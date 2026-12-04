"""诊断：为什么 td-psola 的 F0 相关性（0.697）显著低于 pv-tsm(0.903)/td-sola(0.917)？

三种可能：
  A. 真实现象——基音同步拼接让 F0 轨迹抖动（拼接口相位不连续）；
  B. 度量问题——f0_correlation 对未对齐/清音段敏感；
  C. 实现问题——PSOLA 输出确实有半频/倍频跳变。

做法：对若干句分别算 orig / 三种方法的 F0 轨迹，报告
  * 相关系数、voiced 比例、倍频/半频跳变比例、中位 F0 比值
并对一条保存 F0 轨迹对比图。
"""
from __future__ import annotations

import pathlib
import sys

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src import anonymize as anon          # noqa: E402
from src import data, dsp, metrics, visualize  # noqa: E402

OUT = ROOT / "outputs" / "f0_diag"
OUT.mkdir(parents=True, exist_ok=True)


def octave_jumps(track: np.ndarray) -> float:
    """相邻有声帧之间出现 ~2x 或 ~0.5x 跳变的比例（反映跟踪/合成的不连续）。"""
    v = track[np.isfinite(track) & (track > 0)]
    if len(v) < 3:
        return float("nan")
    r = v[1:] / v[:-1]
    j = np.logical_or((r > 1.7) & (r < 2.3), (r > 0.43) & (r < 0.59))
    return float(j.mean())


def main() -> int:
    utts = data.load_index(r"D:\yyy\datasets\librispeech-wav")
    _, tests, _ = data.build_trials(utts, seed=2022)
    subset = tests[:6]

    print(f"{'utt':22s} {'method':9s} {'corr':>6s} {'voiced':>7s} {'oct_jump':>9s} {'F0 ratio':>9s}")
    summary: dict[str, list] = {m: [] for m in ("pv-tsm", "td-psola", "td-sola")}

    for u in subset:
        x, sr = dsp.load_audio(u.path, 16000)
        f0_o = visualize.f0_track(x, sr)[0]
        for m in ("pv-tsm", "td-psola", "td-sola"):
            y, _ = anon.anonymize(x, sr, method=m, semitones=2)
            f0_a = visualize.f0_track(y, sr)[0]
            c = metrics.f0_correlation(f0_o, f0_a)
            voiced = float(np.mean(np.isfinite(f0_a) & (f0_a > 0)))
            jmp = octave_jumps(f0_a)
            ratio = float(np.nanmedian(f0_a) / np.nanmedian(f0_o))
            summary[m].append((c, voiced, jmp, ratio))
            print(f"{u.utt_id:22s} {m:9s} {c:6.3f} {voiced:7.3f} {jmp:9.3f} {ratio:9.3f}")

    print("\n== 汇总（6 句均值）==")
    for m, rows in summary.items():
        arr = np.array(rows, dtype=float)
        print(f"  {m:9s} corr {np.nanmean(arr[:,0]):.3f}  voiced {np.nanmean(arr[:,1]):.3f}  "
              f"oct_jump {np.nanmean(arr[:,2]):.3f}  F0ratio {np.nanmean(arr[:,3]):.3f}")

    # 存一条对比图
    u = subset[0]
    x, sr = dsp.load_audio(u.path, 16000)
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(11, 4))
    fo = visualize.f0_track(x, sr)[0]
    ax.plot(fo, label="orig", lw=1.2, color="k")
    for m, c in (("pv-tsm", "#C44E52"), ("td-psola", "#4C72B0"), ("td-sola", "#55A868")):
        y, _ = anon.anonymize(x, sr, method=m, semitones=2)
        ax.plot(visualize.f0_track(y, sr)[0], label=m, lw=1.0, color=c, alpha=0.8)
    ax.set_title(f"F0 tracks · {u.utt_id} · +2 semitones")
    ax.set_xlabel("frame"); ax.set_ylabel("F0 (Hz)"); ax.legend(); ax.grid(alpha=.3)
    p = OUT / f"f0_{u.utt_id}.png"
    fig.tight_layout(); fig.savefig(p, dpi=130); plt.close(fig)
    print(f"\n图：{p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
