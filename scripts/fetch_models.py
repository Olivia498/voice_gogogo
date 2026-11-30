"""Download the model weights into ``models/`` (once per machine).

After this finishes the project runs fully offline.

    .venv\\Scripts\\python.exe scripts\\fetch_models.py            # both models
    .venv\\Scripts\\python.exe scripts\\fetch_models.py --only ecapa
    .venv\\Scripts\\python.exe scripts\\fetch_models.py --whisper-size small.en

Notes
-----
* HF is unreachable from mainland China -> HF_ENDPOINT defaults to the mirror.
* ``local_dir`` mode writes files flat into the target folder (no
  ``models--owner--repo/snapshots/<hash>`` nesting), which is what
  faster-whisper / speechbrain expect when given a plain directory.
* huggingface_hub creates symlinks inside the cache by default; on Windows
  without Developer Mode that raises WinError 1314, so symlinks are disabled.
"""
from __future__ import annotations

import argparse
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS", "1")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

ECAPA_REPO = "speechbrain/spkrec-ecapa-voxceleb"
WHISPER_REPO = "Systran/faster-whisper-{size}"

ECAPA_FILES = ("hyperparams.yaml", "embedding_model.ckpt", "classifier.ckpt",
               "mean_var_norm_emb.ckpt", "label_encoder.txt")
WHISPER_FILES = ("config.json", "model.bin", "tokenizer.json", "vocabulary.txt")


def fetch(repo: str, target: pathlib.Path, required: tuple[str, ...]) -> bool:
    from huggingface_hub import snapshot_download

    target.mkdir(parents=True, exist_ok=True)
    print(f"[fetch] {repo} -> {target}")
    snapshot_download(repo_id=repo, local_dir=str(target))

    missing = [f for f in required if not (target / f).is_file()]
    if missing:
        print(f"  [FAIL] missing after download: {missing}")
        return False
    size = sum(p.stat().st_size for p in target.rglob("*") if p.is_file()) / 1024**2
    print(f"  [ok] {size:.0f} MB")
    return True


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=["ecapa", "whisper"], default=None)
    ap.add_argument("--whisper-size", default="base.en",
                    help="tiny.en / base.en / small.en / medium.en ...")
    args = ap.parse_args()

    ok = True
    if args.only in (None, "ecapa"):
        ok &= fetch(ECAPA_REPO, ROOT / "models" / "ecapa", ECAPA_FILES)
    if args.only in (None, "whisper"):
        size = args.whisper_size
        ok &= fetch(WHISPER_REPO.format(size=size),
                    ROOT / "models" / f"whisper-{size}", WHISPER_FILES)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
