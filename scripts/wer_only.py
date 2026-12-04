"""只算 WER 的轻量脚本（不重复做嵌入）。

`evaluate_vpc.py` 把 EER 和 WER 绑在一起跑，重算一次嵌入要 5–20 分钟；
WER 只需要「原音转写 vs 匿名音转写」，所以单独跑：

    python scripts/wer_only.py --corpus D:\\yyy\\datasets\\librispeech-wav \
        --methods all --n-utts 40 --span 23

输出写到 <out>/wer.json，并在终端打印三种方法的 WER 对照。
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import time

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src import anonymize as anon          # noqa: E402
from src import data, dsp, evaluate        # noqa: E402


def semitones_for(utt_id: str, span: str, seed: int) -> int:
    """与 evaluate_vpc.py 完全一致的逐句半音抽样（保证两处结果可比）。

    必须用同一个派生式（seed + crc32(utt_id)），否则 WER 对应的移调量和
    EER 那轮不是同一批，两张表就对不上了。
    """
    import zlib

    rng = np.random.default_rng([seed, zlib.crc32(utt_id.encode())])
    return anon.sample_semitones(rng, span)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", default=str(data.DEFAULT_CORPUS))
    ap.add_argument("--methods", default="all",
                    choices=["pv-tsm", "td-psola", "td-sola", "both", "all"])
    ap.add_argument("--n-utts", type=int, default=40)
    ap.add_argument("--span", default="23", choices=list(anon.SEMITONE_RANGES))
    ap.add_argument("--seed", type=int, default=2022)
    ap.add_argument("--out", default=str(ROOT / "outputs" / "wer"))
    args = ap.parse_args()

    if args.methods == "all":
        methods = ["pv-tsm", "td-psola", "td-sola"]
    elif args.methods == "both":
        methods = ["pv-tsm", "td-psola"]
    else:
        methods = [args.methods]

    utts = data.load_index(args.corpus)
    _, tests, _ = data.build_trials(utts, seed=args.seed)
    subset = tests[: args.n_utts]
    print(f"语料 {len(utts)} 句；WER 子集 {len(subset)} 句")

    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    tmp_o = out / "_o.wav"
    tmp_a = out / "_a.wav"

    refs = []
    for u in subset:
        x, sr = dsp.load_audio(u.path, 16000)
        dsp.save_audio(tmp_o, x, sr)
        refs.append((u, evaluate.transcribe(tmp_o)))
    base_wer = float(np.mean([evaluate.wer(u.text.upper(), r) for u, r in refs]))
    print(f"原音基线 WER = {base_wer*100:.2f}%（ASR 自身的错误率，不是匿名造成）")

    res = {"n_utts": len(subset), "span": args.span, "seed": args.seed,
           "orig_wer_pct": round(base_wer * 100, 2), "methods": {}}

    for method in methods:
        t0 = time.time()
        wers = []
        for u, ref in refs:
            x, sr = dsp.load_audio(u.path, 16000)
            n = semitones_for(u.utt_id, args.span, args.seed)
            y, _ = anon.anonymize(x, sr, method=method, semitones=n)
            dsp.save_audio(tmp_a, y, sr)
            wers.append(evaluate.wer(ref, evaluate.transcribe(tmp_a)))
        m = float(np.mean(wers))
        res["methods"][method] = {"wer_pct": round(m * 100, 2),
                                  "delta_vs_orig_pp": round((m - base_wer) * 100, 2),
                                  "elapsed_s": round(time.time() - t0, 1)}
        print(f"  {method:9s} WER = {m*100:6.2f}%  (相对原音 {(m-base_wer)*100:+.2f} pp)")

    for p in (tmp_o, tmp_a):
        p.unlink(missing_ok=True)
    (out / "wer.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"saved {out / 'wer.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
