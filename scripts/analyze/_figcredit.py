# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Syota Sasaki
"""N=16 と N=28 を比べる図の下端に書く、N=28 データの出典と生成元の版.

N=28 は公式 Zenodo レコード (CC BY 4.0) のデータ。図が単独で埋め込まれたり転載されたり
しても、出典と加工の有無が残るよう図そのものに書く。Stage A / B / C の図と、
過去の図に帯を足す ``stamp_credit`` が共通で使う。
"""

from __future__ import annotations

from pathlib import Path

N28_CREDIT = (
    "N=28 curves: derived by this repository's scripts from B. Wardell, I. Hinder, E. Bentivegna, "
    "\"Simulation of GW150914 binary black hole merger "
    "using the Einstein Toolkit\", Zenodo, doi:10.5281/zenodo.155394 (CC BY 4.0). "
    "N=16: this project's run. "
)
FOOTER_FONTSIZE = 6
# PNG に matplotlib の版を書かない (再実行でバイト単位に同じ図を得るため)
SAVE_KW = {"dpi": 120, "metadata": {"Software": None}}


def save_with_credit(fig, path: Path, revision: str) -> None:
    """出典と版を下端に書いて保存する."""
    fig.tight_layout(rect=(0, 0.035, 1, 1))
    fig.text(0.01, 0.005, N28_CREDIT + f"Generated: {revision}.",
             fontsize=FOOTER_FONTSIZE, ha="left", va="bottom", wrap=True)
    fig.savefig(path, **SAVE_KW)
