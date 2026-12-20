# 汇报梳理：我们做了什么（复现步骤 + 9 分钟讲法）

> 给 12.22 线上验收用。每节后面标注了「PPT 第几页 / 讲多久 / 对应仓库里的东西」。

## 0. 一句话

复现 **SPSC 2022《Speaker Anonymization by Pitch Shifting Based on Time-Scale Modification》**
（Mawalim / Okada / Unoki，DOI `10.21437/SPSC.2022-7`）：
不做训练，只靠**时标修改（PV-TSM / TD-PSOLA）+ 重采样**把音高随机移调 2–5 个半音，
在**隐私（ASV 认不出）**和**可懂度（WER 不崩）**之间做权衡。

## 1. 复现步骤（八步，就是我们的工作主线）

### Step 1 · 读论文、拆方法、定参数（半天）
- 拆出两条算法：**3.2.1 TD-PSOLA**（基音同步叠加）、**3.2.2 PV-TSM**（相位声码器）
- 论文 4.2 参数：分析 hop `synHop = 80`；PV 用 `win(2048, 1)`（sin 窗）；
  TD-PSOLA 用 Hann 窗；逐句随机 `n ~ U{2,3}` 或 `U{3,5}`
- 指标定义：EER、minDCF、C_llr（PAV）、WER、F0 相关、GVD
- 产出：`docs/paper_notes.md`

### Step 2 · 搭环境（1 天）
- **Python 3.12 + uv**（Windows）：numpy / scipy / librosa / soundfile / speechbrain / faster-whisper
- **模型**：ECAPA-TDNN、Whisper base.en（`scripts/fetch_models.py`，226 MB）
- 踩坑：`av==19` 破坏 faster-whisper → 锁 `av==16.1.0`；torch CPU 版走 pytorch 源
- 后来为 Kaldi 补了 **WSL2 + Ubuntu 22.04 + Kaldi + Miniconda**（`scripts/wsl/`）
- 产出：`docs/env.md`、`scripts/check_env.py`

### Step 3 · 数据与 trial（半天）
- **LibriSpeech dev-clean**：2703 句 / 40 说话人（16 kHz，`scripts/prepare_libri.py`）
- **VCTK 子集**：480 句 / 40 说话人（`scripts/prepare_vctk.py`）
- Trial 构造：每说话人 1 句注册 + 8 句测试 → **640 trials（320 target / 320 non-target）**
- 三场景：**o-o / o-a / a-a**；seed=2022，逐句半音由 `(seed, utt_id)` 派生，可复现
- 产出：`src/data.py`、`manifests/*.csv`（11 个配置）

### Step 4 · 自己实现 PV-TSM（1 天）
- 流程：**重采样 → STFT → 相位传播 → ISTFT**（`src/dsp.py`）
- 两个关键细节：
  1. 相位推进必须按**输出帧**累计（按输入帧会得到 1.05 倍而不是 1.189 倍）；
  2. 重采样用 soxr 保质量。
- 自检：纯音 +2/+3/−2 半音，F0 比值误差 < 0.5 %，时长逐样本相等
- 产出：`src/dsp.py`、`scripts/selftest_dsp.py`

### Step 5 · 实现 TD-PSOLA（关键纠错，1 天）
- 一开始误用工具箱的 `wsolaTSM` 当 TD-PSOLA —— **TSM Toolbox 里没有 PSOLA**
- 改为两条腿：
  1. **Praat 的 PSOLA**（`parselmouth`，`Manipulation + Get resynthesis (PSOLA)`，Moulines & Charpentier 的权威实现）；
  2. 自研 `src/td_psola.py`（基音标记 + 帧重采样 + Hann OLA）作为无 parselmouth 时的退路
- 验证：+3 半音 F0 191.6 → 227.8 Hz（×1.1892，正好），F0 相关 0.997
- 产出：`src/td_psola.py`、`src/anonymize.py`（统一接口 `anonymize(x, sr, method, semitones)`）

