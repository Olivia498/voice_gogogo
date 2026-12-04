"""评测工具：身份（ECAPA 相似度）与内容（Whisper 转写）的快速验证。

对应论文 2.2 节的 ASV_eval / ASR_eval，用轻量模型替代 Kaldi：
* 身份：``speechbrain/spkrec-ecapa-voxceleb`` 的 192 维嵌入，余弦相似度越低越"不像同一个人"
* 内容：``faster-whisper`` 转写，和原始语音的转写对比，看内容有没有被破坏
"""
from __future__ import annotations

import pathlib

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[1]
SR = 16000

_ecapa = None
_whisper = None


# ---------------------------------------------------------------- 身份

def _warmup_numba() -> None:
    """先把 librosa 的 STFT 跑一遍，触发 numba 的首次 JIT。

    原因：numba 第一次编译时会用 inspect 回溯调用栈，而 speechbrain 的
    LazyModule 用模块级 __getattr__ 延迟导入，两者叠加会在 Python 3.12 上
    触发 `RecursionError: maximum recursion depth exceeded`。
    在 import speechbrain 之前热身一次，就把这个交互彻底避开了。
    """
    try:
        import librosa
        import numpy as np

        librosa.stft(np.zeros(4096, dtype=np.float32), n_fft=1024, hop_length=80)
    except Exception:          # noqa: BLE001  热身失败不影响主流程
        pass


def _load_ecapa():
    global _ecapa
    if _ecapa is None:
        _warmup_numba()        # 必须在 import speechbrain 之前
        import torch
        from speechbrain.inference.speaker import EncoderClassifier

        from . import win_compat

        win_compat.apply()
        _ecapa = EncoderClassifier.from_hparams(
            source=str(ROOT / "models" / "ecapa"),
            savedir=str(ROOT / "models" / "ecapa"),
            run_opts={"device": "cpu"},
        )
    return _ecapa


def embed(x: np.ndarray, sr: int = SR) -> np.ndarray:
    """一段波形 → 192 维说话人嵌入。"""
    import torch

    enc = _load_ecapa()
    if sr != SR:                       # ECAPA 固定 16 kHz 输入
        import librosa

        x = librosa.resample(np.asarray(x, dtype=np.float32), orig_sr=sr, target_sr=SR)
    wav = torch.from_numpy(np.asarray(x, dtype=np.float32)).unsqueeze(0)
    with torch.no_grad():
        e = enc.encode_batch(wav)
    return e.squeeze().detach().cpu().numpy()


def cosine(a: np.ndarray, b: np.ndarray) -> float:
    """余弦相似度：1 = 完全同一个人，越低说明身份越被抹掉。"""
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    return float(np.dot(a, b) / denom) if denom > 0 else 0.0


# ---------------------------------------------------------------- 内容

def _load_whisper(model_dir: str = "whisper-base.en"):
    global _whisper
    if _whisper is None:
        import os

        from faster_whisper import WhisperModel

        os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
        _whisper = WhisperModel(str(ROOT / "models" / model_dir), device="cpu",
                                compute_type="int8", local_files_only=True)
    return _whisper


def transcribe(path) -> str:
    """语音 → 文本（英文，贪心解码，够用来做粗粒度 WER）。"""
    model = _load_whisper()
    segments, _ = model.transcribe(str(path), language="en", beam_size=1)
    return "".join(s.text for s in segments).strip()


def wer(ref: str, hyp: str) -> float:
    """词错误率（不做文本归一化的简化版）。"""
    r = ref.lower().replace(".", "").replace(",", "").split()
    h = hyp.lower().replace(".", "").replace(",", "").split()
    if not r:
        return 0.0 if not h else 1.0

    # 编辑距离
    prev = list(range(len(h) + 1))
    for i, rw in enumerate(r, start=1):
        cur = [i] + [0] * len(h)
        for j, hw in enumerate(h, start=1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (rw != hw))
        prev = cur
    return prev[-1] / len(r)
