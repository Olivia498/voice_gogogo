"""把我们的 Python 移调结果与官方 TSM Toolbox（MATLAB）参考输出对比。

    python scripts/compare_with_ref.py --ref C:\\wsl\\ref --wav models/ecapa/example1.wav

输出：长度、F0 中位数、最佳滞后相关系数。
"""
from __future__ import annotations

import argparse
import pathlib
import sys

import numpy as np
import soundfile as sf

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src import anonymize as anon, dsp, visualize  # noqa: E402


def best_corr(a: np.ndarray, b: np.ndarray, max_lag: int = 4000) -> tuple[float, int]:
    """在 ±max_lag 内找最佳滞后后的归一化相关系数。"""
    n = min(len(a), len(b))
    a, b = a[:n].astype(np.float64), b[:n].astype(np.float64)
    seg = min(n, 40000)
    a_seg, b_seg = a[:seg], b[:seg]
    corr = np.correlate(b_seg, a_seg, mode="full")
    lag = int(np.argmax(corr)) - (seg - 1)
    lag = max(-max_lag, min(max_lag, lag))
    if lag > 0:
        x, y = b[lag:], a[:n - lag]
    elif lag < 0:
        x, y = b[:n + lag], a[-lag:]
    else:
        x, y = b, a
    m = min(len(x), len(y))
    if m < 100:
        return 0.0, lag
    return float(np.corrcoef(x[:m], y[:m])[0, 1]), lag


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", default=r"C:\wsl\ref")
    ap.add_argument("--wav", default=str(ROOT / "models" / "ecapa" / "example1.wav"))
    args = ap.parse_args()

    refdir = pathlib.Path(args.ref)
    x, sr = dsp.load_audio(args.wav, 16000)
    f0_orig = visualize.median_f0(x, sr)
    print(f"输入 {pathlib.Path(args.wav).name}  sr={sr}  len={len(x)}  F0={f0_orig:.1f} Hz\n")

    cases = [
        ("PV +300（无锁定）", "ex1_pv_+300.wav", "pv-tsm", 3),
        ("PV +300（相位锁定）", "ex1_pv_+300_lock.wav", "pv-tsm", 3),
        ("WSOLA +300", "ex1_wsola_+300.wav", "td-psola", 3),
    ]

    print(f"{'参考':<22}{'长度':>18}{'F0(Hz)':>10}{'与我们的相关':>12}{'滞后':>8}")
    print("-" * 72)
    for label, fname, method, semis in cases:
        f = refdir / fname
        if not f.exists():
            print(f"{label:<22} 缺少 {fname}")
            continue
        ref, sr_r = sf.read(str(f), dtype="float32")
        if ref.ndim > 1:
            ref = ref.mean(axis=1)

        ours, _ = anon.anonymize(x, sr, method=method, semitones=semis, match_rms=False)
        n = min(len(ref), len(ours))
        c, lag = best_corr(ref, ours)
        f0_ref = visualize.median_f0(ref, sr_r)
        f0_ours = visualize.median_f0(ours[:n], sr)

        print(f"{label:<22}{len(ref):>8} / {len(ours):<8}{f0_ref:>10.1f}"
              f"{c:>12.4f}{lag:>8}")
        print(f"{'':22}{'':8} 我们的 F0 {f0_ours:.1f} Hz  （差 {f0_ours - f0_ref:+.1f}）")

    # 官方内部：有/无相位锁定差多少
    a = refdir / "ex1_pv_+300.wav"
    b = refdir / "ex1_pv_+300_lock.wav"
    if a.exists() and b.exists():
        ya, _ = sf.read(str(a), dtype="float32")
        yb, _ = sf.read(str(b), dtype="float32")
        c, _ = best_corr(ya, yb)
        print(f"\n官方内部对照：无锁定 vs 有锁定，相关系数 {c:.4f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
