# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Syota Sasaki
"""N=16 GW150914 データセットの Zenodo 用パッケージを作る (Issue #29).

出力 (``--out-dir``):

    GW150914_16.tar.xz   GW150914_16/ 以下 (README.md, PROVENANCE.json, SHA256SUMS,
                         output/, reports/)
    README.md            アーカイブ内の README.md と同じもの
    SHA256SUMS           上の 2 ファイルの sha256

同じ入力・同じ revision なら、何度作ってもバイト単位で同じになる。
tar の mtime と所有者を固定し、並び順を名前順にし、xz は単一スレッドで圧縮する。
入れてはいけないもの (生成した .par、formaline-jar、cactus-source など) は、
入力に含まれていても入らず、最後にアーカイブを読み直して確かめる。
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import io
import json
import lzma
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

DATASET_DIRNAME = "GW150914_16"
ARCHIVE_NAME = f"{DATASET_DIRNAME}.tar.xz"
REPOSITORY_URL = "https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit"

# run の出力ディレクトリから、そのまま入れるファイル
OUTPUT_FILES: Tuple[str, ...] = (
    "BH_diagnostics.ah1.gp",
    "BH_diagnostics.ah2.gp",
    "BH_diagnostics.ah3.gp",
    "TwoPunctures.bbh",
    "carpet-grid.asc",
    "carpet-timing..asc",
    *(f"ml_admconstraints-ml_{v}.{r}.asc"
      for v in ("ham", "mom")
      for r in ("average", "maximum", "minimum", "norm2", "norm_inf")),
    "mp_psi4.h5",
    "puncturetracker-pt_loc..asc",
    "quasilocalmeasures-qlm_scalars..asc",
    *(f"systemstatistics-process_memory_mb.{r}.asc"
      for r in ("average", "maximum", "minimum", "norm2", "norm_inf")),
)
STDOUT_ARCNAME = "output/GW150914_16.out"
MEMORY_ARCNAME = "output/container-memory.log"

N28_REPORT_FILES: Tuple[str, ...] = (
    "pass_fail.json",
    *(f"plots/{n}.png" for n in (
        "chi_common", "horizon_mass_common", "orbit_separation",
        "orbit_separation_aligned", "orbit_trajectory", "psi4_22_amplitude",
        "psi4_22_amplitude_aligned", "psi4_22_re", "ringdown_aligned",
    )),
)
LIGO_REPORT_FILES: Tuple[str, ...] = (
    "ligo_comparison.json",
    *(f"plots/{n}.png" for n in (
        "nr_strain", "parameters", "prl_fig1_style", "whitened_strain",
    )),
)

# アーカイブに入っていたら失敗にする名前 (ライセンス上の理由と容量の理由)。大文字小文字は区別しない
FORBIDDEN_PATTERNS: Tuple[str, ...] = (
    r"\.r?par$", r"formaline", r"cactus-source", r"checkpoint", r"chkpt", r"\.(xy|xz|yz|xyz)\.h5$",
)
# レポート JSON の中で、N=16 の入力を指すフィールドと、置き換え後の値 (この run 1 つだけ)。
# 置き換え前の値は、--run-dir と同じディレクトリを指す絶対パス 1 つでなければならない
N16_OUTPUT = f"{DATASET_DIRNAME}/output"
N16_INPUT_FIELDS: Dict[str, Tuple[str, Any]] = {
    "pass_fail.json": ("n16_dir", lambda r: r.get("n16_dir"), [N16_OUTPUT]),
    "ligo_comparison.json": ("sims.N=16", lambda r: (r.get("sims") or {}).get("N=16"), N16_OUTPUT),
}
# JSON の文字列のどこかに現れたら止める、パスらしい部分。file:/// と ~/ と /a/ の形
# (https:// の // や単位の km/s、相対パスの a/b、近似記号の ~0.355 や ~3/s は除く)
PATH_LIKE_RE = re.compile(r"(?:file:///|(?<![\w./])(?:~/|/[\w.-]+/))")
# docker stats の 1 行: epoch  使用量 / 上限  割合
MEMORY_LINE_RE = re.compile(r"(\d+) +(\d+(?:\.\d+)?)([KMGT]iB|B) +/ +\d+(?:\.\d+)?(?:[KMGT]iB|B) +\d+(?:\.\d+)?%")
# メモリログの最初と最後の標本が、run の開始・終了から前後にこれ以上離れていたら止める
MEMORY_LOG_COVERAGE_TOLERANCE_S = 300

FINAL_TIME_RE = re.compile(r"Terminating due to cctk_final_time at t = ([0-9.]+)")
MEM_UNITS = {"B": 1, "KiB": 2 ** 10, "MiB": 2 ** 20, "GiB": 2 ** 30, "TiB": 2 ** 40}
FORMALINE_KEYS = ("Cactus_version", "build_id", "compile_date", "compile_time", "start_time")
XZ_PRESET = 9 | lzma.PRESET_EXTREME


class PackageError(RuntimeError):
    """パッケージを作れない、または作ったものが条件を満たさない."""


@dataclass(frozen=True)
class Member:
    """アーカイブの 1 ファイル (``GW150914_16/`` からの相対パスと中身)."""

    path: str
    data: bytes


# ---------------------------------------------------------------------------
# 入力の読み取り
# ---------------------------------------------------------------------------
def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def rewrite_paths(obj: Any, replacements: Dict[str, str], where: str = "") -> Tuple[Any, List[Dict[str, str]]]:
    """JSON 中の絶対パスを置き換える.

    ``replacements`` のキーに一致する文字列だけを置き換え、それ以外の絶対パスが
    残っていれば ``PackageError`` にする (ホームのパスなどを外に出さないため)。
    """
    applied: List[Dict[str, str]] = []

    def check(text: str, path: str) -> None:
        if text.startswith("/") or text == "~" or text.startswith("~/") or PATH_LIKE_RE.search(text):
            raise PackageError(f"{where}{path}: absolute path left in report: {text}")

    def walk(x: Any, path: str) -> Any:
        if isinstance(x, dict):
            for k in x:
                check(str(k), f"{path} (key {k!r})")
            return {k: walk(v, f"{path}.{k}") for k, v in x.items()}
        if isinstance(x, list):
            return [walk(v, f"{path}[{i}]") for i, v in enumerate(x)]
        if isinstance(x, str):
            key = x.rstrip("/")
            if key in replacements:
                applied.append({"field": path, "to": replacements[key]})
                return replacements[key]
            check(x, path)
        return x

    return walk(obj, ""), applied


def git_revision(repo: Path) -> Tuple[str, bool]:
    """``(HEAD の commit SHA, 追跡中のファイルに未コミットの変更があるか)``."""
    head = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"],
                          check=True, capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(["git", "-C", str(repo), "diff", "--quiet", "HEAD", "--"]).returncode != 0
    return head, dirty


def resolve_revision(repo: Path, rev: str) -> Optional[str]:
    """``git describe`` の出力 (短縮 SHA など) を commit SHA に直す."""
    out = subprocess.run(["git", "-C", str(repo), "rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}"],
                         capture_output=True, text=True)
    return out.stdout.strip() or None


def read_formaline_fields(run_dir: Path) -> Dict[str, str]:
    """``formaline-jar.txt`` から公開してよい項目だけを読む (ファイル自体は入れない)."""
    jar = run_dir / "formaline-jar.txt"
    fields: Dict[str, str] = {}
    if not jar.is_file():
        raise PackageError(f"missing input: {jar}")
    for line in jar.read_text(errors="replace").splitlines():
        m = re.match(r'^([A-Za-z_]+)="(.*)"$', line)
        if m and m.group(1) in FORMALINE_KEYS and m.group(1) not in fields:
            fields[m.group(1)] = m.group(2)
    missing = [k for k in FORMALINE_KEYS if k not in fields]
    if missing:
        raise PackageError(f"{jar}: missing {missing}")
    return fields


def parse_stdout(text: str) -> Dict[str, Any]:
    """Cactus の標準出力から終了時刻と正常終了の印を取る."""
    m = FINAL_TIME_RE.findall(text)
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    return {
        "final_time_M": float(m[-1]) if m else None,
        "ended_with_done": bool(lines) and lines[-1] == "Done.",
    }


def parse_memory_log(text: str) -> Dict[str, Any]:
    """``docker stats`` の記録から peak と標本数を取る."""
    peak = 0.0
    samples = 0
    times: List[int] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        m = MEMORY_LINE_RE.fullmatch(line.strip())
        if not m:
            raise PackageError(f"memory log line {lineno}: unexpected sample {line!r}")
        if times and int(m.group(1)) <= times[-1]:
            raise PackageError(f"memory log line {lineno}: time {m.group(1)} is not after the previous sample")
        peak = max(peak, float(m.group(2)) * MEM_UNITS[m.group(3)])
        samples += 1
        times.append(int(m.group(1)))
    if not times:
        raise PackageError("memory log has no samples")
    gaps = sorted(b - a for a, b in zip(times, times[1:]))
    return {
        "peak_GiB": round(peak / 2 ** 30, 2),
        "samples": samples,
        "median_interval_s": gaps[len(gaps) // 2] if gaps else None,
        "first_sample_utc": _utc(times[0]),
        "last_sample_utc": _utc(times[-1]),
    }


def _utc(epoch: int) -> str:
    return dt.datetime.fromtimestamp(epoch, tz=dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _epoch(utc: str) -> int:
    return int(dt.datetime.strptime(utc, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc).timestamp())


def read_thorn_commits(tsv: Path) -> List[Dict[str, str]]:
    rows = tsv.read_text().splitlines() if tsv.is_file() else []
    if not rows or rows[0].split("\t") != ["repository", "commit", "origin"]:
        raise PackageError(f"{tsv}: missing or unexpected header")
    out = []
    for row in rows[1:]:
        if not row.strip():
            continue
        fields = row.split("\t")
        if len(fields) != 3 or not re.fullmatch(r"[0-9a-f]{40}", fields[1]):
            raise PackageError(f"{tsv}: unexpected row {row!r}")
        out.append(dict(zip(("repository", "commit", "origin"), fields)))
    if not out:
        raise PackageError(f"{tsv}: no repositories listed")
    return out


# ---------------------------------------------------------------------------
# パッケージの組み立て
# ---------------------------------------------------------------------------
@dataclass
class Inputs:
    run_dir: Path
    stdout_log: Path
    memory_log: Path
    n28_report_dir: Path
    ligo_report_dir: Path
    dataset_dir: Path
    repo: Path


def _read(path: Path) -> bytes:
    if not path.is_file():
        raise PackageError(f"missing input: {path}")
    return path.read_bytes()


def _report_member(src: Path, arcname: str, run_dir: Path) -> Tuple[Member, str, List[Dict[str, str]]]:
    """レポート JSON を読み、入力パスを置き換えて整形し直す."""
    report = json.loads(_read(src))
    # 置き換える前に、N=16 の入力がこの run 1 つだけであることを確かめる
    # (別の run のレポートや、既に置き換え済みのレポートを拾わないため)
    aliases: List[str] = []
    if src.name in N16_INPUT_FIELDS:
        field, get, want = N16_INPUT_FIELDS[src.name]
        raw = get(report)
        values = raw if isinstance(want, list) and isinstance(raw, list) else [raw]
        if (isinstance(want, list) != isinstance(raw, list) or len(values) != 1
                or not isinstance(values[0], str) or not values[0].startswith("/")
                or Path(values[0]).resolve() != run_dir.resolve()):
            raise PackageError(f"{arcname}: the N=16 input {field} is {raw!r}, "
                               f"not only the run directory {run_dir}")
        # symlink などの別名で記録されていても、照合した綴りのまま置き換える
        aliases.append(values[0])
    replacements = {p.rstrip("/"): f"{DATASET_DIRNAME}/output"
                    for p in (str(run_dir.resolve()), str(run_dir), *aliases)}
    report, applied = rewrite_paths(report, replacements, where=f"{arcname}: ")
    for a in applied:
        a["file"] = arcname
    data = (json.dumps(report, indent=2, ensure_ascii=False, sort_keys=False) + "\n").encode()
    return Member(arcname, data), str(report.get("revision", "unknown")), applied


def collect(inputs: Inputs, allow_dirty: bool = False) -> Tuple[List[Member], Dict[str, Any]]:
    """アーカイブに入れる ``Member`` 一覧と PROVENANCE.json の中身を作る."""
    members: List[Member] = []
    for name in OUTPUT_FILES:
        members.append(Member(f"output/{name}", _read(inputs.run_dir / name)))
    stdout = _read(inputs.stdout_log)
    memory = _read(inputs.memory_log)
    members.append(Member(STDOUT_ARCNAME, stdout))
    members.append(Member(MEMORY_ARCNAME, memory))

    rewrites: List[Dict[str, str]] = []
    report_revisions: Dict[str, str] = {}
    for sub, names, report_dir in (("n28-comparison", N28_REPORT_FILES, inputs.n28_report_dir),
                                   ("ligo-comparison", LIGO_REPORT_FILES, inputs.ligo_report_dir)):
        for name in names:
            arcname = f"reports/{sub}/{name}"
            if name.endswith(".json"):
                member, rev, applied = _report_member(report_dir / name, arcname, inputs.run_dir)
                members.append(member)
                report_revisions[arcname] = rev
                rewrites.extend(applied)
            else:
                members.append(Member(arcname, _read(report_dir / name)))

    head, dirty = git_revision(inputs.repo)
    if dirty and not allow_dirty:
        raise PackageError("the repository has uncommitted changes; commit them first (or pass --allow-dirty)")
    for arcname, rev in report_revisions.items():
        if rev == "unknown" or rev.endswith("-dirty"):
            if not allow_dirty:
                raise PackageError(f"{arcname} was generated from {rev!r}; rerun make zenodo-reports on a clean tree")
        elif resolve_revision(inputs.repo, rev) != head and not allow_dirty:
            raise PackageError(f"{arcname} was generated at {rev}, not at HEAD {head[:12]}; rerun make zenodo-reports")

    run_info = json.loads(_read(inputs.dataset_dir / "run-info.json"))
    stdout_info = parse_stdout(stdout.decode(errors="replace"))
    memory_info = parse_memory_log(memory.decode())
    sim = run_info["simulation"]
    if stdout_info["final_time_M"] != sim["final_time_M"] or not stdout_info["ended_with_done"]:
        raise PackageError(f"stdout log does not match run-info.json: {stdout_info}")
    if memory_info["peak_GiB"] != sim["peak_container_memory_GiB"]:
        raise PackageError(f"memory log peak {memory_info['peak_GiB']} GiB != run-info.json "
                           f"{sim['peak_container_memory_GiB']} GiB")
    tol = MEMORY_LOG_COVERAGE_TOLERANCE_S
    if (abs(_epoch(memory_info["first_sample_utc"]) - _epoch(sim["start_utc"])) > tol
            or abs(_epoch(memory_info["last_sample_utc"]) - _epoch(sim["end_utc"])) > tol):
        raise PackageError(f"memory log covers {memory_info['first_sample_utc']} to {memory_info['last_sample_utc']}, "
                           f"not the run {sim['start_utc']} to {sim['end_utc']}")

    mtime = dt.datetime.strptime(run_info["dataset"]["packaging_mtime_utc"], "%Y-%m-%dT%H:%M:%SZ")
    provenance = {
        "dataset": run_info["dataset"],
        "simulation": run_info["simulation"],
        "execution": run_info["execution"],
        "build": run_info["build"],
        "cactus_formaline": read_formaline_fields(inputs.run_dir),
        "parameter_file": run_info["parameter_file"],
        "checked_against_files": {
            "final_time_M_from_stdout": stdout_info["final_time_M"],
            "stdout_ends_with_done": stdout_info["ended_with_done"],
            "memory_log": memory_info,
        },
        "repository_commits": read_thorn_commits(inputs.dataset_dir / "thorn-commits.tsv"),
        "packaging": {
            "repository": REPOSITORY_URL,
            "revision": head,
            "uncommitted_changes": dirty,
            "report_revisions": report_revisions,
            "report_path_rewrites": rewrites,
            "archive": {
                "format": "POSIX tar (pax), xz preset 9e, CRC64, single thread",
                "mtime_utc": run_info["dataset"]["packaging_mtime_utc"],
                "owner": "0:0",
                "order": "sorted by path",
            },
            "python": platform.python_version(),
        },
    }
    readme = _read(inputs.dataset_dir / "README.md")
    members.append(Member("README.md", readme))
    members.append(Member("PROVENANCE.json",
                          (json.dumps(provenance, indent=2, ensure_ascii=False) + "\n").encode()))
    members.sort(key=lambda m: m.path)
    members.append(Member("SHA256SUMS", sha256sums(members).encode()))
    members.sort(key=lambda m: m.path)
    meta = {"mtime": int(mtime.replace(tzinfo=dt.timezone.utc).timestamp()), "revision": head,
            "dirty": dirty, "readme": readme}
    return members, meta


def check_reports(report_dir: Path) -> List[str]:
    """``report_dir`` の n28-comparison/ と ligo-comparison/ に、梱包するレポートがそろっているか.

    Returns:
        足りないファイルのパス (空ならそろっている)
    """
    missing = []
    for sub, names in (("n28-comparison", N28_REPORT_FILES), ("ligo-comparison", LIGO_REPORT_FILES)):
        missing += [str(report_dir / sub / n) for n in names if not (report_dir / sub / n).is_file()]
    return missing


REPORT_SUBDIRS = ("n28-comparison", "ligo-comparison")


def swap_reports(staged: Path, dest: Path) -> None:
    """``dest`` の n28-comparison/ と ligo-comparison/ を ``staged`` のもので置き換える.

    ``staged`` にレポートがそろっていなければ何もしない。置き換えの途中で失敗したら、
    動かしたものを戻して元の 2 つを残す。古いものは置き換えが済むまで
    ``dest`` の隣の一時ディレクトリに置き、済んでから消す。
    ``dest`` の他のファイルには触れない。
    """
    missing = check_reports(staged)
    if missing:
        raise PackageError("missing report files: " + ", ".join(missing))
    dest.mkdir(parents=True, exist_ok=True)
    old = Path(tempfile.mkdtemp(prefix=".zenodo-reports-old.", dir=dest.parent))
    moved_old: List[str] = []
    moved_new: List[str] = []
    try:
        for sub in REPORT_SUBDIRS:
            if (dest / sub).exists():
                os.rename(dest / sub, old / sub)
                moved_old.append(sub)
        for sub in REPORT_SUBDIRS:
            os.rename(staged / sub, dest / sub)
            moved_new.append(sub)
    except OSError as e:
        try:
            for sub in reversed(moved_new):
                os.rename(dest / sub, staged / sub)
            for sub in reversed(moved_old):
                os.rename(old / sub, dest / sub)
        except OSError as e2:
            raise PackageError(f"could not replace the reports in {dest} ({e}) nor put the old ones back ({e2}); "
                               f"the old reports are in {old}") from e2
        old.rmdir()
        raise PackageError(f"could not replace the reports in {dest}; the old ones were put back ({e})") from e
    shutil.rmtree(old)


def sha256sums(members: Iterable[Member]) -> str:
    return "".join(f"{sha256_hex(m.data)}  {m.path}\n" for m in sorted(members, key=lambda m: m.path)
                   if m.path != "SHA256SUMS")


def _dirs_of(paths: Iterable[str]) -> List[str]:
    dirs = set()
    for p in paths:
        parts = p.split("/")[:-1]
        for i in range(1, len(parts) + 1):
            dirs.add("/".join(parts[:i]))
    return sorted(dirs)


def tar_xz_bytes(members: Sequence[Member], mtime: int) -> bytes:
    """決まった形の tar.xz を作る (入力が同じならバイト単位で同じ)."""
    buf = io.BytesIO()
    with lzma.LZMAFile(buf, "wb", format=lzma.FORMAT_XZ, check=lzma.CHECK_CRC64, preset=XZ_PRESET) as xz:
        with tarfile.open(fileobj=xz, mode="w", format=tarfile.PAX_FORMAT) as tar:
            entries: List[Tuple[str, Optional[Member]]] = [(DATASET_DIRNAME, None)]
            entries += [(f"{DATASET_DIRNAME}/{d}", None) for d in _dirs_of(m.path for m in members)]
            entries += [(f"{DATASET_DIRNAME}/{m.path}", m) for m in members]
            for name, member in sorted(entries, key=lambda e: e[0]):
                info = tarfile.TarInfo(name)
                info.mtime = mtime
                info.uid = info.gid = 0
                info.uname = info.gname = ""
                if member is None:
                    info.type = tarfile.DIRTYPE
                    info.mode = 0o755
                    tar.addfile(info)
                else:
                    info.mode = 0o644
                    info.size = len(member.data)
                    tar.addfile(info, io.BytesIO(member.data))
    return buf.getvalue()


def verify_archive(archive: bytes, members: Sequence[Member]) -> None:
    """アーカイブを読み直し、中身と禁止パターンを確かめる."""
    expected = {f"{DATASET_DIRNAME}/{m.path}": sha256_hex(m.data) for m in members}
    found: Dict[str, str] = {}
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:xz") as tar:
        for info in tar.getmembers():
            if not (info.name == DATASET_DIRNAME or info.name.startswith(DATASET_DIRNAME + "/")):
                raise PackageError(f"unexpected top-level entry: {info.name}")
            for pat in FORBIDDEN_PATTERNS:
                if re.search(pat, info.name, flags=re.IGNORECASE):
                    raise PackageError(f"forbidden entry in archive: {info.name}")
            if info.isfile():
                f = tar.extractfile(info)
                assert f is not None
                found[info.name] = sha256_hex(f.read())
    if found != expected:
        raise PackageError("archive content does not match the collected files")


def build(inputs: Inputs, out_dir: Path, allow_dirty: bool = False) -> Dict[str, str]:
    """パッケージを ``out_dir`` に書き、ファイル名から sha256 への対応を返す."""
    members, meta = collect(inputs, allow_dirty=allow_dirty)
    archive = tar_xz_bytes(members, meta["mtime"])
    verify_archive(archive, members)
    out_dir.mkdir(parents=True, exist_ok=True)
    sums = {ARCHIVE_NAME: sha256_hex(archive), "README.md": sha256_hex(meta["readme"])}
    # SHA256SUMS を最後に置き換える。途中で止まると一覧と中身が食い違い、upload.py が拒否する
    for name, data in ((ARCHIVE_NAME, archive), ("README.md", meta["readme"]),
                       ("SHA256SUMS", "".join(f"{h}  {n}\n" for n, h in sorted(sums.items())).encode())):
        tmp = out_dir / f".{name}.tmp"
        tmp.write_bytes(data)
        os.replace(tmp, out_dir / name)
    return sums


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--swap-reports", nargs=2, type=Path, default=None, metavar=("STAGED", "DEST"),
                   help="only replace DEST/n28-comparison and DEST/ligo-comparison with those in STAGED, "
                        "once STAGED holds every report file; on failure the old ones are put back")
    p.add_argument("--run-dir", type=Path, required=True, help="N=16 run output directory")
    p.add_argument("--stdout-log", type=Path, required=True, help="cactus_sim stdout/stderr log")
    p.add_argument("--memory-log", type=Path, required=True, help="docker stats memory log")
    p.add_argument("--n28-report-dir", type=Path, required=True, help="compare_stage_c output (JSON + plots/)")
    p.add_argument("--ligo-report-dir", type=Path, required=True, help="compare_ligo output (JSON + plots/)")
    p.add_argument("--dataset-dir", type=Path, required=True,
                   help="zenodo/<dataset>/ (README.md, run-info.json, thorn-commits.tsv)")
    p.add_argument("--out-dir", type=Path, required=True)
    p.add_argument("--repo", type=Path, default=Path("."))
    p.add_argument("--allow-dirty", action="store_true",
                   help="allow uncommitted changes and reports from another revision (rehearsal only)")
    return p.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    if argv is None:
        argv = sys.argv[1:]
    if argv[:1] == ["--swap-reports"] and len(argv) == 3:
        try:
            swap_reports(Path(argv[1]), Path(argv[2]))
        except PackageError as e:
            print(f"[build_package] ERROR: {e}", file=sys.stderr)
            return 1
        print(f"[build_package] replaced {', '.join(REPORT_SUBDIRS)} in {argv[2]}")
        return 0
    args = parse_args(argv)
    inputs = Inputs(args.run_dir, args.stdout_log, args.memory_log, args.n28_report_dir,
                    args.ligo_report_dir, args.dataset_dir, args.repo)
    try:
        sums = build(inputs, args.out_dir, allow_dirty=args.allow_dirty)
    except PackageError as e:
        print(f"[build_package] ERROR: {e}", file=sys.stderr)
        return 1
    for name, h in sorted(sums.items()):
        size = (args.out_dir / name).stat().st_size
        print(f"[build_package] {h}  {name}  ({size:,} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
