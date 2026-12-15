# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Syota Sasaki
"""NR の ψ4 から重力波 strain h を作る (Phase 6 / Issue #27).

手順:
    1. ``mp_psi4.h5`` から (l, m) = (2, ±2) を抽出半径 R で読み、等間隔に再標本化
    2. 遅延時間 ``t_ret = t - r_*(R)`` に変換 (``r_* = R + 2 ln(R/2 - 1)``, M = 1)
    3. 初期のジャンク放射を Planck 窓で落とし、末尾も同様に窓を掛ける
    4. fixed-frequency integration (Reisswig & Pollney 2011, arXiv:1006.1632) で
       2 回積分: ``H(ω) = Ψ4(ω) / -(max(|ω|, ω0))²``
    5. スピン荷重 -2 の球面調和 ``Y_{2,±2}(ι, φ)`` で重ねて ``h = h+ - i h×`` を作る

単位: シミュレーションの M は ``TwoPunctures::target_M_plus + target_M_minus`` = 1
(各 BH の質量の和、ADM 質量ではない)。物理単位への変換は検出器系の総質量
``M_det = (1 + z)(m1 + m2)`` を使う。

ψ4 の符号 / 位相の慣習は比較側 (``compare_ligo``) で振幅と位相をフィットするので
結果に影響しない。抽出半径の有限性の補正 (無限遠外挿) は行っていない。
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy.interpolate import CubicSpline

from . import _simdir

# 物理定数 (CODATA 2018 / IAU 2015 nominal)
T_SUN_S = 4.925490947641267e-06     # G M_sun / c^3 [s]
L_SUN_M = 1476.6250385063112        # G M_sun / c^2 [m]
MPC_M = 3.0856775814913673e22       # 1 Mpc [m]

DEFAULT_RADIUS_M = 500.0
JUNK_CUT_M = 150.0        # t_ret がこれより前はジャンク放射として捨てる
JUNK_TAPER_M = 50.0       # ジャンク後の立ち上がり窓の長さ
END_TAPER_M = 50.0        # 末尾の立ち下がり窓の長さ
OMEGA_WINDOW_M = 100.0    # 初期周波数を推定する窓の長さ
FFI_OMEGA0_FACTOR = 0.75  # ω0 = factor × (窓直後の (2,2) 角周波数)


@dataclass(frozen=True)
class NRStrain:
    """幾何単位 (M = 1) の strain.

    Attributes:
        t: 遅延時間 [M]。|h| の最大値で 0 になるようずらしてある。
        h: ``R × (h+ - i h×)`` を合成したもの (無次元、距離 1 M あたり)。
        t_peak_ret: ずらす前の |h| 最大の遅延時間 [M]。
        omega0: FFI のカットオフ角周波数 [1/M]。
        radius: 抽出半径 [M]。
        t_start: 使える区間の始点 (立ち上がり窓の終わり) [M、ずらした後]。
    """

    t: np.ndarray
    h: np.ndarray
    t_peak_ret: float
    omega0: float
    radius: float
    t_start: float


def tortoise_radius(r: float, mass: float = 1.0) -> float:
    """Schwarzschild の亀座標 ``r_* = r + 2M ln(r / 2M - 1)``."""
    return r + 2.0 * mass * math.log(r / (2.0 * mass) - 1.0)


def planck_taper(t: np.ndarray, t_begin: float, t_end: float) -> np.ndarray:
    """``t_begin`` で 0、``t_end`` で 1 に滑らかに繋がる Planck 窓 (無限回微分可能).

    ``t_begin > t_end`` なら立ち下がり (``t_end`` で 1、``t_begin`` で 0)。
    """
    rising = t_end > t_begin
    lo, hi = (t_begin, t_end) if rising else (t_end, t_begin)
    w = np.zeros_like(t, dtype=float)
    width = hi - lo
    inside = (t > lo) & (t < hi)
    x = (t[inside] - lo) / width
    with np.errstate(over="ignore"):
        w[inside] = 1.0 / (1.0 + np.exp(1.0 / x - 1.0 / (1.0 - x)))
    w[t >= hi] = 1.0
    if not rising:
        w = 1.0 - w
        w[t <= lo] = 1.0
        w[t >= hi] = 0.0
    return w


def resample_uniform(t: np.ndarray, z: np.ndarray, dt: float | None = None) -> tuple[np.ndarray, np.ndarray]:
    """複素時系列を等間隔に再標本化 (3 次スプライン). ``dt`` 省略時は中央値間隔."""
    if t.size < 4:
        raise ValueError("need at least 4 samples to resample")
    if dt is None:
        dt = float(np.median(np.diff(t)))
    grid = np.arange(t[0], t[-1] + 0.5 * dt, dt)
    grid = grid[grid <= t[-1]]
    re = CubicSpline(t, z.real)(grid)
    im = CubicSpline(t, z.imag)(grid)
    return grid, re + 1j * im


def mean_angular_frequency(t: np.ndarray, z: np.ndarray, t0: float, t1: float) -> float:
    """``[t0, t1]`` での位相の傾きから平均角周波数 |dφ/dt| を出す."""
    sel = (t >= t0) & (t <= t1)
    if np.count_nonzero(sel) < 4:
        raise ValueError(f"not enough samples in [{t0}, {t1}] to estimate frequency")
    phase = np.unwrap(np.angle(z[sel]))
    slope = np.polyfit(t[sel], phase, 1)[0]
    return float(abs(slope))


def ffi_integrate(t: np.ndarray, psi4: np.ndarray, omega0: float) -> np.ndarray:
    """fixed-frequency integration で ψ4 を 2 回時間積分して h を返す.

    ``t`` は等間隔であること。周期境界の回り込みを避けるため 2 倍以上に零詰めする。
    入力は窓掛け済み (両端が 0 に落ちている) を前提とする。
    """
    if omega0 <= 0:
        raise ValueError("omega0 must be positive")
    n = t.size
    dt = float(t[1] - t[0])
    n_fft = 1 << int(math.ceil(math.log2(2 * n)))
    spec = np.fft.fft(psi4, n=n_fft)
    omega = 2.0 * np.pi * np.fft.fftfreq(n_fft, d=dt)
    denom = -np.maximum(np.abs(omega), omega0) ** 2
    return np.fft.ifft(spec / denom)[:n]


def spin_weighted_y2(m: int, theta: float, phi: float) -> complex:
    """スピン荷重 s = -2、l = 2 の球面調和 ``_{-2}Y_{2m}(θ, φ)`` (m = ±2 のみ).

    ``_{-2}Y_{22} = sqrt(5/64π) (1 + cos θ)² e^{2iφ}``,
    ``_{-2}Y_{2,-2} = sqrt(5/64π) (1 - cos θ)² e^{-2iφ}``.
    """
    norm = math.sqrt(5.0 / (64.0 * math.pi))
    if m == 2:
        return norm * (1.0 + math.cos(theta)) ** 2 * complex(math.cos(2 * phi), math.sin(2 * phi))
    if m == -2:
        return norm * (1.0 - math.cos(theta)) ** 2 * complex(math.cos(2 * phi), -math.sin(2 * phi))
    raise ValueError("only m = ±2 is implemented")


def build_nr_strain(
    sim_dir: _simdir.SimDir,
    radius: float = DEFAULT_RADIUS_M,
    inclination: float = math.pi,
    phi_ref: float = 0.0,
    junk_cut: float = JUNK_CUT_M,
) -> NRStrain:
    """ψ4 (2, ±2) から合成 strain を作る.

    Args:
        sim_dir: simulation ルート (Stage 連結のシーケンスも可)。
        radius: 抽出半径 [M]。
        inclination: 傾き角 ι [rad]。既定値 π (face-off) では m = -2 だけが残る。
            比較側で振幅と位相をフィットするので、(2, ±2) だけの円偏光近似では
            ι の選び方は結果に効かない (振幅と位相に吸収される)。
        phi_ref: 方位角 φ [rad]。
        junk_cut: ジャンク放射を捨てる遅延時間 [M]。

    Returns:
        ``NRStrain``。
    """
    modes: dict[int, tuple[np.ndarray, np.ndarray]] = {}
    for m in (2, -2):
        t, re, im = _simdir.load_psi4_mode(sim_dir, 2, m, radius)
        if t.size == 0:
            raise ValueError(f"psi4 (2,{m}) at r={radius} not found under {sim_dir}")
        modes[m] = (t, re + 1j * im)

    t22, z22 = resample_uniform(*modes[2])
    t2m2, z2m2 = resample_uniform(*modes[-2], dt=float(t22[1] - t22[0]))
    n = min(t22.size, t2m2.size)
    if not np.allclose(t22[:n], t2m2[:n]):
        raise ValueError("(2,2) and (2,-2) time grids differ")
    t = t22[:n] - tortoise_radius(radius)
    psi = {2: z22[:n], -2: z2m2[:n]}

    t_rise_end = junk_cut + JUNK_TAPER_M
    if t_rise_end + OMEGA_WINDOW_M > t[-1] - END_TAPER_M:
        raise ValueError("waveform too short for the junk cut and tapers")
    window = planck_taper(t, junk_cut, t_rise_end) * planck_taper(t, t[-1], t[-1] - END_TAPER_M)

    omega_start = mean_angular_frequency(t, psi[2], t_rise_end, t_rise_end + OMEGA_WINDOW_M)
    omega0 = FFI_OMEGA0_FACTOR * omega_start

    h_total = np.zeros(n, dtype=complex)
    for m in (2, -2):
        h_lm = ffi_integrate(t, psi[m] * window, omega0)
        h_total += radius * h_lm * spin_weighted_y2(m, inclination, phi_ref)

    usable = t >= t_rise_end
    i_peak = int(np.argmax(np.where(usable, np.abs(h_total), 0.0)))
    t_peak = float(t[i_peak])
    return NRStrain(
        t=t - t_peak,
        h=h_total,
        t_peak_ret=t_peak,
        omega0=omega0,
        radius=radius,
        t_start=t_rise_end - t_peak,
    )


def to_physical(nr: NRStrain, m_det_msun: float, distance_mpc: float) -> tuple[np.ndarray, np.ndarray]:
    """幾何単位の strain を秒と無次元 strain に直す.

    Returns:
        ``(t_s, h)``。``t_s`` は |h| 最大を 0 とする秒、``h`` は距離 ``distance_mpc`` での
        ``h+ - i h×``。
    """
    t_s = nr.t * m_det_msun * T_SUN_S
    scale = m_det_msun * L_SUN_M / (distance_mpc * MPC_M)
    return t_s, nr.h * scale