### Step 6 · 官方实现对照 + 控制实验（2 天）
- 装 **MATLAB R2024b + TSM Toolbox 2.03**，按论文参数复现：
  `batch_tsm.m`、`batch_tsm_signed.m`（synHop=80、win(2048,1)、rng(2022)）
- 四套实现对照（Libri + VCTK）：Python / MATLAB PV / WSOLA / Praat PSOLA / PV+相位锁定
- **六组控制实验**：hop（80/512）× 重采样滤波（8/40）× PV/锁定/WSOLA → 定位 WER 暴涨原因
- 产出：`tools/matlab/*.m`、`docs/official_results.md`

### Step 7 · 评测（两套 ASV + ASR）
- **ECAPA-TDNN**（speechbrain）：注册/测试嵌入 → 余弦 → EER / minDCF / minCllr（PAV）
- **Whisper base.en**：WER（40 句子集，原音与匿名分别转写）
- **Kaldi x-vector**：WSL 里自训 251 说话人 / 28539 句（3 epochs，CPU 约 10 小时），
  嵌入做**白化 + LDA** 后端（裸余弦 EER 25.94 % → 11.88 %）
- 产出：`scripts/evaluate_manifest.py`、`docs/kaldi_results.md`、`scripts/xvector_backend.py`

### Step 8 · 论文变调设置补齐 + 前端 + 部署（3 天）
- VCTK 480 条按论文**含升降调**重跑：PV ±2–3、PV ±3–5、TD-PSOLA ±2–3（`batch_tsm_signed.m`）
- 逐条核对 PV 转写，查清 WER 高的原因（见第 3 节）
- **前端**：FastAPI + 原生 HTML（青白配色），只暴露论文的两种方法和两档移调，端口 8000
- **部署**：华为云 ECS（FlexusX 2C4G / Ubuntu 22.04），Docker 镜像 + `--restart unless-stopped`
- 产出：`web/`、`Dockerfile`、`docs/deploy.md`、`docs/vctk_signed_results.md`

## 2. 结果（一张表讲完）

**LibriSpeech，ECAPA，640 trials（o-a / a-a EER）**

| 实现 | o-a | a-a | F0 相关 | GVD | WER |
|---|---|---|---|---|---|
| 原始（基线） | — | — | — | — | 11.46 % |
| **PV-TSM（论文默认，无锁定）** | **21.56 %** | 12.19 % | 0.969 | −0.302 | **28.65 %** |
| **TD-PSOLA（Praat）** | **2.50 %** | 2.81 % | 0.981 | −0.072 | 13.15 % |
| WSOLA（工具箱） | 10.94 % | 7.81 % | 0.962 | −0.225 | 11.26 % |
| PV + 相位锁定 | 10.00 % | 7.50 % | 0.975 | −0.211 | 10.94 % |

**Kaldi x-vector 交叉验证（同 640 trials）**：o-o 11.88 %；
PV 38.12 %、WSOLA 31.56 %、PSOLA 14.69 % → **排序与 ECAPA 完全一致**。

**VCTK 论文变调设置（含升降，480 句）**：基线 o-o 0.94 / WER 1.87 %；
PV ±2–3：o-a 23.12 / a-a 38.12 / WER 34.89 %；
PV ±3–5：o-a 35.00 / a-a 42.81 / WER 46.82 %；
TD-PSOLA ±2–3：o-a 1.25 / a-a 1.56 / WER 1.58 %。

### 三条结论（对应论文）
1. **PV 的隐私 > TD**；TD-PSOLA **几乎不匿名**（o-a 2.50 % vs 基线 1.56 %），与论文 3.82 % vs 3.80 % 一致；
2. **PV 的 WER 显著高于 TD**（28.65 % vs 13.15 %）；
3. **移调范围越大 → 隐私越强、WER 越差**（±2–3 → ±3–5：23.12 → 35.00，34.89 → 46.82）。

