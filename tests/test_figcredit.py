# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Syota Sasaki
"""N=28 比較図の脚注 (``scripts.analyze._figcredit``) のテスト.

スコープ:
    1. 保存した図に、N=28 データの出典 (加工したこと、DOI、ライセンス) と生成元の版が書かれる
    2. PNG に matplotlib の版が入らない (同じ入力ならバイト単位で同じ)
    3. Stage C の図もこの脚注を使う
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("matplotlib")
Image = pytest.importorskip("PIL.Image")

from scripts.analyze import _figcredit, plot_stage_c  # noqa: E402

pytestmark = pytest.mark.smoke


def _figure():
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot([0, 1], [0, 1])
    return fig


def test_credit_names_the_source_the_licence_and_the_modification() -> None:
    credit = _figcredit.N28_CREDIT
    assert "B. Wardell, I. Hinder, E. Bentivegna" in credit
    assert "doi:10.5281/zenodo.155394 (CC BY 4.0)" in credit
    assert "derived by this repository's scripts" in credit


def test_saved_figure_carries_the_credit_and_the_revision(tmp_path: Path) -> None:
    fig = _figure()
    _figcredit.save_with_credit(fig, tmp_path / "a.png", "0123456789ab")
    assert [t.get_text() for t in fig.texts] == [_figcredit.N28_CREDIT + "Generated: 0123456789ab."]
    with Image.open(tmp_path / "a.png") as im:
        assert "Software" not in im.info
        assert im.size == (960, 600)


def test_saved_figure_is_byte_reproducible(tmp_path: Path) -> None:
    for name in ("a.png", "b.png"):
        _figcredit.save_with_credit(_figure(), tmp_path / name, "0123456789ab")
    assert (tmp_path / "a.png").read_bytes() == (tmp_path / "b.png").read_bytes()


def test_stage_c_plots_use_the_same_footer() -> None:
    assert plot_stage_c._save is _figcredit.save_with_credit
    assert "savefig" not in Path(plot_stage_c.__file__).read_text()
