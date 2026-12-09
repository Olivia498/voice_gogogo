"""TD-PSOLA 移调（论文 3.2.1，依据 Moulines & Charpentier [25]）。

TSM Toolbox 里**没有** PSOLA（只有 OLA/WSOLA/PV/HPSS），所以这里按经典 TD-PSOLA 自己实现：

1. **基音同步分析**：用 pYIN 估 F0，按局部基音周期在波形上打"基音标记"（pitch marks），
   每个标记对应一个准周期起点；
2. **帧重采样**：取以标记为中心、长 2P 的帧，重采样到 2P'（P' = P/α，α 为移调比）；
   升调时 P' < P，帧被压缩，帧内周期变短 → 音高升高；
3. **Hann 加窗 + OLA**：把压缩后的帧按 P' 的间隔重叠相加。
   升调时每个分析帧会被复用多次（α>1 需要更多周期），所以总时长保持不变。

与 WSOLA 的区别：WSOLA 靠**时域波形相似性搜索**对齐，不关心周期性；
TD-PSOLA 靠**基音标记**对齐，帧边界永远落在基音周期上，因此谐波结构保持得更好。
"""
from __future__ import annotations

import numpy as np

SR = 16000
DEFAULT_UNVOICED_PERIOD = 0.005      # 清音段用 5 ms 的"虚拟周期"


def _f0_and_voicing(x: np.ndarray, sr: int, hop: int) -> tuple[np.ndarray, np.ndarray]:
    import librosa

    f0, voiced, _ = librosa.pyin(x, fmin=60, fmax=500, sr=sr,
                                 frame_length=2048, hop_length=hop)
    return np.nan_to_num(f0, nan=0.0), voiced


