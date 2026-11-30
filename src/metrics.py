"""评测指标：EER / minDCF / C_minllr / F0 相关性 / GVD。

口径对齐 VPC（[11][21]），用 ECAPA 余弦分代替 Kaldi x-vector 的判决分。
"""
from __future__ import annotations

import numpy as np


# ---------------------------------------------------------------- ASV 指标

def _prep(scores, labels) -> tuple[np.ndarray, np.ndarray]:
    s = np.asarray(scores, dtype=np.float64)
    y = np.asarray(labels, dtype=bool)
    return s, y


def cosine(a: np.ndarray, b: np.ndarray) -> float:
    """余弦相似度：两个说话人嵌入的打分（越大越像同一人）。"""
    a = np.asarray(a, dtype=np.float64).ravel()
    b = np.asarray(b, dtype=np.float64).ravel()
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    return float(np.dot(a, b) / denom) if denom > 0 else 0.0


def eer(scores, labels) -> tuple[float, float]:
    """等错误率（Equal Error Rate）及其阈值。分数越高越像目标说话人。"""
    s, y = _prep(scores, labels)
    if y.all() or (~y).all():
        return float("nan"), float("nan")

    thr = np.unique(np.concatenate([s, [s.max() + 1e-6]]))
    n_tar, n_non = int(y.sum()), int((~y).sum())
    best = (float("inf"), float("nan"))
    for t in thr:
        p_miss = float((s[y] < t).mean())
        p_fa = float((s[~y] >= t).mean())
        gap = abs(p_miss - p_fa)
        if gap < best[0]:
            best = (gap, t)
    t = best[1]
    p_miss = float((s[y] < t).mean())
    p_fa = float((s[~y] >= t).mean())
    return (p_miss + p_fa) / 2.0, float(t)


def min_dcf(scores, labels, p_target: float = 0.05) -> float:
    """最小归一化检测代价（C_miss = C_fa = 1，VPC 默认 p_target = 0.05）。"""
    s, y = _prep(scores, labels)
    if y.all() or (~y).all():
        return float("nan")
    thr = np.unique(np.concatenate([s, [s.max() + 1e-6]]))
    best = float("inf")
    for t in thr:
        p_miss = float((s[y] < t).mean())
        p_fa = float((s[~y] >= t).mean())
        cost = p_target * p_miss + (1.0 - p_target) * p_fa
        best = min(best, cost)
    return best / min(p_target, 1.0 - p_target)


def _pav(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Pool-Adjacent-Violators：把分数转成单调校准后的后验，用于 minCllr。"""
    order = np.argsort(x)
    xs, ys = x[order], y[order].astype(np.float64)

    stack: list[list[float]] = []
    for i in range(len(ys)):
        stack.append([1.0, ys[i], 1.0])
        while len(stack) > 1 and stack[-2][1] > stack[-1][1]:
            n2, m2, w2 = stack.pop()
            n1, m1, w1 = stack.pop()
            n = n1 + n2
            stack.append([n, (m1 * n1 + m2 * n2) / n, w1 + w2])

    out = np.empty_like(ys)
    pos = 0
    for n, m, _ in stack:
        n = int(n)
        out[pos:pos + n] = m
        pos += n
    return out[np.argsort(order)]


def min_c_llr(scores, labels, eps: float = 1e-9) -> float:
    """最小化 C_llr（PAV 校准后），只依赖分数排序，不需要真的概率校准。

    定义：C_llr = ½·(Cllr_target + Cllr_nontarget)，
    单项 Cllr = log2(1 + exp(∓llr))。
    """
    s, y = _prep(scores, labels)
    if y.all() or (~y).all():
        return float("nan")

    p = np.clip(_pav(s, y), eps, 1 - eps)
    llr = np.log(p / (1 - p))
    c_tar = np.log2(1 + np.exp(-llr[y]))
    c_non = np.log2(1 + np.exp(llr[~y]))
    return float(0.5 * (c_tar.mean() + c_non.mean()))


# ---------------------------------------------------------------- 语音学指标

def f0_correlation(f0_a: np.ndarray, f0_b: np.ndarray) -> float:
    """两条 F0 轨迹的皮尔逊相关（只在都判为浊音的帧上算）。

    论文 VPC2022 的 pitch correlation：越高说明音高轮廓保留得越好（效用高）。
    """
    a = np.asarray(f0_a, dtype=np.float64)
    b = np.asarray(f0_b, dtype=np.float64)
    n = min(len(a), len(b))
    a, b = a[:n], b[:n]
    m = np.isfinite(a) & np.isfinite(b) & (a > 0) & (b > 0)
    if m.sum() < 10:
        return float("nan")
    a, b = a[m], b[m]
    if a.std() < 1e-9 or b.std() < 1e-9:
        return float("nan")
    return float(np.corrcoef(a, b)[0, 1])


def voice_distinctiveness(emb_by_spk: dict[str, np.ndarray]) -> float:
    """说话人区分度 VD：不同说话人质心两两之间平均余弦距离（越大越可分）。"""
    keys = list(emb_by_spk)
    if len(keys) < 2:
        return float("nan")
    M = np.stack([emb_by_spk[k] / (np.linalg.norm(emb_by_spk[k]) + 1e-9) for k in keys])
    sim = M @ M.T
    iu = np.triu_indices(len(keys), k=1)
    return float(1.0 - sim[iu].mean())


def gvd(vd_orig: float, vd_anon: float) -> float:
    """Gain of Voice Distinctiveness（VPC2022）：匿名后区分度的相对变化。

    < 0 → 匿名把不同说话人推得更像（隐私↑、效用↓）；> 0 → 反而更可分。
    """
    if not np.isfinite(vd_orig) or vd_orig <= 0:
        return float("nan")
    return float((vd_anon - vd_orig) / vd_orig)
