"""TD-PSOLA / PV-TSM 数值自测（不依赖 librosa、soundfile、scipy）。

    python scripts/selftest_psola.py

做三件事：
  1. 合成一段已知 F0 的元音（带谐波 + 轻微 F0 起伏），当作可控输入；
  2. 对 +2 / +3 / -3 半音分别跑 pv-tsm、td-psola、td-sola；
  3. 用自相关复测输出 F0 与时长，检查：
       * 时长与原信号逐样本相等（论文要求"时长严格保持"）
       * F0 比值 ≈ 2^(n/12)（论文式 2）
       * 不会被削波
"""
from __future__ import annotations

import pathlib
import sys

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src import anonymize as anon          # noqa: E402
from src import dsp                        # noqa: E402

SR = 16000


def synth_vowel(f0: float = 120.0, dur: float = 1.0) -> np.ndarray:
    """谐波叠加的元音近似：F0 带 5% 的 2 Hz 起伏，前 20 次谐波按 1/k 衰减。"""
    t = np.arange(int(SR * dur)) / SR
    track = f0 * (1.0 + 0.05 * np.sin(2 * np.pi * 2.0 * t))
    phase = 2 * np.pi * np.cumsum(track) / SR
    sig = np.zeros_like(t)
    for k in range(1, 21):
        if k * f0 > SR / 2:
            break
        sig += (1.0 / k) * np.sin(k * phase)
    sig *= 0.3 / max(np.max(np.abs(sig)), 1e-9)
    return sig.astype(np.float32)


def median_f0(x: np.ndarray) -> float:
    """用自相关估计中位 F0（只看有声帧）。"""
    f0, _ = dsp.estimate_f0_autocorr(x, SR)
    v = f0[f0 > 0]
    return float(np.median(v)) if v.size else 0.0


def periodicity(x: np.ndarray, frame: int = 1024) -> float:
    """周期性强度：逐帧归一化自相关在 60–400 Hz 对应 lag 内的峰值，取中位数。

    值越接近 1，说明波形越"准周期"、谐波结构越完整。

    .. note::
       在**稳态合成元音**上，SOLA 与 PSOLA 的该项数值接近（甚至 SOLA 略高），
       因为平稳周期信号恰好是互相关对齐的最优场景；PSOLA 的优势要等真实语音
       （F0 有起伏、含爆破/清音过渡）才体现。这里的数值只作实现正确性的旁证，
       不要拿它当"PSOLA 更保谐波"的证据。
    """
    x = np.asarray(x, dtype=np.float32)
    hop = frame // 4
    lag_min = int(np.floor(SR / 400.0))
    lag_max = int(np.ceil(SR / 60.0))
    peaks = []
    for s in range(0, max(1, len(x) - frame), hop):
        seg = x[s:s + frame] - float(np.mean(x[s:s + frame]))
        if float(np.dot(seg, seg)) < 1e-8:
            continue
        ac = np.correlate(seg, seg, mode="full")[frame - 1:]
        ac = ac / (ac[0] + 1e-12)
        hi = min(lag_max, len(ac) - 1)
        if hi <= lag_min:
            continue
        peaks.append(float(np.max(ac[lag_min:hi + 1])))
    return float(np.median(peaks)) if peaks else 0.0


def main() -> int:
    x = synth_vowel()
    f0_in = median_f0(x)
    print(f"输入：{len(x)/SR:.3f}s  F0≈{f0_in:.2f} Hz  峰值={np.max(np.abs(x)):.3f}\n")

    methods = list(anon.METHODS)
    try:
        import librosa  # noqa: F401
    except ModuleNotFoundError:
        methods.remove("pv-tsm")
        print("（未安装 librosa，跳过 pv-tsm；该路径已由 docs/eval_results.md 的历史结果覆盖）\n")

    header = f"{'method':10s} {'n':>3s} {'理论比':>7s} {'实测比':>7s} {'误差%':>7s} {'时长':>8s} {'峰值':>6s} {'耗时ms':>7s}"
    print(header)
    print("-" * len(header))

    rows, fails = [], 0
    for method in methods:
        for n in (2, 3, -3):
            y, info = anon.anonymize(x, SR, method=method, semitones=n)

            f0_out = median_f0(y)
            theory = dsp.semitones_to_ratio(n)
            actual = f0_out / f0_in if f0_in > 0 else float("nan")
            err = abs(actual - theory) / theory * 100.0
            peak = float(np.max(np.abs(y)))
            same_len = len(y) == len(x)

            ok = same_len and err < 3.0 and peak <= 1.0
            fails += 0 if ok else 1
            rows.append((method, n, theory, actual, err, len(y), peak, info["elapsed_ms"], ok))

            print(f"{method:10s} {n:+3d} {theory:7.4f} {actual:7.4f} {err:6.2f}% "
                  f"{'等长' if same_len else f'{len(y)}≠{len(x)}':>8s} {peak:6.3f} "
                  f"{info['elapsed_ms']:7.1f}  {'OK' if ok else 'FAIL'}")

    print()
    worst = max(r[4] for r in rows)
    print(f"最大 F0 相对误差 = {worst:.2f}%   （判据 < 3%）")
    print(f"时长全部逐样本保持 = {all(r[5] == len(x) for r in rows)}")
    print(f"结果：{'全部通过' if fails == 0 else f'{fails} 项未通过'}")

    # ---- 顺手对比：PSOLA 与 SOLA 在「音高是否被保留」上的差别 ----
    print("\n附：同一条输入在 factor=1 附近的重构一致性（应≈原信号）")
    for method in methods:
        y, _ = anon.anonymize(x, SR, method=method, semitones=0)
        ref = np.dot(x, y) / (np.linalg.norm(x) * np.linalg.norm(y) + 1e-12)
        print(f"  {method:10s} 与原信号的相关系数 = {ref:.4f}")

    # ---- 周期性对比：仅作旁证（稳态元音上两者接近，见函数注释）----
    print("\n附：周期性强度（自相关峰中位数，越接近 1 谐波越完整）")
    print(f"  {'orig':10s} {periodicity(x):.4f}")
    for method in methods:
        y, _ = anon.anonymize(x, SR, method=method, semitones=3)
        print(f"  {method:10s} {periodicity(y):.4f}")

    return 0 if fails == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
