# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Syota Sasaki
"""図と JSON に書く、生成元の版 (git describe)."""

from __future__ import annotations

import subprocess


def git_revision() -> str:
    """図と JSON に書く版 (取れなければ ``unknown``)."""
    try:
        out = subprocess.run(
            ["git", "describe", "--always", "--dirty"],
            check=True, capture_output=True, text=True,
        )
        return out.stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"
