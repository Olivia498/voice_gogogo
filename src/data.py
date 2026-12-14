"""语料索引与 trial 构造（简化版 VPC 协议）。

LibriSpeech dev-clean：40 个说话人、2703 句。评测协议：

1. 每个说话人随机留 1 句做 **enrollment**，其余取前 K 句做 **test**；
2. **target trial** = 同一说话人的 (enroll, test)；
3. **nontarget trial** = 不同说话人的 (enroll, test)，数量与 target 持平；
4. 三个场景：o-o（都原始）、o-a（原始 enroll + 匿名 test）、a-a（都匿名）。
"""
from __future__ import annotations

import csv
import dataclasses
import pathlib

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[1]
DEFAULT_CORPUS = pathlib.Path(r"D:\datasets\librispeech-wav")


@dataclasses.dataclass(frozen=True)
class Utterance:
    utt_id: str
    speaker: str
    text: str
    duration: float
    path: pathlib.Path


def load_index(corpus: pathlib.Path | str = DEFAULT_CORPUS) -> list[Utterance]:
    corpus = pathlib.Path(corpus)
    index = corpus / "index.csv"
    if not index.exists():
        raise FileNotFoundError(
            f"{index} 不存在，先跑 scripts/01_data/prepare_libri.py 展开语料")

    out: list[Utterance] = []
    with open(index, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            out.append(Utterance(row["utt_id"], row["speaker"], row["text"],
                                 float(row["duration"]), corpus / f"{row['utt_id']}.wav"))
    return out


def build_trials(utts: list[Utterance], n_test_per_spk: int = 8,
                 seed: int = 2022, min_utts: int = 3):
    """返回 (enroll: spk->Utterance, tests: list[Utterance], trials: list[(enroll, test, label)])."""
    by_spk: dict[str, list[Utterance]] = {}
    for u in utts:
        by_spk.setdefault(u.speaker, []).append(u)

    rng = np.random.default_rng(seed)
    enroll: dict[str, Utterance] = {}
    tests: list[Utterance] = []

    for spk in sorted(by_spk):
        items = sorted(by_spk[spk], key=lambda u: u.utt_id)
        if len(items) < min_utts:
            continue
        idx = rng.permutation(len(items))
        enroll[spk] = items[int(idx[0])]
        for j in idx[1:1 + n_test_per_spk]:
            tests.append(items[int(j)])

    speakers = list(enroll)
    trials: list[tuple[Utterance, Utterance, int]] = []
    for t in tests:
        trials.append((enroll[t.speaker], t, 1))          # target

    # nontarget：与 target 数量一致，随机配对不同说话人
    n_non = len(trials)
    for _ in range(n_non):
        a, b = rng.choice(len(speakers), size=2, replace=False)
        spk_a, spk_b = speakers[int(a)], speakers[int(b)]
        cands = [t for t in tests if t.speaker == spk_b]
        if not cands:
            continue
        trials.append((enroll[spk_a], cands[int(rng.integers(len(cands)))], 0))

    return enroll, tests, trials