## 3. 加分项（15 分）一条线

| 层级 | 我们的内容 |
|---|---|
| 发现问题 +3 | TSM Toolbox 的 PV 不开相位锁定时，VCTK WER 从 **1.87 % 涨到 34.89 %**；逐条转写从 "Ask her to bring these things…" 变成 "All guys really sense what I've been through." |
| 实验证明 +4 | 六组控制实验（hop 80/512 × 滤波 8/40 × PV/PV+锁/WSOLA）：**不是跳距、不是滤波器**，是**相位锁定关闭** |
| 机理分析 +3 | 相位传播误差让谐波相位失配 → 既破坏 ASR 又"破坏"ASV；**隐私其实来源于伪影** |
| 改进验证 +5 | 开相位锁定：WER 28.65 → 10.94 %，但 EER 21.56 → 10.00 % → 隐私–可懂度是**可调旋钮**，不是免费提升 |

一句话总结加分项：**论文只说了"怎么移调"，没说"隐私到底从哪来"；我们用相位锁定把这个来源拆出来了。**

## 4. 9 分钟怎么分（12 页）

| 页 | 内容 | 时间 |
|---|---|---|
| 1 | 标题 + 一句话 + 在线地址 | 20 s |
| 2 | 论文背景与核心问题（移调匿名） | 60 s |
| 3 | 方法：PV-TSM 流程（重采样→STFT→相位传播→ISTFT） | 60 s |
| 4 | 方法：TD-PSOLA（基音标记、帧重采样、OLA） | 45 s |
| 5 | 复现流程八步（一张流程图） | 45 s |
| 6 | 数据与 trial（Libri / VCTK，640 trials，o-o/o-a/a-a） | 40 s |
| 7 | 主结果表（ECAPA 四实现 + Kaldi 交叉验证） | 90 s |
| 8 | 论文变调设置（±2–3 / ±3–5，WER） | 45 s |
| 9 | 加分项：问题 → 实验 → 机理 → 改进 | 120 s |
| 10 | 前端演示（截图或现场上传） | 60 s |
| 11 | 华为云部署（架构 + 地址） | 30 s |
| 12 | 局限与下一步（口径差异、绝对值不可比、VPC 官方模型） | 40 s |

## 5. 可能被问到的问题（准备答案）

| 问题 | 回答要点 |
|---|---|
| 为什么 EER 绝对值和论文差这么多？ | 口径不同：论文用 VPC 官方 trial + Kaldi x-vector（VoxCeleb 训练）；我们用自建 trial + ECAPA / 自训 x-vector。**只比排序**。 |
| 为什么不用官方 VPC recipe？ | 需要注册密码（SFTP 分发），邮件未获回复；已把接口留好（同学写了 `anonymise_dir_vpc.py`）。 |
| TD-PSOLA 为什么几乎不匿名？ | 只移 F0，不动谱包络；ECAPA 对共振峰敏感。 |
| WER 为什么高？ | TSM Toolbox 的 PV 没开 phase locking，相位伪影破坏可懂度；开锁定后 WER 降回 10.94 %。 |
| 和同学的数字为什么不同？ | 同学自研 PSOLA 的 F0 相关 0.783（仍有走音），走音虚高了隐私；Praat 版 F0 相关 0.981。已对齐口径，详见 `compare_with_teammate.md`。 |
| 部署怎么做的？ | 华为云 ECS 2C4G + Docker；容器 `--restart unless-stopped`；`http://120.46.212.205:8000`。 |

## 6. 现场可用的素材

- 在线演示：**http://120.46.212.205:8000**
- 结果表：`docs/official_results.md`、`docs/kaldi_results.md`、`docs/vctk_signed_results.md`
- 自查清单：`docs/checklist.md`
- 一键复现命令（README「试听 / 试跑」一节）
