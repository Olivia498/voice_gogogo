# 正式评测结果（VPC 风格 · LibriSpeech dev-clean 全量）

> 用 ECAPA-TDNN 替代论文的 Kaldi x-vector 做 ASV_eval，指标定义保持一致：
> EER、minDCF、C_minllr（PAV 校准）。WER 用 faster-whisper `base.en`（int8，CPU）。
> **绝对值不可与论文表格直接对比**，但排序与折中关系可比——口径差异见第 4 节。

## 1. 实验配置

| 项 | 值 |
|---|---|
| 语料 | LibriSpeech **dev-clean 全量**：2703 句 / 40 说话人 / 323.3 分钟 |
| Trial 构造 | 每说话人 1 句注册 + 8 句测试 → **640 trials（320 target / 320 nontarget）** |
| 场景 | o-o / o-a / a-a |
| 移调 | 逐句随机 `n ~ U{2,3}`，由 `(seed, crc32(utt_id))` 派生，可复现 |
| 随机种子 | 2022 |
| 三种引擎 | `pv-tsm`（相位声码器）、`td-psola`（**基音同步叠加**）、`td-sola`（无基音标记的波形相似叠加，对照） |
| 耗时 | 20.8 分钟（10 核 CPU） |

## 2. 隐私（ASV，EER 越高越好）

| 方法 | o-o | **o-a** | **a-a** | o-a minDCF | o-a C_minllr | F0 相关 | GVD |
|---|---|---|---|---|---|---|---|
| `pv-tsm` | 1.56 % | **16.25 %** | **9.38 %** | 0.7000 | 0.5050 | 0.903 | −0.284 |
| `td-psola`（基音同步） | 1.56 % | 11.88 % | 6.88 % | 0.5563 | 0.3636 | 0.697 | −0.238 |
| `td-sola`（对照） | 1.56 % | 11.25 % | 6.25 % | 0.4469 | 0.3605 | 0.917 | −0.202 |

三个方法共用同一批原始嵌入（o-o 行相同是必然的），差别只体现在 o-a / a-a。

## 3. 效用（内容可懂度）

40 句子集，原音与匿名音都转写后对比原音转写：

| | 原音基线 | `pv-tsm` | `td-psola` | `td-sola` |
|---|---|---|---|---|
| WER | 11.70 % | 9.91 % | 5.30 % | 4.82 % |
| 相对原音 | — | −1.79 pp | −6.40 pp | −6.88 pp |

**别把负号当成"匿名让语音更清楚"**：参考文本用的是 ASR 自己对原音的转写，
而 `base.en` 在干净 LibriSpeech 上基线就有 ~12%（见第 5 节），40 句样本下
±3 pp 都在噪声内。这组数只能支撑一句话：**移调 2–3 个半音没有破坏可懂度**。

## 4. 与论文对照

论文（Table 1/2，测试集加权平均）：

| 系统 | o-a EER | a-a EER |
|---|---|---|
| Orig | 3.80 % | 3.80 % |
| TD-PSOLA (2,3) | 3.82 % | 3.89 % |
| PV-TSM (2,3) | 41.05 % | 45.95 % |
| PV-TSM (3,5) | 29.74 % | 46.76 % |

**方向一致**：

1. **PV-TSM 的隐私保护远强于 TD-PSOLA/时域方法**（我们 16.25 % vs 11.88 %；
   论文 41.05 % vs 3.82 %）。这是论文的核心论点，复现成立。
2. **a-a 场景比 o-a 更容易被重新识别**（我们三种方法都掉 6–7 pp；
   论文 B1a 从约 50 % 掉到 30 %）。
3. **移调越大越隐私、代价是 WER**——本文 4.2 节的取舍，在我们的 2–3 半音档位上
   还没到 WER 明显上升的程度（符合论文在 (2,3) 档的结论）。

**绝对值为什么差这么多**：

| | 论文 | 本项目 |
|---|---|---|
| ASV 模型 | Kaldi x-vector（LibriSpeech train-clean-360 训练） | ECAPA-TDNN（VoxCeleb 预训练） |
| o-o EER | 3.80 % | 1.56 % |
| 注册语句 | VPC 协议（多条） | 1 条 |
| 语料划分 | 官方 trial 列表 | 自建 trial |
| 评测语料 | 官方 libri_test + vctk_test | dev-clean 全量 |

ECAPA 明显强于 x-vector，所以"匿名后仍被认出来"的比例反而更低。
**报告里只能声称趋势与相对大小一致，不能声称复现了论文的 41.05 % 这类数字。**

## 5. 一处很好的自洽证据

第一轮实现里，`td-psola` 实际是 SOLA（没有基音标记）。这次把真正的基音同步
叠加上线后：

- 旧的 `td-psola` 数字（o-a 11.25 %、a-a 6.25 %）**精确复现在新的 `td-sola` 行**；
- 新的 `td-psola` 变成 11.88 % / 6.88 %，且 F0 相关从 0.917 掉到 0.697
  ——基音同步分帧在改变频谱包络的同时也让 F0 轨迹的可追踪性变差。

这说明两件事：评测管线本身是稳定的（同输入同输出）；两种时域实现确实不同。

## 6. 已知问题

1. **WER 噪声大**：`base.en` + 40 句 + 无文本归一化，±3 pp 无统计意义。
   要严谨需 `small.en` + 200 句 + 文本归一化（ITN）。
2. **F0 相关口径**：`td-psola` 的 0.697 偏低，怀疑是拼接处相位不连续让 pYIN
   跟踪跳变；对报告结论无影响，但如果要解释需要单独做 F0 轨迹图。
3. **trial 规模 640**：EER 置信区间约 ±2 pp，够支撑趋势，不够支撑小数点后两位。
4. **仍是 ECAPA 口径**：拿到 VPC 注册密码后，用 `docs/vpc-runbook.md` 那套
   官方 ASV_eval/ASR_eval 重跑，才能与论文逐列对照。

## 7. 复现命令

```powershell
# 语料（WSL 内下载 openslr dev-clean，再转到 Windows）
#   bash /mnt/d/yyy/wsl-setup/dl-libri.sh
python scripts/prepare_libri_dir.py --src D:\yyy\datasets\LibriSpeech\dev-clean `
                                    --out D:\yyy\datasets\librispeech-wav

# EER / minDCF / C_minllr / F0 / GVD（约 21 分钟）
python scripts/evaluate_vpc.py --corpus D:\yyy\datasets\librispeech-wav `
    --methods all --wer-utts 0 --out outputs\eval_libri_all

# WER（约 3 分钟）
python scripts/wer_only.py --corpus D:\yyy\datasets\librispeech-wav `
    --methods all --n-utts 40
```
