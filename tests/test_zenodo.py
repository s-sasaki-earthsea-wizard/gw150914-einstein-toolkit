# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Syota Sasaki
"""Zenodo パッケージ作成とアップロードのテスト (Issue #29).

スコープ:
    1. 同じ入力から 2 回作ったパッケージがバイト単位で同じ
    2. 入れてはいけないファイル (.par, formaline-jar, cactus-source, 2D slice) が入らない
    3. レポート JSON の絶対パスの置き換えと、未知の絶対パスの拒否
    4. dirty な revision のレポートや、run-info.json と合わないログを拒否する
    5. アップロード: ドラフトの使い回し、md5 の照合、publish の確認 (偽の API で)
"""

from __future__ import annotations

import hashlib
import io
import json
import tarfile
from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest

from scripts.zenodo import build_package as bp
from scripts.zenodo import upload as up

pytestmark = pytest.mark.smoke

HEAD = "0123456789abcdef0123456789abcdef01234567"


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
    _write(run / "formaline-jar.txt", 'Cactus_version="4.18.0"\nbuild_id="b1"\nparameter_file="SECRET PAR"\n')
    _write(run / "gw150914-n16-stage-c.par", "SECRET PAR\n")
    _write(run / "cactus-source" / "Cactus-source-X.tar.gz", "x")
    _write(run / "alpha.0.xy.h5", "slice")

    stdout = _write(tmp_path / "logs" / "run.log",
                    "Cactus\nINFO (Carpet): Terminating due to cctk_final_time at t = 1700.013462\n\nDone.\n")
    memory = _write(tmp_path / "logs" / "mem.log",
                    "# timestamp_epoch  mem_usage  /  mem_limit  mem_percent\n"
                    "100 125.6MiB / 80GiB 0.15%\n131 29.71GiB / 80GiB 37%\n162 27GiB / 80GiB 33%\n")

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
        "simulation": {"final_time_M": 1700.013462, "peak_container_memory_GiB": 29.71},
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


def test_package_is_byte_identical_when_rebuilt(inputs: bp.Inputs, tmp_path: Path) -> None:
    a = bp.build(inputs, tmp_path / "out1")
    b = bp.build(inputs, tmp_path / "out2")
    assert a == b
    for name in ("GW150914_16.tar.xz", "README.md", "SHA256SUMS"):
        assert (tmp_path / "out1" / name).read_bytes() == (tmp_path / "out2" / name).read_bytes()


def test_package_layout_and_exclusions(inputs: bp.Inputs, tmp_path: Path) -> None:
    bp.build(inputs, tmp_path / "out")
    archive = (tmp_path / "out" / "GW150914_16.tar.xz").read_bytes()
    names = _names(archive)
    assert names == sorted(names)
    files = {n for n in names if "." in n.rsplit("/", 1)[-1]}
    assert f"GW150914_16/{bp.STDOUT_ARCNAME}" in files
    assert "GW150914_16/output/mp_psi4.h5" in files
    assert "GW150914_16/PROVENANCE.json" in files
    for bad in ("formaline", ".par", "cactus-source", ".xy.h5"):
        assert not [n for n in names if bad in n], bad
    blob = b"".join(_member(archive, n.split("/", 1)[1]) for n in sorted(files))
    assert b"SECRET PAR" not in blob
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:xz") as tar:
        for info in tar.getmembers():
            assert (info.uid, info.gid, info.uname, info.gname) == (0, 0, "", "")
            assert info.mtime == 1797329525  # 2026-12-15T10:12:05Z


def test_inner_and_outer_checksums(inputs: bp.Inputs, tmp_path: Path) -> None:
    bp.build(inputs, tmp_path / "out")
    archive = (tmp_path / "out" / "GW150914_16.tar.xz").read_bytes()
    sums = _member(archive, "SHA256SUMS").decode().splitlines()
    assert len(sums) == len(bp.OUTPUT_FILES) + 2 + len(bp.N28_REPORT_FILES) + len(bp.LIGO_REPORT_FILES) + 2
    for line in sums:
        digest, name = line.split("  ")
        assert hashlib.sha256(_member(archive, name)).hexdigest() == digest
    outer = (tmp_path / "out" / "SHA256SUMS").read_text()
    assert f"{hashlib.sha256(archive).hexdigest()}  GW150914_16.tar.xz\n" in outer


def test_report_paths_are_rewritten(inputs: bp.Inputs, tmp_path: Path) -> None:
    bp.build(inputs, tmp_path / "out")
    archive = (tmp_path / "out" / "GW150914_16.tar.xz").read_bytes()
    n28 = json.loads(_member(archive, "reports/n28-comparison/pass_fail.json"))
    ligo = json.loads(_member(archive, "reports/ligo-comparison/ligo_comparison.json"))
    assert n28["n16_dir"] == ["GW150914_16/output"]
    assert n28["n28_dir"] == "data/GW150914_28"
    assert ligo["sims"]["N=16"] == "GW150914_16/output"
    prov = json.loads(_member(archive, "PROVENANCE.json"))
    assert len(prov["packaging"]["report_path_rewrites"]) == 2
    assert prov["cactus_formaline"] == {"Cactus_version": "4.18.0", "build_id": "b1"}
    assert prov["checked_against_files"]["memory_log"]["peak_GiB"] == 29.71


