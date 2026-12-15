# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Syota Sasaki
"""Zenodo パッケージ作成とアップロードのテスト (Issue #29).

スコープ:
    1. 同じ入力から 2 回作ったパッケージがバイト単位で同じ。中身の一覧、権限、所有者が決まっている
    2. 入れてはいけないファイル (.par, formaline-jar, cactus-source, checkpoint, 2D/3D slice) が入らない
    3. レポート JSON の絶対パスの置き換えと、未知の絶対パスや別の run を指す入力の拒否
    4. dirty / 古い revision のレポートや、run-info.json と合わないログを拒否する
    5. アップロード: ドラフトの使い回し、md5 とメタデータの照合、環境の取り違えの拒否、
       publish の確認 (偽の API で)
"""

from __future__ import annotations

import hashlib
import io
import json
import subprocess
import tarfile
from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest

from scripts.analyze import _revision
from scripts.zenodo import build_package as bp
from scripts.zenodo import upload as up

pytestmark = pytest.mark.smoke

HEAD = "0123456789abcdef0123456789abcdef01234567"
FORMALINE = ('Cactus_version="4.18.0"\nbuild_id="b1"\ncompile_date="Dec 11 2026"\n'
             'compile_time="12:00:00"\nstart_time="21:29:41"\nparameter_file="SECRET PAR"\n')

# 配布の契約: アーカイブに入るファイルの一覧 (build_package の定数から独立に書く)
EXPECTED_FILES = sorted([
    "GW150914_16/PROVENANCE.json",
    "GW150914_16/README.md",
    "GW150914_16/SHA256SUMS",
    "GW150914_16/output/BH_diagnostics.ah1.gp",
    "GW150914_16/output/BH_diagnostics.ah2.gp",
    "GW150914_16/output/BH_diagnostics.ah3.gp",
    "GW150914_16/output/GW150914_16.out",
    "GW150914_16/output/TwoPunctures.bbh",
    "GW150914_16/output/carpet-grid.asc",
    "GW150914_16/output/carpet-timing..asc",
    "GW150914_16/output/container-memory.log",
    *(f"GW150914_16/output/ml_admconstraints-ml_{v}.{r}.asc"
      for v in ("ham", "mom") for r in ("average", "maximum", "minimum", "norm2", "norm_inf")),
    "GW150914_16/output/mp_psi4.h5",
    "GW150914_16/output/puncturetracker-pt_loc..asc",
    "GW150914_16/output/quasilocalmeasures-qlm_scalars..asc",
    *(f"GW150914_16/output/systemstatistics-process_memory_mb.{r}.asc"
      for r in ("average", "maximum", "minimum", "norm2", "norm_inf")),
    "GW150914_16/reports/ligo-comparison/ligo_comparison.json",
    *(f"GW150914_16/reports/ligo-comparison/plots/{n}.png"
      for n in ("nr_strain", "parameters", "prl_fig1_style", "whitened_strain")),
    "GW150914_16/reports/n28-comparison/pass_fail.json",
    *(f"GW150914_16/reports/n28-comparison/plots/{n}.png"
      for n in ("chi_common", "horizon_mass_common", "orbit_separation", "orbit_separation_aligned",
                "orbit_trajectory", "psi4_22_amplitude", "psi4_22_amplitude_aligned", "psi4_22_re",
                "ringdown_aligned")),
])


def _write(path: Path, data: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data)
    return path


@pytest.fixture
def inputs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> bp.Inputs:
    run = tmp_path / "run"
    for name in bp.OUTPUT_FILES:
        _write(run / name, f"# {name}\n1 2 3\n")
    # 入れてはいけないもの
    _write(run / "formaline-jar.txt", FORMALINE)
    _write(run / "gw150914-n16-stage-c.par", "SECRET PAR\n")
    _write(run / "cactus-source" / "Cactus-source-X.tar.gz", "x")
    _write(run / "alpha.0.xy.h5", "slice")

    stdout = _write(tmp_path / "logs" / "run.log",
                    "Cactus\nINFO (Carpet): Terminating due to cctk_final_time at t = 1700.013462\n\nDone.\n")
    memory = _write(tmp_path / "logs" / "mem.log",
                    "# timestamp_epoch  mem_usage  /  mem_limit  mem_percent\n"
                    "1797024580 125.6MiB / 80GiB 0.15%\n1797024611 29.71GiB / 80GiB 37%\n"
                    "1797329493 27GiB / 80GiB 33%\n")

    n28 = tmp_path / "reports" / "n28"
    _write(n28 / "pass_fail.json", json.dumps({"revision": "abc1234", "n16_dir": [str(run)],
                                               "n28_dir": "data/GW150914_28"}))
    for name in bp.N28_REPORT_FILES[1:]:
        _write(n28 / name, f"png {name}")
    ligo = tmp_path / "reports" / "ligo"
    _write(ligo / "ligo_comparison.json", json.dumps({"revision": "abc1234", "sims": {"N=16": str(run) + "/"}}))
    for name in bp.LIGO_REPORT_FILES[1:]:
        _write(ligo / name, f"png {name}")

    ds = tmp_path / "dataset"
    _write(ds / "README.md", "# readme\n")
    _write(ds / "thorn-commits.tsv", "repository\tcommit\torigin\nCarpet\t" + "a" * 40 + "\thttps://x\n")
    _write(ds / "run-info.json", json.dumps({
        "dataset": {"name": "GW150914_16", "version": "1.0.0", "packaging_mtime_utc": "2026-12-15T10:12:05Z"},
        "simulation": {"final_time_M": 1700.013462, "peak_container_memory_GiB": 29.71,
                       "start_utc": "2026-12-11T21:29:41Z", "end_utc": "2026-12-15T10:12:05Z"},
        "execution": {}, "build": {}, "parameter_file": {"included": False},
    }))

    monkeypatch.setattr(bp, "git_revision", lambda repo: (HEAD, False))
    monkeypatch.setattr(bp, "resolve_revision", lambda repo, rev: HEAD if rev == "abc1234" else None)
    return bp.Inputs(run, stdout, memory, n28, ligo, ds, tmp_path)


def _names(archive: bytes) -> List[str]:
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:xz") as tar:
        return tar.getnames()


def _member(archive: bytes, name: str) -> bytes:
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:xz") as tar:
        f = tar.extractfile(f"GW150914_16/{name}")
        assert f is not None
        return f.read()


def _archive(out: Path) -> bytes:
    return (out / "GW150914_16.tar.xz").read_bytes()


def test_package_is_byte_identical_when_rebuilt(inputs: bp.Inputs, tmp_path: Path) -> None:
    a = bp.build(inputs, tmp_path / "out1")
    b = bp.build(inputs, tmp_path / "out2")
    assert a == b
    for name in ("GW150914_16.tar.xz", "README.md", "SHA256SUMS"):
        assert (tmp_path / "out1" / name).read_bytes() == (tmp_path / "out2" / name).read_bytes()


