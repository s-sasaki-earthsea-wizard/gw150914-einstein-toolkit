# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Syota Sasaki
"""GWOSC GW150914 公開データの reader と信号処理 (Phase 6 / Issue #27).

対象データ (``make fetch-gwosc`` で ``data/gwosc/GW150914/download/`` に取得):
    * LOSC V2 strain HDF5 (H1/L1, 4 kHz, 32 s)
    * PRL 116, 061102 Fig.1 の公開テキスト (observed / waveform / residual)
    * GWOSC event API JSON (GWTC-1 PE の中央値と 90% 信用区間)

データは CC BY 4.0 (https://gwosc.org/acknowledgement/)。

信号処理は scipy のみで行い、gwpy / pycbc には依存しない。
    * ``estimate_psd``: Welch 法 (Hann 窓) による片側 PSD
    * ``whiten``: Tukey 窓 → rFFT → 1/sqrt(PSD) → 帯域制限 → irFFT
    * ``bandpass``: Butterworth (sos, filtfilt) による帯域通過
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import h5py
import numpy as np
from scipy import signal

DEFAULT_GWOSC_DIR = Path("data/gwosc/GW150914/download")
STRAIN_FILES = {
    "H1": "H-H1_LOSC_4_V2-1126259446-32.hdf5",
    "L1": "L-L1_LOSC_4_V2-1126259446-32.hdf5",
}
FIG1_PREFIX = {"H1": "H", "L1": "L"}
EVENT_JSON = "GW150914-v3.json"
EVENT_NAME = "GW150914-v3"
GWTC1_PE_KEY = "gwtc1_pe_GW150914"

# GWTC-1 PE の geocent_time (event JSON)。図の時刻原点の目安に使う。
GW150914_GPS = 1126259462.4

# whitening / PSD の既定値 (GWOSC チュートリアルで一般的な設定に揃える)
PSD_SEGMENT_S = 4.0
WHITEN_TUKEY_ALPHA = 1.0 / 8.0
WHITEN_BAND_HZ = (20.0, 500.0)
# PRL Fig.1 と同じ 35–350 Hz 帯域 (fig1-* データに重ねる時に使う)
PRL_BAND_HZ = (35.0, 350.0)
BUTTER_ORDER = 4


@dataclass(frozen=True)
class StrainSeries:
    """等間隔サンプルの strain 時系列."""

    detector: str
    t0_gps: float
    fs: float
    strain: np.ndarray

    @property
    def times(self) -> np.ndarray:
        return self.t0_gps + np.arange(self.strain.size) / self.fs


def load_losc_strain(path: Path, detector: str) -> StrainSeries:
    """LOSC V2 HDF5 から strain を読む.

    Args:
        path: ``H-H1_LOSC_4_V2-...hdf5`` などのファイルパス。
        detector: ``"H1"`` / ``"L1"`` (表示用ラベル)。

    Returns:
        ``StrainSeries``。
    """
    with h5py.File(path, "r") as f:
        ds = f["strain/Strain"]
        strain = np.asarray(ds[()], dtype=float)
        t0 = float(ds.attrs["Xstart"])
        dt = float(ds.attrs["Xspacing"])
    if not np.all(np.isfinite(strain)):
        raise ValueError(f"non-finite samples in {path}")
    return StrainSeries(detector=detector, t0_gps=t0, fs=1.0 / dt, strain=strain)


def load_fig1(path: Path) -> tuple[np.ndarray, np.ndarray]:
    """PRL Fig.1 の公開テキスト (2 列: time [s], strain × 1e21) を読む.

    時刻の原点はファイルに書かれていない。PRL Fig.1 の横軸と同じく
    GPS 1126259462 からの秒数と解釈する (``compare_ligo`` は Fig.1 データへの
    フィットで時刻を自由パラメータにしているので、この解釈に依存しない)。

    Returns:
        ``(t, strain)``。strain は 1e21 倍を戻した値。
    """
    arr = np.loadtxt(path, comments="#")
    if arr.ndim != 2 or arr.shape[1] < 2:
        raise ValueError(f"unexpected Fig.1 data shape {arr.shape} in {path}")
    return arr[:, 0], arr[:, 1] * 1e-21


def load_event_parameters(path: Path) -> dict[str, dict[str, Any]]:
    """event API JSON から GWTC-1 PE の値を ``{name: {median, lower, upper, unit}}`` で返す.

    ``lower`` / ``upper`` は中央値からの差 (lower は負) で、90% 信用区間。
    """
    with path.open() as f:
        data = json.load(f)
    pe = data["events"][EVENT_NAME]["parameters"][GWTC1_PE_KEY]
    out: dict[str, dict[str, Any]] = {}
    for key, value in pe.items():
        if key.endswith(("_lower", "_upper", "_unit", "_meta")):
            continue
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            continue
        out[key] = {
            "median": float(value),
            "lower": _as_float(pe.get(f"{key}_lower")),
            "upper": _as_float(pe.get(f"{key}_upper")),
            "unit": pe.get(f"{key}_unit", ""),
        }
    out["_source"] = {"data_url": pe.get("data_url", ""), "waveform_family": pe.get("waveform_family", "")}
    return out


def _as_float(value: Any) -> float:
    return float(value) if isinstance(value, (int, float)) else float("nan")


def estimate_psd(series: StrainSeries, segment_s: float = PSD_SEGMENT_S) -> tuple[np.ndarray, np.ndarray]:
    """Welch 法 (Hann 窓、50% overlap、中央値平均) の片側 PSD.

    中央値平均にするのは、32 s の中に信号自体が入っていて平均が引っ張られるのを避けるため。
    """
    nperseg = int(round(segment_s * series.fs))
    freqs, psd = signal.welch(
        series.strain, fs=series.fs, window="hann", nperseg=nperseg,
        noverlap=nperseg // 2, average="median",
    )
    return freqs, psd


def whiten(
    x: np.ndarray,
    fs: float,
    psd_freqs: np.ndarray,
    psd: np.ndarray,
    band_hz: tuple[float, float] = WHITEN_BAND_HZ,
    tukey_alpha: float = WHITEN_TUKEY_ALPHA,
) -> np.ndarray:
    """PSD で白色化して帯域制限した時系列を返す (線形演算).

    データとテンプレートの両方に同じ演算を掛けられるよう、PSD は引数で受け取る。
    帯域外は滑らかな窓 (Tukey) で落とし、帯域端のリンギングを抑える。

    Returns:
        白色化済み時系列 (無次元、白色雑音なら分散 ~1)。
    """
    n = x.size
    window = signal.windows.tukey(n, alpha=tukey_alpha)
    xf = np.fft.rfft(x * window)
    freqs = np.fft.rfftfreq(n, d=1.0 / fs)
    psd_interp = np.interp(freqs, psd_freqs, psd)
    with np.errstate(divide="ignore", invalid="ignore"):
        wf = np.where(psd_interp > 0, xf / np.sqrt(psd_interp * fs / 2.0), 0.0)
    wf *= _band_mask(freqs, band_hz)
    return np.fft.irfft(wf, n=n)


def _band_mask(freqs: np.ndarray, band_hz: tuple[float, float], taper_hz: float = 5.0) -> np.ndarray:
    """``band_hz`` の内側で 1、外側で 0、端を cos² で ``taper_hz`` 幅だけ繋ぐマスク."""
    lo, hi = band_hz
    mask = np.zeros_like(freqs)
    inside = (freqs >= lo) & (freqs <= hi)
    mask[inside] = 1.0
    rise = (freqs >= lo - taper_hz) & (freqs < lo)
    mask[rise] = np.sin(0.5 * np.pi * (freqs[rise] - (lo - taper_hz)) / taper_hz) ** 2
    fall = (freqs > hi) & (freqs <= hi + taper_hz)
    mask[fall] = np.cos(0.5 * np.pi * (freqs[fall] - hi) / taper_hz) ** 2
    return mask


def bandpass(
    x: np.ndarray,
    fs: float,
    band_hz: tuple[float, float] = PRL_BAND_HZ,
    order: int = BUTTER_ORDER,
) -> np.ndarray:
    """Butterworth 帯域通過 (零位相、filtfilt)."""
    sos = signal.butter(order, band_hz, btype="bandpass", fs=fs, output="sos")
    return signal.sosfiltfilt(sos, x)
