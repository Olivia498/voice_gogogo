"""DSP 单元自测：长度、音高保持、移调正确性。"""
import sys, pathlib
import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from src import dsp, anonymize as anon


def tone(freq=220.0, sec=1.0, sr=16000):
    t = np.arange(int(sec * sr)) / sr
    return (0.5 * np.sin(2 * np.pi * freq * t)).astype(np.float32)


def f0(x, sr=16000):
    import librosa
    v = librosa.yin(x, fmin=60, fmax=600, sr=sr)
    return float(np.median(v))


sr = 16000
x = tone()

print("== pv_stretch 保持音高 ==")
for factor in (2.0, 1.189, 0.841):
    y = dsp.pv_stretch(x, factor)
    print(f"  factor={factor:<6} len {len(x)/sr:.3f}->{len(y)/sr:.3f}s (expect {factor:.3f})  F0 {f0(x):.1f}->{f0(y):.1f}")

print("== sola_stretch 保持音高 ==")
for factor in (2.0, 1.189, 0.841):
    y = dsp.sola_stretch(x, factor)
    print(f"  factor={factor:<6} len {len(x)/sr:.3f}->{len(y)/sr:.3f}s (expect {factor:.3f})  F0 {f0(x):.1f}->{f0(y):.1f}")

print("== anonymize：移调正确性 ==")
for method in ("pv-tsm", "td-psola"):
    for n in (2, 3, -2):
        y, info = anon.anonymize(x, sr, method=method, semitones=n)
        exp = 220 * 2 ** (n / 12)
        print(f"  {method:<9} n={n:+d}  F0 {f0(x):.1f}->{f0(y):.1f} (expect {exp:.1f})  "
              f"len {len(y)/sr:.3f}s  {info['elapsed_ms']:.0f}ms")
