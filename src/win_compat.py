"""Windows workarounds shared by every entry point.

1) speechbrain / huggingface_hub link model files with symlinks.  On Windows
   without "Developer Mode" enabled, os.symlink raises WinError 1314.  We
   monkeypatch the link strategy to plain file copies.
2) HF is not reachable from mainland China by default; point it at a mirror.
"""
from __future__ import annotations

import os
import shutil
import pathlib


def apply() -> None:
    os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")

    import speechbrain.utils.fetching as fetching

    def _link_with_strategy(src, dst, strategy=None) -> None:
        dst = pathlib.Path(dst)
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.exists():
            return
        shutil.copy2(src, dst)

    fetching.link_with_strategy = _link_with_strategy
