"""VPC 风格正式评测：EER / minDCF / C_minllr / WER / F0 相关性 / GVD。

    # 快速试跑（5 个说话人，不做 WER）
    python scripts/evaluate_vpc.py --limit-speakers 5 --wer-utts 0

    # 完整跑（40 说话人）
    python scripts/evaluate_vpc.py

    # 两种方法都跑
    python scripts/evaluate_vpc.py --methods both
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import time
import zlib

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src import anonymize as anon      # noqa: E402
from src import data, dsp, evaluate, metrics, visualize  # noqa: E402


def semitones_for(utt_id: str, span: str, seed: int) -> int:
    """按 utt_id 派生随机移调量——同一句永远得到同一个 n，便于复现。"""
    rng = np.random.default_rng([seed, zlib.crc32(utt_id.encode())])
    return anon.sample_semitones(rng, span)


def cos_scores(pairs, orig_e, anon_e, mode: str):
    scores, labels = [], []
    for enroll_u, test_u, label in pairs:
        if mode == "o-o":
            a, b = orig_e[enroll_u.utt_id], orig_e[test_u.utt_id]
        elif mode == "o-a":
            a, b = orig_e[enroll_u.utt_id], anon_e[test_u.utt_id]
        else:                                   # a-a
            a, b = anon_e[enroll_u.utt_id], anon_e[test_u.utt_id]
        scores.append(metrics.cosine(a, b))
        labels.append(label)
    return np.array(scores), np.array(labels, dtype=bool)


def summarize(scores, labels) -> dict:
    e, thr = metrics.eer(scores, labels)
    return {
        "eer_pct": round(e * 100, 2),
        "eer_threshold": round(thr, 4),
        "min_dcf": round(metrics.min_dcf(scores, labels), 4),
        "min_c_llr": round(metrics.min_c_llr(scores, labels), 4),
        "n_trials": int(len(labels)),
        "n_target": int(labels.sum()),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", default=str(data.DEFAULT_CORPUS))
    ap.add_argument("--methods", default="pv-tsm",
                    choices=["pv-tsm", "td-psola", "td-sola", "both", "all"])
    ap.add_argument("--n-test", type=int, default=8, help="每个说话人取几条做 test")
    ap.add_argument("--limit-speakers", type=int, default=0)
    ap.add_argument("--seed", type=int, default=2022)
    ap.add_argument("--span", default="23", choices=list(anon.SEMITONE_RANGES))
    ap.add_argument("--wer-utts", type=int, default=60, help="算 WER 的句数，0 表示跳过")
    ap.add_argument("--out", default=str(ROOT / "outputs" / "eval"))
    args = ap.parse_args()

    t_all = time.time()
    utts = data.load_index(args.corpus)
    enroll, tests, pairs = data.build_trials(utts, n_test_per_spk=args.n_test, seed=args.seed)

    if args.limit_speakers:
        keep = sorted(enroll)[: args.limit_speakers]
        enroll = {k: enroll[k] for k in keep}
        pairs = [p for p in pairs if p[0].speaker in enroll and p[1].speaker in enroll]
        tests = [t for t in tests if t.speaker in enroll]

    print(f"语料 {len(utts)} 句 / 说话人 {len(enroll)} / test 句 {len(tests)} / "
          f"trials {len(pairs)}（target {sum(p[2] for p in pairs)}）")

    needed = {u.utt_id: u for u in list(enroll.values()) + tests}

    # ---- 原始嵌入 -------------------------------------------------------
    t0 = time.time()
    orig_e: dict[str, np.ndarray] = {}
    for i, (uid, u) in enumerate(needed.items(), 1):
        x, sr = dsp.load_audio(u.path, 16000)
        orig_e[uid] = evaluate.embed(x, sr)
        if i % 40 == 0:
            print(f"  原始嵌入 {i}/{len(needed)}  ({time.time() - t0:.0f}s)", flush=True)
    print(f"原始嵌入完成 {len(orig_e)} 条，{time.time() - t0:.0f}s")

    outdir = pathlib.Path(args.out)
    outdir.mkdir(parents=True, exist_ok=True)
    if args.methods == "both":
        methods = ["pv-tsm", "td-psola"]
    elif args.methods == "all":
        methods = ["pv-tsm", "td-psola", "td-sola"]
    else:
        methods = [args.methods]

    results = {}
    for method in methods:
        t0 = time.time()
        anon_e: dict[str, np.ndarray] = {}
        f0_corrs: list[float] = []
        shifts: list[int] = []

        for i, (uid, u) in enumerate(needed.items(), 1):
            x, sr = dsp.load_audio(u.path, 16000)
            n = semitones_for(uid, args.span, args.seed)
            y, _ = anon.anonymize(x, sr, method=method, semitones=n)
            anon_e[uid] = evaluate.embed(y, sr)
            shifts.append(n)
            if uid in {t.utt_id for t in tests} and len(f0_corrs) < 40:
                f0_corrs.append(metrics.f0_correlation(visualize.f0_track(x, sr)[0],
                                                       visualize.f0_track(y, sr)[0]))
            if i % 40 == 0:
                print(f"  [{method}] 匿名+嵌入 {i}/{len(needed)}  ({time.time() - t0:.0f}s)", flush=True)

        scen = {}
        for mode in ("o-o", "o-a", "a-a"):
            s, y = cos_scores(pairs, orig_e, anon_e, mode)
            scen[mode] = summarize(s, y)

        # 说话人质心 → GVD
        def centroids(embs: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
            acc: dict[str, list[np.ndarray]] = {}
            for uid, u in needed.items():
                acc.setdefault(u.speaker, []).append(embs[uid])
            return {k: np.mean(v, axis=0) for k, v in acc.items()}

        vd_o = metrics.voice_distinctiveness(centroids(orig_e))
        vd_a = metrics.voice_distinctiveness(centroids(anon_e))

        rec = {
            "method": method,
            "span": args.span,
            "semitones": {"mean": round(float(np.mean(shifts)), 2),
                          "min": int(np.min(shifts)), "max": int(np.max(shifts))},
            "asv": scen,
            "f0_correlation": round(float(np.nanmean(f0_corrs)), 4),
            "voice_distinctiveness": {"orig": round(vd_o, 4), "anon": round(vd_a, 4),
                                      "gvd": round(metrics.gvd(vd_o, vd_a), 4)},
            "elapsed_s": round(time.time() - t0, 1),
        }

        # ---- WER -------------------------------------------------------
        # 注意：Whisper 模型缺失时不要让整个评测崩掉——EER/隐私侧的结果更贵，
        # 已经算出来了就必须落盘（实测：模型没下会 ValueError，把前面 5 分钟白跑）。
        if args.wer_utts > 0:
            t1 = time.time()
            subset = tests[: args.wer_utts]
            wer_o, wer_a = [], []
            try:
                for j, u in enumerate(subset, 1):
                    x, sr = dsp.load_audio(u.path, 16000)
                    y, _ = anon.anonymize(x, sr, method=method,
                                          semitones=semitones_for(u.utt_id, args.span, args.seed))
                    tmp_a = outdir / "_tmp_orig.wav"
                    tmp_b = outdir / "_tmp_anon.wav"
                    dsp.save_audio(tmp_a, x, sr)
                    dsp.save_audio(tmp_b, y, sr)
                    ref = u.text.upper()
                    wer_o.append(evaluate.wer(ref, evaluate.transcribe(tmp_a)))
                    wer_a.append(evaluate.wer(ref, evaluate.transcribe(tmp_b)))
                    if j % 10 == 0:
                        print(f"  [{method}] WER {j}/{len(subset)}  ({time.time() - t1:.0f}s)", flush=True)
                rec["wer"] = {"orig_pct": round(float(np.mean(wer_o)) * 100, 2),
                              "anon_pct": round(float(np.mean(wer_a)) * 100, 2),
                              "n_utts": len(subset)}
            except Exception as exc:                      # noqa: BLE001
                rec["wer_error"] = f"{type(exc).__name__}: {exc}"
                print(f"  [{method}] WER 跳过：{rec['wer_error']}", flush=True)
            finally:
                for p in (outdir / "_tmp_orig.wav", outdir / "_tmp_anon.wav"):
                    p.unlink(missing_ok=True)

        results[method] = rec
        # 每跑完一个方法就落盘，长任务中途挂掉不至于全丢
        (outdir / "results.json").write_text(
            json.dumps({"config": vars(args), "results": results}, ensure_ascii=False, indent=2),
            encoding="utf-8")
        print(f"\n== {method} ==")
        for mode in ("o-o", "o-a", "a-a"):
            v = scen[mode]
            print(f"  {mode}: EER {v['eer_pct']:5.2f}%  minDCF {v['min_dcf']:.4f}  "
                  f"minCllr {v['min_c_llr']:.4f}")
        print(f"  F0 相关 {rec['f0_correlation']:.3f}  "
              f"GVD {rec['voice_distinctiveness']['gvd']:+.3f}"
              + (f"  WER {rec['wer']['orig_pct']:.2f}% → {rec['wer']['anon_pct']:.2f}%"
                 if "wer" in rec else ""))

    (outdir / "results.json").write_text(
        json.dumps({"config": vars(args), "results": results}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    print(f"\n总耗时 {(time.time() - t_all) / 60:.1f} 分钟；结果 {outdir / 'results.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