def test_unknown_absolute_path_is_rejected() -> None:
    with pytest.raises(bp.PackageError, match="absolute path"):
        bp.rewrite_paths({"a": ["/home/someone/data"]}, {"/run": "x"})
    out, applied = bp.rewrite_paths({"a": "/run/", "b": "rel/path"}, {"/run": "x"})
    assert out == {"a": "x", "b": "rel/path"} and applied == [{"field": ".a", "to": "x"}]


def test_dirty_or_stale_reports_are_rejected(inputs: bp.Inputs, tmp_path: Path) -> None:
    report = inputs.n28_report_dir / "pass_fail.json"
    for rev in ("abc1234-dirty", "unknown", "fffffff"):
        report.write_text(json.dumps({"revision": rev, "n16_dir": []}))
        with pytest.raises(bp.PackageError):
            bp.build(inputs, tmp_path / "out")
    bp.build(inputs, tmp_path / "out", allow_dirty=True)


def test_uncommitted_changes_are_rejected(inputs: bp.Inputs, tmp_path: Path,
                                         monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(bp, "git_revision", lambda repo: (HEAD, True))
    with pytest.raises(bp.PackageError, match="uncommitted"):
        bp.build(inputs, tmp_path / "out")
    bp.build(inputs, tmp_path / "out", allow_dirty=True)


@pytest.mark.parametrize("name", ["output/gw150914.par", "output/formaline-jar.txt",
                                  "output/cactus-source/x.tar.gz", "output/alpha.0.xy.h5",
                                  "output/checkpoint.chkpt.it_0.h5"])
def test_verify_archive_rejects_forbidden_names(name: str) -> None:
    members = [bp.Member("README.md", b"r"), bp.Member(name, b"x")]
    archive = bp.tar_xz_bytes(members, 0)
    with pytest.raises(bp.PackageError, match="forbidden"):
        bp.verify_archive(archive, members)


def test_logs_must_match_run_info(inputs: bp.Inputs, tmp_path: Path) -> None:
    inputs.memory_log.write_text("100 30.5GiB / 80GiB 38%\n")
    with pytest.raises(bp.PackageError, match="peak"):
        bp.build(inputs, tmp_path / "out")


def test_unfinished_run_is_rejected(inputs: bp.Inputs, tmp_path: Path) -> None:
    inputs.stdout_log.write_text("INFO (Carpet): Terminating due to cctk_final_time at t = 1700.013462\n")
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

    def __init__(self, corrupt: Optional[str] = None) -> None:
        self.headers: Dict[str, str] = {}
        self.deps: Dict[int, Dict[str, Any]] = {}
        self.calls: List[str] = []
        self.corrupt = corrupt

    def _files(self, dep_id: int) -> List[Dict[str, Any]]:
        return [{"id": k, "filename": k, "filesize": len(v), "checksum": hashlib.md5(v).hexdigest()}
                for k, v in sorted(self.deps[dep_id]["files"].items())]

    def request(self, method: str, url: str, **kw: Any) -> FakeResponse:
        self.calls.append(f"{method} {url.replace(self.base, '')}")
        path = url.replace(self.base, "")
        if method == "POST" and path == "/deposit/depositions":
            dep_id = 100 + len(self.deps)
            self.deps[dep_id] = {"id": dep_id, "submitted": False, "files": {}, "metadata": {},
                                 "links": {"bucket": f"https://fake/bucket/{dep_id}",
                                           "html": f"https://fake/deposit/{dep_id}"}}
            return FakeResponse(201, self._public(dep_id))
        if url.startswith("https://fake/bucket/") and method == "PUT":
            dep_id, name = url.split("/")[-2:]
            data = kw["data"].read()
            if name == self.corrupt:
                data += b"!"
            self.deps[int(dep_id)]["files"][name] = data
            return FakeResponse(201, {"key": name, "size": len(data),
                                      "checksum": "md5:" + hashlib.md5(data).hexdigest()})
        parts = path.split("/")
        dep_id = int(parts[3])
        if method == "GET" and len(parts) == 4:
            return FakeResponse(200, self._public(dep_id))
        if method == "GET" and parts[4:] == ["files"]:
            return FakeResponse(200, self._files(dep_id))
        if method == "DELETE" and parts[4] == "files":
            del self.deps[dep_id]["files"][parts[5]]
            return FakeResponse(204)
        if method == "PUT" and len(parts) == 4:
            self.deps[dep_id]["metadata"] = kw["json"]["metadata"]
            return FakeResponse(200, self._public(dep_id))
        if method == "POST" and parts[4:] == ["actions", "publish"]:
            self.deps[dep_id]["submitted"] = True
            return FakeResponse(202, {**self._public(dep_id), "doi": f"10.5072/zenodo.{dep_id}"})
        return FakeResponse(404, {"message": "not found"})

    def _public(self, dep_id: int) -> Dict[str, Any]:
        d = self.deps[dep_id]
        return {"id": dep_id, "submitted": d["submitted"], "links": d["links"], "metadata": d["metadata"]}


@pytest.fixture
def package(tmp_path: Path) -> Path:
    pkg = tmp_path / "pkg"
    for name in up.PACKAGE_FILES:
        _write(pkg / name, f"content of {name}\n")
    return pkg


def _client(fake: FakeZenodo) -> up.ZenodoClient:
    return up.ZenodoClient(FakeZenodo.base, "TOKEN", session=fake)


def test_draft_creates_once_and_reuses(package: Path, tmp_path: Path) -> None:
    fake = FakeZenodo()
    state = tmp_path / "state.json"
    meta = {"title": "t"}
    s1 = up.draft(_client(fake), "sandbox", state, package, meta, log=lambda *_: None)
    s2 = up.draft(_client(fake), "sandbox", state, package, meta, log=lambda *_: None)
    assert s1["id"] == s2["id"] == 100 and len(fake.deps) == 1
    assert sorted(fake.deps[100]["files"]) == sorted(up.PACKAGE_FILES)
    assert sum(c.startswith("PUT https://fake/bucket") for c in fake.calls) == 3  # 2 回目は上げ直さない
    assert fake.deps[100]["metadata"] == meta and not fake.deps[100]["submitted"]
    assert fake.headers["Authorization"] == "Bearer TOKEN"


def test_draft_replaces_changed_and_stale_files(package: Path, tmp_path: Path) -> None:
    fake = FakeZenodo()
    state = tmp_path / "state.json"
    up.draft(_client(fake), "sandbox", state, package, {}, log=lambda *_: None)
    fake.deps[100]["files"]["old.txt"] = b"stale"
    (package / "README.md").write_text("changed\n")
    up.draft(_client(fake), "sandbox", state, package, {}, log=lambda *_: None)
    assert sorted(fake.deps[100]["files"]) == sorted(up.PACKAGE_FILES)
    assert fake.deps[100]["files"]["README.md"] == b"changed\n"


def test_draft_detects_md5_mismatch(package: Path, tmp_path: Path) -> None:
    fake = FakeZenodo(corrupt="GW150914_16.tar.xz")
    with pytest.raises(up.ZenodoError, match=r"tar\.xz: server md5 \w+ != local"):
        up.draft(_client(fake), "sandbox", tmp_path / "s.json", package, {}, log=lambda *_: None)
    assert fake.deps[100]["metadata"] == {}  # 照合に失敗したらメタデータまで進まない


def test_publish_requires_matching_confirm(package: Path, tmp_path: Path) -> None:
    fake = FakeZenodo()
    state = tmp_path / "state.json"
    up.draft(_client(fake), "sandbox", state, package, {}, log=lambda *_: None)
    for confirm in (None, 999):
        with pytest.raises(up.ZenodoError, match="refusing"):
            up.publish(_client(fake), state, package, confirm, log=lambda *_: None)
    assert not fake.deps[100]["submitted"]
    (package / "README.md").write_text("edited after the draft\n")
    with pytest.raises(up.ZenodoError, match="files differ"):
        up.publish(_client(fake), state, package, 100, log=lambda *_: None)
    assert not fake.deps[100]["submitted"]


def test_published_draft_is_not_reused(package: Path, tmp_path: Path) -> None:
    fake = FakeZenodo()
    state = tmp_path / "state.json"
    up.draft(_client(fake), "sandbox", state, package, {}, log=lambda *_: None)
    out = up.publish(_client(fake), state, package, 100, log=lambda *_: None)
    assert out["doi"] == "10.5072/zenodo.100"
    with pytest.raises(up.ZenodoError, match="already published"):
        up.draft(_client(fake), "sandbox", state, package, {}, log=lambda *_: None)


def test_state_from_another_env_is_rejected(package: Path, tmp_path: Path) -> None:
    state = tmp_path / "state.json"
    state.write_text(json.dumps({"env": "sandbox", "id": 1}))
    with pytest.raises(up.ZenodoError, match="belongs to sandbox"):
        up.draft(_client(FakeZenodo()), "production", state, package, {}, log=lambda *_: None)


def test_token_file_must_be_private(tmp_path: Path) -> None:
    tok = tmp_path / "token"
    tok.write_text("abc\n")
    tok.chmod(0o644)
    with pytest.raises(up.ZenodoError, match="chmod 600"):
        up.read_token(tok)
    tok.chmod(0o600)
    assert up.read_token(tok) == "abc"
