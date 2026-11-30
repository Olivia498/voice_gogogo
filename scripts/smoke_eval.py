"""End-to-end smoke test of the *evaluation* stack (ECAPA + Whisper).

We have no speech corpus yet, so this only proves that both models load and
run on this machine without crashing, and prints the CPU cost per second of
audio.  Real metrics come later once VCTK / LibriSpeech samples exist.

Run:  .venv\\Scripts\\python.exe scripts\\smoke_eval.py
"""
from __future__ import annotations

import sys
import time
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402

from src import win_compat  # noqa: E402

win_compat.apply()


def make_clip(path: pathlib.Path, seconds: float = 3.0, sr: int = 16000) -> None:
    rng = np.random.default_rng(0)
    t = np.arange(int(seconds * sr)) / sr
    # 语音无关的测试信号：几个谐波 + 噪声，只为跑通链路
    sig = 0.2 * np.sin(2 * np.pi * 160 * t) + 0.05 * rng.standard_normal(t.size)
    sig *= np.hanning(t.size) ** 0.2
    sf.write(path, sig.astype(np.float32), sr)


def main() -> int:
    clip = ROOT / "outputs" / "_smoke.wav"
    clip.parent.mkdir(parents=True, exist_ok=True)
    make_clip(clip)
    print(f"test clip: {clip}  ({sf.info(clip).duration:.2f}s)")

    # --- 1. ECAPA-TDNN speaker embedding -------------------------------------
    import torch
    from speechbrain.inference.speaker import EncoderClassifier

    t0 = time.time()
    enc = EncoderClassifier.from_hparams(
        source=str(ROOT / "models" / "ecapa"),
        savedir=str(ROOT / "models" / "ecapa"),
        run_opts={"device": "cpu"},
    )
    wav, sr = sf.read(clip, dtype="float32")
    wav = torch.from_numpy(wav).unsqueeze(0)
    if sr != 16000:
        import librosa

        wav = torch.from_numpy(librosa.resample(wav.squeeze().numpy(), orig_sr=sr, target_sr=16000)).unsqueeze(0)
    with torch.no_grad():
        emb = enc.encode_batch(wav)
    print(f"[ECAPA]   ok  embed={tuple(emb.shape)}  {time.time() - t0:.1f}s")

    # --- 2. faster-whisper ASR ----------------------------------------------
    from faster_whisper import WhisperModel

    t0 = time.time()
    model = WhisperModel(
        str(ROOT / "models" / "whisper-base.en"),
        device="cpu",
        compute_type="int8",
        local_files_only=True,
    )
    segments, info = model.transcribe(str(clip), language="en", beam_size=1)
    text = "".join(s.text for s in segments).strip()
    dur = info.duration
    print(f"[Whisper] ok  audio={dur:.2f}s  wall={time.time() - t0:.1f}s  (RTF={(time.time() - t0) / max(dur, 1e-9):.2f})")
    print(f"[Whisper] text: {text!r}   <- 占位信号，正常应为空或乱码")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
