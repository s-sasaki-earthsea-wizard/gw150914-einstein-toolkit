# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Syota Sasaki
"""Zenodo にデータセットを上げる (Issue #29).

サブコマンド:

    draft    ドラフトを作る (既にあれば使い回す)、ファイルとメタデータを上げ、
             サーバーが返す md5 と大きさを手元と照合する。公開はしない
    status   ドラフトの状態と、ファイル・メタデータの照合結果を表示する
    publish  ``--confirm <deposition id>`` と ``--archive-sha256 <レビューした tar.xz の sha256>``
             が一致し、ファイルとメタデータが手元と一致するときだけ公開する。
             公開すると DOI が発行され、取り消せない

どのサブコマンドも、通信の前に次を確かめる。

- 手元の ``SHA256SUMS`` が手元の 2 ファイルと一致する
- tar.xz の中の README.md が外の README.md と同じ
- ``--metadata`` と ``--description`` が、tar.xz の PROVENANCE.json に記録された版
  (パッケージを作った commit) のものとバイト単位で同じ
- state ファイルが ``--env`` と同じ環境のもの

Zenodo の旧 deposit API (``/api/deposit/depositions``) と bucket API (大きいファイル用)
を使う。トークンはファイルから読み、表示もログ出力もしない。
ドラフトの id は ``--state`` のファイルに残し、再実行で同じドラフトを更新する。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tarfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence
from urllib.parse import urlsplit

API_BASE = {
    "sandbox": "https://sandbox.zenodo.org/api",
    "production": "https://zenodo.org/api",
}
DEFAULT_TOKEN_FILE = {
    "sandbox": "~/.config/zenodo/sandbox-token",
    "production": "~/.config/zenodo/token",
}
ARCHIVE = "GW150914_16.tar.xz"
ARCHIVE_TOP = "GW150914_16"  # tar.xz の中の最上位ディレクトリ
PACKAGE_FILES = (ARCHIVE, "README.md", "SHA256SUMS")
SUMMED_FILES = (ARCHIVE, "README.md")  # SHA256SUMS が覆うファイル
# 手元の metadata.json に無くても、サーバーが自分で付けるので許すキー。
# これ以外のキーがサーバー側だけにあれば、UI で足されたものとして止める (contributors など)
SERVER_ADDED_KEYS = frozenset({"doi", "imprint_publisher", "prereserve_doi", "publication_date"})
# build_package が PROVENANCE.json の report_revisions に記録するレポート (両方そろっていること)
REPORT_JSONS = frozenset({"reports/n28-comparison/pass_fail.json",
                          "reports/ligo-comparison/ligo_comparison.json"})
USER_AGENT = "gw150914-zenodo-upload/1.0"
TIMEOUT_S = 120
UPLOAD_TIMEOUT_S = 3600


class ZenodoError(RuntimeError):
    """API がエラーを返した、または照合が合わない."""

    def __init__(self, message: str, status: Optional[int] = None) -> None:
        super().__init__(message)
        self.status = status


def _hash_file(path: Path, algo: str) -> str:
    h = hashlib.new(algo)
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def md5_file(path: Path) -> str:
    return _hash_file(path, "md5")


def sha256_file(path: Path) -> str:
    return _hash_file(path, "sha256")


def _origin(url: str) -> tuple:
    u = urlsplit(url)
    return (u.scheme, u.hostname, u.port)


def read_token(path: Path) -> str:
    path = path.expanduser()
    if not path.is_file():
        raise ZenodoError(f"token file not found: {path}")
    mode = path.stat().st_mode & 0o777
    if mode & 0o077:
        raise ZenodoError(f"token file {path} is readable by others (mode {mode:o}); chmod 600 it")
    token = path.read_text().strip()
    if not token:
        raise ZenodoError(f"token file is empty: {path}")
    return token


def _checksum_md5(entry: Dict[str, Any]) -> str:
    """ファイル一覧と bucket の応答の両方の書き方 (``md5:...`` かどうか) に対応する."""
    c = str(entry.get("checksum", ""))
    return c.split(":", 1)[1] if c.startswith("md5:") else c


def _filename(entry: Dict[str, Any]) -> str:
    return str(entry.get("filename") or entry.get("key") or "")


def _filesize(entry: Dict[str, Any]) -> int:
    return int(entry.get("filesize", entry.get("size", -1)))


class ZenodoClient:
    """旧 deposit API の薄いラッパー."""

    def __init__(self, base: str, token: str, session: Any = None) -> None:
        if session is None:
            import requests
            session = requests.Session()
        self.base = base.rstrip("/")
        self.s = session
        self.s.headers.update({"Authorization": f"Bearer {token}", "User-Agent": USER_AGENT})

    def _req(self, method: str, url: str, expect: Sequence[int] = (200, 201, 202, 204), **kw: Any) -> Any:
        # トークンを付けて送るのは API と同じオリジンだけ (bucket の URL もサーバーの応答から来る)
        if _origin(url) != _origin(self.base):
            raise ZenodoError(f"refusing to send the token to {url}: not on {self.base}")
        kw.setdefault("timeout", TIMEOUT_S)
        try:
            r = self.s.request(method, url, **kw)
        except ZenodoError:
            raise
        except Exception as e:  # requests の接続エラーやタイムアウト
            raise ZenodoError(f"{method} {url}: {type(e).__name__}: {e}") from e
        if r.status_code not in expect:
            body = (r.text or "")[:800]
            raise ZenodoError(f"{method} {url} -> HTTP {r.status_code}: {body}", status=r.status_code)
        if r.status_code == 204 or not r.content:
            return None
        return r.json()

    def create(self) -> Dict[str, Any]:
        return self._req("POST", f"{self.base}/deposit/depositions", json={})

    def get(self, dep_id: int) -> Dict[str, Any]:
        return self._req("GET", f"{self.base}/deposit/depositions/{dep_id}")

    def files(self, dep_id: int) -> List[Dict[str, Any]]:
        return self._req("GET", f"{self.base}/deposit/depositions/{dep_id}/files") or []

    def delete_file(self, dep_id: int, file_id: str) -> None:
        self._req("DELETE", f"{self.base}/deposit/depositions/{dep_id}/files/{file_id}")

    def upload(self, bucket: str, path: Path) -> Dict[str, Any]:
        with path.open("rb") as f:
            return self._req("PUT", f"{bucket}/{path.name}", data=f, timeout=UPLOAD_TIMEOUT_S,
                             headers={"Content-Type": "application/octet-stream"})

    def set_metadata(self, dep_id: int, metadata: Dict[str, Any]) -> Dict[str, Any]:
        return self._req("PUT", f"{self.base}/deposit/depositions/{dep_id}", json={"metadata": metadata})

    def publish(self, dep_id: int) -> Dict[str, Any]:
        return self._req("POST", f"{self.base}/deposit/depositions/{dep_id}/actions/publish")


# ---------------------------------------------------------------------------
def load_metadata(metadata_path: Path, description_path: Path) -> Dict[str, Any]:
    metadata = json.loads(metadata_path.read_text())
    metadata["description"] = description_path.read_text().strip()
    for key in ("upload_type", "title", "creators", "license", "description"):
        if not metadata.get(key):
            raise ZenodoError(f"metadata is missing {key}")
    return metadata


def local_files(package_dir: Path) -> Dict[str, Path]:
    """手元の 3 ファイルを返す。``SHA256SUMS`` が残り 2 ファイルと一致しなければ止める."""
    out = {}
    for name in PACKAGE_FILES:
        p = package_dir / name
        if not p.is_file():
            raise ZenodoError(f"missing package file: {p} (run make zenodo-package)")
        out[name] = p
    listed: Dict[str, str] = {}
    for line in out["SHA256SUMS"].read_text().splitlines():
        if not line.strip():
            continue
        digest, sep, name = line.partition("  ")
        if not sep or name in listed:
            raise ZenodoError(f"{out['SHA256SUMS']}: unexpected line {line!r}")
        listed[name] = digest
    if sorted(listed) != sorted(SUMMED_FILES):
        raise ZenodoError(f"{out['SHA256SUMS']} lists {sorted(listed)}, expected {list(SUMMED_FILES)}")
    for name in SUMMED_FILES:
        if listed[name] != sha256_file(out[name]):
            raise ZenodoError(f"{name} does not match {out['SHA256SUMS']}; rerun make zenodo-package")
    return out


def compare_files(remote: List[Dict[str, Any]], local: Dict[str, Path]) -> List[str]:
    """サーバー側の一覧と手元のファイルを比べ、食い違いを文で返す (空なら一致)."""
    problems = []
    by_name = {_filename(e): e for e in remote}
    for name, path in sorted(local.items()):
        e = by_name.get(name)
        if e is None:
            problems.append(f"{name}: not on the server")
            continue
        if _filesize(e) != path.stat().st_size:
            problems.append(f"{name}: size {_filesize(e)} on the server, {path.stat().st_size} here")
        if _checksum_md5(e) != md5_file(path):
            problems.append(f"{name}: md5 {_checksum_md5(e)} on the server, {md5_file(path)} here")
    for name in sorted(set(by_name) - set(local)):
        problems.append(f"{name}: on the server but not in the package")
    return problems


def _normalise(value: Any) -> Any:
    """サーバーが書き換えうる表記をそろえる (空白、license の dict 表記)."""
    if isinstance(value, str):
        return " ".join(value.split())
    if isinstance(value, dict) and set(value) == {"id"}:
        return _normalise(value["id"])
    return value


def _contains(remote: Any, local: Any) -> bool:
    """``local`` の値がすべて ``remote`` にあるか。dict はサーバーが足したキー (scheme など) を許す."""
    remote, local = _normalise(remote), _normalise(local)
    if isinstance(local, dict):
        return isinstance(remote, dict) and all(k in remote and _contains(remote[k], v) for k, v in local.items())
    if isinstance(local, list):
        return (isinstance(remote, list) and len(remote) == len(local)
                and all(_contains(r, x) for r, x in zip(remote, local)))
    return remote == local


def compare_metadata(remote: Dict[str, Any], local: Dict[str, Any]) -> List[str]:
    """サーバー側のメタデータが手元の ``metadata.json`` + description と一致するか (空なら一致).

    手元にあるキーは値まで比べる。サーバー側だけにあるキーは ``SERVER_ADDED_KEYS`` だけ許す。
    """
    problems = [f"metadata {key}: on the server {json.dumps(remote.get(key), ensure_ascii=False)[:200]}"
                for key, value in local.items() if not _contains(remote.get(key), value)]
    problems += [f"metadata {key}: set on the server only "
                 f"{json.dumps(remote[key], ensure_ascii=False)[:200]}"
                 for key in sorted(set(remote) - set(local) - SERVER_ADDED_KEYS)]
    return problems


def read_packaging(package_dir: Path) -> Dict[str, Any]:
    """tar.xz の PROVENANCE.json の ``packaging`` 節を返す.

    tar.xz の中の README.md が外の README.md と違えば止める (古いパッケージとの取り違えを防ぐ)。
    """
    archive = package_dir / ARCHIVE
    try:
        with tarfile.open(archive, "r:xz") as tar:
            prov = json.load(tar.extractfile(f"{ARCHIVE_TOP}/PROVENANCE.json"))
            inner_readme = tar.extractfile(f"{ARCHIVE_TOP}/README.md").read()
    except (tarfile.TarError, KeyError, OSError, AttributeError, TypeError, ValueError) as e:
        raise ZenodoError(f"{archive}: cannot read {ARCHIVE_TOP}/PROVENANCE.json and README.md ({e})") from e
    if inner_readme != (package_dir / "README.md").read_bytes():
        raise ZenodoError(f"{package_dir / 'README.md'} differs from {ARCHIVE_TOP}/README.md in {archive}")
    packaging = prov.get("packaging") if isinstance(prov, dict) else None
    if not isinstance(packaging, dict) or not re.fullmatch(r"[0-9a-f]{40}", str(packaging.get("revision"))):
        raise ZenodoError(f"{archive}: PROVENANCE.json has no packaging revision")
    return packaging


def check_sources(packaging: Dict[str, Any], paths: Sequence[Path]) -> List[str]:
    """``paths`` が、パッケージを作った commit のものとバイト単位で同じか (空なら同じ)."""
    rev = packaging["revision"]
    problems = []
    for path in paths:
        path = path.resolve()
        if not path.is_file():
            problems.append(f"{path}: not found")
            continue
        top = subprocess.run(["git", "-C", str(path.parent), "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True)
        if top.returncode != 0:
            problems.append(f"{path}: not in a git repository")
            continue
        rel = path.relative_to(Path(top.stdout.strip()).resolve()).as_posix()
        old = subprocess.run(["git", "-C", top.stdout.strip(), "show", f"{rev}:{rel}"], capture_output=True)
        if old.returncode != 0:
            problems.append(f"{rel}: not found at the packaging revision {rev[:12]}")
        elif old.stdout != path.read_bytes():
            problems.append(f"{rel}: differs from the packaging revision {rev[:12]}; "
                            "rerun make zenodo-package or check out that revision")
    return problems


def preflight(package_dir: Path, metadata_path: Path, description_path: Path) -> Dict[str, Any]:
    """通信の前の照合。パッケージ、tar.xz の中身、メタデータの版がそろっていなければ止める."""
    local_files(package_dir)
    packaging = read_packaging(package_dir)
    problems = check_sources(packaging, [metadata_path, description_path])
    if problems:
        raise ZenodoError("the metadata does not belong to this package: " + "; ".join(problems))
    return packaging


def load_state(state_path: Path, env: str) -> Dict[str, Any]:
    """state を読む。別の環境 (sandbox / production) のものなら止める."""
    if not state_path.is_file():
        return {}
    state = json.loads(state_path.read_text())
    if state.get("env") != env:
        raise ZenodoError(f"{state_path} belongs to {state.get('env')}, not {env}")
    return state


def save_state(state_path: Path, state: Dict[str, Any]) -> None:
    """一時ファイルに書いてから置き換える (途中で失敗しても古い state が残る)."""
    state_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = state_path.with_name(state_path.name + ".tmp")
    tmp.write_text(json.dumps(state, indent=2) + "\n")
    os.replace(tmp, state_path)


def draft(client: ZenodoClient, env: str, state_path: Path, package_dir: Path,
          metadata: Dict[str, Any], log: Any = print) -> Dict[str, Any]:
    """ドラフトを作るか更新し、ファイルとメタデータを上げて照合する。公開はしない."""
    local = local_files(package_dir)
    state = load_state(state_path, env)
    dep = None
    if state.get("id"):
        try:
            dep = client.get(state["id"])
        except ZenodoError as e:
            if e.status in (404, 410):
                raise ZenodoError(f"draft {state['id']} recorded in {state_path} is gone from {env}; "
                                  f"delete {state_path} to create a new draft") from e
            raise
        if dep.get("submitted"):
            raise ZenodoError(f"deposition {state['id']} is already published; "
                              "a change needs a new version, which this script does not do")
        log(f"[zenodo] reusing draft {dep['id']}")
    else:
        dep = client.create()
        log(f"[zenodo] created draft {dep['id']}")
        state = {"env": env, "id": dep["id"]}
        try:
            save_state(state_path, state)
        except OSError as e:
            raise ZenodoError(f"created draft {dep['id']} but could not record it in {state_path}: {e}. "
                              f"Write {json.dumps(state)} there before rerunning, "
                              "or the next run creates another draft") from e
    dep_id = dep["id"]
    bucket = dep["links"]["bucket"]

    remote = {_filename(e): e for e in client.files(dep_id)}
    for name, e in sorted(remote.items()):
        if name not in local or _checksum_md5(e) != md5_file(local[name]):
            client.delete_file(dep_id, e["id"])
            log(f"[zenodo] removed {name} from the draft")
    remote = {_filename(e): e for e in client.files(dep_id)}
    for name, path in sorted(local.items()):
        if name in remote:
            log(f"[zenodo] {name}: already on the server with the same md5")
            continue
        res = client.upload(bucket, path)
        got, want = _checksum_md5(res), md5_file(path)
        if got != want:
            raise ZenodoError(f"{name}: server md5 {got} != local {want}")
        log(f"[zenodo] uploaded {name} ({path.stat().st_size:,} bytes, md5 {want})")

    client.set_metadata(dep_id, metadata)
    log("[zenodo] metadata set")
    problems = compare_files(client.files(dep_id), local)
    if problems:
        raise ZenodoError("files on the server do not match: " + "; ".join(problems))
    dep = client.get(dep_id)
    problems = compare_metadata(dep.get("metadata", {}), metadata)
    if problems:
        raise ZenodoError("metadata on the server does not match: " + "; ".join(problems))
    links = dep.get("links", {})
    state.update({"id": dep_id, "html": links.get("html") or links.get("latest_draft_html"),
                  "doi": dep.get("doi") or dep.get("metadata", {}).get("prereserve_doi", {}).get("doi"),
                  "files_checked": sorted(local), "archive_sha256": sha256_file(local[ARCHIVE])})
    save_state(state_path, state)
    log(f"[zenodo] draft {dep_id} is ready for review: {state['html']}")
    log(f"[zenodo] {ARCHIVE} sha256 {state['archive_sha256']}")
    return state


def _check_draft(client: ZenodoClient, dep_id: int, package_dir: Path,
                 metadata: Dict[str, Any]) -> tuple:
    """``(deposition, 食い違いの一覧)``。ファイルとメタデータを手元と比べる."""
    local = local_files(package_dir)
    dep = client.get(dep_id)
    problems = compare_files(client.files(dep_id), local)
    problems += compare_metadata(dep.get("metadata", {}), metadata)
    return dep, problems


def status(client: ZenodoClient, env: str, state_path: Path, package_dir: Path,
           metadata: Dict[str, Any], log: Any = print) -> int:
    state = load_state(state_path, env)
    if not state.get("id"):
        log(f"[zenodo] no draft recorded in {state_path}")
        return 1
    dep, problems = _check_draft(client, state["id"], package_dir, metadata)
    log(f"[zenodo] deposition {dep['id']}: state={dep.get('state')} submitted={dep.get('submitted')}")
    log(f"[zenodo] title: {dep.get('metadata', {}).get('title')}")
    log(f"[zenodo] {ARCHIVE} sha256 {sha256_file(package_dir / ARCHIVE)}, "
        f"packaged at {read_packaging(package_dir)['revision']}")
    for p in problems:
        log(f"[zenodo] MISMATCH {p}")
    if not problems:
        log("[zenodo] files (name, size, md5) and metadata match the local package")
    return 1 if problems else 0


def publish(client: ZenodoClient, env: str, state_path: Path, package_dir: Path,
            metadata: Dict[str, Any], confirm: Optional[int], archive_sha256: Optional[str],
            log: Any = print) -> Dict[str, Any]:
    """公開する。次がすべてそろったときだけ.

    - ``confirm`` が記録したドラフトの id と一致する
    - ``archive_sha256`` (レビューした tar.xz の sha256) が手元の tar.xz と一致する
    - パッケージが未コミットの変更なしで作られ、両レポートがパッケージと同じ commit で作られている
    - サーバー上のファイルとメタデータが手元と一致する
    """
    state = load_state(state_path, env)
    if not state.get("id"):
        raise ZenodoError(f"no draft recorded in {state_path}")
    if confirm != state["id"]:
        raise ZenodoError(f"refusing to publish: pass --confirm {state['id']} to publish deposition {state['id']}")
    actual = sha256_file(local_files(package_dir)[ARCHIVE])
    if archive_sha256 != actual:
        raise ZenodoError(f"refusing to publish: {ARCHIVE} is sha256 {actual}, "
                          f"not the reviewed {archive_sha256}; pass --archive-sha256 with the reviewed hash")
    packaging = read_packaging(package_dir)
    if packaging.get("uncommitted_changes") is not False:
        raise ZenodoError("refusing to publish a package built with uncommitted changes (--allow-dirty)")
    # --allow-dirty なら作業ツリーがクリーンでも、別の版や dirty のレポートが入りうる
    reports = packaging.get("report_revisions")
    if not isinstance(reports, dict) or set(reports) != REPORT_JSONS or not all(
            isinstance(v, str) and len(v) >= 7 and packaging["revision"].startswith(v) for v in reports.values()):
        raise ZenodoError(f"refusing to publish: the reports were not all generated at the packaging revision "
                          f"{packaging['revision'][:12]}: {reports}")
    dep, problems = _check_draft(client, state["id"], package_dir, metadata)
    if dep.get("submitted"):
        raise ZenodoError(f"deposition {state['id']} is already published")
    if problems:
        raise ZenodoError("refusing to publish, the draft differs from the local package: " + "; ".join(problems))
    dep = client.publish(state["id"])
    state.update({"published": True, "doi": dep.get("doi"), "record_html": dep.get("links", {}).get("record_html")
                  or dep.get("links", {}).get("html")})
    # 公開は取り消せないので、state を書けなくても DOI は先に出しておく
    log(f"[zenodo] published {state['id']}: doi {state['doi']} {state['record_html']}")
    try:
        save_state(state_path, state)
    except OSError as e:
        raise ZenodoError(f"published {state['id']} (doi {state['doi']}) but could not record it in "
                          f"{state_path}: {e}. Write {json.dumps(state)} there") from e
    return state


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--env", choices=sorted(API_BASE), required=True)
    p.add_argument("--token-file", type=Path, default=None)
    p.add_argument("--package-dir", type=Path, required=True)
    p.add_argument("--state", type=Path, required=True, help="JSON file that records the draft id")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("draft", "status", "publish"):
        c = sub.add_parser(name)
        c.add_argument("--metadata", type=Path, required=True)
        c.add_argument("--description", type=Path, required=True)
        if name == "publish":
            c.add_argument("--confirm", type=int, default=None, help="the deposition id, to confirm")
            c.add_argument("--archive-sha256", default=None, help="sha256 of the reviewed tar.xz, to confirm")
    return p.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    try:
        preflight(args.package_dir, args.metadata, args.description)
        metadata = load_metadata(args.metadata, args.description)
        token = read_token(args.token_file or Path(DEFAULT_TOKEN_FILE[args.env]))
        client = ZenodoClient(API_BASE[args.env], token)
        if args.cmd == "draft":
            draft(client, args.env, args.state, args.package_dir, metadata)
            return 0
        if args.cmd == "status":
            return status(client, args.env, args.state, args.package_dir, metadata)
        publish(client, args.env, args.state, args.package_dir, metadata, args.confirm, args.archive_sha256)
        return 0
    except ZenodoError as e:
        print(f"[zenodo] ERROR: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
