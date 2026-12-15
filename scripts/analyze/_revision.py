# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Syota Sasaki
"""図と JSON に書く、生成元の版 (commit SHA)."""

from __future__ import annotations

import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
# 図と JSON に書く SHA の桁数。tag を打っても変わらないよう、git describe ではなく SHA を使う
SHORT_SHA_LEN = 12


def git_revision() -> str:
    """図と JSON に書く版 (取れなければ ``unknown``).

    追跡中のファイルに未コミットの変更があれば ``-dirty`` を付ける。
    """
    try:
        sha = subprocess.run(
            ["git", "-C", str(REPO), "rev-parse", f"--short={SHORT_SHA_LEN}", "HEAD"],
            check=True, capture_output=True, text=True,
        ).stdout.strip()
        dirty = subprocess.run(["git", "-C", str(REPO), "diff", "--quiet", "HEAD", "--"]).returncode
    except (OSError, subprocess.CalledProcessError):
        return "unknown"
    if dirty not in (0, 1):
        return "unknown"
    return sha + ("-dirty" if dirty else "")
