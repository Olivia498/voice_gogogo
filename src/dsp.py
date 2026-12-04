"""信号处理基础组件：音频 IO、重采样、STFT/ISTFT、相位声码器、PSOLA / SOLA。

对应论文第 3 节需要的两个"时标修改（TSM）"引擎：

* :func:`pv_stretch`        —— 相位声码器（PV-TSM），频域，带相位传播
* :func:`td_psola_stretch`  —— 基音同步叠加（TD-PSOLA，论文 3.2.1，**按基音标记分帧**）
* :func:`sola_stretch`      —— 时域 SOLA，靠波形相关做帧对齐（无基音标记，仅作对照）

以及论文移调流程的第一步：:func:`resample_for_pitch`（重采样改音高）。

参数按论文 4.2 节：分析帧移 ``HOP = 80``（16 kHz 下即 5 ms），Hann 窗。

.. note::
   ``soundfile`` 延迟到 IO 函数内导入，使纯算法部分可以在没装 libsndfile
   的环境里被引用/测试（``scripts/selftest_psola.py`` 就是这么用的）。
"""
from __future__ import annotations

from fractions import Fraction

import numpy as np

SR = 16000      # 统一采样率（LibriSpeech 原生 16k；VCTK 48k 会先降下来）
N_FFT = 1024    # 64 ms 分析窗
HOP = 80        # 论文 4.2：analysis hop size = 80


# ---------------------------------------------------------------- 音频 IO

def load_audio(path, sr: int = SR) -> tuple[np.ndarray, int]:
    """读任意格式音频 → 单声道 float32 + 目标采样率。

    libsndfile 1.2.2 自带 mp3 解码，所以不需要 ffmpeg。
    """
    import soundfile as sf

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
    import soundfile as sf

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
        try:
            from scipy.signal import resample_poly

            fr = Fraction(1.0 / alpha).limit_denominator(1000)
            y = resample_poly(x, fr.numerator, fr.denominator)
        except Exception:
            # 最后退路：线性插值（音质一般，但保证纯 numpy 环境可用）
            pos = np.arange(target_len, dtype=np.float64) * alpha
            y = np.interp(pos, np.arange(len(x), dtype=np.float64), x)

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


# ---------------------------------------------------------------- 基频估计

