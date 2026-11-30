"""对比图：复刻论文 Figure 2 的观察方式（波形 / 频谱 / 色度 / F0 轨迹）。"""
from __future__ import annotations

import pathlib

import matplotlib

matplotlib.use("Agg")               # 无界面环境也能出图
import matplotlib.pyplot as plt     # noqa: E402
import numpy as np                  # noqa: E402

SR = 16000


def f0_track(x: np.ndarray, sr: int = SR, hop: int = 80):
    """pYIN 基频轨迹（论文 Figure 2 第三行用的就是 pYIN）。"""
    import librosa

    f0, voiced, _ = librosa.pyin(np.asarray(x, dtype=np.float32),
                                 fmin=60, fmax=500, sr=sr,
                                 frame_length=2048, hop_length=hop)
    return f0, voiced


def median_f0(x: np.ndarray, sr: int = SR) -> float:
    f0, voiced = f0_track(x, sr)
    v = f0[voiced] if voiced is not None else f0[np.isfinite(f0)]
    v = v[np.isfinite(v)]
    return float(np.median(v)) if v.size else float("nan")


def plot_comparison(x: np.ndarray, y: np.ndarray, sr: int, path,
                    title: str = "", semitones: int | None = None) -> str:
    """四联图：波形叠加 / 原始谱 / 匿名后谱 / F0 轨迹对比。"""
    import librosa
    import librosa.display

    t = np.arange(len(x)) / sr
    ty = np.arange(len(y)) / sr

    fig = plt.figure(figsize=(11, 9), constrained_layout=True)
    gs = fig.add_gridspec(3, 2, height_ratios=[1.0, 1.3, 1.0])

    ax0 = fig.add_subplot(gs[0, :])
    ax0.plot(t, x, color="#4C72B0", lw=0.7, alpha=0.85, label="original")
    ax0.plot(ty, y, color="#C44E52", lw=0.7, alpha=0.75, label="anonymized")
    ax0.set_title(title or "waveform")
    ax0.set_xlabel("time (s)")
    ax0.set_ylabel("amplitude")
    ax0.legend(loc="upper right", fontsize=8, framealpha=0.9)
    ax0.set_xlim(0, max(t[-1] if t.size else 0, ty[-1] if ty.size else 0))

    def spec(ax, sig, name):
        S = librosa.amplitude_to_db(np.abs(librosa.stft(sig, n_fft=1024, hop_length=80)), ref=np.max)
        img = librosa.display.specshow(S, sr=sr, hop_length=80, x_axis="time",
                                       y_axis="log", ax=ax, cmap="magma")
        ax.set_title(name, fontsize=9)
        ax.set_ylim(60, 8000)
        return img

    ax1 = fig.add_subplot(gs[1, 0])
    spec(ax1, x, "spectrogram · original")
    ax1.set_xlabel("")
    ax2 = fig.add_subplot(gs[1, 1])
    spec(ax2, y, "spectrogram · anonymized")
    ax2.set_ylabel("")
    ax2.set_xlabel("")

    ax3 = fig.add_subplot(gs[2, :])
    f0x, vx = f0_track(x, sr)
    f0y, vy = f0_track(y, sr)
    tx = np.arange(len(f0x)) * 80 / sr
    tyy = np.arange(len(f0y)) * 80 / sr
    ax3.plot(tx, np.where(vx, f0x, np.nan), color="#4C72B0", lw=1.2, label="original")
    ax3.plot(tyy, np.where(vy, f0y, np.nan), color="#C44E52", lw=1.2, label="anonymized")
    ax3.set_xlabel("time (s)")
    ax3.set_ylabel("F0 (Hz)")
    ax3.set_ylim(60, 500)
    ax3.grid(alpha=0.25)

    mx, my = np.nanmedian(f0x), np.nanmedian(f0y)
    if np.isfinite(mx) and np.isfinite(my) and mx > 0:
        ratio = my / mx
        exp = 2 ** (semitones / 12) if semitones is not None else None
        note = f"median F0  {mx:.1f} → {my:.1f} Hz  (×{ratio:.3f}"
        if exp:
            note += f", expect ×{exp:.3f}"
        note += ")"
        if semitones is not None:
            note += f"   shift = {semitones:+d} semitones"
        ax3.set_title(note, fontsize=9)
    ax3.legend(loc="upper right", fontsize=8, framealpha=0.9)

    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return str(path)
