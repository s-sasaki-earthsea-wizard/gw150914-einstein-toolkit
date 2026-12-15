# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Syota Sasaki
"""過去の図に N=28 の出典の帯を足す ``scripts.analyze.stamp_credit`` のテスト.

スコープ:
    1. 元の図の画素は変わらず、下に文字の入った白い帯が足される。同じ入力なら同じバイト列
    2. 元の図は作業ツリーではなく、指定した commit の版を読む (何度実行しても帯は 1 本)
    3. dirty / unknown の版では書かない。1 枚でも読めなければ何も書かない
    4. 対象の一覧が docs の Phase 4 の図と一致する
"""

from __future__ import annotations

import io
import subprocess
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("matplotlib")
Image = pytest.importorskip("PIL.Image")

from scripts.analyze import _figcredit, _revision, stamp_credit as sc  # noqa: E402

pytestmark = pytest.mark.smoke

REVISION = "0123456789ab"


def _png(width: int = 480, height: int = 120, seed: int = 0) -> bytes:
    """画素がすべて違う RGBA の PNG (白い帯と区別できるよう、白は使わない)."""
    rng = np.random.default_rng(seed)
    pixels = rng.integers(0, 200, size=(height, width, 4), dtype=np.uint8)
    pixels[..., 3] = 255
    out = io.BytesIO()
    Image.fromarray(pixels).save(out, format="PNG")
    return out.getvalue()


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                           *args], check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """図を 2 枚コミットしたリポジトリ."""
    repo = tmp_path / "repo"
    (repo / "docs").mkdir(parents=True)
    _git(repo, "init", "-q")
    (repo / "docs" / "a.png").write_bytes(_png(seed=1))
    (repo / "docs" / "b.png").write_bytes(_png(width=960, seed=2))
    _git(repo, "add", "docs")
    _git(repo, "commit", "-q", "-m", "plots")
    return repo


def _sources(repo: Path) -> list:
    commit = _git(repo, "rev-parse", "HEAD")
    return [sc.Source(commit, "docs/a.png", "Plot A"), sc.Source(commit, "docs/b.png", "Plot B")]


def test_stamp_keeps_the_plot_and_adds_a_footer() -> None:
    original = _png()
    stamped = sc.stamp(original, "N=28 curves: somebody's data (CC BY 4.0).")
    before, after = sc._pixels(original), sc._pixels(stamped)
    assert after.shape[1] == before.shape[1] and after.shape[0] > before.shape[0]
    assert np.array_equal(after[:before.shape[0]], before)
    strip = after[before.shape[0]:, :, :3]
    assert (strip == 255).all(axis=2).mean() > 0.5    # 帯の地は白
    assert (strip < 128).all(axis=2).any()            # 文字が書かれている
    assert (after[..., 3] == 255).all()


def test_stamp_is_deterministic_and_wraps_long_text() -> None:
    original = _png()
    short = sc.stamp(original, "short")
    long_text = "word " * 120
    assert sc.stamp(original, long_text) == sc.stamp(original, long_text)
    assert sc._pixels(sc.stamp(original, long_text)).shape[0] > sc._pixels(short).shape[0]


def test_footer_text_names_the_data_the_plot_and_the_revision() -> None:
    source = sc.Source("a" * 40, "docs/a.png", "Plot of the Stage B comparison")
    text = sc.footer_text(source, REVISION)
    assert text.startswith(_figcredit.N28_CREDIT)
    assert "doi:10.5281/zenodo.155394 (CC BY 4.0)" in text and "derived by this repository's scripts" in text
    assert "Plot of the Stage B comparison, as committed in aaaaaaaaaaaa" in text
    assert text.endswith(f"this footer was added at {REVISION}.")


def test_stamp_all_reads_the_committed_plot_so_reruns_do_not_stack_footers(repo: Path) -> None:
    sources = _sources(repo)
    originals = {s.path: (repo / s.path).read_bytes() for s in sources}
    sc.stamp_all(repo, sources, REVISION, log=lambda _: None)
    first = {s.path: (repo / s.path).read_bytes() for s in sources}
    for s in sources:
        assert first[s.path] == sc.stamp(originals[s.path], sc.footer_text(s, REVISION))
    sc.stamp_all(repo, sources, REVISION, log=lambda _: None)   # 作業ツリーには帯つきの図がある
    assert {s.path: (repo / s.path).read_bytes() for s in sources} == first


@pytest.mark.parametrize("revision", ["unknown", REVISION + "-dirty"])
def test_stamp_all_refuses_a_dirty_or_unknown_revision(repo: Path, revision: str) -> None:
    sources = _sources(repo)
    before = {s.path: (repo / s.path).read_bytes() for s in sources}
    with pytest.raises(sc.StampError, match="refusing to write a footer"):
        sc.stamp_all(repo, sources, revision, log=lambda _: None)
    assert {s.path: (repo / s.path).read_bytes() for s in sources} == before


def test_stamp_all_writes_nothing_when_one_plot_cannot_be_read(repo: Path) -> None:
    sources = _sources(repo) + [sc.Source(_git(repo, "rev-parse", "HEAD"), "docs/missing.png", "Plot C")]
    before = {s.path: (repo / s.path).read_bytes() for s in sources[:2]}
    with pytest.raises(sc.StampError, match="cannot read docs/missing.png"):
        sc.stamp_all(repo, sources, REVISION, log=lambda _: None)
    assert {s.path: (repo / s.path).read_bytes() for s in sources[:2]} == before
    assert not (repo / "docs" / "missing.png").exists()


def test_sources_are_the_phase4_plots_in_docs() -> None:
    docs = _revision.REPO / "docs"
    tracked = sorted(p.relative_to(_revision.REPO).as_posix()
                     for d in ("img/phase4", "images/phase4") for p in (docs / d).rglob("*.png"))
    assert sorted(s.path for s in sc.SOURCES) == tracked
    assert len(tracked) == 9
    for s in sc.SOURCES:
        assert len(s.commit) == 40 and set(s.commit) <= set("0123456789abcdef")
        assert s.origin.startswith("Plot of the Stage ")
