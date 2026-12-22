"""信号处理基础组件：音频 IO、重采样、STFT/ISTFT、相位声码器、SOLA。

对应论文第 3 节需要的两个"时标修改（TSM）"引擎：

* :func:`pv_stretch`   —— 相位声码器（PV-TSM），频域，带相位传播
* :func:`sola_stretch` —— 时域 SOLA，靠波形相关做帧对齐后重叠相加

以及论文移调流程的第一步：:func:`resample_for_pitch`（重采样改音高）。

参数按论文 4.2 节：分析帧移 ``HOP = 80``（16 kHz 下即 5 ms），Hann 窗。
"""
from __future__ import annotations

from fractions import Fraction

import numpy as np
import soundfile as sf

SR = 16000      # 统一采样率（LibriSpeech 原生 16k；VCTK 48k 会先降下来）
N_FFT = 1024    # 64 ms 分析窗
HOP = 80        # 论文 4.2：analysis hop size = 80


# ---------------------------------------------------------------- 音频 IO

def load_audio(path, sr: int = SR) -> tuple[np.ndarray, int]:
    """读任意格式音频 → 单声道 float32 + 目标采样率。

    libsndfile 1.2.2 自带 mp3 解码，所以不需要 ffmpeg。
    """
    x, fs = sf.read(str(path), dtype="float32", always_2d=False)
    if x.ndim > 1:
        x = x.mean(axis=1)
    x = np.ascontiguousarray(x, dtype=np.float32)

    if fs != sr:
        import librosa

        x = librosa.resample(x, orig_sr=fs, target_sr=sr).astype(np.float32)
    return x, sr


def save_audio(path, x: np.ndarray, sr: int = SR) -> None:
    """写 16-bit PCM wav（和 VPC 提交格式一致，别用 float 省事）。"""
    peak = float(np.max(np.abs(x))) if x.size else 0.0
    if peak > 1.0:                       # 防止重采样/叠加后削波
        x = x / peak * 0.98
    sf.write(str(path), x.astype(np.float32), sr, subtype="PCM_16")


# ---------------------------------------------------------------- 重采样

def semitones_to_ratio(n: float) -> float:
    """论文式 (2)：n 个半音 → 频率比例 2^(n/12)。"""
    return float(2.0 ** (n / 12.0))


def resample_for_pitch(x: np.ndarray, alpha: float) -> np.ndarray:
    """按 alpha 倍"播放速度"重采样：音高 ×alpha，时长 /alpha。

    这是论文里两种移调方法的共同第一步（3.2.1 / 3.2.2 的 "resampled"）。
    """
    if abs(alpha - 1.0) < 1e-9:
        return x.copy()
    target_len = int(round(len(x) / alpha))
    try:
        import soxr

        y = soxr.resample(x, 1.0, 1.0 / alpha, quality="HQ")
    except Exception:                     # soxr 缺席时的退路
        from scipy.signal import resample_poly

        fr = Fraction(1.0 / alpha).limit_denominator(1000)
        y = resample_poly(x, fr.numerator, fr.denominator)

    y = np.asarray(y, dtype=np.float32)
    return _fit_length(y, target_len)


def _fit_length(y: np.ndarray, n: int) -> np.ndarray:
    """裁剪或补零到精确长度（避免累积误差导致时长漂移）。"""
    if len(y) == n:
        return y
    if len(y) > n:
        return y[:n]
    return np.pad(y, (0, n - len(y)))


# ---------------------------------------------------------------- STFT

def stft(x: np.ndarray, n_fft: int = N_FFT, hop: int = HOP) -> np.ndarray:
    import librosa

    return librosa.stft(np.asarray(x, dtype=np.float32), n_fft=n_fft,
                        hop_length=hop, window="hann", center=True)


def istft(D: np.ndarray, n_fft: int = N_FFT, hop: int = HOP, length: int | None = None) -> np.ndarray:
    import librosa

    return librosa.istft(D, hop_length=hop, window="hann", center=True,
                         length=length).astype(np.float32)


