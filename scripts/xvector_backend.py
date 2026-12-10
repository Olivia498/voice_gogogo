"""x-vector 后端：WCCN/LDA 投影 + 余弦打分，把 EER 压下来。

裸余弦在高维 x-vector 上效果差（尤其训练集小时）。标准做法是在训练集上做
类内协方差归一化（WCCN）或 LDA，再做余弦。

    python scripts/xvector_backend.py --train-scp xvec_train.txt ^
        --orig-scp xvec_orig.txt --anon-scp xvec_anon.txt ^
        --trials trials.txt --out result.json
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src import metrics  # noqa: E402


def load_scp(path: str) -> tuple[list[str], np.ndarray]:
    keys, vecs = [], []
    with open(path, encoding="utf-8") as f:
        for line in f:
            parts = line.replace("[", " ").replace("]", " ").split()
            if len(parts) < 2:
                continue
            keys.append(parts[0])
            vecs.append(np.array([float(x) for x in parts[1:]], dtype=np.float64))
    return keys, np.vstack(vecs)


def lda_transform(X: np.ndarray, y: np.ndarray, n_components: int = 150) -> np.ndarray:
    from sklearn.discriminant_analysis import LinearDiscriminantAnalysis

    n_comp = min(n_components, len(np.unique(y)) - 1, X.shape[1])
    lda = LinearDiscriminantAnalysis(n_components=n_comp, solver="eigen", shrinkage="auto")
    lda.fit(X, y)
    return lda


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--train-scp", required=True, help="训练集 x-vector（跑后端统计用）")
    ap.add_argument("--orig-scp", required=True)
    ap.add_argument("--anon-scp", required=True)
    ap.add_argument("--trials", required=True)
    ap.add_argument("--out", default="result_backend.json")
    ap.add_argument("--lda-dim", type=int, default=150)
    args = ap.parse_args()

    tr_keys, tr_X = load_scp(args.train_scp)
    tr_y = np.array([k.split("-")[0] for k in tr_keys])
    print(f"后端训练集：{tr_X.shape[0]} 条 / {len(np.unique(tr_y))} 人 / {tr_X.shape[1]} 维")

    mu = tr_X.mean(axis=0)
    lda = lda_transform(tr_X, tr_y, args.lda_dim)
    print(f"LDA 输出维度：{lda.scalings_.shape[1]}")

    o_keys, o_X = load_scp(args.orig_scp)
    a_keys, a_X = load_scp(args.anon_scp)
    o = {k: v for k, v in zip(o_keys, lda.transform(o_X))}
    a = {k: v for k, v in zip(a_keys, lda.transform(a_X))}

    trials = []
    with open(args.trials, encoding="utf-8") as f:
        for line in f:
            p = line.split()
            if len(p) >= 3:
                trials.append((p[0], p[1], p[2] == "target"))

    res = {}
    for mode in ("o-o", "o-a", "a-a"):
        s, y = [], []
        for en, te, lab in trials:
            src_en, src_te = (o, o) if mode == "o-o" else (o, a) if mode == "o-a" else (a, a)
            if en in src_en and te in src_te:
                s.append(metrics.cosine(src_en[en], src_te[te]))
                y.append(lab)
        s = np.array(s); y = np.array(y, dtype=bool)
        e, _ = metrics.eer(s, y)
        res[mode] = {
            "eer_pct": round(float(e) * 100, 2),
            "min_dcf": round(metrics.min_dcf(s, y), 4),
            "min_c_llr": round(metrics.min_c_llr(s, y), 4),
            "n_trials": int(len(y)),
        }
        print(f"  {mode}: EER {e*100:5.2f}%  minDCF {res[mode]['min_dcf']:.4f}")

    pathlib.Path(args.out).write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"保存 {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
