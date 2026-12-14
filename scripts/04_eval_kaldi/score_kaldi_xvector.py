"""用 Kaldi x-vector 嵌入 + 我们的 trial 列表算 EER / minDCF。

    python scripts/score_kaldi_xvector.py ^
        --orig-scp exp/xvec_orig/xvector.scp ^
        --anon-scp exp/xvec_anon/xvector.scp ^
        --trials kaldi_trials/libri_pv/trials.txt ^
        --out results_kaldi.json
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src import metrics  # noqa: E402


def load_scp(path: str) -> dict[str, np.ndarray]:
    """支持 Kaldi 的两种文本格式：
    - ark,t 导出：``utt [ 0.1 0.2 ... ]``
    - 纯文本：``utt 0.1 0.2 ...``
    """
    out = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            parts = line.replace("[", " ").replace("]", " ").split()
            if len(parts) < 2:
                continue
            uid = parts[0]
            out[uid] = np.array([float(x) for x in parts[1:]], dtype=np.float64)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--orig-scp", required=True)
    ap.add_argument("--anon-scp", required=True)
    ap.add_argument("--trials", required=True)
    ap.add_argument("--out", default="results_kaldi.json")
    args = ap.parse_args()

    orig = load_scp(args.orig_scp)
    anon = load_scp(args.anon_scp)
    print(f"嵌入：orig {len(orig)} 条，anon {len(anon)} 条，维度 {len(next(iter(orig.values())))}")

    trials = []
    with open(args.trials, encoding="utf-8") as f:
        for line in f:
            p = line.split()
            if len(p) >= 3:
                trials.append((p[0], p[1], p[2] == "target"))
    print(f"trials：{len(trials)}（target {sum(t[2] for t in trials)}）")

    def score(mode: str):
        s, y = [], []
        for en, te, lab in trials:
            try:
                if mode == "o-o":
                    a, b = orig[en], orig[te]
                elif mode == "o-a":
                    a, b = orig[en], anon[te]
                else:
                    a, b = anon[en], anon[te]
            except KeyError:
                continue
            s.append(metrics.cosine(a, b))
            y.append(lab)
        return np.array(s), np.array(y, dtype=bool)

    res = {"asv": {}}
    for mode in ("o-o", "o-a", "a-a"):
        s, y = score(mode)
        e, _ = metrics.eer(s, y)
        res["asv"][mode] = {
            "eer_pct": round(float(e) * 100, 2),
            "min_dcf": round(metrics.min_dcf(s, y), 4),
            "min_c_llr": round(metrics.min_c_llr(s, y), 4),
            "n_trials": int(len(y)),
        }
        print(f"  {mode}: EER {e*100:5.2f}%  minDCF {res['asv'][mode]['min_dcf']:.4f}  "
              f"minCllr {res['asv'][mode]['min_c_llr']:.4f}")

    pathlib.Path(args.out).write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n保存 {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
