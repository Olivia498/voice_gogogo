# 交给 Kaldi 同学的交接说明

> ⚠️ **本文是历史文档（2026-12-13 标注）**：当时把 Kaldi 评测外包给组员用的说明书。
> Kaldi x-vector 链路**已经自建完成**，当前状态与数字见 [`kaldi_results.md`](kaldi_results.md)。
> 导航见 [`INDEX.md`](INDEX.md)。

> 你负责：用 Kaldi 按 VPC2020 协议对**已经生成好的匿名语音**做 ASV / ASR 评测。
> 匿名化部分不用你做——MATLAB 已经跑完，音频在 Release 数据包里。

## 1. 仓库里有什么 / 不在仓库里的是什么

| 内容 | 在哪 | 说明 |
|---|---|---|
| 代码（Python 实现、MATLAB 脚本、评测脚本） | **git 仓库** | 0.2 MB，clone 即可 |
| `manifests/*.csv` | **git 仓库** | 每句的 utt_id / speaker / 移调半音数 / 原始与匿名音频的相对路径 |
| 原始语料 + 匿名音频（约 2.2 GB） | **[Release v1.0-data](https://github.com/Olivia498/voice_gogogo/releases/tag/v1.0-data)** | 不进 git（会撑爆仓库），用脚本下载 |
| VPC 官方模型与 trial 列表 | **需邮件申请** | 见第 5 步 |

## 2. 准备 WSL2 + Ubuntu

管理员 PowerShell：

```powershell
wsl --install -d Ubuntu-22.04
# 重启一次；若之后 wsl 仍报「未安装」，说明缺 WSL 本体：
winget install --id 9P9TQF7MRM4R --source msstore
```

## 3. 拉仓库

```powershell
git clone https://github.com/Olivia498/voice_gogogo.git
cd voice_gogogo
```

## 4. 下载数据包（原始语料 + 匿名音频）

**前置：你必须是这个私有仓库的 collaborator**（找仓库所有者加你），否则下载会 404。

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\fetch_artifacts.ps1 `
    -BaseUrl https://github.com/Olivia498/voice_gogogo/releases/tag/v1.0-data
```

脚本会自动从 git credential 里取凭证（clone 时已存下），走 GitHub API 下载私有资产，
下载后校验 sha256 并解包。

> **关于速度**：GitHub 的资产下载在国内视网络而定（校园网实测约 **10 KB/s**，2.2 GB 要几十小时；
> 家宽/VPN 通常能到几 MB/s）。如果太慢，找仓库所有者要网盘链接或 U 盘拷贝，别硬等。

最终结构：

```
D:\datasets\
├── corpora\
│   ├── librispeech-wav\   2703 条 16 kHz 原始音频 + index.csv
│   └── vctk-wav\           480 条
└── anonymized\
    ├── libri-matlab-pv\           PV，无相位锁定（论文默认）
    ├── libri-matlab-pvlock\       PV + identity phase locking
    ├── libri-matlab-wsola\        WSOLA（论文的时域方案）
    ├── libri-psola\               TD-PSOLA（Praat）
    ├── vctk-matlab-{pv,pvlock,wsola}\   同上的 VCTK 版本
    ├── vctk-psola\                TD-PSOLA（Praat）
    ├── vctk-pv23s\                VCTK · PV ±2–3（论文变调设置，升/降随机）
    ├── vctk-pv35s\                VCTK · PV ±3–5
    └── vctk-psola23s\             VCTK · TD-PSOLA ±2–3
```

## 5. 装 Kaldi + VPC2020（两个脚本）

```bash
bash scripts/wsl/01_setup_kaldi.sh       # 60~90 分钟
bash scripts/wsl/02_setup_vpc2020.sh     # 20~40 分钟
source ~/vpc2020/env.sh && source ~/vpc2020/venv/bin/activate
```

细节与踩坑说明见 [`scripts/wsl/README.md`](../scripts/wsl/README.md)。

## 6. 申请 VPC 官方模型（可否决整个评测口径）

VPC2020 的预训练 ASV/ASR 模型和官方 trial 列表**需要组织者发的密码**，注册已截止，要发邮件：

```
To: organisers@lists.voiceprivacychallenge.org
Subject: VoicePrivacy-2020

Dear VoicePrivacy organisers,

I am a student at Beijing Institute of Technology. We reproduce the VoicePrivacy
2020 evaluation protocol for a course project on speaker anonymization
(Mawalim et al., SPSC 2022), using the official TSM toolbox.

May I kindly request access to the baseline models and the development /
evaluation data (libri_dev, libri_test, vctk_dev, vctk_test trials)?

- Contact person: <姓名>
- Country: China
- Status: academic

Thank you. Best regards,
<姓名>
```

拿到之前**不要空等**：可以先用我们自建的 trial 跑通全流程（第 7 步）。

## 7. 导出 trial 并跑评测

```powershell
# 生成 utt2spk / trials.txt / wav.scp（划分与 Python 评测完全一致：seed 2022，每人 8 句测试）
.\.venv\Scripts\python.exe scripts\export_trials.py `
    --manifest manifests\libri-matlab-pv.csv --out kaldi_trials\libri_pv
```

产物：`utt2spk`、`trials.txt`（640 条，320 target）、`wav_orig.scp`、`wav_anon.scp`、`split.json`。

然后按 VPC recipe 跑：

```bash
# 三个场景
#   o-o: enroll=原始  test=原始
#   o-a: enroll=原始  test=匿名
#   a-a: enroll=匿名  test=匿名
xvector-eval --trials trials.txt --scoring-opts "--normalize-length=true" \
             --model <xvector 模型> --lda-mat <lda> ...
compute-eer < scores
```

## 8. 要交回什么

对**每个 config**（libri-pv / libri-pvlock / libri-wsola / vctk-*）给出一行：

| 指标 | 说明 |
|---|---|
| o-o / o-a / a-a 的 EER | 隐私主指标 |
| minDCF (p=0.05) | 隐私副指标 |
| C_llr / C_minllr | 论文报的口径 |
| WER（ASR） | 可懂度 |

汇总成 Markdown 表格提交，和 `docs/official_results.md` 里现有的 ECAPA 结果并排放，用来对比
「Kaldi x-vector」与「ECAPA」两种 ASV 的排序是否一致。

## 9. 注意事项

1. **trial 划分必须用 `export_trials.py` 生成**（seed 2022），否则和现有数字不可比。
2. 音频都是 **16 kHz 单声道 PCM16 wav**，Kaldi 直接可读，不需要再转换。
3. 若自己重跑 `prepare_libri.py` / `prepare_vctk.py` 生成语料，注意 utt_id 必须与 `manifests/` 一致。
4. VCTK 组**没有转写文本**（下载的 zip 不含 txt），所以 VCTK 只能算 ASV 指标，不能算 WER。
5. 磁盘预留 30 GB：Kaldi 约 10 GB，数据 2.4 GB，中间特征另算。