def estimate_f0_autocorr(x: np.ndarray, sr: int = SR, frame: int = 1024,
                         hop: int | None = None, fmin: float = 60.0,
                         fmax: float = 400.0, voicing_thr: float = 0.30
                         ) -> tuple[np.ndarray, int]:
    """逐帧自相关基频估计（纯 numpy，无外部依赖）。

    返回 ``(f0, hop)``；``f0[i] <= 0`` 表示该帧清音/静音。
    用途：给 TD-PSOLA 提供基音标记的位置（论文 3.2.1 的 "pitch mark"）。

    只在生产端（写文件、出报告）用 librosa.pyin 更准；这里是给算法内部和
    自测脚本用的轻量实现，避免把 librosa 拖进纯 DSP 路径。
    """
    x = np.asarray(x, dtype=np.float32)
    n = len(x)
    if hop is None:
        hop = max(1, frame // 4)

    lag_min = max(1, int(np.floor(sr / fmax)))
    lag_max = max(lag_min + 1, int(np.ceil(sr / fmin)))

    n_frames = max(1, 1 + max(0, n - frame) // hop)
    f0 = np.zeros(n_frames, dtype=np.float32)

    for i in range(n_frames):
        s = i * hop
        seg = x[s:s + frame]
        if len(seg) < frame:
            seg = np.pad(seg, (0, frame - len(seg)))
        seg = seg - float(seg.mean())
        if float(np.dot(seg, seg)) < 1e-8:
            continue                      # 全零/静音

        ac = np.correlate(seg, seg, mode="full")[frame - 1:]
        ac = ac / (ac[0] + 1e-12)

        lo = lag_min
        hi = min(lag_max, len(ac) - 1)
        if hi <= lo:
            continue
        win = ac[lo:hi + 1]
        k = int(np.argmax(win))
        if float(win[k]) < voicing_thr:
            continue                      # 周期性不足 → 当清音

        lag = float(lo + k)
        if 0 < k < len(win) - 1:          # 抛物线插值，细化到亚样本
            a, b, c = float(win[k - 1]), float(win[k]), float(win[k + 1])
            den = a - 2.0 * b + c
            if abs(den) > 1e-9:
                lag += 0.5 * (a - c) / den
        f0[i] = sr / lag

    return f0, hop


def f0_track(x: np.ndarray, sr: int = SR, frame: int = 1024, hop: int | None = None,
             fmin: float = 60.0, fmax: float = 400.0) -> tuple[np.ndarray, int]:
    """逐帧 F0：优先 librosa.pyin（更准），没有 librosa 时退回自相关。

    返回 ``(f0, hop)``。实测同一段语音做 PSOLA：pyin 的周期性 0.8228 明显
    高于自相关的 0.8098——基音标记精度直接决定 OLA 的相干程度。
    """
    x = np.asarray(x, dtype=np.float32)
    hop = hop or HOP
    try:
        import librosa

        f0, _voiced, _prob = librosa.pyin(x, fmin=fmin, fmax=fmax, sr=sr,
                                          frame_length=frame, hop_length=hop)
        return np.nan_to_num(f0, nan=0.0).astype(np.float32), hop
    except Exception:
        return estimate_f0_autocorr(x, sr, frame=frame, hop=hop, fmin=fmin, fmax=fmax)


def _period_track(x: np.ndarray, sr: int, frame: int = 1024,
                  hop: int | None = None) -> np.ndarray:
    """把逐帧 F0 变成逐样本基音周期（样本数），供基音标记使用。

    处理三件事：清音帧用相邻有声值补齐、5 帧中值平滑（压掉倍频/半频跳变）、
    首尾按边值延拓。
    """
    x = np.asarray(x, dtype=np.float32)
    n = len(x)
    f0, fh = f0_track(x, sr, frame=frame, hop=hop)
    centers = (np.arange(len(f0)) + 0.5) * fh

    voiced = np.flatnonzero(f0 > 0)
    if voiced.size == 0:                  # 整段清音：退回 120 Hz 的固定周期
        return np.full(n, sr / 120.0, dtype=np.float64)

    # 中值平滑（窗口 5 帧）
    pad = np.pad(f0[voiced], 2, mode="edge")
    f0[voiced] = np.array([np.median(pad[i:i + 5]) for i in range(len(voiced))],
                          dtype=np.float32)

    v = np.flatnonzero(f0 > 0)
    filled = np.interp(np.arange(len(f0)), v, f0[v])       # 清音帧线性补齐
    track = np.interp(np.arange(n), centers, filled)       # 升到样本级
    track = np.clip(track, 60.0, 400.0)
    return (sr / track).astype(np.float64)


# ---------------------------------------------------------------- TD-PSOLA

def _pitch_marks(x: np.ndarray, T0: np.ndarray) -> np.ndarray:
    """生成基音标记：按周期网格前进，再用"与上一帧的互相关"精化标记位置。

    两步都必要：

    1. 按 ``T0`` 网格给出候选位置（纯 cumsum 会和真实声门脉冲逐渐漂移，
       漂移后相邻帧内容相差非整数个周期，叠加就会互相抵消，音高被"抹平"）；
    2. 在候选 ±T/4 内找与上一帧归一化互相关最大的位置——这是 TD-PSOLA
       里标准的 "mark refinement"，比吸附到幅度峰值可靠得多
       （幅度峰在谐波丰富的语音里并不等于声门闭合点）。
    """
    n = len(x)
    if n < 64:
        return np.asarray([0], dtype=np.int64)

    # 第一个标记：留出半个窗的余量（否则参考窗会越界，直接退化成"原样返回"），
    # 在 [T, 2T) 里找 |x| 最大处。
    first_T = max(int(round(float(T0[0]))), 8)
    lo0, hi0 = min(first_T, n - 1), min(2 * first_T, n)
    if hi0 <= lo0:
        lo0, hi0 = 0, n
    head = x[lo0:hi0]
    marks: list[int] = [int(lo0 + np.argmax(np.abs(head)))] if head.size else [0]

    while True:
        prev = marks[-1]
        T = max(float(T0[min(prev, n - 1)]), 4.0)
        half_T = max(2, int(round(T * 0.25)))
        center = prev + int(round(T))
        if center - half_T >= n - 1:
            break

        L = max(int(round(T)), 8)
        half_L = L // 2
        ref_c = prev
        r0 = ref_c - half_L
        if r0 < 0 or r0 + L > n:
            break
        ref = x[r0:r0 + L]
        ref = ref - float(ref.mean())
        ref_n = float(np.linalg.norm(ref)) + 1e-12

        # 候选"标记位置"（= 窗中心），围绕 prev + T 搜索 ±T/4
        lo = max(half_L, center - half_T)
        hi = min(n - L + half_L, center + half_T)
        best_pos, best_val = center, -np.inf
        for m in range(lo, hi + 1):
            c = m - half_L
            seg = x[c:c + L]
            seg = seg - float(seg.mean())
            val = float(np.dot(ref, seg)) / (ref_n * (float(np.linalg.norm(seg)) + 1e-12))
            if val > best_val:
                best_val, best_pos = val, m

        if best_pos >= n - 1 or best_pos <= marks[-1]:
            break
        marks.append(int(best_pos))

    return np.asarray(marks, dtype=np.int64)


def _frame_period(x: np.ndarray, m: int, T_hint: float) -> float:
    """在基音标记 `m` 处用自相关实测该帧的周期，`T_hint` 只作为搜索中心。

    为什么不能直接用帧级 F0 轨迹的 `T0[m]` 当合成步进：轨迹是 25 ms 一帧估出来
    再插值的，帧内实际周期会有几 % 的偏差；而 PSOLA 的输出音高**就等于**合成步进，
    所以这点偏差会变成整体跑音。实测：直接用 T0 时 6 句的 F0 比值均值 1.136
    （理论 1.122），个别句偏差到 +0.7 半音、相关系数掉到 0.45。
    """
    half = int(round(max(T_hint, 4.0)))
    lo, hi = max(0, m - half), min(len(x), m + half + 1)
    seg = x[lo:hi].astype(np.float64)
    if seg.size < 32:
        return T_hint
    seg = seg - float(seg.mean())
    e = float(np.dot(seg, seg))
    if e < 1e-8:
        return T_hint

    lag_min = max(8, int(T_hint * 0.75))
    lag_max = min(len(seg) - 4, int(T_hint * 1.35))
    if lag_max <= lag_min + 1:
        return T_hint

    ac = np.correlate(seg, seg, mode="full")[len(seg) - 1:]
    ac = ac / (ac[0] + 1e-12)
    win = ac[lag_min:lag_max + 1]
    k = int(np.argmax(win))
    lag = float(lag_min + k)
    if 0 < k < len(win) - 1:                      # 抛物线细化
        a, b, c = float(win[k - 1]), float(win[k]), float(win[k + 1])
        den = a - 2.0 * b + c
        if abs(den) > 1e-9:
            lag += 0.5 * (a - c) / den
    return float(lag)


def td_psola_stretch(x: np.ndarray, factor: float, sr: int = SR,
                     f0: np.ndarray | None = None, frame: int = 1024,
                     hop: int | None = None) -> np.ndarray:
    """基音同步叠加（TD-PSOLA）时标修改：长度 ×factor，音高不变。

    与 :func:`sola_stretch` 的本质区别：**分帧位置由基音标记决定**，而不是靠
    互相关在固定网格上搜。对应论文 3.2.1 的四步（输入帧 → 重采样 → Hann 窗
    → OLA 调时长）里的第 2、3、4 步；重采样由调用方先做完
    （:func:`resample_for_pitch`）。

    实现要点（SOLA 做不到的部分）：
      * 分析帧只取自**基音标记**（每标记一帧，窗长 2T，50% 重叠）；
      * 合成位置按该标记的周期 ``T`` 递进，分析标记索引按 ``1/factor`` 递进——
        拉伸时**重复**同一周期，压缩时**跳过**若干周期，时长因此改变；
      * 因为输出相邻标记的间隔始终是 ``T``，音高保持不变。

    Parameters
    ----------
    x : 输入波形（已经按 alpha 重采样过，音高已改、时长已变）
    factor : 需要拉长的倍数（= alpha，把时长补回原长）
    sr : 采样率
    f0 : 可选的逐样本 F0（``<=0`` 允许）；不给则内部用自相关估计
    """
    x = np.asarray(x, dtype=np.float32)
    n = len(x)
    target = int(round(n * factor))
    if n < 256 or abs(factor - 1.0) < 1e-6:
        return x.copy()

    if f0 is None:
        T0 = _period_track(x, sr, frame=frame, hop=hop)
    else:
        f0 = np.asarray(f0, dtype=np.float64).ravel()
        if f0.size != n:
            raise ValueError(f"f0 长度应为 {n}，实际 {f0.size}")
        f0s = f0.copy()
        pos = f0s > 0
        if not pos.any():
            f0s[:] = 120.0
        else:
            f0s[~pos] = float(np.median(f0s[pos]))
        T0 = sr / np.clip(f0s, 60.0, 400.0)

    marks = _pitch_marks(x, T0)
    if marks.size < 2:
        # 退化（极短/全清音）：用 SOLA 兜底，至少保证时长正确
        return sola_stretch(x, factor)

    pad = int(np.ceil(T0.max())) + 2
    out = np.zeros(target + 2 * pad, dtype=np.float64)
    wsum = np.zeros_like(out)
    win_cache: dict[int, np.ndarray] = {}

    ana_idx = 0.0
    syn = 0.0
    while syn < target and ana_idx < marks.size:
        m = int(marks[int(ana_idx)])
        T_hint = max(float(T0[m]), 4.0)
        # 输出音高 = 合成步进，所以步进必须用该帧实测周期，而不是帧级轨迹值
        T = _frame_period(x, m, T_hint)
        T = float(np.clip(T, T_hint * 0.75, T_hint * 1.35))
        half = int(round(T))
        half = max(half, 8)

        if half not in win_cache:
            win_cache[half] = np.hanning(2 * half + 1)
        w_full = win_cache[half]

        lo, hi = m - half, m + half + 1
        a0, a1 = max(lo, 0), min(hi, n)
        seg = x[a0:a1].astype(np.float64)
        w_seg = w_full[(a0 - lo):(a0 - lo) + (a1 - a0)]

        o = int(round(syn))
        if o + len(seg) > len(out):
            break
        out[o:o + len(seg)] += seg * w_seg
        wsum[o:o + len(seg)] += w_seg

        syn += T                     # 输出：每个周期一帧，间隔不变 → 音高不变
        ana_idx += 1.0 / factor      # 分析：按 1/factor 取标记 → 重复或跳过周期

    wsum[wsum < 1e-6] = 1.0
    y = (out / wsum)[:target]
    return _fit_length(y.astype(np.float32), target)
