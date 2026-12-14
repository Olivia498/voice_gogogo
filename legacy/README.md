# 历史版本（第一阶段）

这里放的是**项目第一阶段**留下的文档，保留只为追溯，**不要照着这里跑**。

## 现在的版本在哪

一切以仓库根目录 + `docs/` 为准。入口： [`../docs/INDEX.md`](../docs/INDEX.md)

| 阶段 | 时间 | 实现 | 评测口径 | 对应文档 |
|---|---|---|---|---|
| **第一阶段（本目录）** | 11 月 | 只有 Python 两种方法：PV-TSM + **SOLA 冒充 TD-PSOLA** | ECAPA 余弦 / Whisper 快速指标 | `results_first_round.md` |
| 第二阶段 | 12 月初 | 加了 MATLAB TSM Toolbox 官方实现（PV / PV+锁 / WSOLA） | ECAPA 全量 640 trials | `../docs/official_results.md` |
| 第三阶段（现在） | 12 月中 | 换成 **Praat 原生 TD-PSOLA** + 自训 **Kaldi x-vector** 交叉验证 | ECAPA + Kaldi 双口径 | `../docs/official_results.md`、`../docs/kaldi_results.md` |

## 第一阶段的完整代码怎么找

Git 里打了 tag：

```bash
git tag -l                     # 会看到 v0-python-two-methods
git show v0-python-two-methods --stat
git checkout v0-python-two-methods   # 只读查看，看完记得切回 main
```

那时的 `src/dsp.py` 只有 `pv_stretch` 和 `sola_stretch`，`METHODS = ("pv-tsm", "td-psola")`
——注意当时的 `td-psola` **其实是 SOLA**，不是论文的基音同步 PSOLA。这也是后来换掉它的原因。

## 本目录文件

| 文件 | 原位置 | 为什么退役 |
|---|---|---|
| `results_first_round.md` | `docs/results.md` | 只有两种方法 + 快速代理指标，已被正式结果取代 |
| `handoff_kaldi_2025.md` | `docs/handoff_kaldi.md` | 当时"把 Kaldi 评测外包给组员"的说明书；Kaldi 链路现已自建完成 |
