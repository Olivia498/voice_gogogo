"""为 Kaldi 评测生成 data 目录与 trials（从 MATLAB/PSOLA 的 manifest 出发）。

    python scripts/kaldi_eval_prep.py --manifest D:\\datasets\\libri-psola\\manifest.csv ^
        --out W:/kaldi_egs/data --wsl-prefix /mnt/d

产出：
    <out>/eval_orig/{wav.scp,utt2spk,spk2utt}
    <out>/eval_anon/{wav.scp,utt2spk,spk2utt}
    <out>/trials.txt
划分与 Python 评测一致（seed 2022 / 每人 8 句测试）。
"""
from __future__ import annotations

import argparse
import csv
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src import data  # noqa: E402


def to_wsl(path: str, prefix: str) -> str:
    p = path.replace("\\", "/")
    if len(p) > 2 and p[1] == ":":
        return prefix + p[2:]
    return p


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--wsl-prefix", default="/mnt/d")
    ap.add_argument("--n-test", type=int, default=8)
    ap.add_argument("--seed", type=int, default=2022)
    args = ap.parse_args()

    rows = list(csv.DictReader(open(args.manifest, encoding="utf-8")))
    utts = [data.Utterance(r["utt_id"], r["speaker"], "", 0.0, pathlib.Path(r["in_path"]))
            for r in rows]
    anon = {r["utt_id"]: r["out_path"] for r in rows}

    enroll, tests, pairs = data.build_trials(utts, n_test_per_spk=args.n_test, seed=args.seed)
    needed = {u.utt_id: u for u in list(enroll.values()) + tests}

    out = pathlib.Path(args.out)
    for sub, pathfn in (("eval_orig", lambda u: u.path), ("eval_anon", lambda u: anon[u.utt_id])):
        d = out / sub
        d.mkdir(parents=True, exist_ok=True)
        with open(d / "wav.scp", "w", encoding="utf-8", newline="\n") as f:
            for uid in sorted(needed):
                f.write(f"{uid} {to_wsl(str(pathfn(needed[uid])), args.wsl_prefix)}\n")
        with open(d / "utt2spk", "w", encoding="utf-8", newline="\n") as f:
            for uid in sorted(needed):
                f.write(f"{uid} {needed[uid].speaker}\n")
        spk2u = {}
        for uid in sorted(needed):
            spk2u.setdefault(needed[uid].speaker, []).append(uid)
        with open(d / "spk2utt", "w", encoding="utf-8", newline="\n") as f:
            for spk in sorted(spk2u):
                f.write(f"{spk} {' '.join(spk2u[spk])}\n")

    with open(out / "trials.txt", "w", encoding="utf-8", newline="\n") as f:
        for en, te, lab in pairs:
            f.write(f"{en.utt_id} {te.utt_id} {'target' if lab else 'nontarget'}\n")

    print(f"utterances {len(needed)} / speakers {len(enroll)} / trials {len(pairs)}")
    print(f"输出 {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
