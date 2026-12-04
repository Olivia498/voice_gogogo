"""把 openslr 版 LibriSpeech 目录转成 `src/data.py` 需要的 wav + index.csv。

仓库原有的 `prepare_libri.py` 读的是 HuggingFace 导出的 parquet；
本脚本读 openslr 的原始目录结构：

    LibriSpeech/dev-clean/<spk>/<chap>/<utt>.flac
    LibriSpeech/dev-clean/<spk>/<chap>/<spk>-<chap>.trans.txt

    python scripts/prepare_libri_dir.py --src D:\\yyy\\datasets\\LibriSpeech\\dev-clean ^
                                       --out D:\\yyy\\datasets\\librispeech-wav
"""
from __future__ import annotations

import argparse
import csv
import pathlib
import sys

import numpy as np
import soundfile as sf

SR = 16000


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True, help="dev-clean 目录")
    ap.add_argument("--out", default=r"D:\yyy\datasets\librispeech-wav")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    src = pathlib.Path(args.src)
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    rows = []
    n = 0
    for trans in sorted(src.rglob("*.trans.txt")):
        chapter = trans.parent
        speaker = chapter.parent.name
        texts = {}
        for line in trans.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            utt, text = line.split(maxsplit=1)
            texts[utt] = text.strip()

        for flac in sorted(chapter.glob("*.flac")):
            utt = flac.stem
            if args.limit and n >= args.limit:
                break
            wav_path = out / f"{utt}.wav"
            data, sr = sf.read(str(flac), dtype="float32", always_2d=False)
            if data.ndim > 1:
                data = data.mean(axis=1)
            if sr != SR:
                import librosa

                data = librosa.resample(data, orig_sr=sr, target_sr=SR)
            if not wav_path.exists():
                sf.write(str(wav_path), data.astype(np.float32), SR, subtype="PCM_16")
            rows.append((utt, speaker, texts.get(utt, ""), round(len(data) / SR, 3)))
            n += 1
            if n % 200 == 0:
                print(f"  {n} ...", flush=True)
        if args.limit and n >= args.limit:
            break

    index_path = out / "index.csv"
    with open(index_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["utt_id", "speaker", "text", "duration"])
        w.writerows(rows)

    spk = {r[1] for r in rows}
    total = sum(r[3] for r in rows)
    print(f"完成：{len(rows)} 条 / {len(spk)} 个说话人 / {total/60:.1f} 分钟")
    print(f"  音频 {out}")
    print(f"  索引 {index_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
