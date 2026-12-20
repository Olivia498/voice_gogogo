# 汇报梳理：WSL2 + Kaldi + MATLAB 主线

> 12.22 线上验收用。**主线 = WSL2 环境 + MATLAB 官方 TSM Toolbox 匿名化 + Kaldi 评测**；
> Python 版实现放在最后简单提一句。

## 0. 一句话

复现 **SPSC 2022《Speaker Anonymization by Pitch Shifting Based on Time-Scale Modification》**
（Mawalim / Okada / Unoki，DOI `10.21437/SPSC.2022-7`）：
不做训练，只靠 **时标修改 + 重采样** 把音高随机移调 2–5 个半音，
在**隐私（ASV 认不出）**和**可懂度（WER 不崩）**之间做权衡。

**主线三块**：

```
WSL2 (Ubuntu 22.04) ── 编译 Kaldi + 装 VPC2020 recipe + Miniconda 环境
        │
MATLAB R2024b + TSM Toolbox 2.03 ── 论文原版匿名化（PV / WSOLA / 相位锁定）
        │
Kaldi x-vector (自训) ── ASV 评测（EER / minDCF / C_llr）
```

## 1. 为什么是这条线

- 论文 3.2 的两个方法来自 **TSM Toolbox（MATLAB）**，原版复现必须用 MATLAB
- 论文评测用的是 **VPC2020 recipe（Kaldi）**，需要 Linux 环境
- 我们的机器是 Windows，所以用 **WSL2 装 Ubuntu 22.04** 跑 Kaldi，MATLAB 留在 Windows 侧
- 结果：**算法原版（MATLAB）+ 评测原版（Kaldi）**，Python 只作为辅助对照

## 2. WSL2 环境（第一天的工作）

| 步骤 | 内容 | 踩过的坑 |
|---|---|---|
| 装 WSL2 | Ubuntu 22.04，18 核 / 15 GB 内存 | 新系统 WSL 是 MSIX 应用，要 `winget install 9P9TQF7MRM4R`；快速启动导致改动不生效，要真正重启 |
| 网络 | eth0 MTU 降到 1400 | 否则访问 GitHub 报 `GnuTLS recv error` |
| 编译 Kaldi | 源码编译，**507 个二进制** | cub / sctk / sph2pipe 下载被截断 → 代理重下 + 手工编译；`git clone` 慢 → Gitee 镜像 |
| VPC2020 recipe | 克隆 + 子模块 | `git submodule` 卡死 → 逐个 clone + 重试 |
| Python 环境 | Miniconda py38 + numpy/librosa | `numba 0.48` 段错误 → 升到 numpy 1.24 / numba 0.58 / librosa 0.10 |
| 代码化 | `scripts/wsl/01_setup_kaldi.sh`、`02_setup_vpc2020.sh` | 把所有坑固化进脚本，队友可复现 |

细节：`scripts/wsl/README.md`、`docs/env.md`。

## 3. MATLAB 侧：论文原版匿名化

### 3.1 工具与参数
- **MATLAB R2024b** + **TSM Toolbox 2.03**（Driedger & Müller，MIT，`pitchShiftViaTSM.m`）
- 论文 4.2 参数：`synHop = 80`；PV 用 `win(2048,1)`（sin 窗）；TD 用 Hann 窗
- 逐句随机移调 `n ~ U{2,3}`，`rng(2022)` 固定可复现
- 脚本：`tools/matlab/batch_tsm.m`（PV/WSOLA）、`batch_tsm2.m`（加 phaseLock 参数）、
  `batch_tsm_signed.m`（升/降随机）、`cfg_test.m` / `cfg_test2.m`（控制实验）