# ---------------------------------------------------------------- 相位声码器

def phase_vocoder(D: np.ndarray, factor: float, hop: int = HOP) -> np.ndarray:
    """相位传播（phase propagation）把频谱在时间轴上拉伸 factor 倍。

    factor > 1 → 变长（放慢），< 1 → 变短。音高保持不变。

    做法即论文 3.2.2 的第三步（Driedger & Müller 综述里的标准 PV）：

    1. 每个 bin 的"理论推进量" ω_k = 2π·k·hop/n_fft 是常数；
    2. 实测相邻帧相位差减去 ω_k，再 wrap 到 ±π，得到该正弦分量的**频率偏差** dev；
    3. 合成时按**输出帧**推进：φ(t) = φ(0) + ω_k·t + Σ dev——
       每输出一帧相位前进 ω_k，而不是像重采样那样按输入帧前进，
       这正是"时长变了、音高没变"的原因。
    """
    n_bins, n_frames = D.shape
    if n_frames < 2 or abs(factor - 1.0) < 1e-9:
        return D.copy()

    n_fft = 2 * (n_bins - 1)
    omega = (2.0 * np.pi * hop / n_fft) * np.arange(n_bins)     # 每 hop 的理论相位推进

    ang = np.angle(D)
    dev = np.diff(ang, axis=1) - omega[:, None]
    dev = (dev + np.pi) % (2.0 * np.pi) - np.pi                  # wrap 到 ±π

    steps = np.arange(0.0, n_frames - 1, 1.0 / factor)           # 输出帧对应的输入帧位置
    idx = np.floor(steps).astype(int)
    frac = steps - idx

    dev_sel = (1.0 - frac)[None, :] * dev[:, idx] + frac[None, :] * dev[:, np.minimum(idx + 1, n_frames - 2)]
    mag = (1.0 - frac)[None, :] * np.abs(D[:, idx]) + frac[None, :] * np.abs(D[:, np.minimum(idx + 1, n_frames - 1)])

    advance = omega[:, None] * np.arange(len(steps))[None, :]
    phase = ang[:, :1] + advance + np.cumsum(dev_sel, axis=1)
    return mag * np.exp(1j * phase)


def pv_stretch(x: np.ndarray, factor: float, hop: int = HOP, n_fft: int = N_FFT) -> np.ndarray:
    """相位声码器时标修改：长度 ×factor，音高不变。"""
    target = int(round(len(x) * factor))
    D = stft(x, n_fft=n_fft, hop=hop)
    D2 = phase_vocoder(D, factor, hop=hop)
    y = istft(D2, n_fft=n_fft, hop=hop, length=target)
    return _fit_length(np.asarray(y, dtype=np.float32), target)


# ---------------------------------------------------------------- SOLA

def sola_stretch(x: np.ndarray, factor: float, frame: int = 512,
                 tol: int = 128) -> np.ndarray:
    """时域 SOLA 时标修改：长度 ×factor，音高不变。

    每个合成帧在原信号上"找一段最像当前输出末尾"的波形再叠上去（互相关搜索），
    这样避免了固定帧移带来的相位相互抵消——这正是 SOLA 相对朴素 OLA 的关键。
    """
    if abs(factor - 1.0) < 1e-6 or len(x) < frame * 2:
        return x.copy()

    target = int(round(len(x) * factor))
    hs = frame // 2                      # 合成帧移
    step_in = hs / factor                # 对应的输入推进量
    win = np.hanning(frame).astype(np.float32)

    out = np.zeros(target + frame, dtype=np.float32)
    wsum = np.zeros(target + frame, dtype=np.float32)

    in_pos = 0.0
    out_pos = 0
    while out_pos + frame <= len(out):
        i0 = int(round(in_pos))
        if i0 + frame > len(x):
            break

        if out_pos == 0:
            best = i0
        else:
            lo = max(0, i0 - tol)
            hi = min(len(x) - frame, i0 + tol)
            if hi <= lo:
                best = i0
            else:
                seg = out[out_pos:out_pos + frame]
                corr = np.correlate(x[lo:hi + frame], seg, mode="valid")
                best = lo + int(np.argmax(corr))

        out[out_pos:out_pos + frame] += x[best:best + frame] * win
        wsum[out_pos:out_pos + frame] += win
        out_pos += hs
        in_pos += step_in

    wsum[wsum < 1e-6] = 1.0
    return _fit_length((out / wsum)[:target].astype(np.float32), target)

