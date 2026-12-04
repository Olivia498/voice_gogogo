"""从仓库里的 manifest 导出 Kaldi 需要的 trial 列表（与 Python 评测使用同一划分）。

    python scripts/export_trials.py --manifest manifests/libri-matlab-pv.csv --out kaldi_trials/libri

输出：
    utt2spk           utt_id speaker
    trials.txt        enroll_utt  test_utt  target|nontarget
    wav_orig.scp      utt_id /绝对路径（用 --data-root 拼出来）
    wav_anon.scp      utt_id /绝对路径
    split.json        记录 seed / n_test / 统计，便于复现

划分规则与 scripts/evaluate_manifest.py 完全一致（同一 seed），
所以 Kaldi 得到的 EER 可以和 README 里的数字直接对比。
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src import data  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--data-root", default=r"D:\datasets",
                    help="数据包解包后的根目录（含 corpora/ 与 anonymized/）")
    ap.add_argument("--out", required=True)
    ap.add_argument("--n-test", type=int, default=8)
    ap.add_argument("--seed", type=int, default=2022)
    args = ap.parse_args()

    import csv

    rows = list(csv.DictReader(open(args.manifest, encoding="utf-8")))
    data_root = pathlib.Path(args.data_root)

    utts = []
    anon_path = {}
    for r in rows:
        utts.append(data.Utterance(r["utt_id"], r["speaker"], "", 0.0,
                                   data_root / r["orig_rel"]))
        anon_path[r["utt_id"]] = data_root / r["anon_rel"]

    enroll, tests, pairs = data.build_trials(utts, n_test_per_spk=args.n_test, seed=args.seed)

    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    # utt2spk
    used = {u.utt_id: u.speaker for u in list(enroll.values()) + tests}
    with open(out / "utt2spk", "w", encoding="utf-8") as f:
        for uid in sorted(used):
            f.write(f"{uid} {used[uid]}\n")

    # trials
    with open(out / "trials.txt", "w", encoding="utf-8") as f:
        for en, te, lab in pairs:
            f.write(f"{en.utt_id} {te.utt_id} {'target' if lab else 'nontarget'}\n")

    # wav.scp
    with open(out / "wav_orig.scp", "w", encoding="utf-8") as f:
        for uid in sorted(used):
            p = next(u.path for u in list(enroll.values()) + tests if u.utt_id == uid)
            f.write(f"{uid} {p.as_posix()}\n")
    with open(out / "wav_anon.scp", "w", encoding="utf-8") as f:
        for uid in sorted(used):
            f.write(f"{uid} {anon_path[uid].as_posix()}\n")

    stat = {
        "manifest": args.manifest,
        "seed": args.seed,
        "n_test_per_speaker": args.n_test,
        "speakers": len(enroll),
        "test_utts": len(tests),
        "trials": len(pairs),
        "target": sum(1 for _, _, l in pairs if l),
        "nontarget": sum(1 for _, _, l in pairs if not l),
    }
    (out / "split.json").write_text(json.dumps(stat, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps(stat, ensure_ascii=False, indent=2))
    print(f"\n输出目录 {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
