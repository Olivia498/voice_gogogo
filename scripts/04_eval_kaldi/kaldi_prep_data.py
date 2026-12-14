"""把 wav 目录 + index.csv 转成 Kaldi 的 data 目录。

    python scripts/kaldi_prep_data.py --wav-dir D:\\datasets\\librispeech-train100 ^
        --out-dir W:/kaldi_work/data/train --limit-utts 0

生成 wav.scp / utt2spk / spk2utt / text / segments(不需要)
用法（WSL 里）：--out-dir ~/xvec_libri/data/train
"""
from __future__ import annotations

import argparse
import csv
import pathlib
import sys


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--wav-dir", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--index", default=None, help="index.csv（有 text 列时写 text 文件）")
    ap.add_argument("--limit-utts", type=int, default=0)
    ap.add_argument("--max-per-spk", type=int, default=0)
    args = ap.parse_args()

    wavdir = pathlib.Path(args.wav_dir)
    outdir = pathlib.Path(args.out_dir)
    outdir.mkdir(parents=True, exist_ok=True)

    texts = {}
    if args.index and pathlib.Path(args.index).exists():
        with open(args.index, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                texts[r["utt_id"]] = r.get("text", "")

    utts = []
    for w in sorted(wavdir.glob("*.wav")):
        uid = w.stem
        spk = uid.split("-")[0]
        utts.append((uid, spk, w.resolve()))

    if args.max_per_spk:
        from collections import defaultdict
        cnt = defaultdict(int)
        kept = []
        for uid, spk, p in utts:
            if cnt[spk] < args.max_per_spk:
                kept.append((uid, spk, p)); cnt[spk] += 1
        utts = kept
    if args.limit_utts:
        utts = utts[: args.limit_utts]

    spk2utts = {}
    with open(outdir / "wav.scp", "w", encoding="utf-8") as f:
        for uid, spk, p in utts:
            f.write(f"{uid} {p}\n")
            spk2utts.setdefault(spk, []).append(uid)

    with open(outdir / "utt2spk", "w", encoding="utf-8") as f:
        for uid, spk, _ in utts:
            f.write(f"{uid} {spk}\n")

    with open(outdir / "spk2utt", "w", encoding="utf-8") as f:
        for spk in sorted(spk2utts):
            f.write(f"{spk} {' '.join(sorted(spk2utts[spk]))}\n")

    if texts:
        with open(outdir / "text", "w", encoding="utf-8") as f:
            for uid, _, _ in utts:
                f.write(f"{uid} {texts.get(uid, '').upper()}\n")

    print(f"写出 {len(utts)} 条 / {len(spk2utts)} 个说话人 -> {outdir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
