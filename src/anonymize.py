"""说话人匿名化：论文第 3 节的两种移调实现（对外接口）。

    from src.anonymize import anonymize
    y, info = anonymize(x, 16000, method="pv-tsm", semitones=3)

两种方法的流程完全对称，差别只在"把时长拉回原长"用哪个引擎：

    原始 x ──重采样(×alpha)──> 音高×alpha、时长/alpha ──┬─ PV-TSM  ─> 时长×alpha
                                                        └─ TD-PSOLA ─> 时长×alpha
"""
from __future__ import annotations

import time

import numpy as np

from . import dsp

METHODS = ("pv-tsm", "td-psola")

# 论文 4.2：移调量 n ~ U{(2,3)} 或 U{(3,5)}（半音）
SEMITONE_RANGES = {"23": (2, 3), "35": (3, 5)}


def sample_semitones(rng: np.random.Generator, span: str = "23") -> int:
    """逐句随机抽一个移调半音数（含两端）。"""
    lo, hi = SEMITONE_RANGES[span]
    return int(rng.integers(lo, hi + 1))


def anonymize(x: np.ndarray, sr: int, method: str = "pv-tsm",
              semitones: int = 3, hop: int = dsp.HOP,
              n_fft: int = dsp.N_FFT, match_rms: bool = True) -> tuple[np.ndarray, dict]:
    """把一段语音匿名化，返回 (y, info)。

    Parameters
    ----------
    x : 单声道 float 波形
    sr : 采样率
    method : ``"pv-tsm"``（相位声码器）或 ``"td-psola"``（时域 SOLA/PSOLA）
    semitones : 移调半音数，可正可负；论文取 2~5

    Returns
    -------
    y : 与 ``x`` 等长的匿名化波形
    info : 记录 method / semitones / alpha / 耗时，用于写进元数据
    """
    if method not in METHODS:
        raise ValueError(f"method must be one of {METHODS}, got {method!r}")

    x = np.asarray(x, dtype=np.float32)
    alpha = dsp.semitones_to_ratio(semitones)
    t0 = time.perf_counter()

    # 第一步（两种方法共用）：重采样 → 音高 ×alpha，时长 /alpha
    y = dsp.resample_for_pitch(x, alpha)

    # 第二步：把时长拉回原长的两种不同引擎
    if method == "pv-tsm":
        y = dsp.pv_stretch(y, factor=alpha, hop=hop, n_fft=n_fft)
    else:
        y = dsp.sola_stretch(y, factor=alpha)

    # 相位声码器的相位重构会有能量损失，这里把响度拉回原始水平（只调增益，不改内容）
    gain = 1.0
    if match_rms:
        rx = float(np.sqrt(np.mean(np.square(x)))) if x.size else 0.0
        ry = float(np.sqrt(np.mean(np.square(y)))) if y.size else 0.0
        if rx > 1e-8 and ry > 1e-8:
            gain = rx / ry
            y = y * gain
            peak = float(np.max(np.abs(y))) if y.size else 0.0
            if peak > 0.99:
                y = y / peak * 0.99

    elapsed = (time.perf_counter() - t0) * 1000.0
    info = {
        "method": method,
        "semitones": int(semitones),
        "alpha": round(alpha, 6),
        "elapsed_ms": round(elapsed, 1),
        "hop": hop,
        "n_fft": n_fft,
        "rms_gain": round(gain, 4),
        "samples_in": int(len(x)),
        "samples_out": int(len(y)),
    }
    return y, info