- 输出：`D:\datasets\{libri,vctk}-matlab-{pv,pvlock,wsola}\`（每句 wav + manifest.csv）

### 3.2 跑的系统
| 配置 | MATLAB 工具 | 数据 |
|---|---|---|
| `matlab-pv` | `pvTSM`，**phaseLocking=0**（论文默认） | Libri 2703 句 / VCTK 480 句 |
| `matlab-pvlock` | `pvTSM` + 相位锁定 | 同上 |
| `matlab-wsola` | `wsolaTSM` | 同上 |
| `vctk-pv23s` | `pvTSM`，±2–3 半音，升/降随机 | VCTK 480 句 |
| `vctk-pv35s` | `pvTSM`，±3–5 半音，升/降随机 | VCTK 480 句 |

> 踩坑：MATLAB `parfor` 报「无法对变量分类」→ 参数移进子函数；parpool 启动失败 →
> 改串行 `nWorkers=0`（0.3 秒/句，480 句约 2.5 分钟）。Octave 也试过，但 `resample` 第 4 参数的语义不同，
> 结果增益/频谱都错，最终用 MATLAB 原版。

### 3.3 六组控制实验（全在 MATLAB 里跑）

| 配置 | WER | Δ vs 原始 | F0 比 |
|---|---|---|---|
| 原始 | 11.46 % | — | 1.000 |
| A: hop=80, 重采样滤波 8（官方默认） | 28.49 % | +17.03 | 1.163 |
| B: hop=80, 滤波 40 | 27.73 % | +16.27 | 1.164 |
| C: hop=512, 滤波 8 | 30.08 % | +18.62 | 1.165 |
| D: hop=512, 滤波 40 | 28.87 % | +17.41 | 1.165 |
| **E: PV + 相位锁定** | **10.94 %** | −0.52 | 1.144 |
| **F: WSOLA（时域）** | **11.26 %** | −0.20 | 1.157 |

**结论：不是跳距、不是滤波器，是相位锁定关闭。** 这就是加分项的"实验证明"。

## 4. Kaldi 侧：自训 x-vector 评测

### 4.1 为什么自训
- VPC2020 的官方模型和 trial 列表靠 SFTP 密码发放（`getdata@voiceprivacychallenge.univ-avignon.fr`），
  我们发了邮件没收到回复
- 官方 ASV_eval 用 **VoxCeleb1+2（约 300 GB / 7000+ 说话人）** 训练，拿不到也训不动
- 所以用 **LibriSpeech train-clean-100** 自己训一个同结构的 x-vector

### 4.2 数据与训练
| 项 | 值 |
|---|---|
| 数据 | train-clean-100（6 GB parquet → 28539 条 16 kHz wav） |
| 说话人 | **251 人**（与 dev-clean 评测的 40 人天然不重叠） |
| 特征 | 30 维 MFCC + 能量 VAD（与 VPC `conf/mfcc.conf` 一致） |
| 网络 | Kaldi nnet3 x-vector，4.6M 参数，251 类 |
| 训练 | 3 epochs / 101 迭代 / 8 job 并行 / CPU **约 10 小时** |
| 嵌入 | 512 维，句级平均 |

### 4.3 踩坑（WSL2 + Kaldi 的真实工作）

| 坑 | 解决 |
|---|---|
| recipe 的 `steps/local/utils/sid` 是符号链接 | `cp -r` 得断链 → 改 `cp -rL` |
| `path.sh` 找不到 tools | 工作目录必须在 `$KALDI_ROOT/egs/<语料>/<版本>` 层级 |
| `cmd.sh` 默认 SGE | 改 `run.pl`（本机没有 qsub） |
| **`allocate_egs.py` 死循环** | 官方 bug：`while utt_len < length` 在该说话人所有句子都短于 chunk 时永不退出；改成先筛够长的句子 |
| `python: No such file` | Ubuntu 22.04 只有 python3，`ln -sf /usr/bin/python3 /usr/local/bin/python` |
| `0.raw` 未生成 | 手动 `nnet3-init nnet.config 0.raw` 后再跑 stage 8 |
| 提取脚本找不到 | 在 `sid/nnet3/xvector/`，参数是 `<nnet-dir> <data> <out>` |
| Python 写的 data 文件是 CRLF | 改 `newline="\n"` |
| 宿主机重启打断训练 | 从 `N.raw` 检查点 `--train-stage N` 续跑 + supervisor 自动拉起 |

### 4.4 后端：裸余弦几乎不能用

| 后端 | o-o EER | 正样本余弦 | 负样本余弦 |
|---|---|---|---|
| 裸余弦 | 25.94 % | 0.992 | 0.975 |
| 减均值 | 21.88 % | 0.720 | 0.129 |
| **白化** | 15.31 % | 0.232 | 0.003 |
| **白化 + LDA** | **11.88 %** | — | — |

裸余弦正负样本都接近 0.99 → 嵌入空间塌缩；白化 + LDA 后 EER 降到 11.88 %。

### 4.5 结果（40 说话人 / 640 trials）

| 配置 | o-o | **o-a** | a-a | minDCF(o-a) | C_llr(o-a) |
|---|---|---|---|---|---|
| 基线 | 11.88 % | — | — | — | — |
| **PV（论文默认）** | 11.88 % | **38.12 %** | 22.50 % | 0.984 | 0.913 |
| **WSOLA** | 11.88 % | **31.56 %** | 16.25 % | 0.966 | 0.843 |
| **TD-PSOLA** | 11.88 % | **14.69 %** | 12.19 % | 0.513 | 0.405 |

排序：**PV > WSOLA > PSOLA**，与 ECAPA 的结果完全一致（交叉验证）。

## 5. 论文变调设置补齐（MATLAB，VCTK 480 句）

| 配置 | 实现 | 移调 | o-a | a-a | WER |
|---|---|---|---|---|---|
| 原始 | — | — | — | — | 1.87 % |
| **PV ±2–3** | MATLAB `pvTSM` | ±2–3，升 232 / 降 248 | **23.12 %** | 38.12 % | **34.89 %** |
| **PV ±3–5** | MATLAB `pvTSM` | ±3–5，升 232 / 降 248 | **35.00 %** | 42.81 % | **46.82 %** |
| TD-PSOLA ±2–3 | Praat（见第 6 节） | ±2–3 | 1.25 % | 1.56 % | 1.58 % |

- 移调范围越大 → 隐私越强、WER 越差（论文 4.2 的 trade-off）
- 符号随机化后 **a-a > o-a**（38.12 > 23.12），与论文 Table 1 方向一致
- **TD-PSOLA 几乎不匿名**（o-a 1.25 % vs 基线 0.94 %），与论文 3.82 % vs 3.80 % 一致

### WER 排查（加分项“发现问题”）

抽 8 条逐条对比转写，问题出在 **TSM Toolbox 的 PV 不开相位锁定**：

| 句子 | n | 原音 WER | 匿名 WER | 匿名转写 |
|---|---|---|---|---|
| p225_001 | +2 | 0 % | 33 % | Please call **Sarah**（原：Stella） |
| p225_002 | −2 | 0 % | **100 %** | All guys really sense what I've been through. |
| p225_004 | −2 | 0 % | **100 %** | Wilson is known as his sake, but it's so appropriate. |
| p225_006 | −2 | 0 % | 47 % | When this on the historic trade drops in the air… |

原音转写几乎全对，匿名后变成无关句子 → **相位失真**，不是移调量的锅。开相位锁定后 WER 从 28.65 % 回到 10.94 %。

## 6. Python 部分（放最后，简单提）

| 内容 | 作用 |
|---|---|
| `src/dsp.py` / `src/td_psola.py` | 自实现 PV-TSM、Praat PSOLA（TSM Toolbox 没有 PSOLA，补这个缺口） |
| `src/evaluate.py` | ECAPA-TDNN + Whisper 的辅助评测（用于对照） |
| `web/` | 青白配色前端（FastAPI，只暴露论文两种方法和两档移调） |
| `scripts/wsl/`、`tools/matlab/` | 上面两条主线的全部脚本 |

> 一句话：**Python 版是补充和工程化，原版复现以 MATLAB + Kaldi 为准。**

## 7. 9 分钟怎么分（12 页，主线为主）

| 页 | 内容 | 时间 |
|---|---|---|
| 1 | 标题：复现 SPSC 2022 + 在线地址 | 20 s |
| 2 | 论文背景与核心问题 | 50 s |
| 3 | 方法：PV-TSM（重采样→STFT→相位传播→ISTFT） | 50 s |
| 4 | 方法：TD-PSOLA（基音标记、帧重采样、OLA） | 40 s |
| 5 | **WSL2 环境搭建**（Kaldi 507 二进制、VPC2020、Miniconda） | 60 s |
| 6 | **MATLAB 原版匿名化**（TSM Toolbox、参数、六组控制实验） | 90 s |
| 7 | **Kaldi 自训 x-vector**（数据、训练、后端、踩坑） | 90 s |
| 8 | **主结果**：ECAPA + Kaldi 两套 ASV 排序一致 | 80 s |
| 9 | 论文变调设置（±2–3 / ±3–5）与 WER 排查 | 60 s |
| 10 | 加分项：问题 → 实验 → 机理 → 改进 | 100 s |
| 11 | 前端演示（截图） | 40 s |
| 12 | 华为云部署 + 局限 | 40 s |

## 8. 可能被问到的问题

| 问题 | 回答要点 |
|---|---|
| 为什么用 WSL2 而不是直接 Windows？ | Kaldi / VPC2020 是 Linux 工程；WSL2 里有完整 Ubuntu 22.04，和服务器环境一致 |
| Kaldi 为什么自己训 x-vector？ | VPC 官方模型要 SFTP 密码（邮件无回复）；官方用 VoxCeleb 300 GB 训，我们用 LibriSpeech train-clean-100 251 人替代，**只比排序不比绝对值** |
| Kaldi 结果为什么 o-o 基线 11.88 % 这么高？ | 训练集只有 251 个说话人、3 epochs、没有真 PLDA（用白化+LDA 近似）；VoxCeleb 7000+ 人才有 1.5 % 级别的基线 |
| MATLAB 部分和时间成本？ | 单句 0.3 秒（串行）；Libri 2703 句约 14 分钟，VCTK 480 句约 2.5 分钟 |
| 为什么 PV 的 WER 高？ | 相位锁定关闭，相位传播误差破坏可懂度；开锁定 WER 立刻恢复 |
| 和论文绝对值为什么对不上？ | 口径不同（自建 trial、自训模型 vs VPC 官方），**只比排序** |
| 哪部分是自己做的？ | WSL2+Kaldi 环境、MATLAB 原版跑通、六组控制实验、Kaldi 自训+后端、相位锁定机理分析 |

## 9. 素材位置

- 结果：`docs/official_results.md`（MATLAB + ECAPA）、`docs/kaldi_results.md`、`docs/vctk_signed_results.md`
- 环境：`docs/env.md`、`scripts/wsl/README.md`
- 自查：`docs/checklist.md`
- 在线：<http://120.46.212.205:8000>
