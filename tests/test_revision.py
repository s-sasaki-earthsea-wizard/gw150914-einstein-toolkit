# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Syota Sasaki
"""図と JSON に書く生成元の版 (``scripts.analyze._revision``) のテスト.

スコープ:
    1. 版は HEAD の 12 桁の commit SHA で、tag を打っても変わらない
    2. 追跡中のファイルに未コミットの変更があれば ``-dirty`` が付く
    3. git が使えなければ ``unknown``
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from scripts.analyze import _revision

pytestmark = pytest.mark.smoke


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                           *args], check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    (repo / "a.txt").write_text("a\n")
    _git(repo, "add", "a.txt")
    _git(repo, "commit", "-q", "-m", "a")
    monkeypatch.setattr(_revision, "REPO", repo)
    return repo


def test_revision_is_the_short_sha_and_ignores_tags(repo: Path) -> None:
    before = _revision.git_revision()
    assert before == _git(repo, "rev-parse", "HEAD")[:_revision.SHORT_SHA_LEN]
    assert len(before) == 12
    _git(repo, "tag", "-a", "v1", "-m", "v1")
    assert _revision.git_revision() == before


def test_revision_marks_uncommitted_changes_as_dirty(repo: Path) -> None:
    clean = _revision.git_revision()
    (repo / "a.txt").write_text("b\n")
    assert _revision.git_revision() == clean + "-dirty"


def test_revision_is_unknown_outside_a_repository(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    outside = tmp_path / "not-a-repo"
    outside.mkdir()
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    monkeypatch.setattr(_revision, "REPO", outside)
    assert _revision.git_revision() == "unknown"
