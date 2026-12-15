# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Syota Sasaki
"""LIGO 観測データとの比較図 (Phase 6 / Issue #27).

``compare_ligo.main`` から呼ばれる。生成図 (PNG, 再実行でバイト単位で同じ):
    parameters.png       — q, χ_eff, M_f/M, χ_f: LIGO の中央値と 90% 区間 + 各シミュレーション
    whitened_strain.png  — 白色化した H1/L1 strain とフィットした NR 波形
    prl_fig1_style.png   — PRL Fig.1 の公開データ (観測・LIGO NR) と自前 NR (35–350 Hz)
    nr_strain.png        — 物理単位に直した NR の h+ (フィット前、d_L の face-off)

配色は Okabe-Ito (色覚多様性に配慮した 8 色) から取る。
各図の下端に出典 (GWOSC, CC BY 4.0) と生成した版を入れる。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from . import _gwosc  # noqa: E402

COLOR_DATA = "#7f7f7f"
COLOR_LIGO_NR = "#009E73"   # bluish green
SIM_COLORS = {"N=16": "#D55E00", "N=28 (Zenodo)": "#0072B2"}  # vermillion / blue
FALLBACK_COLORS = ("#CC79A7", "#E69F00", "#56B4E9")

CREDIT = "Data: LIGO / Gravitational Wave Open Science Center (gwosc.org), CC BY 4.0. "
FIG1_CREDIT = "Observed and LIGO NR curves: PRL 116, 061102 Fig. 1 data release (GWOSC). "
# N=28 は公式 Zenodo レコード (CC BY 4.0)。図が単独で転載されても出典と加工の有無が残るよう図に書く
N28_CREDIT = ("N=28 curves and values: derived by this repository's scripts from B. Wardell, I. Hinder, "
              "E. Bentivegna, \"Simulation of GW150914 binary black hole merger using the Einstein Toolkit\", "
              "Zenodo, doi:10.5281/zenodo.155394 (CC BY 4.0). ")
# 中央値どうしの比しか無いパネルで、微小な差が誇張されないよう横軸の半幅に下限を付ける
MIN_HALF_SPAN_FRAC = 0.05
SAVE_KW = {"dpi": 150, "metadata": {"Software": None}}


def _sim_color(label: str, i: int) -> str:
    return SIM_COLORS.get(label, FALLBACK_COLORS[i % len(FALLBACK_COLORS)])


# N=16 と N=28 はフィット後ほぼ重なるので、N=16 を点線で上に描いて両方見えるようにする
SIM_LINESTYLES = {"N=16": (":", 1.8, 4), "N=28 (Zenodo)": ("--", 1.2, 3)}


def _sim_line(label: str, i: int) -> dict[str, Any]:
    """重ね描き用の線の書式 (色・線種・太さ・描画順)."""
    ls, lw, zorder = SIM_LINESTYLES.get(label, ("-.", 1.2, 3))
    return {"color": _sim_color(label, i), "ls": ls, "lw": lw, "zorder": zorder}


def _footer(fig: plt.Figure, report: dict[str, Any], extra: str = "") -> None:
    n28 = N28_CREDIT if any(label.startswith("N=28") for label in report.get("sims", {})) else ""
    fig.text(0.01, 0.005, CREDIT + extra + n28 + f"Generated: {report['revision']}.",
             fontsize=6, ha="left", va="bottom", wrap=True)


def plot_parameters(report: dict[str, Any], path: Path) -> None:
    names = [("q", "q = m1/m2"), ("chi_eff", r"$\chi_{\rm eff}$"),
             ("m_final_over_m", r"$M_f / M$"), ("chi_final", r"$\chi_f$")]
    labels = list(report["sims"].keys())
    fig, axes = plt.subplots(1, 4, figsize=(11, 2.8))
    for ax, (key, title) in zip(axes, names):
        row = report["parameters"][key]
        ref = row["ligo"]
        y_ligo = len(labels)
        lo, hi = ref.get("lower"), ref.get("upper")
        if isinstance(lo, (int, float)) and isinstance(hi, (int, float)) and np.isfinite(lo) and np.isfinite(hi):
            ax.errorbar(ref["median"], y_ligo, xerr=[[-lo], [hi]], fmt="s", color="k", capsize=3,
                        label="LIGO (90%)")
        else:
            ax.plot(ref["median"], y_ligo, "s", mfc="none", color="k", label="LIGO (median ratio)")
        for i, label in enumerate(labels):
            ax.plot(row["sims"][label]["sim"], i, "o", color=_sim_color(label, i))
        ax.set_yticks(range(len(labels) + 1), labels + ["LIGO"])
        ax.set_ylim(-0.7, len(labels) + 0.7)
        ax.set_title(title, fontsize=10)
        ax.grid(axis="x", alpha=0.3)
        ax.margins(x=0.25)
        lo_x, hi_x = ax.get_xlim()
        center = 0.5 * (lo_x + hi_x)
        half = max(0.5 * (hi_x - lo_x), MIN_HALF_SPAN_FRAC * abs(ref["median"]))
        ax.set_xlim(center - half, center + half)
        ax.ticklabel_format(axis="x", useOffset=False)
    for ax in axes[1:]:
        ax.set_yticklabels([])
    fig.suptitle("GW150914: simulation vs LIGO GWTC-1 (filled: 90% interval, open: ratio of medians)",
                 fontsize=10)
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    _footer(fig, report, "LIGO values: GWTC-1 via GWOSC event API v3. ")
    fig.savefig(path, **SAVE_KW)
    plt.close(fig)


def plot_whitened(report: dict[str, Any], arrays: dict[str, Any], path: Path) -> None:
    fig, axes = plt.subplots(2, 1, figsize=(9, 5.5), sharex=True)
    for ax, det in zip(axes, ("H1", "L1")):
        first = next(iter(arrays["sims"].values()))["whitened"][det]
        ax.plot(first["t"], first["data"], color=COLOR_DATA, lw=0.8, label=f"{det} data (whitened)")
        for i, (label, sim) in enumerate(arrays["sims"].items()):
            fit = sim["whitened"][det]
            ax.plot(fit["t"], fit["model"], **_sim_line(label, i),
                    label=f"{label} fit ($R^2$={fit['r2']:.2f})")
        ax.set_xlim(-0.22, 0.07)
        ax.set_ylabel("whitened strain")
        ax.legend(loc="upper left", fontsize=7)
        ax.grid(alpha=0.3)
    axes[-1].set_xlabel(f"time from GPS {_gwosc.GW150914_GPS} [s]")
    fig.suptitle("Whitened strain (20–500 Hz) and NR waveforms fitted in time, amplitude and phase",
                 fontsize=10)
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    _footer(fig, report, "Strain: LOSC V2 4 kHz 32 s. ")
    fig.savefig(path, **SAVE_KW)
    plt.close(fig)


def plot_prl_fig1(report: dict[str, Any], arrays: dict[str, Any], path: Path) -> None:
    fig, axes = plt.subplots(2, 1, figsize=(9, 5.5), sharex=True)
    for ax, det in zip(axes, ("H1", "L1")):
        t_obs, y_obs = arrays["fig1"][det]["observed"]
        t_wf, y_wf = arrays["fig1"][det]["waveform"]
        ax.plot(t_obs, y_obs * 1e21, color=COLOR_DATA, lw=0.8, label=f"{det} observed (PRL Fig. 1)")
        ax.plot(t_wf, y_wf * 1e21, color=COLOR_LIGO_NR, lw=1.4, label="LIGO NR (PRL Fig. 1)")
        for i, (label, sim) in enumerate(arrays["sims"].items()):
            fit = sim["prl_fig1"][det]
            ax.plot(fit["t"], fit["model"] * 1e21, **_sim_line(label, i),
                    label=f"{label} fit ($R^2$={fit['r2']:.2f})")
        ax.set_ylabel(r"strain [$10^{-21}$]")
        ax.legend(loc="upper left", fontsize=7)
        ax.grid(alpha=0.3)
    axes[-1].set_xlabel("time from GPS 1126259462 [s] (PRL Fig. 1 axis)")
    fig.suptitle("35–350 Hz band-passed strain: PRL Fig. 1 data and Einstein Toolkit NR waveforms",
                 fontsize=10)
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    _footer(fig, report, FIG1_CREDIT)
    fig.savefig(path, **SAVE_KW)
    plt.close(fig)


def plot_nr_strain(report: dict[str, Any], arrays: dict[str, Any], path: Path) -> None:
    fig, ax = plt.subplots(figsize=(9, 3.2))
    for i, (label, sim) in enumerate(arrays["sims"].items()):
        # 白黒でも見分けられるよう、N=28 だけ破線にする
        ls = "--" if label == "N=28 (Zenodo)" else "-"
        ax.plot(sim["t_s"], sim["h"].real * 1e21, color=_sim_color(label, i), lw=1.0, ls=ls, label=label)
    a = report["assumptions"]
    ax.set_xlabel("time from peak |h| [s]")
    ax.set_ylabel(r"$h_+$ [$10^{-21}$]")
    ax.set_title(f"NR strain, modes (2,±2), r = {a['extraction_radius_M']:.0f} M, "
                 f"M_det = {a['m_det_msun']:.2f} Msun, d_L = {a['distance_mpc']:.0f} Mpc, face-off",
                 fontsize=9)
    ax.legend(fontsize=7)
    ax.grid(alpha=0.3)
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    _footer(fig, report, "Scaling: GWTC-1 medians. ")
    fig.savefig(path, **SAVE_KW)
    plt.close(fig)


def generate_plots(report: dict[str, Any], arrays: dict[str, Any], output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    plot_parameters(report, output_dir / "parameters.png")
    plot_whitened(report, arrays, output_dir / "whitened_strain.png")
    plot_prl_fig1(report, arrays, output_dir / "prl_fig1_style.png")
    plot_nr_strain(report, arrays, output_dir / "nr_strain.png")