def pitch_marks(x: np.ndarray, sr: int, hop: int = 80) -> np.ndarray:
    """返回基音标记（样本下标），用"峰跟踪"而不是纯 F0 积分。

    做法（Praat 一类实现的标准路子）：

    1. 对信号做 1 kHz 低通，让基音周期结构更干净；
    2. 从第一个浊音帧开始，已知局部周期 P；
    3. 在 [t + 0.5P, t + 1.5P] 里找**最大峰**，作为下一个标记。

    这样每个下一个标记都落在真实基音峰上，误差不会像纯积分那样逐帧累积
    （累积误差会让 OLA 时相邻帧相位错位，输出抖动、F0 相关性和 WER 都变差）。
    """
    from scipy.signal import butter, filtfilt

    f0, voiced = _f0_and_voicing(x, sr, hop)
    n_frames = len(f0)

    period_of_frame = np.where((f0 > 0) & voiced, sr / np.maximum(f0, 1e-6),
                               sr * DEFAULT_UNVOICED_PERIOD)
    period_of_frame = np.clip(period_of_frame, sr / 500, sr / 60)

    n = len(x)
    # 低通到 1 kHz 再找峰（浊音基频一般 < 400 Hz，谐波结构更清晰）
    b, a = butter(4, min(1000.0, sr / 2 - 1) / (sr / 2), btype="low")
    xl = filtfilt(b, a, np.asarray(x, dtype=np.float64))

    def period_at(t: int) -> float:
        return float(period_of_frame[min(t // hop, n_frames - 1)])

    def voiced_at(t: int) -> bool:
        i = min(t // hop, n_frames - 1)
        return bool(voiced[i] and f0[i] > 0)

    marks: list[int] = []
    t = 0
    while t < n - 2:
        marks.append(t)
        p = period_at(t)
        if voiced_at(t):
            lo = min(int(t + 0.5 * p), n - 1)
            hi = min(int(t + 1.5 * p), n - 1)
            if hi - lo >= 2:
                t = lo + int(np.argmax(xl[lo:hi + 1]))
            else:
                t = int(round(t + p))
        else:
            t = int(round(t + p))
        if t <= marks[-1]:          # 防止卡住
            t = marks[-1] + max(int(p), 1)
    return np.asarray(marks, dtype=np.int64)


def _resample_linear(seg: np.ndarray, n_out: int) -> np.ndarray:
    """线性插值重采样到 n_out 点（帧长只有几百点，足够）。"""
    if n_out <= 0 or len(seg) == 0:
        return np.zeros(max(n_out, 0), dtype=np.float32)
    src = np.linspace(0.0, len(seg) - 1, n_out, dtype=np.float32)
    return np.interp(src, np.arange(len(seg), dtype=np.float32), seg).astype(np.float32)


def psola_pitch_shift(x: np.ndarray, semitones: float, sr: int = SR,
                      hop: int = 80) -> np.ndarray:
    """TD-PSOLA 移调（**Praat 实现**，权威版本）。

    Praat 的 Manipulation + "Get resynthesis (PSOLA)" 就是 Moulines & Charpentier 那套
    基音同步重叠相加；这是学术界和工程界公认的参考实现，比自己写的更稳
    （自己实现的版本在浊音边界容易抖动，见 :func:`psola_pitch_shift_simple`）。

    流程：
      1. To Manipulation（分析出 PitchTier + DurationTier）
      2. PitchTier 乘上移调比 α（时间范围必须用 tier 的真实起止，给 0/0 会被当成空区间）
      3. Replace pitch tier
      4. Get resynthesis (PSOLA) → 时长不变、音高 ×α
    """
    x = np.asarray(x, dtype=np.float32)
    if abs(semitones) < 1e-9:
        return x.copy()

    import parselmouth
    from parselmouth.praat import call

    alpha = float(2.0 ** (semitones / 12.0))
    snd = parselmouth.Sound(x.astype(np.float64), sampling_frequency=sr)
    manip = call(snd, "To Manipulation", 0.01, 60, 500)
    tier = call(manip, "Extract pitch tier")
    call(tier, "Multiply frequencies", call(tier, "Get start time"),
         call(tier, "Get end time"), alpha)
    call([manip, tier], "Replace pitch tier")
    out = call(manip, "Get resynthesis (PSOLA)")

    y = np.asarray(out.values).squeeze().astype(np.float32)
    n = len(x)
    return y[:n] if len(y) >= n else np.pad(y, (0, n - len(y)))


def psola_pitch_shift_simple(x: np.ndarray, semitones: float, sr: int = SR,
                             hop: int = 80) -> np.ndarray:
    """TD-PSOLA 移调（**自己实现**的版本，作为无 parselmouth 时的退路）。

    音高正确、时长严格保持，但浊音边界不如 Praat 稳（F0 相关性明显偏低）。
    """
    x = np.asarray(x, dtype=np.float32)
    alpha = float(2.0 ** (semitones / 12.0))
    if abs(alpha - 1.0) < 1e-9:
        return x.copy()

    marks = pitch_marks(x, sr, hop)
    if len(marks) < 4:
        return x.copy()

    n = len(x)
    pad = int(sr * 0.05)
    out = np.zeros(n + 2 * pad, dtype=np.float64)
    wsum = np.zeros(n + 2 * pad, dtype=np.float64)

    # 每个分析标记的周期（前半段间距）
    spac = np.diff(marks, append=marks[-1] + marks[-1] - marks[-2])

    t_out = 0.0                      # 输出时间（样本）
    while t_out < n:
        # 输出 t_out 对应原信号的时刻（时长不变 → t_in = t_out / alpha）
        t_in = t_out / alpha
        k = int(np.searchsorted(marks, t_in) - 1)
        k = min(max(k, 0), len(marks) - 1)

        p_in = float(spac[k])
        p_out = p_in / alpha

        # 取以标记为中心、长 2P 的帧
        c = marks[k]
        half = int(round(p_in))
        lo, hi = c - half, c + half
        seg = x[max(lo, 0):min(hi, n)]
        if len(seg) < 4:
            t_out += p_out
            continue

        seg_r = _resample_linear(seg, int(round(2 * p_out)))
        win = np.hanning(len(seg_r)).astype(np.float32)
        start = int(round(t_out - p_out)) + pad
        end = start + len(seg_r)
        if start < 0:
            seg_r = seg_r[-start:]
            win = win[-start:]
            start = 0
        if end > len(out):
            seg_r = seg_r[:len(out) - start]
            win = win[:len(out) - start]
        if len(seg_r) <= 0:
            break
        out[start:start + len(seg_r)] += seg_r * win
        wsum[start:start + len(seg_r)] += win

        t_out += p_out

    wsum[wsum < 1e-6] = 1.0
    y = (out / wsum)[pad:pad + n].astype(np.float32)
    return y
