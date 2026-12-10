"""把 LibriSpeech parquet 分片展开成 wav + index.csv（支持目录下多个分片）。

    python scripts/prepare_libri_shards.py --src D:\\datasets\\librispeech-train100-raw ^
        --out D:\\datasets\\librispeech-train100 --workers 6
"""
from __future__ import annotations

import argparse
import csv
import io
import pathlib
import sys
import time

import numpy as np
import soundfile as sf

SR = 16000


def convert_one(args):
    parquet, outdir = args
    import pyarrow.parquet as pq

    outdir = pathlib.Path(outdir)
    pf = pq.ParquetFile(parquet)
    n = 0
    for group in range(pf.num_row_groups):
        t = pf.read_row_group(group).to_pydict()
        for utt_id, spk, text, audio in zip(t["id"], t["speaker_id"], t["text"], t["audio"]):
            wav = outdir / f"{utt_id}.wav"
            if wav.exists():
                n += 1
                continue
            data, sr = sf.read(io.BytesIO(audio["bytes"]), dtype="float32")
            sf.write(wav, data, sr, subtype="PCM_16")
            n += 1
    return n


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=6)
    args = ap.parse_args()

    from concurrent.futures import ProcessPoolExecutor

    src = pathlib.Path(args.src)
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    shards = sorted(src.rglob("*.parquet"))
    if not shards:
        print("没有 parquet 分片"); return 1
    print(f"{len(shards)} 个分片 -> {out}")

    t0 = time.time()
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for i, n in enumerate(pool.map(convert_one, [(s, str(out)) for s in shards]), 1):
            print(f"  分片 {i}/{len(shards)} 完成（{n} 条），累计 {time.time()-t0:.0f}s", flush=True)

    wavs = list(out.glob("*.wav"))
    print(f"共 {len(wavs)} 条 wav，用时 {(time.time()-t0)/60:.1f} 分钟")
    return 0


if __name__ == "__main__":
    sys.exit(main())
