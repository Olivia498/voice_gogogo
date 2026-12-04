"""对「官方实现（MATLAB TSM Toolbox）」生成的匿名语音做 VPC 风格评测。

    python scripts/evaluate_manifest.py --manifest D:\\datasets\\vctk-matlab-pv\\manifest.csv
    python scripts/evaluate_manifest.py --manifest ... --index D:\\datasets\\librispeech-wav\\index.csv --wer-utts 40

manifest 列：utt_id,speaker,semitones,method,in_path,out_path
"""
from __future__ import annotations

import argparse
import csv
import json
import pathlib
import sys

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src import data, dsp, evaluate, metrics, visualize  # noqa: E402


def load_manifest(path: str) -> list[dict]:
    rows = []
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            rows.append(r)
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--index", default=None, help="可选：语料 index.csv，用来取 transcript 算 WER")
    ap.add_argument("--n-test", type=int, default=8)
    ap.add_argument("--seed", type=int, default=2022)
    ap.add_argument("--wer-utts", type=int, default=0)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    rows = load_manifest(args.manifest)
    print(f"manifest {len(rows)} 条")

    texts: dict[str, str] = {}
    if args.index and pathlib.Path(args.index).exists():
        with open(args.index, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                texts[r["utt_id"]] = r.get("text", "")

    # 构造 Utterance（path 指向原始音频），同时记录匿名后的路径
    utts: list[data.Utterance] = []
    anon_path: dict[str, pathlib.Path] = {}
    semi_of: dict[str, int] = {}
    for r in rows:
        utts.append(data.Utterance(r["utt_id"], r["speaker"],
                                   texts.get(r["utt_id"], ""), 0.0,
                                   pathlib.Path(r["in_path"])))
        anon_path[r["utt_id"]] = pathlib.Path(r["out_path"])
        semi_of[r["utt_id"]] = int(r["semitones"])

    enroll, tests, pairs = data.build_trials(utts, n_test_per_spk=args.n_test, seed=args.seed)
    print(f"说话人 {len(enroll)} / test 句 {len(tests)} / trials {len(pairs)}")

    needed = {u.utt_id: u for u in list(enroll.values()) + tests}

    # 原始与匿名的嵌入
    orig_e: dict[str, np.ndarray] = {}
    anon_e: dict[str, np.ndarray] = {}
    f0_corrs: list[float] = []
    for i, (uid, u) in enumerate(needed.items(), 1):
        x, sr = dsp.load_audio(u.path, 16000)
        y, sr2 = dsp.load_audio(anon_path[uid], 16000)
        orig_e[uid] = evaluate.embed(x, sr)
        anon_e[uid] = evaluate.embed(y, sr2)
        if i <= 40:
            f0_corrs.append(metrics.f0_correlation(visualize.f0_track(x, sr)[0],
                                                   visualize.f0_track(y, sr2)[0]))
        if i % 40 == 0:
            print(f"  嵌入 {i}/{len(needed)}", flush=True)

    def scores(mode: str):
        s, y = [], []
        for en, te, lab in pairs:
            if mode == "o-o":
                a, b = orig_e[en.utt_id], orig_e[te.utt_id]
            elif mode == "o-a":
                a, b = orig_e[en.utt_id], anon_e[te.utt_id]
            else:
                a, b = anon_e[en.utt_id], anon_e[te.utt_id]
            s.append(metrics.cosine(a, b))
            y.append(bool(lab))
        return np.array(s), np.array(y)

    res: dict = {"manifest": str(args.manifest), "method": rows[0].get("method", "?"),
                 "semitones": {"min": min(semi_of.values()), "max": max(semi_of.values()),
                               "mean": round(float(np.mean(list(semi_of.values()))), 2)},
                 "asv": {}, "f0_correlation": round(float(np.nanmean(f0_corrs)), 4)}

    for mode in ("o-o", "o-a", "a-a"):
        s, y = scores(mode)
        e, _ = metrics.eer(s, y)
        res["asv"][mode] = {"eer_pct": round(e * 100, 2),
                            "min_dcf": round(metrics.min_dcf(s, y), 4),
                            "min_c_llr": round(metrics.min_c_llr(s, y), 4),
                            "n_trials": int(len(y))}

    def centroids(embs):
        acc = {}
        for uid, u in needed.items():
            acc.setdefault(u.speaker, []).append(embs[uid])
        return {k: np.mean(v, axis=0) for k, v in acc.items()}

    vd_o = metrics.voice_distinctiveness(centroids(orig_e))
    vd_a = metrics.voice_distinctiveness(centroids(anon_e))
    res["voice_distinctiveness"] = {"orig": round(vd_o, 4), "anon": round(vd_a, 4),
                                    "gvd": round(metrics.gvd(vd_o, vd_a), 4)}

    # 可选 WER
    if args.wer_utts > 0 and texts:
        subset = [t for t in tests if texts.get(t.utt_id)][: args.wer_utts]
        w_o, w_a = [], []
        for j, u in enumerate(subset, 1):
            ref = texts[u.utt_id].upper()
            x, sr = dsp.load_audio(u.path, 16000)
            y, sr2 = dsp.load_audio(anon_path[u.utt_id], 16000)
            tmp_o = ROOT / "outputs" / "_w_orig.wav"
            tmp_a = ROOT / "outputs" / "_w_anon.wav"
            dsp.save_audio(tmp_o, x, sr)
            dsp.save_audio(tmp_a, y, sr2)
            w_o.append(evaluate.wer(ref, evaluate.transcribe(tmp_o)))
            w_a.append(evaluate.wer(ref, evaluate.transcribe(tmp_a)))
            if j % 10 == 0:
                print(f"  WER {j}/{len(subset)}", flush=True)
        for p in (tmp_o, tmp_a):
            p.unlink(missing_ok=True)
        res["wer"] = {"orig_pct": round(float(np.mean(w_o)) * 100, 2),
                      "anon_pct": round(float(np.mean(w_a)) * 100, 2),
                      "n_utts": len(subset)}

    out = pathlib.Path(args.out) if args.out else pathlib.Path(args.manifest).parent / "eval.json"
    out.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\n方法 {res['method']} | 移调 U{{{res['semitones']['min']},{res['semitones']['max']}}}"
          f"（均值 {res['semitones']['mean']}）")
    for mode in ("o-o", "o-a", "a-a"):
        v = res["asv"][mode]
        print(f"  {mode}: EER {v['eer_pct']:5.2f}%  minDCF {v['min_dcf']:.4f}  "
              f"minCllr {v['min_c_llr']:.4f}")
    print(f"  F0 相关 {res['f0_correlation']:.3f}  GVD {res['voice_distinctiveness']['gvd']:+.3f}")
    if "wer" in res:
        print(f"  WER {res['wer']['orig_pct']:.2f}% -> {res['wer']['anon_pct']:.2f}%")
    print(f"\n保存 {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
