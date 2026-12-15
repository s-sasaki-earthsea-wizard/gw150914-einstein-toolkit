# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Syota Sasaki
"""描き直せない過去の図の下に、N=28 データの出典を書いた帯を足す.

Phase 4 の Stage A / Stage B 比較図 (``docs/images/phase4/``, ``docs/img/phase4/``) は
stage 分割 run の出力から作った。その出力は残っておらず、同じ図は描き直せない
(通し run から描くと N=16 の線が stage の終端より先まで伸び、当時の説明と合わなくなる)。
一方で issue のコメントがこれらの図を ``main`` から直接表示しているので、N=28 の
曲線の出典 (CC BY 4.0) を図そのものに入れておく必要がある。

そこで、図をコミットした時点の版を git の履歴から読み、その下に出典と由来を書いた
帯を足して保存する。元の図の画素は変えない。毎回、履歴にある元の版から作るので、
何度実行しても帯は 1 本だけで、同じ commit で実行すればバイト単位で同じ出力になる。

実行::

    make phase4-figures        # = python3 -m scripts.analyze.stamp_credit
"""

from __future__ import annotations

import argparse
import io
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple, Sequence

import numpy as np

from . import _figcredit, _revision

STAGE_A_COMMIT = "da8b970fe901445217f8fc7305efb4a98fac06e3"
STAGE_B_COMMIT = "d2e2f9b0c6cc378fc9c698f24fe1a50a66ba1217"
STAGE_A_ORIGIN = "Plot of the Stage A comparison (N=16 run up to t = 100 M)"
STAGE_B_ORIGIN = "Plot of the Stage B comparison (N=16 run up to t = 1000 M)"

DPI = _figcredit.SAVE_KW["dpi"]   # 元の図と同じ。帯の文字の大きさを他の図の脚注とそろえる
PAD_PX = 6                         # 帯の上下の余白 [px]
STRIP_RGB = (255, 255, 255)


class Source(NamedTuple):
    """帯を足す図 1 枚."""

    commit: str   # 元の図をコミットした commit
    path: str     # リポジトリ内のパス (読み出しも書き込みも同じ)
    origin: str   # 図の由来 (帯に書く)


SOURCES: Sequence[Source] = (
    *(Source(STAGE_A_COMMIT, f"docs/images/phase4/stage_a/{name}.png", STAGE_A_ORIGIN)
      for name in ("horizon_mass", "orbit_separation", "psi4_22_amplitude", "psi4_22_re", "spin")),
    *(Source(STAGE_B_COMMIT, f"docs/img/phase4/{name}.png", STAGE_B_ORIGIN)
      for name in ("orbit_separation_aligned", "orbit_trajectory", "psi4_22_amplitude_aligned",
                   "ringdown_aligned")),
)


class StampError(RuntimeError):
    """帯を足せないとき."""


def footer_text(source: Source, revision: str) -> str:
    """帯に書く文: N=28 の出典、図の由来、帯を足した版."""
    return (f"{_figcredit.N28_CREDIT}{source.origin}, as committed in {source.commit[:12]}; "
            f"this footer was added at {revision}.")


def read_original(repo: Path, source: Source) -> bytes:
    """元の図を、コミットした時点の版で読む."""
    done = subprocess.run(["git", "-C", str(repo), "show", f"{source.commit}:{source.path}"],
                          capture_output=True, check=False)
    if done.returncode != 0:
        raise StampError(f"cannot read {source.path} at {source.commit[:12]}: "
                         f"{done.stderr.decode(errors='replace').strip()}")
    return done.stdout


def _pixels(png: bytes) -> np.ndarray:
    from PIL import Image

    with Image.open(io.BytesIO(png)) as im:
        return np.asarray(im.convert("RGBA"))


def stamp(png: bytes, text: str) -> bytes:
    """``png`` の下に ``text`` を書いた白い帯を足した PNG を返す。元の画素は変えない."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    original = _pixels(png)
    height, width = original.shape[:2]

    def draw(strip_px: int):
        fig = plt.figure(figsize=(width / DPI, (height + strip_px) / DPI), dpi=DPI, facecolor="white")
        note = fig.text(0.01, PAD_PX / (height + strip_px), text, fontsize=_figcredit.FOOTER_FONTSIZE,
                        ha="left", va="bottom", wrap=True)
        return fig, note

    # 1 回目は折り返した文の高さを測るだけ。帯の高さはそこから決める
    fig, note = draw(strip_px=200)
    text_px = note.get_window_extent(fig.canvas.get_renderer()).height
    plt.close(fig)
    strip_px = int(np.ceil(text_px)) + 2 * PAD_PX

    fig, _ = draw(strip_px)
    fig.figimage(original, xo=0, yo=strip_px)   # 左下が原点。画素をそのまま置く (補間しない)
    out = io.BytesIO()
    fig.savefig(out, format="png", dpi=DPI, facecolor="white", metadata=_figcredit.SAVE_KW["metadata"])
    plt.close(fig)

    stamped = _pixels(out.getvalue())
    if stamped.shape != (height + strip_px, width, 4) or not np.array_equal(stamped[:height], original):
        raise StampError("the original pixels changed while adding the footer")
    return out.getvalue()


def stamp_all(repo: Path, sources: Sequence[Source], revision: str, log=print) -> None:
    """``sources`` の図すべてに帯を足して、同じパスに書く。1 枚でも失敗したら何も書かない."""
    if revision == "unknown" or revision.endswith("-dirty"):
        raise StampError(f"refusing to write a footer that says {revision!r}: commit the changes first")
    outputs = [(repo / s.path, stamp(read_original(repo, s), footer_text(s, revision))) for s in sources]
    for path, data in outputs:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        log(f"[stamp_credit] wrote {path.relative_to(repo)} ({len(data):,} bytes)")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.parse_args(argv)
    try:
        stamp_all(_revision.REPO, SOURCES, _revision.git_revision())
    except StampError as e:
        print(f"[stamp_credit] ERROR: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
