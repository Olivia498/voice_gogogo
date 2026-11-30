"""把 LibriSpeech dev-clean 的 parquet 展开成 wav + 索引 CSV。

    python scripts/prepare_libri.py
    python scripts/prepare_libri.py --parquet D:\\datasets\\librispeech-dev\\all\\validation.clean\\0000.parquet

输出（默认 D:\\datasets\\librispeech-wav\\）：

    <utt_id>.wav      16 kHz 单声道
    index.csv         utt_id,speaker,text,duration

之后 ``src/data.py`` 只依赖这个目录，和 parquet 解耦。
"""
from __future__ import annotations

import argparse
import csv
import io
import pathlib
import sys

import numpy as np
import soundfile as sf

DEFAULT_PARQUET = r"D:\datasets\librispeech-dev\all\validation.clean\0000.parquet"
DEFAULT_OUT = r"D:\datasets\librispeech-wav"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--parquet", default=DEFAULT_PARQUET)
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--limit", type=int, default=0, help="只处理前 N 条（调试用）")
    args = ap.parse_args()

    import pyarrow.parquet as pq

    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    index_path = out / "index.csv"

    pf = pq.ParquetFile(args.parquet)
    rows = []
    n = 0
    for group in range(pf.num_row_groups):
        table = pf.read_row_group(group).to_pydict()
        for utt_id, spk, text, audio in zip(table["id"], table["speaker_id"],
                                            table["text"], table["audio"]):
            if args.limit and n >= args.limit:
                break
            wav_path = out / f"{utt_id}.wav"
            if not wav_path.exists():
                data, sr = sf.read(io.BytesIO(audio["bytes"]), dtype="float32")
                sf.write(wav_path, data, sr, subtype="PCM_16")
            rows.append((utt_id, str(spk), text, round(len(data) / sr, 3) if wav_path.exists() else 0))
            n += 1
        if args.limit and n >= args.limit:
            break

    with open(index_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["utt_id", "speaker", "text", "duration"])
        w.writerows(rows)

    spk = {r[1] for r in rows}
    total = sum(r[3] for r in rows)
    print(f"完成：{len(rows)} 条 / {len(spk)} 个说话人 / {total / 60:.1f} 分钟音频")
    print(f"  音频目录 {out}")
    print(f"  索引     {index_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