def test_archive_holds_exactly_the_expected_files(inputs: bp.Inputs, tmp_path: Path) -> None:
    bp.build(inputs, tmp_path / "out")
    with tarfile.open(fileobj=io.BytesIO(_archive(tmp_path / "out")), mode="r:xz") as tar:
        infos = tar.getmembers()
    assert [i.name for i in infos] == sorted(i.name for i in infos)
    assert sorted(i.name for i in infos if i.isfile()) == EXPECTED_FILES
    assert sorted(i.name for i in infos if i.isdir()) == [
        "GW150914_16", "GW150914_16/output", "GW150914_16/reports",
        "GW150914_16/reports/ligo-comparison", "GW150914_16/reports/ligo-comparison/plots",
        "GW150914_16/reports/n28-comparison", "GW150914_16/reports/n28-comparison/plots"]
    for info in infos:
        assert (info.uid, info.gid, info.uname, info.gname) == (0, 0, "", "")
        assert info.mtime == 1797329525  # 2026-12-15T10:12:05Z
        assert info.mode == (0o755 if info.isdir() else 0o644)


def test_excluded_inputs_do_not_leak(inputs: bp.Inputs, tmp_path: Path) -> None:
    bp.build(inputs, tmp_path / "out")
    archive = _archive(tmp_path / "out")
    blob = b"".join(_member(archive, n.split("/", 1)[1]) for n in EXPECTED_FILES)
    assert b"SECRET PAR" not in blob and b"slice" not in blob


def test_inner_and_outer_checksums(inputs: bp.Inputs, tmp_path: Path) -> None:
    out = tmp_path / "out"
    bp.build(inputs, out)
    archive = _archive(out)
    sums = _member(archive, "SHA256SUMS").decode().splitlines()
    assert sorted(line.split("  ")[1] for line in sums) == sorted(
        n.split("/", 1)[1] for n in EXPECTED_FILES if not n.endswith("/SHA256SUMS"))
    for line in sums:
        digest, name = line.split("  ")
        assert hashlib.sha256(_member(archive, name)).hexdigest() == digest
    outer = dict(reversed(line.split("  ")) for line in (out / "SHA256SUMS").read_text().splitlines())
    assert outer == {"GW150914_16.tar.xz": hashlib.sha256(archive).hexdigest(),
                     "README.md": hashlib.sha256((out / "README.md").read_bytes()).hexdigest()}
    assert (out / "README.md").read_bytes() == _member(archive, "README.md") == b"# readme\n"


def test_report_paths_are_rewritten(inputs: bp.Inputs, tmp_path: Path) -> None:
    bp.build(inputs, tmp_path / "out")
    archive = _archive(tmp_path / "out")
    n28 = json.loads(_member(archive, "reports/n28-comparison/pass_fail.json"))
    ligo = json.loads(_member(archive, "reports/ligo-comparison/ligo_comparison.json"))
    assert n28["n16_dir"] == ["GW150914_16/output"]
    assert n28["n28_dir"] == "data/GW150914_28"
    assert ligo["sims"]["N=16"] == "GW150914_16/output"
    prov = json.loads(_member(archive, "PROVENANCE.json"))
    assert len(prov["packaging"]["report_path_rewrites"]) == 2
    assert prov["cactus_formaline"] == {"Cactus_version": "4.18.0", "build_id": "b1", "compile_date": "Dec 11 2026",
                                        "compile_time": "12:00:00", "start_time": "21:29:41"}
    mem = prov["checked_against_files"]["memory_log"]
    assert (mem["peak_GiB"], mem["samples"]) == (29.71, 3)
    assert (mem["first_sample_utc"], mem["last_sample_utc"]) == ("2026-12-11T21:29:40Z", "2026-12-15T10:11:33Z")


@pytest.mark.parametrize("obj", [{"a": ["/home/someone/data"]}, {"a": "~/data"}, {"a": "~"}, {"a": "see /home/someone/x"},
                                 {"/home/someone/x": 1}, {"a": {"b": "/mnt/nas/x"}}, {"a": "see ~/file.txt"},
                                 {"a": "file:///home/user/run"}, {"a": "dir:/home/user/run"},
                                 {"a": "PATH=a:/home/user/bin"}])
def test_unknown_absolute_path_is_rejected(obj: Dict[str, Any]) -> None:
    with pytest.raises(bp.PackageError, match="absolute path"):
        bp.rewrite_paths(obj, {"/run": "x"})


def test_path_rewrite_keeps_relative_paths_and_urls() -> None:
    keep = {"b": "rel/path", "c": "https://gwosc.org/x/y", "d": "km/s", "e": "10.5281/zenodo.155394",
            "f": "GW150914_16/output", "g": "a / b", "h": "rate ~3/s", "i": "1 M ~0.355 ms", "j": "~0.355 ms",
            "k": "~3/s"}
    out, applied = bp.rewrite_paths({"a": "/run/", **keep}, {"/run": "x"})
    assert out == {"a": "x", **keep}
    assert applied == [{"field": ".a", "to": "x"}]


@pytest.mark.parametrize("report", ["n28", "ligo"])
@pytest.mark.parametrize("rev", ["abc1234-dirty", "unknown", "fffffff"])
def test_dirty_or_stale_reports_are_rejected(inputs: bp.Inputs, tmp_path: Path, report: str, rev: str) -> None:
    path = (inputs.n28_report_dir / "pass_fail.json" if report == "n28"
            else inputs.ligo_report_dir / "ligo_comparison.json")
    data = json.loads(path.read_text())
    data["revision"] = rev
    path.write_text(json.dumps(data))
    with pytest.raises(bp.PackageError, match="generated"):
        bp.build(inputs, tmp_path / "out")
    bp.build(inputs, tmp_path / "out", allow_dirty=True)


@pytest.mark.parametrize("report,change", [("n28", "other"), ("n28", "extra"), ("n28", "missing"),
                                           ("ligo", "other"), ("ligo", "missing")])
def test_report_from_another_run_is_rejected(inputs: bp.Inputs, tmp_path: Path, report: str, change: str) -> None:
    path = (inputs.n28_report_dir / "pass_fail.json" if report == "n28"
            else inputs.ligo_report_dir / "ligo_comparison.json")
    data = json.loads(path.read_text())
    if report == "n28":
        data["n16_dir"] = {"other": ["unrelated/relative/run"], "missing": [],
                           "extra": [str(inputs.run_dir), "unrelated/relative/run"]}[change]
    elif change == "other":
        data["sims"]["N=16"] = "unrelated/relative/run"
    else:
        del data["sims"]["N=16"]
    path.write_text(json.dumps(data))
    with pytest.raises(bp.PackageError, match="N=16 input"):
        bp.build(inputs, tmp_path / "out")


