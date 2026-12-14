"""用指定方法批量匿名化一个语料目录，产出与 MATLAB 版同格式的 manifest。

    # 按已有 manifest 的移调序列重跑（保证与 PV / WSOLA 的可比性）
    python scripts/anonymize_corpus.py --from-manifest D:\\datasets\\libri-matlab-pv\\manifest.csv ^
        --method td-psola --out D:\\datasets\\libri-psola --workers 8

输出：<out>/*.wav + <out>/manifest.csv（utt_id,speaker,semitones,method,in_path,out_path）
"""
from __future__ import annotations

import argparse
import csv
import pathlib
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def _worker(args: tuple) -> tuple[str, bool, str]:
    utt_id, in_path, out_path, semitones, method = args
    try:
        from src import anonymize as anon, dsp

        x, sr = dsp.load_audio(in_path, 16000)
        y, _ = anon.anonymize(x, sr, method=method, semitones=semitones, match_rms=True)
        dsp.save_audio(out_path, y, sr)
        return utt_id, True, ""
    except Exception as exc:  # noqa: BLE001
        return utt_id, False, f"{type(exc).__name__}: {exc}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from-manifest", required=True, help="沿用这个 manifest 的移调半音数与输入路径")
    ap.add_argument("--method", default="td-psola", choices=["td-psola", "sola", "pv-tsm"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    rows = list(csv.DictReader(open(args.from_manifest, encoding="utf-8")))
    if args.limit:
        rows = rows[: args.limit]

    outdir = pathlib.Path(args.out)
    outdir.mkdir(parents=True, exist_ok=True)

    jobs = []
    for r in rows:
        utt = r["utt_id"]
        jobs.append((utt, r["in_path"], str(outdir / f"{utt}.wav"),
                     int(r["semitones"]), args.method))

    print(f"共 {len(jobs)} 句，method={args.method}，workers={args.workers}")
    t0 = time.time()
    ok, fail = 0, []
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        futs = [pool.submit(_worker, j) for j in jobs]
        for i, fut in enumerate(as_completed(futs), 1):
            uid, good, err = fut.result()
            if good:
                ok += 1
            else:
                fail.append((uid, err))
            if i % 100 == 0 or i == len(futs):
                el = time.time() - t0
                print(f"  {i}/{len(futs)}  ok={ok}  {el:.0f}s  "
                      f"({el / i:.2f}s/句, 预计剩余 {(len(futs) - i) * el / i / 60:.1f} 分钟)", flush=True)

    # manifest
    with open(outdir / "manifest.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["utt_id", "speaker", "semitones", "method", "in_path", "out_path"])
        done = {p.stem for p in outdir.glob("*.wav")}
        for r in rows:
            if r["utt_id"] in done:
                w.writerow([r["utt_id"], r["speaker"], r["semitones"], args.method,
                            r["in_path"], str(outdir / f"{r['utt_id']}.wav")])

    print(f"\n完成 {ok}/{len(jobs)}，用时 {(time.time() - t0) / 60:.1f} 分钟")
    if fail:
        print(f"失败 {len(fail)} 条，例如：{fail[:3]}")
    print(f"manifest: {outdir / 'manifest.csv'}")
    return 0 if not fail else 1


if __name__ == "__main__":
    raise SystemExit(main())
