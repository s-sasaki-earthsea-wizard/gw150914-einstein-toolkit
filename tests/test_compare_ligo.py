# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Syota Sasaki
"""Phase 6 LIGO 比較ロジックのユニットテスト (Issue #27).

スコープ:
    1. FFI が解析的な波束の 2 階微分から元の h を復元する
    2. スピン荷重球面調和 _{-2}Y_{2,±2} の既知の値
    3. Planck 窓の端点と単調性
    4. lsq_fit_lag が注入した時刻・振幅・位相を復元する
    5. whiten が白色雑音を分散 ~1 に揃える
    6. パラメータ比較 (χ_eff、区間判定、中央値どうしの比)
    7. 実データ (Zenodo N=28 + GWOSC) での end-to-end (データが無ければ skip)
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest

from scripts.analyze import _gwosc, _nr_strain, compare_ligo, load_zenodo_n28

pytestmark = pytest.mark.smoke

REPO_ROOT = Path(__file__).resolve().parent.parent
ZENODO_DEFAULT = REPO_ROOT / load_zenodo_n28.DEFAULT_ZENODO_BASE
GWOSC_DEFAULT = REPO_ROOT / _gwosc.DEFAULT_GWOSC_DIR


# ----------------------------------------------------------------------------
# 1. FFI
# ----------------------------------------------------------------------------
def _wave_packet(t: np.ndarray, omega: float, t0: float, sigma: float) -> np.ndarray:
    return np.exp(-0.5 * ((t - t0) / sigma) ** 2) * np.exp(-1j * omega * t)


def _wave_packet_ddot(t: np.ndarray, omega: float, t0: float, sigma: float) -> np.ndarray:
    """解析的な 2 階微分: g = exp(-(t-t0)²/2σ² - iωt), g'' = g [(-(t-t0)/σ² - iω)² - 1/σ²]."""
    g = _wave_packet(t, omega, t0, sigma)
    return g * ((-(t - t0) / sigma**2 - 1j * omega) ** 2 - 1.0 / sigma**2)


@pytest.mark.parametrize("omega", [0.3, -0.3])
def test_ffi_recovers_wave_packet(omega: float) -> None:
    t = np.arange(0.0, 2000.0, 0.5)
    sigma = 150.0  # 帯域幅 1/σ ≈ 0.007 ≪ |ω| - ω0 = 0.15
    h = _wave_packet(t, omega, 1000.0, sigma)
    psi4 = _wave_packet_ddot(t, omega, 1000.0, sigma)
    h_rec = _nr_strain.ffi_integrate(t, psi4, omega0=0.5 * abs(omega))
    err = np.max(np.abs(h_rec - h)) / np.max(np.abs(h))
    assert err < 1e-6


def test_ffi_suppresses_low_frequency_drift() -> None:
    """ω0 より低い成分は 1/ω0² で抑えられ、1/ω² のように発散しない."""
    t = np.arange(0.0, 2000.0, 0.5)
    psi4 = np.full(t.size, 1e-3, dtype=complex)  # 直流成分 (積分すると t² で発散する)
    h = _nr_strain.ffi_integrate(t, psi4, omega0=0.1)
    assert np.max(np.abs(h)) < 2.0 * 1e-3 / 0.1**2


def test_ffi_rejects_nonpositive_omega0() -> None:
    with pytest.raises(ValueError):
        _nr_strain.ffi_integrate(np.arange(8.0), np.zeros(8, dtype=complex), 0.0)


# ----------------------------------------------------------------------------
# 2. 球面調和
# ----------------------------------------------------------------------------
def test_spin_weighted_y2_known_values() -> None:
    face = math.sqrt(5.0 / (4.0 * math.pi))
    assert _nr_strain.spin_weighted_y2(2, 0.0, 0.0) == pytest.approx(face)
    assert abs(_nr_strain.spin_weighted_y2(2, math.pi, 0.0)) == pytest.approx(0.0, abs=1e-15)
    assert _nr_strain.spin_weighted_y2(-2, math.pi, 0.0) == pytest.approx(face)
    # 真横 (ι = π/2) では |Y22| = sqrt(5/64π)
    assert abs(_nr_strain.spin_weighted_y2(2, math.pi / 2, 0.3)) == pytest.approx(math.sqrt(5 / (64 * math.pi)))
    # 方位角依存 e^{±2iφ}
    phi = 0.7
    ratio = _nr_strain.spin_weighted_y2(2, 0.4, phi) / _nr_strain.spin_weighted_y2(2, 0.4, 0.0)
    assert ratio == pytest.approx(complex(math.cos(2 * phi), math.sin(2 * phi)))


def test_spin_weighted_y2_normalization() -> None:
    """∫ |Y|² dΩ = 1 を数値積分で確認."""
    theta = np.linspace(0.0, math.pi, 4001)
    for m in (2, -2):
        vals = np.array([abs(_nr_strain.spin_weighted_y2(m, th, 0.0)) ** 2 for th in theta])
        integral = 2.0 * math.pi * np.trapezoid(vals * np.sin(theta), theta)
        assert integral == pytest.approx(1.0, rel=1e-6)


def test_spin_weighted_y2_rejects_other_m() -> None:
    with pytest.raises(ValueError):
        _nr_strain.spin_weighted_y2(1, 0.0, 0.0)


# ----------------------------------------------------------------------------
# 3. Planck 窓
# ----------------------------------------------------------------------------
def test_planck_taper_rising_and_falling() -> None:
    t = np.linspace(0.0, 10.0, 1001)
    up = _nr_strain.planck_taper(t, 2.0, 4.0)
    assert np.all(up[t <= 2.0] == 0.0)
    assert np.all(up[t >= 4.0] == 1.0)
    assert np.all(np.diff(up) >= 0.0)
    down = _nr_strain.planck_taper(t, 8.0, 6.0)
    assert np.all(down[t <= 6.0] == 1.0)
    assert np.all(down[t >= 8.0] == 0.0)
    assert np.all(np.diff(down) <= 0.0)


def test_tortoise_radius() -> None:
    assert _nr_strain.tortoise_radius(500.0) == pytest.approx(500.0 + 2.0 * math.log(249.0))


# ----------------------------------------------------------------------------
# 4. フィット
# ----------------------------------------------------------------------------
def test_lsq_fit_lag_recovers_injection() -> None:
    fs = 4096.0
    t = np.arange(-0.5, 0.5, 1.0 / fs)

    def basis(tq: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        env = np.exp(-0.5 * (tq / 0.05) ** 2)
        phase = 2.0 * np.pi * 100.0 * tq
        return env * np.cos(phase), env * np.sin(phase)

    lag_true, amp_true, phase_true = 0.0123, 2.5, 1.1
    u, v = basis(t - lag_true)
    y = amp_true * (math.cos(phase_true) * u + math.sin(phase_true) * v)
    lags = np.arange(-0.05, 0.05, 1e-4)
    fit = compare_ligo.lsq_fit_lag(t, y, basis, lags, (-0.3, 0.3))
    assert fit["lag"] == pytest.approx(lag_true, abs=1.5e-4)
    assert fit["amplitude"] == pytest.approx(amp_true, rel=0.02)
    assert fit["phase"] == pytest.approx(phase_true, abs=0.1)
    assert fit["r2"] > 0.99


def test_lsq_fit_lag_rejects_empty_window() -> None:
    t = np.linspace(0.0, 1.0, 10)
    with pytest.raises(ValueError):
        compare_ligo.lsq_fit_lag(t, t, lambda x: (x, x), np.array([0.0]), (5.0, 6.0))


# ----------------------------------------------------------------------------
# 5. whitening
# ----------------------------------------------------------------------------
def test_whiten_white_noise_has_unit_variance() -> None:
    rng = np.random.default_rng(20151914)
    fs = 4096.0
    sigma = 3.0e-21
    x = rng.normal(0.0, sigma, size=int(32 * fs))
    series = _gwosc.StrainSeries("X1", 0.0, fs, x)
    freqs, psd = _gwosc.estimate_psd(series)
    w = _gwosc.whiten(x, fs, freqs, psd, band_hz=(0.0, fs), tukey_alpha=0.01)
    core = w[int(2 * fs):-int(2 * fs)]
    # scipy の Welch は中央値平均の偏りを補正するので、PSD は真値 2σ²/fs に一致し、分散は ~1
    assert np.std(core) == pytest.approx(1.0, rel=0.05)


def test_band_mask_edges() -> None:
    f = np.array([0.0, 14.0, 17.5, 20.0, 100.0, 500.0, 502.5, 506.0])
    mask = _gwosc._band_mask(f, (20.0, 500.0), taper_hz=5.0)
    assert mask[0] == 0.0 and mask[1] == 0.0
    assert 0.0 < mask[2] < 1.0
    assert mask[3] == 1.0 and mask[4] == 1.0 and mask[5] == 1.0
    assert 0.0 < mask[6] < 1.0
    assert mask[7] == 0.0


# ----------------------------------------------------------------------------
# 6. パラメータ比較
# ----------------------------------------------------------------------------
def test_chi_eff_matches_rpar_values() -> None:
    expected = (36.0 * 0.31 + 29.0 * (-0.46)) / 65.0
    assert compare_ligo.chi_eff(36.0 / 29.0, 0.31, -0.46) == pytest.approx(expected)


def _fake_params() -> dict:
    def p(median: float, lower: float, upper: float) -> dict:
        return {"median": median, "lower": lower, "upper": upper, "unit": ""}

    return {
        "mass_1_source": p(35.6, -3.1, 4.7),
        "mass_2_source": p(30.6, -4.4, 3.0),
        "final_mass_source": p(63.1, -3.0, 3.4),
        "chi_eff": p(-0.01, -0.13, 0.12),
        "a_final": p(0.69, -0.04, 0.05),
        "redshift": p(0.09, -0.03, 0.03),
    }


def test_ligo_derived_ratios_have_no_interval() -> None:
    d = compare_ligo.ligo_derived(_fake_params())
    assert d["q"]["median"] == pytest.approx(35.6 / 30.6)
    assert d["m_final_over_m"]["median"] == pytest.approx(63.1 / 66.2)
    assert math.isnan(d["q"]["lower"]) and math.isnan(d["m_final_over_m"]["upper"])
    assert d["chi_final"]["median"] == 0.69


def test_parameter_table_interval_check() -> None:
    ligo = compare_ligo.ligo_derived(_fake_params())
    sims = {
        "inside": {"q": 1.2, "chi_eff": 0.10, "m_final_over_m": 0.95, "chi_final": 0.65},
        "outside": {"q": 1.2, "chi_eff": 0.12000001, "m_final_over_m": 0.95, "chi_final": 0.7400001},
    }
    table = compare_ligo.parameter_table(ligo, sims)
    assert table["chi_eff"]["sims"]["inside"]["within_90"] is True
    assert table["chi_final"]["sims"]["inside"]["within_90"] is True   # 下端ちょうど
    assert table["chi_eff"]["sims"]["outside"]["within_90"] is False
    assert table["chi_final"]["sims"]["outside"]["within_90"] is False
    assert table["q"]["sims"]["inside"]["within_90"] is None


def test_detector_frame_total_mass() -> None:
    assert compare_ligo.detector_frame_total_mass(_fake_params()) == pytest.approx(1.09 * 66.2)


# ----------------------------------------------------------------------------
# 7. end-to-end (実データ)
# ----------------------------------------------------------------------------
@pytest.fixture(scope="module")
def n28_report() -> tuple[dict, dict]:
    if not ZENODO_DEFAULT.is_dir():
        pytest.skip(f"Zenodo data not available: {ZENODO_DEFAULT}")
    if not (GWOSC_DEFAULT / _gwosc.EVENT_JSON).is_file():
        pytest.skip(f"GWOSC data not available: {GWOSC_DEFAULT}")
    sims = [compare_ligo.SimInput("N=28 (Zenodo)", ZENODO_DEFAULT)]
    return compare_ligo.build_report(sims, gwosc_dir=GWOSC_DEFAULT)


def test_end_to_end_n28_fits_observed_signal(n28_report: tuple[dict, dict]) -> None:
    report, _ = n28_report
    s = report["waveform"]["sims"]["N=28 (Zenodo)"]
    for det in compare_ligo.DETECTORS:
        assert s["whitened"][det]["r2"] > 0.3
        assert s["prl_fig1"][det]["r2"] > 0.5
        assert s["vs_ligo_nr"][det]["r2"] > 0.8
        assert 0.0 < s["whitened"][det]["amplitude_factor"] < 1.5
    # H1 は L1 より数 ms 遅れて信号を受ける (光速での検出器間距離 ~10 ms 以内)
    assert 0.0 < s["h1_minus_l1"]["delta_t_ms"] < 10.0


def test_end_to_end_n28_parameters(n28_report: tuple[dict, dict]) -> None:
    report, _ = n28_report
    params = report["parameters"]
    assert params["chi_final"]["sims"]["N=28 (Zenodo)"]["within_90"] is True
    assert params["chi_eff"]["sims"]["N=28 (Zenodo)"]["within_90"] is True
    assert params["m_final_over_m"]["sims"]["N=28 (Zenodo)"]["sim"] == pytest.approx(0.9527, abs=5e-4)