def test_reports_already_rewritten_are_rejected(inputs: bp.Inputs, tmp_path: Path) -> None:
    # 配布用の相対名は run に依らず同じなので、置き換える前の値で照合しないと別 run のものが通る
    for path, key in ((inputs.n28_report_dir / "pass_fail.json", "n16_dir"),
                      (inputs.ligo_report_dir / "ligo_comparison.json", "sims")):
        data = json.loads(path.read_text())
        data[key] = ["GW150914_16/output"] if key == "n16_dir" else {"N=16": "GW150914_16/output"}
        path.write_text(json.dumps(data))
        with pytest.raises(bp.PackageError, match="N=16 input"):
            bp.build(inputs, tmp_path / "out")


def test_report_from_another_absolute_run_is_rejected(inputs: bp.Inputs, tmp_path: Path) -> None:
    other = tmp_path / "other-run"
    other.mkdir()
    path = inputs.ligo_report_dir / "ligo_comparison.json"
    data = json.loads(path.read_text())
    data["sims"]["N=16"] = str(other)
    path.write_text(json.dumps(data))
    with pytest.raises(bp.PackageError, match="N=16 input"):
        bp.build(inputs, tmp_path / "out")


def test_relative_run_path_is_rejected_even_if_it_points_at_the_run(inputs: bp.Inputs, tmp_path: Path,
                                                                     monkeypatch: pytest.MonkeyPatch) -> None:
    # 相対パスは置き換えの対象にならず、そのまま配布物に残ってしまう
    monkeypatch.chdir(inputs.run_dir.parent)
    path = inputs.n28_report_dir / "pass_fail.json"
    data = json.loads(path.read_text())
    data["n16_dir"] = [inputs.run_dir.name]
    path.write_text(json.dumps(data))
    with pytest.raises(bp.PackageError, match="N=16 input"):
        bp.build(inputs, tmp_path / "out")


def test_run_path_recorded_through_a_symlink_is_replaced(inputs: bp.Inputs, tmp_path: Path) -> None:
    # 照合は resolve で通すので、置き換えも記録された綴りで行う (でないと後段で止まる)
    alias = tmp_path / "alias-of-run"
    alias.symlink_to(inputs.run_dir)
    for path, key in ((inputs.n28_report_dir / "pass_fail.json", "n16_dir"),
                      (inputs.ligo_report_dir / "ligo_comparison.json", "sims")):
        data = json.loads(path.read_text())
        data[key] = [str(alias)] if key == "n16_dir" else {"N=16": str(alias) + "/"}
        path.write_text(json.dumps(data))
    out = tmp_path / "out"
    bp.build(inputs, out)
    n28 = json.loads(_member(_archive(out), "reports/n28-comparison/pass_fail.json"))
    ligo = json.loads(_member(_archive(out), "reports/ligo-comparison/ligo_comparison.json"))
    assert n28["n16_dir"] == ["GW150914_16/output"]
    assert ligo["sims"]["N=16"] == "GW150914_16/output"


