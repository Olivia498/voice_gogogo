"""x-vector 后端：中心化 → 白化 → LDA → 余弦打分。

裸余弦在 x-vector 上几乎失效（所有向量方向趋同，正负样本余弦都接近 0.99），
必须做后端：

    原始余弦            EER 25.9%（正 0.992 / 负 0.975，空间塌缩）
    减均值 + 白化        EER 15.3%
    白化 + LDA          EER 11.9%  ← 本项目采用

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


def l2n(x: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(x, axis=-1, keepdims=True)
    n[n == 0] = 1.0
    return x / n


class Backend:
    """PLDA 的轻量替代：白化（WCCN 简化）+ LDA。"""

    def __init__(self, train_X: np.ndarray, train_y: np.ndarray, lda_dim: int = 150):
        self.mu = train_X.mean(axis=0)
        cov = np.cov((train_X - self.mu).T) + 1e-6 * np.eye(train_X.shape[1])
        self.W = np.linalg.cholesky(np.linalg.pinv(cov))
        Z = self._whiten(train_X)
        from sklearn.discriminant_analysis import LinearDiscriminantAnalysis

        n_comp = min(lda_dim, len(np.unique(train_y)) - 1, Z.shape[1])
        self.lda = LinearDiscriminantAnalysis(n_components=n_comp, solver="eigen",
                                              shrinkage="auto")
        self.lda.fit(Z, train_y)

    def _whiten(self, X: np.ndarray) -> np.ndarray:
        return l2n((X - self.mu) @ self.W)

    def transform(self, X: np.ndarray) -> np.ndarray:
        return l2n(self.lda.transform(self._whiten(X)))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--train-scp", required=True, help="训练集 x-vector（拟合后端）")
    ap.add_argument("--orig-scp", required=True)
    ap.add_argument("--anon-scp", required=True)
    ap.add_argument("--trials", required=True)
    ap.add_argument("--out", default="result_backend.json")
    ap.add_argument("--lda-dim", type=int, default=150)
    args = ap.parse_args()

    tr_k, TR = load_scp(args.train_scp)
    tr_y = np.array([k.split("-")[0] for k in tr_k])
    print(f"后端训练集：{TR.shape[0]} 条 / {len(np.unique(tr_y))} 人 / {TR.shape[1]} 维")

    be = Backend(TR, tr_y, args.lda_dim)
    o_k, O = load_scp(args.orig_scp)
    a_k, A = load_scp(args.anon_scp)
    o = dict(zip(o_k, be.transform(O)))
    a = dict(zip(a_k, be.transform(A)))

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
            se, st = (o, o) if mode == "o-o" else (o, a) if mode == "o-a" else (a, a)
            if en in se and te in st:
                s.append(metrics.cosine(se[en], st[te]))
                y.append(lab)
        s = np.array(s); y = np.array(y, dtype=bool)
        e, _ = metrics.eer(s, y)
        res[mode] = {
            "eer_pct": round(float(e) * 100, 2),
            "min_dcf": round(metrics.min_dcf(s, y), 4),
            "min_c_llr": round(metrics.min_c_llr(s, y), 4),
            "n_trials": int(len(y)),
        }
        print(f"  {mode}: EER {e*100:5.2f}%  minDCF {res[mode]['min_dcf']:.4f}  "
              f"minCllr {res[mode]['min_c_llr']:.4f}")

    pathlib.Path(args.out).write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"保存 {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
