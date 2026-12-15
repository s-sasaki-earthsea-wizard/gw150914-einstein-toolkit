# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Syota Sasaki
"""LIGO 観測データ (GWOSC) との比較 (Phase 6 / Issue #27).

A. パラメータ比較: シミュレーションの q, χ_eff, M_f/M, χ_f を GWTC-1 PE の
   中央値と 90% 信用区間に並べる。
B. 波形の重ね合わせ: NR の strain を物理単位に直し、各検出器のデータに
   時刻・振幅・位相の 3 パラメータでフィットして重ねる。
     * whitened: GWOSC の H1/L1 strain (32 s) を Welch PSD で白色化し、
       テンプレートにも同じ演算を掛ける
     * prl_fig1: PRL 116, 061102 Fig.1 の公開データ (35–350 Hz 帯域通過済み) に、
       同じ帯域の Butterworth を掛けたテンプレートをフィットする。
       LIGO の NR 波形 (fig1-waveform) にも同じフィットを掛け、
       自前 NR と LIGO の NR がどこまで一致するかを見る

振幅と位相をフィットするので、振幅の一致は予言ではない。傾き角・偏極角・
アンテナ応答はすべてフィットした振幅と位相に吸収される ((2, ±2) モードだけを
使っているため。``_nr_strain.build_nr_strain`` 参照)。参考として、フィットした
振幅を「d_L での face-off 最適配置の振幅」に対する比 (``amplitude_factor``) で出す。
物理的には 0 < factor ≲ 1 になるはず (d_L の不確かさ ±35% 程度を除いて)。

主要関数 (テストから直接呼び出し可能):
    lsq_fit_lag(...) -> dict
    parameter_table(...) -> dict
    build_report(...) -> dict
    main(argv) -> int
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import numpy as np
from scipy.interpolate import CubicSpline

from . import _gwosc, _nr_strain, _simdir
from .compare_stage_a import _sanitize_for_json
from .compare_stage_b import (
    POST_MERGER_DELTA_M,
    compute_post_merger_state,
    detect_merger_time,
)

# GW150914.rpar の設定値 (par/GW150914/GW150914.rpar の q, chip, chim)
SIM_Q = 36.0 / 29.0
SIM_CHI1 = 0.31
SIM_CHI2 = -0.46

# フィットの探索範囲と窓 (GW150914_GPS からの秒)
LAG_SEARCH_S = 0.1
LAG_STEP_S = 1.0e-4
WHITENED_FIT_WINDOW_S = (-0.20, 0.05)
# PRL Fig.1 データの時刻原点 (_gwosc.load_fig1 参照) とフィット窓
FIG1_GPS_ORIGIN = 1126259462.0
FIG1_FIT_WINDOW_S = (0.25, 0.46)
FIG1_FS = 16384.0

DETECTORS = ("H1", "L1")


@dataclass(frozen=True)
class SimInput:
    """比較に使う 1 本のシミュレーション."""

    label: str
    sim_dir: _simdir.SimDir


# ----------------------------------------------------------------------------
# A. パラメータ比較
# ----------------------------------------------------------------------------
def chi_eff(q: float, chi1: float, chi2: float) -> float:
    """有効スピン ``χ_eff = (m1 χ1 + m2 χ2) / (m1 + m2)`` (q = m1/m2 ≥ 1)."""
    return (q * chi1 + chi2) / (q + 1.0)


def _interval_check(value: float, ref: dict[str, Any]) -> dict[str, Any]:
    """``value`` が中央値 ± 90% 区間に入るか。区間が無い場合 ``within_90 = None``."""
    median, lower, upper = ref["median"], ref["lower"], ref["upper"]
    if math.isnan(lower) or math.isnan(upper):
        within = None
    else:
        within = bool(median + lower <= value <= median + upper)
    return {
        "sim": value,
        "ligo_median": median,
        "ligo_lower": lower,
        "ligo_upper": upper,
        "within_90": within,
    }


def ligo_derived(params: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """GWTC-1 の値から比較用の量を作る.

    q と M_f/M は中央値どうしの比で、事後分布の比ではない (相関があるため
    区間は単純に伝播できない)。それぞれ ``lower = upper = NaN`` にしておく。
    """
    m1 = params["mass_1_source"]["median"]
    m2 = params["mass_2_source"]["median"]
    nan = float("nan")
    return {
        "q": {"median": m1 / m2, "lower": nan, "upper": nan, "note": "ratio of medians"},
        "chi_eff": dict(params["chi_eff"]),
        "m_final_over_m": {
            "median": params["final_mass_source"]["median"] / (m1 + m2),
            "lower": nan, "upper": nan, "note": "ratio of medians",
        },
        "chi_final": dict(params["a_final"]),
    }


def sim_parameters(sim_dir: _simdir.SimDir, post_merger_delta_M: float = POST_MERGER_DELTA_M) -> dict[str, float]:
    """シミュレーションの q, χ_eff (rpar 設定値) と M_f, χ_f (merger 後の common horizon)."""
    merger_time = detect_merger_time(sim_dir)
    post = compute_post_merger_state(sim_dir, merger_time, post_merger_delta_M)
    return {
        "q": SIM_Q,
        "chi_eff": chi_eff(SIM_Q, SIM_CHI1, SIM_CHI2),
        "m_final_over_m": float(post["m_horizon"]),
        "chi_final": float(post["chi"]),
        "merger_time_M": float(merger_time),
    }


def parameter_table(
    ligo: dict[str, dict[str, Any]],
    sims: dict[str, dict[str, float]],
) -> dict[str, Any]:
    """``{quantity: {ligo: {...}, sims: {label: check}}}`` を作る."""
    table: dict[str, Any] = {}
    for name in ("q", "chi_eff", "m_final_over_m", "chi_final"):
        ref = ligo[name]
        table[name] = {
            "ligo": ref,
            "sims": {label: _interval_check(values[name], ref) for label, values in sims.items()},
        }
    return table


# ----------------------------------------------------------------------------
# B. 波形フィット
# ----------------------------------------------------------------------------
def lsq_fit_lag(
    t_data: np.ndarray,
    y_data: np.ndarray,
    basis: Callable[[np.ndarray], tuple[np.ndarray, np.ndarray]],
    lags: np.ndarray,
    window: tuple[float, float],
) -> dict[str, Any]:
    """``y ≈ a u(t - τ) + b v(t - τ)`` を窓内で最小二乗フィットし、τ を格子探索する.

    Args:
        t_data, y_data: データ (等間隔でなくてよい)。
        basis: 時刻配列を受け取り ``(u, v)`` を返す関数 (処理済みテンプレートの
            実部・虚部)。
        lags: 探索する τ の配列。
        window: フィットに使う ``t_data`` の区間。

    Returns:
        ``{lag, a, b, amplitude, phase, r2, model}``。``r2`` は窓内の決定係数
        ``1 - |y - model|² / |y|²``、``model`` は全 ``t_data`` での最良モデル。
    """
    sel = (t_data >= window[0]) & (t_data <= window[1])
    if np.count_nonzero(sel) < 3:
        raise ValueError("fit window contains fewer than 3 samples")
    y = y_data[sel]
    norm_y = float(np.dot(y, y))
    best: dict[str, Any] | None = None
    for lag in lags:
        u, v = basis(t_data[sel] - lag)
        design = np.column_stack([u, v])
        coef, *_ = np.linalg.lstsq(design, y, rcond=None)
        resid = y - design @ coef
        r2 = 1.0 - float(np.dot(resid, resid)) / norm_y
        if best is None or r2 > best["r2"]:
            best = {"lag": float(lag), "a": float(coef[0]), "b": float(coef[1]), "r2": r2}
    assert best is not None
    u_all, v_all = basis(t_data - best["lag"])
    best["model"] = best["a"] * u_all + best["b"] * v_all
    best["amplitude"] = math.hypot(best["a"], best["b"])
    best["phase"] = math.atan2(best["b"], best["a"])
    return best


def _spline_basis(t: np.ndarray, u: np.ndarray, v: np.ndarray) -> Callable[[np.ndarray], tuple[np.ndarray, np.ndarray]]:
    """処理済みテンプレートを任意時刻で評価する関数 (範囲外は 0)."""
    su, sv = CubicSpline(t, u), CubicSpline(t, v)

    def basis(tq: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        inside = (tq >= t[0]) & (tq <= t[-1])
        return np.where(inside, su(tq), 0.0), np.where(inside, sv(tq), 0.0)

    return basis


def template_on_grid(t_tmpl: np.ndarray, h_tmpl: np.ndarray, grid: np.ndarray, t_ref: float) -> np.ndarray:
    """テンプレート (|h| 最大が 0 秒) を ``grid`` 上に、最大が ``t_ref`` に来るよう置く."""
    sp_re = CubicSpline(t_tmpl, h_tmpl.real)
    sp_im = CubicSpline(t_tmpl, h_tmpl.imag)
    tq = grid - t_ref
    inside = (tq >= t_tmpl[0]) & (tq <= t_tmpl[-1])
    out = np.zeros(grid.size, dtype=complex)
    out[inside] = sp_re(tq[inside]) + 1j * sp_im(tq[inside])
    return out


def fit_whitened(
    strain: _gwosc.StrainSeries,
    t_tmpl: np.ndarray,
    h_tmpl: np.ndarray,
) -> dict[str, Any]:
    """白色化した strain に処理済みテンプレートをフィット (時刻は GW150914_GPS からの秒)."""
    freqs, psd = _gwosc.estimate_psd(strain)
    grid = strain.times
    t_ref = _gwosc.GW150914_GPS
    data_w = _gwosc.whiten(strain.strain, strain.fs, freqs, psd)
    placed = template_on_grid(t_tmpl, h_tmpl, grid, t_ref)
    u_w = _gwosc.whiten(placed.real, strain.fs, freqs, psd)
    v_w = _gwosc.whiten(placed.imag, strain.fs, freqs, psd)
    t_rel = grid - t_ref
    basis = _spline_basis(t_rel, u_w, v_w)
    lags = np.arange(-LAG_SEARCH_S, LAG_SEARCH_S + 0.5 * LAG_STEP_S, LAG_STEP_S)
    fit = lsq_fit_lag(t_rel, data_w, basis, lags, WHITENED_FIT_WINDOW_S)
    fit["t"] = t_rel
    fit["data"] = data_w
    return fit


def fit_fig1(
    t_fig1: np.ndarray,
    y_fig1: np.ndarray,
    t_tmpl: np.ndarray,
    h_tmpl: np.ndarray,
) -> dict[str, Any]:
    """PRL Fig.1 データ (帯域通過済み) に、同じ帯域を掛けたテンプレートをフィット."""
    pad = 0.5
    grid = np.arange(t_tmpl[0] - pad, t_tmpl[-1] + pad, 1.0 / FIG1_FS)
    placed = template_on_grid(t_tmpl, h_tmpl, grid, 0.0)
    u_bp = _gwosc.bandpass(placed.real, FIG1_FS)
    v_bp = _gwosc.bandpass(placed.imag, FIG1_FS)
    basis = _spline_basis(grid, u_bp, v_bp)
    # Fig.1 時刻での |h| 最大の目安は GW150914_GPS - FIG1_GPS_ORIGIN 付近
    center = _gwosc.GW150914_GPS - FIG1_GPS_ORIGIN
    lags = center + np.arange(-LAG_SEARCH_S, LAG_SEARCH_S + 0.5 * LAG_STEP_S, LAG_STEP_S)
    fit = lsq_fit_lag(t_fig1, y_fig1, basis, lags, FIG1_FIT_WINDOW_S)
    fit["t"] = t_fig1
    fit["data"] = y_fig1
    return fit


def _summary(fit: dict[str, Any]) -> dict[str, float]:
    """JSON 用にフィット結果から配列を除く."""
    return {k: v for k, v in fit.items() if k not in ("model", "t", "data")}


def waveform_comparison(
    sims: list[SimInput],
    gwosc_dir: Path,
    m_det_msun: float,
    distance_mpc: float,
    radius: float,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """全シミュレーション × 全検出器のフィット.

    Returns:
        ``(summary, arrays)``。summary は JSON 用、arrays は plot 用の配列を含む。
    """
    strains = {d: _gwosc.load_losc_strain(gwosc_dir / f, d) for d, f in _gwosc.STRAIN_FILES.items()}
    fig1 = {}
    for d, p in _gwosc.FIG1_PREFIX.items():
        fig1[d] = {
            kind: _gwosc.load_fig1(gwosc_dir / f"fig1-{kind}-{p}.txt")
            for kind in ("observed", "waveform", "residual")
        }

    summary: dict[str, Any] = {"sims": {}, "ligo_nr": {}}
    arrays: dict[str, Any] = {"sims": {}, "fig1": fig1}

    # LIGO の NR 波形 (fig1-waveform) が観測データをどこまで説明しているか (参照値)
    for d in DETECTORS:
        t_obs, y_obs = fig1[d]["observed"]
        t_wf, y_wf = fig1[d]["waveform"]
        y_wf_on_obs = np.interp(t_obs, t_wf, y_wf)
        sel = (t_obs >= FIG1_FIT_WINDOW_S[0]) & (t_obs <= FIG1_FIT_WINDOW_S[1])
        resid = y_obs[sel] - y_wf_on_obs[sel]
        summary["ligo_nr"][d] = {
            "r2_vs_observed": 1.0 - float(np.dot(resid, resid) / np.dot(y_obs[sel], y_obs[sel])),
        }

    for sim in sims:
        nr = _nr_strain.build_nr_strain(sim.sim_dir, radius=radius)
        t_s, h = _nr_strain.to_physical(nr, m_det_msun, distance_mpc)
        sim_summary: dict[str, Any] = {
            "omega0": nr.omega0,
            "t_peak_ret_M": nr.t_peak_ret,
            "t_start_s": float(nr.t_start * m_det_msun * _nr_strain.T_SUN_S),
            "whitened": {},
            "prl_fig1": {},
            "vs_ligo_nr": {},
        }
        sim_arrays: dict[str, Any] = {"t_s": t_s, "h": h, "whitened": {}, "prl_fig1": {}}
        for d in DETECTORS:
            w = fit_whitened(strains[d], t_s, h)
            # whitened データは無次元なので、振幅比はテンプレートの振幅倍率そのもの
            w["amplitude_factor"] = w["amplitude"]
            sim_summary["whitened"][d] = _summary(w)
            sim_arrays["whitened"][d] = w

            t_obs, y_obs = fig1[d]["observed"]
            f1 = fit_fig1(t_obs, y_obs, t_s, h)
            f1["amplitude_factor"] = f1["amplitude"]
            sim_summary["prl_fig1"][d] = _summary(f1)
            sim_arrays["prl_fig1"][d] = f1

            t_wf, y_wf = fig1[d]["waveform"]
            vs = fit_fig1(t_wf, y_wf, t_s, h)
            sim_summary["vs_ligo_nr"][d] = _summary(vs)

        wh, wl = sim_summary["whitened"]["H1"], sim_summary["whitened"]["L1"]
        sim_summary["h1_minus_l1"] = {
            "delta_t_ms": 1e3 * (wh["lag"] - wl["lag"]),
            "delta_phase_rad": _wrap_phase(wh["phase"] - wl["phase"]),
        }
        summary["sims"][sim.label] = sim_summary
        arrays["sims"][sim.label] = sim_arrays
    return summary, arrays


def _wrap_phase(x: float) -> float:
    """位相差を (-π, π] に畳む."""
    return float(math.atan2(math.sin(x), math.cos(x)))


# ----------------------------------------------------------------------------
# report
# ----------------------------------------------------------------------------
def detector_frame_total_mass(params: dict[str, dict[str, Any]]) -> float:
    """``M_det = (1 + z)(m1 + m2)`` (中央値から)."""
    m_total = params["mass_1_source"]["median"] + params["mass_2_source"]["median"]
    return (1.0 + params["redshift"]["median"]) * m_total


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


def build_report(
    sims: list[SimInput],
    gwosc_dir: Path = _gwosc.DEFAULT_GWOSC_DIR,
    radius: float = _nr_strain.DEFAULT_RADIUS_M,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """A と B をまとめたレポート (JSON 用 dict と plot 用配列) を返す."""
    params = _gwosc.load_event_parameters(gwosc_dir / _gwosc.EVENT_JSON)
    m_det = detector_frame_total_mass(params)
    distance = params["luminosity_distance"]["median"]

    ligo = ligo_derived(params)
    sim_params = {s.label: sim_parameters(s.sim_dir) for s in sims}
    table = parameter_table(ligo, sim_params)

    wave_summary, arrays = waveform_comparison(sims, gwosc_dir, m_det, distance, radius)

    report = {
        "phase": 6,
        "revision": git_revision(),
        "ligo_source": {
            "event_json": str(gwosc_dir / _gwosc.EVENT_JSON),
            "catalog": "GWTC-1 (GWOSC event API v3, gwtc1_pe_GW150914)",
            "credible_interval": "90%",
            **params["_source"],
        },
        "assumptions": {
            "m_det_msun": m_det,
            "m_det_note": "(1 + z) * (m1 + m2) from GWTC-1 medians",
            "distance_mpc": distance,
            "extraction_radius_M": radius,
            "modes": "(2, +2) and (2, -2) only; amplitude and phase fitted per detector",
            "post_merger_delta_M": POST_MERGER_DELTA_M,
        },
        "sims": {s.label: _stringify(s.sim_dir) for s in sims},
        "parameters": table,
        "sim_raw_parameters": sim_params,
        "waveform": wave_summary,
    }
    return _sanitize_for_json(report), arrays


def _stringify(sim_dir: _simdir.SimDir) -> Any:
    if isinstance(sim_dir, (str, Path)):
        return str(sim_dir)
    return [str(d) for d in sim_dir]


def markdown_table(report: dict[str, Any]) -> str:
    """パラメータ比較を Markdown 表にする."""
    labels = list(report["sims"].keys())
    head = "| 量 | LIGO (GWTC-1, 90%) | " + " | ".join(labels) + " |"
    sep = "| --- | ---: | " + " | ".join("---:" for _ in labels) + " |"
    names = {"q": "q = m1/m2", "chi_eff": "χ_eff", "m_final_over_m": "M_f / M", "chi_final": "χ_f"}
    lines = [head, sep]
    for key, title in names.items():
        row = report["parameters"][key]
        ref = row["ligo"]
        if ref.get("lower") is None or (isinstance(ref.get("lower"), float) and math.isnan(ref["lower"])):
            ligo_cell = f"{ref['median']:.3f} ({ref.get('note', '')})"
        else:
            ligo_cell = f"{ref['median']:.2f} ({ref['upper']:+.2f}/{ref['lower']:+.2f})"
        cells = []
        for label in labels:
            c = row["sims"][label]
            mark = {True: " ✓", False: " ✗", None: ""}[c["within_90"]]
            cells.append(f"{c['sim']:.4f}{mark}")
        lines.append(f"| {title} | {ligo_cell} | " + " | ".join(cells) + " |")
    lines.append("")
    lines.append("✓ / ✗: LIGO の 90% 信用区間に入る / 入らない。印なし: 区間を出していない量 (中央値どうしの比)。")
    lines.append(f"出典: GWOSC event API (GWTC-1), `{report['ligo_source']['event_json']}`。生成: `{report['revision']}`。")
    return "\n".join(lines) + "\n"


# ----------------------------------------------------------------------------
# CLI
# ----------------------------------------------------------------------------
def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--n28-dir", type=Path, default=None,
                   help="Zenodo N=28 reference top-level (extracted/GW150914_28)")
    p.add_argument("--n16-dirs", type=Path, nargs="+", default=None,
                   help="自前 N=16 simulation top-level (通し run なら 1 つ、stage 分割なら順に並べる)")
    p.add_argument("--gwosc-dir", type=Path, default=_gwosc.DEFAULT_GWOSC_DIR,
                   help=f"make fetch-gwosc の取得先 (デフォルト {_gwosc.DEFAULT_GWOSC_DIR})")
    p.add_argument("--radius", type=float, default=_nr_strain.DEFAULT_RADIUS_M,
                   help=f"ψ4 抽出半径 [M] (デフォルト {_nr_strain.DEFAULT_RADIUS_M})")
    p.add_argument("--output-dir", "-o", type=Path, required=True,
                   help="JSON / Markdown / plot の出力先")
    args = p.parse_args(argv)
    if args.n28_dir is None and args.n16_dirs is None:
        p.error("--n28-dir と --n16-dirs の少なくとも一方が必要です")
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    sims: list[SimInput] = []
    if args.n16_dirs is not None:
        n16 = args.n16_dirs[0] if len(args.n16_dirs) == 1 else list(args.n16_dirs)
        sims.append(SimInput("N=16", n16))
    if args.n28_dir is not None:
        sims.append(SimInput("N=28 (Zenodo)", args.n28_dir))

    report, arrays = build_report(sims, gwosc_dir=args.gwosc_dir, radius=args.radius)

    out = args.output_dir
    out.mkdir(parents=True, exist_ok=True)
    (out / "ligo_comparison.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    (out / "parameters.md").write_text(markdown_table(report))
    print(f"[compare_ligo] wrote {out / 'ligo_comparison.json'} and {out / 'parameters.md'}")

    from . import plot_ligo  # 遅延 import (matplotlib)
    plot_ligo.generate_plots(report, arrays, out / "plots")
    print(f"[compare_ligo] wrote plots to {out / 'plots'}")

    print(markdown_table(report))
    for label, s in report["waveform"]["sims"].items():
        for d in DETECTORS:
            w, f1, vs = s["whitened"][d], s["prl_fig1"][d], s["vs_ligo_nr"][d]
            print(f"  {label} {d}: whitened r2={w['r2']:.3f} amp={w['amplitude_factor']:.3f} "
                  f"| fig1 r2={f1['r2']:.3f} | vs LIGO NR r2={vs['r2']:.3f}")
        print(f"  {label} H1-L1: Δt = {s['h1_minus_l1']['delta_t_ms']:+.2f} ms, "
              f"Δφ = {s['h1_minus_l1']['delta_phase_rad']:+.2f} rad")
    for d in DETECTORS:
        print(f"  LIGO NR {d}: r2 vs observed = {report['waveform']['ligo_nr'][d]['r2_vs_observed']:.3f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