def test_uncommitted_changes_are_rejected(inputs: bp.Inputs, tmp_path: Path,
                                         monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(bp, "git_revision", lambda repo: (HEAD, True))
    with pytest.raises(bp.PackageError, match="uncommitted"):
        bp.build(inputs, tmp_path / "out")
    bp.build(inputs, tmp_path / "out", allow_dirty=True)


@pytest.mark.parametrize("name", ["output/gw150914.par", "output/GW150914.rpar", "output/X.PAR",
                                  "output/formaline-jar.txt", "output/cactus-source/x.tar.gz",
                                  "output/alpha.0.xy.h5", "output/alpha.0.xz.h5", "output/alpha.0.yz.h5",
                                  "output/alpha.xyz.h5", "output/checkpoint.chkpt.it_0.h5",
                                  "output/run.CHKPT.h5"])
def test_verify_archive_rejects_forbidden_names(name: str) -> None:
    members = [bp.Member("README.md", b"r"), bp.Member(name, b"x")]
    archive = bp.tar_xz_bytes(members, 0)
    with pytest.raises(bp.PackageError, match="forbidden"):
        bp.verify_archive(archive, members)


def test_verify_archive_compares_the_content() -> None:
    members = [bp.Member("README.md", b"r"), bp.Member("output/a.asc", b"1")]
    archive = bp.tar_xz_bytes(members, 0)
    bp.verify_archive(archive, members)
    with pytest.raises(bp.PackageError, match="does not match"):
        bp.verify_archive(archive, [bp.Member("README.md", b"r"), bp.Member("output/a.asc", b"2")])
    with pytest.raises(bp.PackageError, match="does not match"):
        bp.verify_archive(archive, members + [bp.Member("output/b.asc", b"3")])


def test_archive_is_compressed_with_the_stated_settings() -> None:
    # 解凍して、PROVENANCE に書いた設定で圧縮し直すとバイト単位で一致する (preset 1 などでは一致しない)
    import lzma
    members = [bp.Member("README.md", b"r" * 5000), bp.Member("output/a.asc", bytes(range(256)) * 300)]
    archive = bp.tar_xz_bytes(members, 0)
    again = lzma.compress(lzma.decompress(archive), format=lzma.FORMAT_XZ, check=lzma.CHECK_CRC64,
                          preset=9 | lzma.PRESET_EXTREME)
    assert again == archive


def test_archive_is_xz_with_crc64() -> None:
    archive = bp.tar_xz_bytes([bp.Member("README.md", b"r")], 0)
    assert archive[:6] == b"\xfd7zXZ\x00"   # xz の magic
    assert archive[6:8] == b"\x00\x04"       # stream flags: check = CRC64
    assert bp.XZ_PRESET == 9 | __import__("lzma").PRESET_EXTREME


def test_build_runs_the_archive_check(inputs: bp.Inputs, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    collect = bp.collect

    def with_par(*a: Any, **kw: Any) -> Any:
        members, meta = collect(*a, **kw)
        return members + [bp.Member("output/leaked.par", b"x")], meta

    monkeypatch.setattr(bp, "collect", with_par)
    with pytest.raises(bp.PackageError, match="forbidden"):
        bp.build(inputs, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_memory_peak_must_match_run_info(inputs: bp.Inputs, tmp_path: Path) -> None:
    inputs.memory_log.write_text("1797024580 30.5GiB / 80GiB 38%\n1797329493 1GiB / 80GiB 1%\n")
    with pytest.raises(bp.PackageError, match="peak"):
        bp.build(inputs, tmp_path / "out")


@pytest.mark.parametrize("lines", [
    ["1797024611 29.71GiB / 80GiB 37%"],                                       # peak だけ同じ 1 行
    ["1797020000 1GiB / 80GiB 1%", "1797024611 29.71GiB / 80GiB 37%", "1797329493 27GiB / 80GiB 33%"],  # 開始が早すぎる
    ["1797024580 1GiB / 80GiB 1%", "1797024611 29.71GiB / 80GiB 37%", "1797339493 27GiB / 80GiB 33%"],  # 終了が遅すぎる
    ["1796900000 1GiB / 80GiB 1%", "1797024611 29.71GiB / 80GiB 37%", "1797500000 27GiB / 80GiB 33%"],  # 前後に広すぎる
])
def test_memory_log_must_cover_the_run(inputs: bp.Inputs, tmp_path: Path, lines: List[str]) -> None:
    inputs.memory_log.write_text("\n".join(lines) + "\n")
    with pytest.raises(bp.PackageError, match="covers"):
        bp.build(inputs, tmp_path / "out")


@pytest.mark.parametrize("text", ["oops\n", "1797024580\n", "abc 1GiB / 80GiB 1%\n", "# header only\n",
                                  "1797024580 1GiB\n", "1797024580 1.2.3GiB / 80GiB 1%\n",
                                  "1797024580 1GiB / 80GiB\n"])
def test_malformed_memory_log_is_a_package_error(inputs: bp.Inputs, tmp_path: Path, text: str) -> None:
    inputs.memory_log.write_text(text)
    with pytest.raises(bp.PackageError):
        bp.build(inputs, tmp_path / "out")


def test_memory_log_error_names_the_line() -> None:
    with pytest.raises(bp.PackageError, match="line 3"):
        bp.parse_memory_log("# header\n1797024580 1GiB / 80GiB 1%\n1797024611 1GiB\n")


def test_memory_log_out_of_order_sample_is_rejected(inputs: bp.Inputs, tmp_path: Path) -> None:
    # 両端は run に合っているが、途中に run の後の標本がある
    inputs.memory_log.write_text("1797024580 1GiB / 80GiB 1%\n1797500000 29.71GiB / 80GiB 37%\n"
                                 "1797329493 1GiB / 80GiB 1%\n")
    with pytest.raises(bp.PackageError, match="line 3: time 1797329493 is not after"):
        bp.build(inputs, tmp_path / "out")


def _stage_reports(inputs: bp.Inputs, top: Path, tag: str) -> Path:
    """``top`` に n28-comparison/ と ligo-comparison/ を作る (中身の末尾に ``tag``)."""
    for sub, src in (("n28-comparison", inputs.n28_report_dir), ("ligo-comparison", inputs.ligo_report_dir)):
        for f in src.rglob("*"):
            if f.is_file():
                _write(top / sub / f.relative_to(src), f.read_text() + tag)
    return top


def _tags(dest: Path) -> List[str]:
    return [(dest / sub / names[0]).read_text()[-3:] for sub, names in
            (("n28-comparison", bp.N28_REPORT_FILES), ("ligo-comparison", bp.LIGO_REPORT_FILES))]


def test_check_reports_lists_missing_files(inputs: bp.Inputs, tmp_path: Path) -> None:
    top = _stage_reports(inputs, tmp_path / "rep", "new")
    assert bp.check_reports(top) == []
    (top / "ligo-comparison" / bp.LIGO_REPORT_FILES[-1]).unlink()
    assert bp.check_reports(top) == [str(top / "ligo-comparison" / bp.LIGO_REPORT_FILES[-1])]


def test_swap_reports_replaces_only_the_two_subdirs(inputs: bp.Inputs, tmp_path: Path) -> None:
    reports = tmp_path / "area"
    dest = _stage_reports(inputs, reports / "ds", "old")
    _write(dest / "keep.txt", "keep")
    staged = _stage_reports(inputs, reports / ".staged", "new")
    assert bp.main(["--swap-reports", str(staged), str(dest)]) == 0
    assert _tags(dest) == ["new", "new"] and (dest / "keep.txt").read_text() == "keep"
    assert sorted(p.name for p in reports.iterdir()) == [".staged", "ds"]  # 古いものの一時置き場は消えた


def test_swap_reports_does_nothing_when_a_file_is_missing(inputs: bp.Inputs, tmp_path: Path) -> None:
    dest = _stage_reports(inputs, tmp_path / "area" / "ds", "old")
    staged = _stage_reports(inputs, tmp_path / "area" / ".staged", "new")
    (staged / "n28-comparison" / bp.N28_REPORT_FILES[-1]).unlink()
    assert bp.main(["--swap-reports", str(staged), str(dest)]) == 1
    assert _tags(dest) == ["old", "old"]


def test_swap_reports_puts_the_old_ones_back_when_a_move_fails(inputs: bp.Inputs, tmp_path: Path,
                                                                monkeypatch: pytest.MonkeyPatch) -> None:
    reports = tmp_path / "area"
    dest = _stage_reports(inputs, reports / "ds", "old")
    staged = _stage_reports(inputs, reports / ".staged", "new")
    rename = bp.os.rename

    def fail_second_new(src: Any, dst: Any) -> None:
        if Path(src) == staged / "ligo-comparison":  # 2 つ目の新しいレポートを入れるところで失敗
            raise OSError("injected")
        rename(src, dst)

    monkeypatch.setattr(bp.os, "rename", fail_second_new)
    with pytest.raises(bp.PackageError, match="the old ones were put back"):
        bp.swap_reports(staged, dest)
    assert _tags(dest) == ["old", "old"]
    assert bp.check_reports(staged) == []  # 新しいものも元の場所に戻った
    assert sorted(p.name for p in reports.iterdir()) == [".staged", "ds"]


def test_swap_reports_keeps_the_old_ones_if_putting_back_fails(inputs: bp.Inputs, tmp_path: Path,
                                                               monkeypatch: pytest.MonkeyPatch) -> None:
    reports = tmp_path / "area"
    dest = _stage_reports(inputs, reports / "ds", "old")
    staged = _stage_reports(inputs, reports / ".staged", "new")
    rename = bp.os.rename

    def fail(src: Any, dst: Any) -> None:
        if Path(src) == staged / "ligo-comparison" or Path(dst) == dest / "ligo-comparison":
            raise OSError("injected")
        rename(src, dst)

    monkeypatch.setattr(bp.os, "rename", fail)
    with pytest.raises(bp.PackageError, match="the old reports are in"):
        bp.swap_reports(staged, dest)
    (old,) = reports.glob(".zenodo-reports-old.*")
    assert (old / "ligo-comparison" / bp.LIGO_REPORT_FILES[0]).read_text().endswith("old")


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                           *args], check=True, capture_output=True, text=True).stdout.strip()


def test_revision_does_not_change_with_a_tag(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    _write(repo / "a.txt", "a\n")
    _git(repo, "add", "a.txt")
    _git(repo, "commit", "-q", "-m", "a")
    monkeypatch.setattr(_revision, "REPO", repo)
    before = _revision.git_revision()
    assert before == _git(repo, "rev-parse", "HEAD")[:_revision.SHORT_SHA_LEN]
    _git(repo, "tag", "-a", "v1", "-m", "v1")
    assert _revision.git_revision() == before
    (repo / "a.txt").write_text("b\n")
    assert _revision.git_revision() == before + "-dirty"


@pytest.mark.parametrize("text", ["", "repository\tcommit\n", "repository\tcommit\torigin\nCarpet\tabc\thttps://x\n",
                                  "repository\tcommit\torigin\nCarpet\n", "repository\tcommit\torigin\n"])
def test_malformed_thorn_commits_is_a_package_error(inputs: bp.Inputs, tmp_path: Path, text: str) -> None:
    (inputs.dataset_dir / "thorn-commits.tsv").write_text(text)
    with pytest.raises(bp.PackageError, match="thorn-commits"):
        bp.build(inputs, tmp_path / "out")


@pytest.mark.parametrize("text", [None, 'Cactus_version="4.18.0"\n'])
def test_formaline_fields_are_required(inputs: bp.Inputs, tmp_path: Path, text: Optional[str]) -> None:
    jar = inputs.run_dir / "formaline-jar.txt"
    if text is None:
        jar.unlink()
    else:
        jar.write_text(text)
    with pytest.raises(bp.PackageError, match="formaline"):
        bp.build(inputs, tmp_path / "out")


def test_unfinished_run_is_rejected(inputs: bp.Inputs, tmp_path: Path) -> None:
    inputs.stdout_log.write_text("INFO (Carpet): Terminating due to cctk_final_time at t = 1700.013462\n")
    with pytest.raises(bp.PackageError, match="stdout"):
        bp.build(inputs, tmp_path / "out")


def test_stdout_with_another_final_time_is_rejected(inputs: bp.Inputs, tmp_path: Path) -> None:
    inputs.stdout_log.write_text("INFO (Carpet): Terminating due to cctk_final_time at t = 1000.013462\n\nDone.\n")
    with pytest.raises(bp.PackageError, match="stdout"):
        bp.build(inputs, tmp_path / "out")


# ---------------------------------------------------------------------------
# アップロード (偽の deposit API)
# ---------------------------------------------------------------------------
class FakeResponse:
    def __init__(self, status: int, body: Any = None) -> None:
        self.status_code = status
        self._body = body
        self.text = "" if body is None else json.dumps(body)
        self.content = self.text.encode()

    def json(self) -> Any:
        return self._body


class FakeZenodo:
    """``requests.Session`` の代わり。deposit と bucket の最小限の動き."""

    base = "https://fake/api"

    def __init__(self, corrupt: Optional[str] = None, bucket_host: str = "https://fake",
                 drop_on_save: Optional[str] = None) -> None:
        self.headers: Dict[str, str] = {}
        self.deps: Dict[int, Dict[str, Any]] = {}
        self.calls: List[str] = []
        self.corrupt = corrupt
        self.bucket_host = bucket_host
        self.drop_on_save = drop_on_save  # 保存時に黙って落とすメタデータのキー
        self.corrupt_silently: Optional[str] = None  # 応答の md5 は正しいが、保存した中身が違うファイル

    def _files(self, dep_id: int) -> List[Dict[str, Any]]:
        return [{"id": k, "filename": k, "filesize": len(v), "checksum": hashlib.md5(v).hexdigest()}
                for k, v in sorted(self.deps[dep_id]["files"].items())]

    def request(self, method: str, url: str, **kw: Any) -> FakeResponse:
        self.calls.append(f"{method} {url.replace(self.base, '')}")
        path = url.replace(self.base, "")
        if method == "POST" and path == "/deposit/depositions":
            dep_id = 100 + len(self.deps)
            self.deps[dep_id] = {"id": dep_id, "submitted": False, "files": {}, "metadata": {},
                                 "links": {"bucket": f"{self.bucket_host}/bucket/{dep_id}",
                                           "html": f"https://fake/deposit/{dep_id}"}}
            return FakeResponse(201, self._public(dep_id))
        if url.startswith("https://fake/bucket/") and method == "PUT":
            dep_id, name = url.split("/")[-2:]
            data = kw["data"].read()
            if name == self.corrupt:
                data += b"!"
            stored = data + b"?" if name == self.corrupt_silently else data
            self.deps[int(dep_id)]["files"][name] = stored
            return FakeResponse(201, {"key": name, "size": len(data),
                                      "checksum": "md5:" + hashlib.md5(data).hexdigest()})
        parts = path.split("/")
        dep_id = int(parts[3])
        if dep_id not in self.deps:
            return FakeResponse(404, {"message": "not found"})
        if method == "GET" and len(parts) == 4:
            return FakeResponse(200, self._public(dep_id))
        if method == "GET" and parts[4:] == ["files"]:
            return FakeResponse(200, self._files(dep_id))
        if method == "DELETE" and parts[4] == "files":
            del self.deps[dep_id]["files"][parts[5]]
            return FakeResponse(204)
        if method == "PUT" and len(parts) == 4:
            # 実際の Zenodo は related_identifiers に scheme を足して返す
            meta = json.loads(json.dumps(kw["json"]["metadata"]))
            for r in meta.get("related_identifiers", []):
                r["scheme"] = "doi"
            meta.pop(self.drop_on_save or "", None)
            self.deps[dep_id]["metadata"] = meta
            return FakeResponse(200, self._public(dep_id))
        if method == "POST" and parts[4:] == ["actions", "publish"]:
            self.deps[dep_id]["submitted"] = True
            return FakeResponse(202, {**self._public(dep_id), "doi": f"10.5072/zenodo.{dep_id}"})
        return FakeResponse(404, {"message": "not found"})

    def _public(self, dep_id: int) -> Dict[str, Any]:
        d = self.deps[dep_id]
        return {"id": dep_id, "submitted": d["submitted"], "links": d["links"], "metadata": d["metadata"]}


META: Dict[str, Any] = {"title": "t", "license": "cc-by-4.0", "description": "<p>d</p>",
                        "related_identifiers": [{"identifier": "10.5281/zenodo.155394", "relation": "references"}]}


def _write_sums(pkg: Path) -> None:
    lines = [f"{hashlib.sha256((pkg / n).read_bytes()).hexdigest()}  {n}\n" for n in up.SUMMED_FILES]
    (pkg / "SHA256SUMS").write_text("".join(sorted(lines, key=lambda x: x.split("  ")[1])))


def _build_package(pkg: Path, readme: str = "content of README.md\n", revision: str = HEAD,
                   uncommitted: bool = False, inner_readme: Optional[str] = None,
                   reports: Any = "same") -> Path:
    """tar.xz (中に README.md と PROVENANCE.json) と、外の README.md、SHA256SUMS を作る."""
    if reports == "same":
        reports = {"reports/n28-comparison/pass_fail.json": revision[:12],
                   "reports/ligo-comparison/ligo_comparison.json": revision[:12]}
    prov = json.dumps({"packaging": {"revision": revision, "uncommitted_changes": uncommitted,
                                     "report_revisions": reports}}).encode()
    members = [bp.Member("PROVENANCE.json", prov),
               bp.Member("README.md", (readme if inner_readme is None else inner_readme).encode())]
    pkg.mkdir(parents=True, exist_ok=True)
    (pkg / up.ARCHIVE).write_bytes(bp.tar_xz_bytes(members, 0))
    _write(pkg / "README.md", readme)
    _write_sums(pkg)
    return pkg


@pytest.fixture
def package(tmp_path: Path) -> Path:
    return _build_package(tmp_path / "pkg")


def _sha(pkg: Path) -> str:
    return hashlib.sha256((pkg / up.ARCHIVE).read_bytes()).hexdigest()


def _client(fake: FakeZenodo) -> up.ZenodoClient:
    return up.ZenodoClient(FakeZenodo.base, "TOKEN", session=fake)


def _quiet(*_: Any) -> None:
    return None


def _draft(fake: FakeZenodo, state: Path, package: Path, env: str = "sandbox") -> Dict[str, Any]:
    return up.draft(_client(fake), env, state, package, META, log=_quiet)


def _publish(fake: FakeZenodo, state: Path, package: Path, confirm: Optional[int] = 100,
             env: str = "sandbox", meta: Optional[Dict[str, Any]] = None,
             archive_sha256: Optional[str] = "") -> Dict[str, Any]:
    sha = _sha(package) if archive_sha256 == "" else archive_sha256
    return up.publish(_client(fake), env, state, package, META if meta is None else meta, confirm, sha, log=_quiet)


def test_draft_creates_once_and_reuses(package: Path, tmp_path: Path) -> None:
    fake = FakeZenodo()
    state = tmp_path / "state.json"
    s1 = _draft(fake, state, package)
    s2 = _draft(fake, state, package)
    assert s1["id"] == s2["id"] == 100 and len(fake.deps) == 1
    assert sorted(fake.deps[100]["files"]) == sorted(up.PACKAGE_FILES)
    assert sum(c.startswith("PUT https://fake/bucket") for c in fake.calls) == 3  # 2 回目は上げ直さない
    assert fake.deps[100]["metadata"]["title"] == "t" and not fake.deps[100]["submitted"]
    assert fake.headers["Authorization"] == "Bearer TOKEN"
    assert fake.headers["User-Agent"] == up.USER_AGENT


def test_draft_replaces_changed_and_stale_files(package: Path, tmp_path: Path) -> None:
    fake = FakeZenodo()
    state = tmp_path / "state.json"
    _draft(fake, state, package)
    fake.deps[100]["files"]["old.txt"] = b"stale"
    _build_package(package, readme="changed\n")
    s2 = _draft(fake, state, package)
    assert sorted(fake.deps[100]["files"]) == sorted(up.PACKAGE_FILES)
    assert fake.deps[100]["files"]["README.md"] == b"changed\n"
    assert s2["archive_sha256"] == _sha(package)


def test_draft_detects_md5_mismatch_and_keeps_the_id(package: Path, tmp_path: Path) -> None:
    fake = FakeZenodo(corrupt="GW150914_16.tar.xz")
    state = tmp_path / "s.json"
    with pytest.raises(up.ZenodoError, match=r"tar\.xz: server md5 \w+ != local"):
        _draft(fake, state, package)
    assert fake.deps[100]["metadata"] == {}  # 照合に失敗したらメタデータまで進まない
    fake.corrupt = None
    assert _draft(fake, state, package)["id"] == 100 and len(fake.deps) == 1  # 再実行で同じドラフトを直す


def test_draft_lists_the_files_again_after_uploading(package: Path, tmp_path: Path) -> None:
    fake = FakeZenodo()
    fake.corrupt_silently = "README.md"
    with pytest.raises(up.ZenodoError, match="files on the server do not match: README.md"):
        _draft(fake, tmp_path / "s.json", package)
    assert fake.deps[100]["metadata"]  # メタデータは書いたが、照合で止まる


def test_draft_checks_what_the_server_stored(package: Path, tmp_path: Path) -> None:
    fake = FakeZenodo(drop_on_save="license")  # 受け付けたふりをして license を落とすサーバー
    with pytest.raises(up.ZenodoError, match="metadata on the server does not match: metadata license"):
        _draft(fake, tmp_path / "s.json", package)


def test_failed_state_save_reports_the_new_id(package: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*_: Any) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(up, "save_state", fail)
    with pytest.raises(up.ZenodoError, match=r"created draft 100 but could not record it"):
        _draft(FakeZenodo(), tmp_path / "s.json", package)


def test_state_is_written_atomically(tmp_path: Path) -> None:
    state = tmp_path / "d" / "s.json"
    up.save_state(state, {"env": "sandbox", "id": 1})
    assert json.loads(state.read_text()) == {"env": "sandbox", "id": 1}
    assert [p.name for p in state.parent.iterdir()] == ["s.json"]


def test_vanished_draft_says_how_to_recover(package: Path, tmp_path: Path) -> None:
    state = tmp_path / "s.json"
    state.write_text(json.dumps({"env": "sandbox", "id": 555}))
    with pytest.raises(up.ZenodoError, match="is gone from sandbox; delete"):
        _draft(FakeZenodo(), state, package)


def test_token_is_not_sent_to_another_host(package: Path, tmp_path: Path) -> None:
    fake = FakeZenodo(bucket_host="https://elsewhere")
    with pytest.raises(up.ZenodoError, match="refusing to send the token"):
        _draft(fake, tmp_path / "s.json", package)
    assert not [c for c in fake.calls if "elsewhere" in c]


def test_connection_errors_become_zenodo_errors(package: Path, tmp_path: Path) -> None:
    class Broken(FakeZenodo):
        def request(self, method: str, url: str, **kw: Any) -> FakeResponse:
            raise ConnectionError("reset by peer")

    with pytest.raises(up.ZenodoError, match="ConnectionError: reset by peer"):
        _draft(Broken(), tmp_path / "s.json", package)


@pytest.mark.parametrize("change", ["edit_readme", "drop_line", "extra_line"])
def test_local_checksums_must_match(package: Path, tmp_path: Path, change: str) -> None:
    sums = package / "SHA256SUMS"
    if change == "edit_readme":
        (package / "README.md").write_text("edited, SHA256SUMS left as it was\n")
    elif change == "drop_line":
        sums.write_text(sums.read_text().splitlines(keepends=True)[0])
    else:
        sums.write_text(sums.read_text() + f"{'0' * 64}  other.txt\n")
    fake = FakeZenodo()
    with pytest.raises(up.ZenodoError, match="SHA256SUMS"):
        _draft(fake, tmp_path / "s.json", package)
    assert not fake.calls  # 何も送らない


def test_publish_requires_matching_confirm(package: Path, tmp_path: Path) -> None:
    fake = FakeZenodo()
    state = tmp_path / "state.json"
    _draft(fake, state, package)
    for confirm in (None, 999):
        with pytest.raises(up.ZenodoError, match="refusing"):
            _publish(fake, state, package, confirm)
    assert not fake.deps[100]["submitted"]


@pytest.mark.parametrize("server_change", ["same_size_other_bytes", "missing_file", "extra_file"])
def test_publish_refuses_when_server_files_differ(package: Path, tmp_path: Path, server_change: str) -> None:
    fake = FakeZenodo()
    state = tmp_path / "state.json"
    _draft(fake, state, package)
    files = fake.deps[100]["files"]
    if server_change == "same_size_other_bytes":
        data = files["README.md"]
        files["README.md"] = data[:-2] + b"X\n"
    elif server_change == "missing_file":
        del files["SHA256SUMS"]
    else:
        files["notes.txt"] = b"x"
    with pytest.raises(up.ZenodoError, match="differs from the local package"):
        _publish(fake, state, package)
    assert not fake.deps[100]["submitted"]
    assert up.status(_client(fake), "sandbox", state, package, META, log=_quiet) == 1


@pytest.mark.parametrize("key,value", [("license", "cc-zero"), ("title", "other"), ("description", "<p>x</p>"),
                                       ("related_identifiers", [])])
def test_publish_refuses_when_server_metadata_differs(package: Path, tmp_path: Path, key: str, value: Any) -> None:
    fake = FakeZenodo()
    state = tmp_path / "state.json"
    _draft(fake, state, package)
    assert up.status(_client(fake), "sandbox", state, package, META, log=_quiet) == 0
    fake.deps[100]["metadata"][key] = value  # 誰かが UI で変えた
    assert up.status(_client(fake), "sandbox", state, package, META, log=_quiet) == 1
    with pytest.raises(up.ZenodoError, match=f"metadata {key}"):
        _publish(fake, state, package)
    assert not fake.deps[100]["submitted"]


def test_failed_state_save_after_publish_still_shows_the_doi(package: Path, tmp_path: Path,
                                                           monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeZenodo()
    state = tmp_path / "state.json"
    _draft(fake, state, package)
    logged: List[str] = []

    def fail(*_: Any) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(up, "save_state", fail)
    with pytest.raises(up.ZenodoError, match=r"published 100 \(doi 10\.5072/zenodo\.100\) but could not record"):
        up.publish(_client(fake), "sandbox", state, package, META, 100, _sha(package), log=logged.append)
    assert any("doi 10.5072/zenodo.100" in line for line in logged)


def test_metadata_comparison_allows_server_additions() -> None:
    remote = {"title": "t", "license": {"id": "cc-by-4.0"}, "description": "<p>d</p>\n",
              "related_identifiers": [{"identifier": "10.5281/zenodo.155394", "relation": "references",
                                       "scheme": "doi"}], "publication_date": "2026-12-15",
              "imprint_publisher": "Zenodo", "prereserve_doi": {"doi": "10.5281/zenodo.1", "recid": 1}}
    assert up.compare_metadata(remote, META) == []
    assert up.compare_metadata({**remote, "license": "cc-zero"}, META) != []


@pytest.mark.parametrize("key,value", [("contributors", [{"name": "Someone", "type": "Editor"}]),
                                       ("notes", "added in the UI"), ("communities", [{"identifier": "x"}])])
def test_metadata_set_only_on_the_server_is_a_mismatch(package: Path, tmp_path: Path, key: str, value: Any) -> None:
    fake = FakeZenodo()
    state = tmp_path / "state.json"
    _draft(fake, state, package)
    fake.deps[100]["metadata"][key] = value  # 手元の metadata.json に無いキーを UI で足した
    assert up.status(_client(fake), "sandbox", state, package, META, log=_quiet) == 1
    with pytest.raises(up.ZenodoError, match=f"metadata {key}: set on the server only"):
        _publish(fake, state, package)
    assert not fake.deps[100]["submitted"]


@pytest.mark.parametrize("sha", [None, "0" * 64])
def test_publish_requires_the_reviewed_archive_hash(package: Path, tmp_path: Path, sha: Optional[str]) -> None:
    fake = FakeZenodo()
    state = tmp_path / "state.json"
    _draft(fake, state, package)
    with pytest.raises(up.ZenodoError, match="not the reviewed"):
        _publish(fake, state, package, archive_sha256=sha)
    assert not fake.deps[100]["submitted"]


def test_publish_refuses_a_package_built_with_uncommitted_changes(tmp_path: Path) -> None:
    pkg = _build_package(tmp_path / "pkg", uncommitted=True)
    fake = FakeZenodo()
    state = tmp_path / "state.json"
    _draft(fake, state, pkg)
    with pytest.raises(up.ZenodoError, match="uncommitted"):
        _publish(fake, state, pkg)
    assert not fake.deps[100]["submitted"]


N28_JSON, LIGO_JSON = "reports/n28-comparison/pass_fail.json", "reports/ligo-comparison/ligo_comparison.json"


@pytest.mark.parametrize("reports", [
    {N28_JSON: HEAD[:12], LIGO_JSON: "fffffff"}, {N28_JSON: HEAD[:12] + "-dirty", LIGO_JSON: HEAD[:12]},
    {N28_JSON: "unknown", LIGO_JSON: HEAD[:12]}, {N28_JSON: "", LIGO_JSON: HEAD[:12]},
    {N28_JSON: HEAD[:12]}, {LIGO_JSON: HEAD[:12]},  # 片方のレポートが記録されていない
    {N28_JSON: HEAD[:12], LIGO_JSON: HEAD[:12], "reports/other.json": HEAD[:12]}, {}, None])
def test_publish_refuses_reports_from_another_revision(tmp_path: Path, reports: Any) -> None:
    pkg = _build_package(tmp_path / "pkg", reports=reports)  # 作業ツリーはクリーンでも --allow-dirty で梱包した
    fake = FakeZenodo()
    state = tmp_path / "state.json"
    _draft(fake, state, pkg)
    with pytest.raises(up.ZenodoError, match="reports were not all generated"):
        _publish(fake, state, pkg)
    assert not fake.deps[100]["submitted"]


def test_publish_expects_the_reports_build_package_records() -> None:
    recorded = {f"reports/n28-comparison/{n}" for n in bp.N28_REPORT_FILES if n.endswith(".json")}
    recorded |= {f"reports/ligo-comparison/{n}" for n in bp.LIGO_REPORT_FILES if n.endswith(".json")}
    assert up.REPORT_JSONS == recorded


@pytest.mark.parametrize("change", ["inner_readme", "no_revision", "not_xz"])
def test_read_packaging_rejects_mismatched_packages(tmp_path: Path, change: str) -> None:
    pkg = tmp_path / "pkg"
    if change == "inner_readme":
        _build_package(pkg, inner_readme="an older README\n")
    elif change == "no_revision":
        _build_package(pkg, revision="abc1234")
    else:
        _build_package(pkg)
        (pkg / up.ARCHIVE).write_bytes(b"not an archive")
        _write_sums(pkg)
    with pytest.raises(up.ZenodoError):
        up.read_packaging(pkg)


def _metadata_repo(tmp_path: Path) -> Dict[str, Path]:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    meta = _write(repo / "zenodo" / "metadata.json", json.dumps({"upload_type": "dataset", "creators": [{"name": "a"}],
                                                                  **{k: v for k, v in META.items()
                                                                     if k != "description"}}))
    desc = _write(repo / "zenodo" / "description.html", META["description"] + "\n")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "metadata")
    return {"repo": repo, "metadata": meta, "description": desc}


def test_preflight_checks_the_metadata_against_the_packaging_revision(tmp_path: Path) -> None:
    src = _metadata_repo(tmp_path)
    rev = _git(src["repo"], "rev-parse", "HEAD")
    pkg = _build_package(tmp_path / "pkg", revision=rev)
    assert up.preflight(pkg, src["metadata"], src["description"])["revision"] == rev
    src["description"].write_text("<p>edited after packaging</p>\n")
    with pytest.raises(up.ZenodoError, match="description.html: differs from the packaging revision"):
        up.preflight(pkg, src["metadata"], src["description"])
    old = _build_package(tmp_path / "old", revision="f" * 40)
    with pytest.raises(up.ZenodoError, match="not found at the packaging revision"):
        up.preflight(old, src["metadata"], src["description"])
    src["description"].unlink()  # git には残っているが、手元には無い
    with pytest.raises(up.ZenodoError, match="description.html: not found"):
        up.preflight(pkg, src["metadata"], src["description"])


@pytest.mark.parametrize("command", ["draft", "status", "publish"])
def test_main_runs_the_preflight_before_any_request(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                    command: str) -> None:
    src = _metadata_repo(tmp_path)
    pkg = _build_package(tmp_path / "pkg", revision=_git(src["repo"], "rev-parse", "HEAD"))
    fake = FakeZenodo()
    monkeypatch.setattr(up, "read_token", lambda path: "TOKEN")
    real_client = up.ZenodoClient
    monkeypatch.setattr(up, "ZenodoClient", lambda base, token: real_client(FakeZenodo.base, token, session=fake))
    state = tmp_path / "state.json"
    common = ["--env", "sandbox", "--package-dir", str(pkg), "--state", str(state)]
    files = ["--metadata", str(src["metadata"]), "--description", str(src["description"])]
    assert up.main(common + ["draft"] + files) == 0
    calls = len(fake.calls)
    src["metadata"].write_text(src["metadata"].read_text().replace('"t"', '"edited"'))
    extra = ["--confirm", "100", "--archive-sha256", _sha(pkg)] if command == "publish" else []
    assert up.main(common + [command] + files + extra) == 1
    assert len(fake.calls) == calls and not fake.deps[100]["submitted"]  # 何も送らない


def test_status_shows_the_archive_hash(package: Path, tmp_path: Path) -> None:
    fake = FakeZenodo()
    state = tmp_path / "state.json"
    _draft(fake, state, package)
    logged: List[str] = []
    assert up.status(_client(fake), "sandbox", state, package, META, log=logged.append) == 0
    assert any(_sha(package) in line and HEAD in line for line in logged)


def test_publish_and_record(package: Path, tmp_path: Path) -> None:
    fake = FakeZenodo()
    state = tmp_path / "state.json"
    _draft(fake, state, package)
    out = _publish(fake, state, package)
    assert out["doi"] == "10.5072/zenodo.100" and fake.deps[100]["submitted"]
    saved = json.loads(state.read_text())
    assert saved["published"] is True and saved["doi"] == "10.5072/zenodo.100"
    with pytest.raises(up.ZenodoError, match="already published"):
        _draft(fake, state, package)
    with pytest.raises(up.ZenodoError, match="already published"):
        _publish(fake, state, package)


@pytest.mark.parametrize("command", ["draft", "status", "publish"])
def test_state_from_another_env_is_rejected(package: Path, tmp_path: Path, command: str) -> None:
    fake = FakeZenodo()
    state = tmp_path / "state.json"
    _draft(fake, state, package)
    with pytest.raises(up.ZenodoError, match="belongs to sandbox, not production"):
        if command == "draft":
            _draft(fake, state, package, env="production")
        elif command == "status":
            up.status(_client(fake), "production", state, package, META, log=_quiet)
        else:
            _publish(fake, state, package, env="production")
    assert not fake.deps[100]["submitted"]


def test_compare_files_reports_size_and_md5(package: Path) -> None:
    local = up.local_files(package)
    remote = [{"filename": n, "filesize": p.stat().st_size, "checksum": "md5:" + up.md5_file(p)}
              for n, p in local.items()]
    assert up.compare_files(remote, local) == []
    remote[0] = {**remote[0], "filesize": 1}
    remote[1] = {**remote[1], "checksum": "0" * 32}
    problems = up.compare_files(remote, local)
    assert any("size 1 on the server" in p for p in problems)
    assert any(f"md5 {'0' * 32} on the server" in p for p in problems)


def test_load_metadata_requires_the_main_fields(tmp_path: Path) -> None:
    desc = _write(tmp_path / "d.html", "<p>d</p>\n")
    for missing in ("upload_type", "title", "creators", "license"):
        meta = {"upload_type": "dataset", "title": "t", "creators": [{"name": "A, B"}], "license": "cc-by-4.0"}
        del meta[missing]
        with pytest.raises(up.ZenodoError, match=f"missing {missing}"):
            up.load_metadata(_write(tmp_path / "m.json", json.dumps(meta)), desc)
    with pytest.raises(up.ZenodoError, match="missing description"):
        up.load_metadata(_write(tmp_path / "m.json", json.dumps({"upload_type": "dataset", "title": "t",
                                                                  "creators": [{"name": "A"}],
                                                                  "license": "cc-by-4.0"})),
                         _write(tmp_path / "empty.html", "\n"))


def test_token_file_must_be_private(tmp_path: Path) -> None:
    tok = tmp_path / "token"
    with pytest.raises(up.ZenodoError, match="not found"):
        up.read_token(tok)
    tok.write_text("abc\n")
    tok.chmod(0o644)
    with pytest.raises(up.ZenodoError, match="chmod 600"):
        up.read_token(tok)
    tok.chmod(0o600)
    assert up.read_token(tok) == "abc"
    tok.write_text("\n")
    with pytest.raises(up.ZenodoError, match="empty"):
        up.read_token(tok)
