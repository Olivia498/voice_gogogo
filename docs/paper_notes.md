# 论文拆解：Speaker Anonymization by Pitch Shifting Based on Time-Scale Modification

> Mawalim, Okada, Unoki (JAIST). *2nd Symposium on Security and Privacy in Speech
> Communication (SPSC)*, 2022, Incheon. DOI `10.21437/SPSC.2022-7`.
> 本地文件：`../Speaker anonymization by pitch shifting based on time-scale modification.pdf`

这份笔记只记录"要复现什么、参数是多少、拿什么对齐结果"，写代码时直接照抄。

## 1. 任务定义

说话人匿名化 = 抹掉语音里的身份信息（PII），同时保住语言内容。VPC 的四条要求：

1. 输出必须是波形（不是 embedding、不是文本）；
2. 说话人身份要藏住；
3. 输出要自然可懂；
4. 同一说话人的多句匿名结果不能被认出是同一人（也就是"一致性"也是指标）。

## 2. 方法（论文第 3 节）

两个算法都是"移调（pitch shifting）"的两种实现，**都不需要训练**，是纯信号处理。

### 2.1 TD-PSOLA（时域基音同步叠加）

论文 3.2.1 的四个步骤：

1. 输入语音 `x`，按分析帧 `x_m` 迭代；
2. 把原始帧 `x_m` **重采样**（升/降音高）；
3. 给分析帧加 **Hann 窗** 得到合成帧 `y_m`；
4. 用 **OLA** 把时长调回原信号长度。

关键点：帧移（hop）按基音周期对齐，所以要先做基音标记（pitch mark / 基频估计）。

> **实现对应**：`src/dsp.py::td_psola_stretch`。基音标记用「周期网格 + 与上一帧
> 归一化互相关在 ±T/4 内精化」（标准 mark refinement；单纯吸附幅度峰在谐波丰富的
> 语音上会漂移，实测周期性从 0.87 掉到 0.63）。数值自测见
> `scripts/selftest_psola.py`：+2/+3/−3 半音的 F0 比值误差 ≤ 0.34%，时长逐样本保持。
> 对照组 `td-sola`（无基音标记的波形相似叠加）保留在同一接口里，用于说明
> 「有没有基音标记」到底差在哪。

### 2.2 PV-TSM（相位声码器时标修改）

论文 3.2.2 的四个步骤：

1. 先把原始帧 **重采样**（改变音高，同时时长被压/拉）；
2. 对重采样后的信号做 **STFT** 得到 `X`；
3. 用 **相位传播**（phase propagation，按瞬时频率积分修正相邻帧的相位跳变）修相位；
4. 用修改后的相位谱 `X_Mod` **ISTFT** 重建，时长回到原长。

方向记清楚：升 n 个半音 → 先重采样到 `sr / 2^(n/12)`（变短、变高），再用相位声码器把时长拉回 `2^(n/12)` 倍。

### 2.3 移调量

- `n ~ U{2,3}` 或 `U{3,5}`（半音），**逐句随机**；
- 频率比例 `F0_y(t) = 2^(n/12) * F0_x(t)`；
- 一个半音 = 100 cents。

### 2.4 论文实现细节（第 4.2 节）

- 用的是 **MATLAB TSM toolbox**（文献 [29]）；
- 默认分析帧长，**分析 hop = 80**；
- 评测用 VPC2020 recipe，最佳系统再跑 VPC2022 recipe。

> 我们没有 MATLAB 授权，复现时用 Python 自研实现，但必须保持 hop=80、STFT 窗长等参数与论文一致，否则结果不可比。

## 3. 数据（第 4.1 节）

- **LibriSpeech**（Libri）+ **VCTK**，划分同 VPC2020 / VPC2022；
- 各自分 dev / test；
- VCTK 额外分 `common`（同文本）和 `different`（不同文本），用来检验语言内容对说话人可区分度的影响。

## 4. 评测指标（第 2.2 节）

| 类别 | 指标 | 原始实现 |
|---|---|---|
| 隐私 | EER、`C_llr`、`C_minllr` | Kaldi x-vector ASV（`ASV_eval`） |
| 效用 | WER | Kaldi ASR（`ASR_eval`） |
| 效用（VPC2022） | F0 相关性、`G_VD`（音色区分度增益） | — |
| 场景 | o-o / o-a / a-a | o-a 与 a-a 是重点 |

- `ASV_eval` / `ASR_eval` 都在 LibriSpeech-train-clean-360 上用 Kaldi 训练。
- **a-a 场景才是真正考验**：攻击者能拿到同一人的多条匿名语音时，隐私还保不保得住。

## 5. 关键结果（用于对齐，测试集）

WER（%，Table 3，VPC2020 ASR eval）：

| 系统 | Libri | VCTK | 平均 |
|---|---|---|---|
| Orig（不移调） | 4.14 | 12.81 | 8.48 |
| TD-PSOLA (2,3) | 4.49 | 14.24 | 9.37 |
| PV-TSM (2,3) | 5.61 | 16.98 | 11.30 |
| PV-TSM (3,5) | 8.18 | 23.64 | 15.91 |
| B1a（x-vector NSF） | 7.78 | 15.74 | 11.76 |
| B2b（McAdams 随机） | 48.12 | 62.35 | 55.24 |

结论（第 5 节）：

- PV-TSM 在 **a-a 场景** 最好，且移调范围越大隐私越好；
- TD-PSOLA 对 x-vector ASV 保护不足（与文献 [20] 一致）；
- 移调越大，WER 越高（效用下降），PV-TSM 在 privacy–utility 折中上优于 B2b。

## 6. 复现时的注意点

1. **"随机"要可复现**：逐句随机抽 n，必须固定 seed，并把 n 记录到输出元数据里。
2. **时长必须严格保持**：评估 WER 时用原始 transcript，时长漂移会污染结果。
3. **采样率**：VCTK 原始 48 kHz、LibriSpeech 16 kHz，统一到 16 kHz 再处理，评测时与 VPC 一致。
4. **不用 Kaldi 的替代方案**：ECAPA-TDNN（speechbrain）算 EER / minDCF，faster-whisper 算 WER，
   librosa.pyin 算 F0 相关性。指标定义保持一致即可，结论方向与论文对齐。
5. **B1a/B2b 基线**：本次不实现（需要 NSF/HiFi-GAN 训练），报告中引用论文数值做对照即可。