# ---------------------------------------------------------------- 相位锁定 PV

def phase_vocoder_locked(D: np.ndarray, factor: float, hop: int = HOP) -> np.ndarray:
    """带 identity phase locking 的相位声码器（Laroche & Dolson 1999）。

    与 :func:`phase_vocoder` 唯一区别：对每个输出帧先找幅度谱峰，把相邻 bin 的相位
    锁到该峰上（保持分析与合成时 bin 与峰的相位差不变）。这样谐波相位关系不被
    相位传播误差打散，听感/可懂度显著好于未锁定 PV。
    """
    from scipy.signal import find_peaks

    n_bins, n_frames = D.shape
    if n_frames < 2 or abs(factor - 1.0) < 1e-9:
        return D.copy()

    n_fft = 2 * (n_bins - 1)
    omega = (2.0 * np.pi * hop / n_fft) * np.arange(n_bins)

    ang = np.angle(D)
    mag = np.abs(D)
    dev = np.diff(ang, axis=1) - omega[:, None]
    dev = (dev + np.pi) % (2.0 * np.pi) - np.pi

    steps = np.arange(0.0, n_frames - 1, 1.0 / factor)
    idx = np.floor(steps).astype(int)
    frac = steps - idx
    idx1 = np.minimum(idx + 1, n_frames - 2)

    dev_sel = (1.0 - frac)[None, :] * dev[:, idx] + frac[None, :] * dev[:, idx1]
    mag_sel = (1.0 - frac)[None, :] * mag[:, idx] + frac[None, :] * mag[:, np.minimum(idx + 1, n_frames - 1)]
    advance = omega[:, None] * np.arange(len(steps))[None, :]
    phase = ang[:, :1] + advance + np.cumsum(dev_sel, axis=1)

    # 逐输出帧做 identity phase locking
    for t in range(len(steps)):
        pk, _ = find_peaks(mag_sel[:, t])
        if len(pk) == 0:
            continue
        pk = pk[np.argsort(mag_sel[pk, t])[::-1]][:40]   # 最多 40 个峰
        pk = np.sort(pk)
        a = ang[:, int(idx[t])]
        p_new = phase[:, t]
        # 以相邻峰中点为界划分每个峰的覆盖区
        bounds = (pk[:-1] + pk[1:]) // 2
        edges = np.concatenate([[0], bounds + 1, [n_bins]])
        for j, p in enumerate(pk):
            lo, hi = edges[j], edges[j + 1]
            if hi <= lo:
                continue
            p_new[lo:hi] = phase[p, t] + (a[lo:hi] - a[p])
        phase[:, t] = p_new

    return mag_sel * np.exp(1j * phase)


def pv_stretch_locked(x: np.ndarray, factor: float, hop: int = HOP, n_fft: int = N_FFT) -> np.ndarray:
    """PV-TSM + 相位锁定：长度 ×factor，音高不变（对照 PV-TSM 的改进项）。"""
    target = int(round(len(x) * factor))
    D = stft(x, n_fft=n_fft, hop=hop)
    D2 = phase_vocoder_locked(D, factor, hop=hop)
    y = istft(D2, n_fft=n_fft, hop=hop, length=target)
    return _fit_length(np.asarray(y, dtype=np.float32), target)

