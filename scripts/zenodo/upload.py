# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Syota Sasaki
"""Zenodo にデータセットを上げる (Issue #29).

サブコマンド:

    draft    ドラフトを作る (既にあれば使い回す)、ファイルとメタデータを上げ、
             サーバーが返す md5 と大きさを手元と照合する。公開はしない
    status   ドラフトの状態とファイルの照合結果を表示する
    publish  ``--confirm <deposition id>`` が一致したときだけ公開する。
             公開すると DOI が発行され、取り消せない

Zenodo の旧 deposit API (``/api/deposit/depositions``) と bucket API (大きいファイル用)
を使う。トークンはファイルから読み、表示もログ出力もしない。
ドラフトの id は ``--state`` のファイルに残し、再実行で同じドラフトを更新する。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

API_BASE = {
    "sandbox": "https://sandbox.zenodo.org/api",
    "production": "https://zenodo.org/api",
}
DEFAULT_TOKEN_FILE = {
    "sandbox": "~/.config/zenodo/sandbox-token",
    "production": "~/.config/zenodo/token",
}
PACKAGE_FILES = ("GW150914_16.tar.xz", "README.md", "SHA256SUMS")
TIMEOUT_S = 120
UPLOAD_TIMEOUT_S = 3600


class ZenodoError(RuntimeError):
    """API がエラーを返した、または照合が合わない."""


def md5_file(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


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
        self.s.headers.update({"Authorization": f"Bearer {token}"})

    def _req(self, method: str, url: str, expect: Sequence[int] = (200, 201, 202, 204), **kw: Any) -> Any:
        kw.setdefault("timeout", TIMEOUT_S)
        r = self.s.request(method, url, **kw)
        if r.status_code not in expect:
            body = (r.text or "")[:800]
            raise ZenodoError(f"{method} {url} -> HTTP {r.status_code}: {body}")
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
    out = {}
    for name in PACKAGE_FILES:
        p = package_dir / name
        if not p.is_file():
            raise ZenodoError(f"missing package file: {p} (run make zenodo-package)")
        out[name] = p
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


def load_state(state_path: Path) -> Dict[str, Any]:
    return json.loads(state_path.read_text()) if state_path.is_file() else {}


def save_state(state_path: Path, state: Dict[str, Any]) -> None:
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps(state, indent=2) + "\n")


def draft(client: ZenodoClient, env: str, state_path: Path, package_dir: Path,
          metadata: Dict[str, Any], log: Any = print) -> Dict[str, Any]:
    """ドラフトを作るか更新し、ファイルとメタデータを上げて照合する。公開はしない."""
    local = local_files(package_dir)
    state = load_state(state_path)
    if state and state.get("env") != env:
        raise ZenodoError(f"{state_path} belongs to {state.get('env')}, not {env}")
    dep = None
    if state.get("id"):
        dep = client.get(state["id"])
        if dep.get("submitted"):
            raise ZenodoError(f"deposition {state['id']} is already published; "
                              "a change needs a new version, which this script does not do")
        log(f"[zenodo] reusing draft {dep['id']}")
    else:
        dep = client.create()
        state = {"env": env, "id": dep["id"]}
        save_state(state_path, state)
        log(f"[zenodo] created draft {dep['id']}")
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
    links = dep.get("links", {})
    state.update({"id": dep_id, "html": links.get("html") or links.get("latest_draft_html"),
                  "doi": dep.get("doi") or dep.get("metadata", {}).get("prereserve_doi", {}).get("doi"),
                  "files_checked": sorted(local)})
    save_state(state_path, state)
    log(f"[zenodo] draft {dep_id} is ready for review: {state['html']}")
    return state


def status(client: ZenodoClient, state_path: Path, package_dir: Path, log: Any = print) -> int:
    state = load_state(state_path)
    if not state.get("id"):
        log(f"[zenodo] no draft recorded in {state_path}")
        return 1
    dep = client.get(state["id"])
    log(f"[zenodo] deposition {dep['id']}: state={dep.get('state')} submitted={dep.get('submitted')}")
    log(f"[zenodo] title: {dep.get('metadata', {}).get('title')}")
    problems = compare_files(client.files(dep["id"]), local_files(package_dir))
    for p in problems:
        log(f"[zenodo] MISMATCH {p}")
    if not problems:
        log("[zenodo] files match the local package (name, size, md5)")
    return 1 if problems else 0


def publish(client: ZenodoClient, state_path: Path, package_dir: Path, confirm: Optional[int],
            log: Any = print) -> Dict[str, Any]:
    """``confirm`` が記録したドラフトの id と一致し、ファイルが一致するときだけ公開する."""
    state = load_state(state_path)
    if not state.get("id"):
        raise ZenodoError(f"no draft recorded in {state_path}")
    if confirm != state["id"]:
        raise ZenodoError(f"refusing to publish: pass --confirm {state['id']} to publish deposition {state['id']}")
    problems = compare_files(client.files(state["id"]), local_files(package_dir))
    if problems:
        raise ZenodoError("refusing to publish, files differ: " + "; ".join(problems))
    dep = client.publish(state["id"])
    state.update({"published": True, "doi": dep.get("doi"), "record_html": dep.get("links", {}).get("record_html")
                  or dep.get("links", {}).get("html")})
    save_state(state_path, state)
    log(f"[zenodo] published {state['id']}: doi {state['doi']} {state['record_html']}")
    return state


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--env", choices=sorted(API_BASE), required=True)
    p.add_argument("--token-file", type=Path, default=None)
    p.add_argument("--package-dir", type=Path, required=True)
    p.add_argument("--state", type=Path, required=True, help="JSON file that records the draft id")
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("draft")
    d.add_argument("--metadata", type=Path, required=True)
    d.add_argument("--description", type=Path, required=True)
    sub.add_parser("status")
    pub = sub.add_parser("publish")
    pub.add_argument("--confirm", type=int, default=None, help="the deposition id, to confirm")
    return p.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    try:
        token = read_token(args.token_file or Path(DEFAULT_TOKEN_FILE[args.env]))
        client = ZenodoClient(API_BASE[args.env], token)
        if args.cmd == "draft":
            draft(client, args.env, args.state, args.package_dir,
                  load_metadata(args.metadata, args.description))
            return 0
        if args.cmd == "status":
            return status(client, args.state, args.package_dir)
        publish(client, args.state, args.package_dir, args.confirm)
        return 0
    except ZenodoError as e:
        print(f"[zenodo] ERROR: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
