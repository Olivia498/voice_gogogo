"""Environment self-check for the SPSC-2022 speaker-anonymization reproduction.

Run:  python scripts/check_env.py
It only uses this project's venv; no network, no data files required.
"""
from __future__ import annotations

import sys
import platform


def _warm_numba() -> None:
    """先跑一次 librosa STFT，触发 numba 的首次 JIT。

    numba 第一次编译时会用 ``inspect`` 回溯调用栈，而 speechbrain 用模块级
    ``__getattr__`` 做惰性导入；两者在 Python 3.12 上叠加会抛
    ``RecursionError: maximum recursion depth exceeded``。
    在 import speechbrain（下面 opt 段）之前热身一次即可避开。
    """
    try:
        import librosa
        import numpy as np

        librosa.stft(np.zeros(4096, dtype=np.float32), n_fft=1024, hop_length=80)
    except Exception:          # noqa: BLE001  热身失败不影响主流程
        pass


def show_versions() -> bool:
    ok = True
    _warm_numba()
    print("=" * 62)
    print("Python :", sys.version.split()[0], "|", platform.platform())
    print("=" * 62)
    mods = [
        ("numpy", "np"),
        ("scipy", None),
        ("librosa", None),
        ("soundfile", None),
        ("soxr", None),
        ("matplotlib", None),
        ("pandas", None),
        ("sklearn", None),
        ("gradio", None),
    ]
    for name, _ in mods:
        try:
            m = __import__(name)
            ver = getattr(m, "__version__", "?")
            extra = ""
            if name == "soundfile":
                extra = f" (libsndfile {m.__libsndfile_version__})"
            print(f"  [ok]   {name:<12} {ver}{extra}")
        except Exception as exc:  # noqa: BLE001
            ok = False
            print(f"  [FAIL] {name:<12} {type(exc).__name__}: {exc}")

    # optional: evaluation stack (installed later, see README)
    for name in ("torch", "speechbrain", "faster_whisper"):
        try:
            m = __import__(name)
            print(f"  [opt]  {name:<12} {getattr(m, '__version__', '?')}")
        except Exception:
            print(f"  [--]   {name:<12} not installed (evaluation step only)")
    return ok


def smoke_test() -> bool:
    """Paper's core operation: pitch shift = resample + PV time-stretch."""
    import numpy as np
    import librosa

    sr = 16000
    t = np.arange(int(1.0 * sr)) / sr
    x = 0.5 * np.sin(2 * np.pi * 220.0 * t)

    semitones = 2.0
    alpha = 2.0 ** (semitones / 12.0)          # pitch ratio, e.g. 1.1225

    # 1) resample to sr/alpha: pitch x alpha, duration / alpha
    y = librosa.resample(x, orig_sr=sr, target_sr=int(round(sr / alpha)))
    # 2) phase-vocoder time-stretch by alpha -> duration back to original
    D = librosa.stft(y, n_fft=1024, hop_length=80)
    D2 = librosa.phase_vocoder(D, rate=1.0 / alpha)
    y = librosa.istft(D2, hop_length=80, length=len(x))

    f0_x = float(np.median(librosa.yin(x, fmin=80, fmax=500, sr=sr)))
    f0_y = float(np.median(librosa.yin(y, fmin=80, fmax=500, sr=sr)))
    target = 220.0 * alpha

    print("-" * 62)
    print(f"  tone            : {f0_x:6.2f} Hz")
    print(f"  after +{semitones:.0f} st   : {f0_y:6.2f} Hz (expect {target:.2f})")
    print(f"  duration        : {len(x) / sr:.3f}s -> {len(y) / sr:.3f}s")
    good = abs(f0_y - target) < 0.03 * target and abs(len(y) - len(x)) < 0.02 * len(x)
    print("  verdict         :", "PV-TSM pitch shift works" if good else "MISMATCH")
    return good


if __name__ == "__main__":
    a = show_versions()
    b = smoke_test()
    print("=" * 62)
    sys.exit(0 if (a and b) else 1)
