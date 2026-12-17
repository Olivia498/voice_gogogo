# 说话人匿名化复现（SPSC 2022）

复现论文 **"Speaker Anonymization by Pitch Shifting Based on Time-Scale Modification"**
（Candy Olivia Mawalim, Shogo Okada, Masashi Unoki，JAIST，SPSC 2022，DOI `10.21437/SPSC.2022-7`）。

一句话概括论文：不做任何训练的语音信号处理方案——用 **TD-PSOLA** 和 **相位声码器（PV-TSM）**
两种时标修改算法把说话人音高随机移调 2~5 个半音，抹掉身份信息，同时保住内容可懂度。

> **在线演示（华为云）**：<http://120.46.212.205:8000> —— 上传音频 → 选 TD-PSOLA / PV-TSM → 选 U{2,3} / U{3,5}。

## 仓库地图

76 个受控文件，**先看 [`docs/INDEX.md`](docs/INDEX.md)**：文档导航、每个脚本的职责、数据在哪、已知的不一致。

| 你想…… | 看这里 |
|---|---|
| 快速跑起来 | [`docs/QUICKSTART.md`](docs/QUICKSTART.md) |
| **看正式结果** | [`docs/official_results.md`](docs/official_results.md)（ECAPA 口径四套实现对照）· [`docs/kaldi_results.md`](docs/kaldi_results.md)（自训 Kaldi x-vector 交叉验证） |
| 按论文参数复现 | [`docs/paper_notes.md`](docs/paper_notes.md) |
| 部署到华为云 | [`docs/deploy.md`](docs/deploy.md) |
| 接 VPC 官方评测（需注册密码） | [`docs/vpc-runbook.md`](docs/vpc-runbook.md) |

> 历史文档（只作追溯）：`docs/results.md`（首轮验证）、`docs/handoff_kaldi.md`（Kaldi 交接说明）。

## 一键安装

> **队友先看 [`docs/QUICKSTART.md`](docs/QUICKSTART.md)**：clone → 一条命令装环境 → 浏览器出结果。
> 不需要 GPU / conda / MATLAB。

```powershell
git clone https://github.com/Olivia498/voice_gogogo.git
cd voice_gogogo
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

脚本会自动：找 Python 3.12 → 装 uv → 建 `.venv` → 按 `requirements.lock` 装依赖 → 下模型 → 跑自检。
首次约 5~10 分钟（模型 230 MB，走 hf-mirror）。参数：

| 参数 | 作用 |
|---|---|
| `-DryRun` | 只打印要执行的命令，不实际安装 |
| `-SkipModels` | 跳过模型下载（已有 `models\` 时用） |
| `-Mirror <url>` | 换 PyPI 镜像 |

**前置条件**：Python **3.12**（`winget install Python.Python.3.12`）+ PowerShell 5.1。
不需要 conda / CUDA / GPU / ffmpeg / MATLAB。3.13、3.14 不行（numba、torch 的 wheel 没跟上）。

要发给别人：`pack.ps1` 打包 + [`docs/share.md`](docs/share.md) 里的注意事项。

## 试听 / 试跑

```powershell
# 用模型自带的两条 LibriSpeech 样例
.\.venv\Scripts\python.exe scripts\demo.py

# 换成你自己的音频（文件或整个文件夹，wav/flac/mp3/ogg/m4a 都行）
.\.venv\Scripts\python.exe scripts\demo.py -i D:\audio\a.wav D:\audio\clips

# 只跑相位声码器、固定 +3 半音、跳过评测（最快）
.\.venv\Scripts\python.exe scripts\demo.py -i D:\audio\a.wav -m pv-tsm -s 3 --no-eval
```

每条音频在 `outputs\demo\<文件名>\` 下产出：

```
<名字>_orig.wav                 原始（统一 16 kHz 单声道）
<名字>_pv-tsm.wav               相位声码器匿名结果
<名字>_td-psola.wav             时域 SOLA 匿名结果
<名字>_listen.wav               试听用：原始 → pv-tsm → td-psola（间隔 0.35 s）
<名字>_<方法>_compare.png       波形 / 频谱 / F0 三联对比图（复刻论文 Figure 2）
```

`outputs\demo\meta.json` 记录每条的移调半音数、F0 实测比例、耗时、
ECAPA 相似度、Whisper 转写与 WER。

首轮实测结果见 [`docs/results.md`](docs/results.md)：移调比例误差 < 1%、时长逐样本保持、
PV-TSM 的身份抑制明显强于 TD-PSOLA（与论文结论一致）。

## 目录结构

```
speaker-anon/
├── setup.ps1                 # 一键安装（别人拿到包就跑这个）
├── pack.ps1                  # 打包成 zip 发给别人
├── requirements.txt          # 直接依赖（人看）
├── requirements.lock         # 完整锁定 98 个包（机器装）
├── src/                      # 核心代码
│   └── win_compat.py         # Windows 软链接 / HF 镜像兼容补丁
├── app.py                    # Gradio Web 前端（上传/录音 → 试听 + 图 + 指标）
├── Dockerfile                # 云端部署镜像（CPU 版 torch）
├── setup.ps1                 # 一键安装（别人拿到包就跑这个）
├── pack.ps1                  # 打包成 zip 发给别人
├── requirements.txt          # 直接依赖（人看）
├── requirements.lock         # 完整锁定 98 个包（机器装）
├── src/                      # 核心代码
│   ├── dsp.py                # STFT / 相位声码器 / SOLA / 重采样
│   ├── anonymize.py          # 移调接口（两种方法共用重采样流程）
│   ├── metrics.py            # EER / minDCF / C_minllr / F0 相关 / GVD
│   ├── data.py               # 语料索引与 trial 构造
│   ├── evaluate.py           # ECAPA 嵌入 / Whisper 转写 / WER
│   ├── visualize.py          # 论文 Figure 2 风格三联图
│   └── win_compat.py         # Windows 软链接 / HF 镜像兼容补丁
├── scripts/
│   ├── check_env.py          # 环境自检 + 移调冒烟测试
│   ├── demo.py               # 试听/试跑（单文件或批量）
│   ├── selftest_dsp.py       # 移调正确性自测
│   ├── evaluate_vpc.py       # VPC 风格正式评测
│   ├── prepare_libri.py      # LibriSpeech parquet → wav + 索引
│   ├── prepare_vctk.py       # VCTK zip → wav 子集 + 索引
│   ├── plot_privacy_utility.py
│   ├── fetch_models.py       # 下载 ECAPA / Whisper 权重
│   ├── fetch_vctk.py         # 下载 VCTK（断点续传）
│   └── smoke_eval.py         # ECAPA + Whisper 端到端冒烟
├── docs/
│   ├── env.md                # 环境安装记录（怎么装、四个坑）
│   ├── share.md              # 打包发给别人的注意事项
│   ├── paper_notes.md        # 论文拆解：方法 / 参数 / 指标 / 对齐基准
│   ├── results.md            # 首轮快速验证（冒烟级）
│   ├── eval_results.md       # 正式评测报告（两语料 × 两方法）
│   ├── deploy.md             # 华为云部署步骤
│   └── reference/            # 论文正文文本（便于检索）
├── models/                   # 模型权重（226 MB，离线可用）
├── outputs/                  # 匿名化音频与图表输出
└── .venv/                    # Python 3.12 虚拟环境（1.3 GB，不随包分发）
```

## 日常使用

**① 激活环境**（每个新开的终端都要做一次）

```powershell
cd "C:\Users\12866\Desktop\环境＋代码\speaker-anon"
.\.venv\Scripts\Activate.ps1
```

激活后 `python` 就是这个环境。不想激活就用全路径：

```powershell
& ".\.venv\Scripts\python.exe" scripts\check_env.py
```

**② 跑自检**（改过环境、换机器、发现异常时先跑这个）

```powershell
python scripts\check_env.py      # 版本 + 移调冒烟，应输出 "PV-TSM pitch shift works"
python scripts\smoke_eval.py     # ECAPA + Whisper 能否加载、CPU 跑多快
```

**③ 加/换依赖**——不要直接 `pip install`，否则 `requirements.lock` 会和实际环境脱节：

```powershell
py -3.12 -m uv pip install --python .venv\Scripts\python.exe -i https://pypi.tuna.tsinghua.edu.cn/simple <包名>
py -3.12 -m uv pip freeze --python .venv\Scripts\python.exe > requirements.lock   # 同步锁文件
```

**④ 环境变量**（脚本里已自动设，手工跑别的程序时需要）

```powershell
$env:HF_ENDPOINT = "https://hf-mirror.com"     # HuggingFace 镜像，否则连不上
$env:HF_HUB_DISABLE_SYMLINKS_WARNING = "1"     # 静音软链接告警
```

**⑤ 模型是离线的**：`models\ecapa\`（85 MB）、`models\whisper-base.en\`（141 MB）。
首次由 `scripts\fetch_models.py` 下载，之后 `local_files_only` 加载只要 1~3 秒。
要换更大的 Whisper：`python scripts\fetch_models.py --only whisper --whisper-size small.en`。

**⑥ 排错顺序**：`check_env.py` 不过 → 看 [`docs/env.md`](docs/env.md) 第 5 节的四个坑；
模型加载报 `No Python at ...` → `.venv` 被搬过，删掉重跑 `setup.ps1`。

## 复现进度

| 项 | 状态 |
|---|---|
| 环境搭建 + 冒烟验证 | ✅ 完成 |
| PV-TSM 移调核心（相位传播） | ✅ 完成，误差 < 1% |
| TD-PSOLA 移调核心（SOLA） | ✅ 完成，误差 < 1% |
| 单文件 / 批量输入输出 + 元数据 | ✅ 完成（`scripts/demo.py`） |
| 对比图（波形 / 频谱 / F0） | ✅ 完成 |
| 快速评测（ECAPA cos / Whisper WER） | ✅ 完成（代理指标） |
| 正式评测：EER / minDCF / C_minllr / F0 相关性 / GVD | ✅ 完成（LibriSpeech + VCTK 双语料，见 [docs/eval_results.md](docs/eval_results.md)） |
| Gradio 前端 | ✅ 完成（`app.py`，上传/录音 → 试听 + 对比图 + 实时指标） |
| Docker 镜像 + 云部署文档 | 🟡 Dockerfile 就绪，待云端实机验证（[docs/deploy.md](docs/deploy.md)） |

## 评测结果速览

40 说话人 / 640 trials / 逐句随机 U{2,3} 半音（详见 [docs/eval_results.md](docs/eval_results.md)）：

| 场景 | Libri·pv-tsm | Libri·td-psola | VCTK·pv-tsm | VCTK·td-psola |
|---|---|---|---|---|
| o-o（基线） | 1.56 % | 1.56 % | 0.94 % | 0.94 % |
| o-a（EER ↑ 好） | **16.25 %** | 11.25 % | **16.88 %** | 12.50 % |
| a-a（EER ↑ 好） | **9.38 %** | 6.25 % | **9.06 %** | 5.00 % |
| F0 相关性 | 0.903 | 0.917 | 0.847 | 0.956 |
| GVD | −0.284 | −0.202 | −0.301 | −0.237 |

两个语料给出一致结论：**PV-TSM 隐私更强、TD-PSOLA 韵律保真更好、a-a 比 o-a 更易被重新识别**——
与论文第 5 节的判断一致。注意绝对值不可直接与论文比较（ASV 模型与协议不同）。

## 官方实现复现（MATLAB TSM Toolbox）

除上面的 Python 实现外，仓库还提供**论文原版实现**的跑法：用 MATLAB + TSM Toolbox 2.03
（`pitchShiftViaTSM`，`synHop=80`、PV 用 sin 窗 2048），逐句随机移调后重新评测。
脚本在 `tools/matlab/`，结果与能耗对照见 [`docs/official_results.md`](docs/official_results.md)。

要点（详见该文档）：

| 实现 | Libri o-a EER | Libri WER | VCTK o-a EER |
|---|---|---|---|
| Python 版 | 16.25 % | 11.46 → 11.74 % | 16.88 % |
| **MATLAB 官方 PV（无锁定）** | **21.56 %** | 11.46 → **28.65 %** | **20.00 %** |
| **原生 TD-PSOLA（Praat）** | **2.50 %** | 11.46 → 13.15 % | **0.94 %** |
| WSOLA（工具箱时域方案） | 10.94 % | 11.46 → 11.26 % | 11.88 % |
| MATLAB PV + 相位锁定 | 10.00 % | 11.46 → 10.94 % | 11.25 % |

六组控制实验证明：WER 暴涨**不是**跳距或重采样滤波器造成的，而是**相位锁定关闭**——
开启后 WER 恢复正常，但隐私也随之下降，是一个可调的隐私–效用旋钮。

而**原生 TD-PSOLA 的隐私效果几乎为零**（o-a EER 2.50 % vs 基线 1.56 %）：它只搬移 F0、
不动谱包络，身份特征基本保留。这既印证了论文「TD-PSOLA 不足以对抗 x-vector ASV」的判断，
也说明 WSOLA / PV 那些「看起来有效」的匿名，很大一部分来自它们自身的时间/相位伪影。

### 数据怎么分发给队友（重要）

**音频不进 git。** 原始语料 + 8 组匿名音频共约 **2.7 GB**，进仓库会让每次 clone 都下载 2.7 GB，
而且 GitHub 有 100 MB 单文件上限。所以：

| 内容 | 位置 | 获取方式 |
|---|---|---|
| 代码、manifest、文档 | **git 仓库**（0.2 MB） | `git clone` |
| 原始语料 + 匿名音频 | **GitHub Release 资产** | `scripts/fetch_artifacts.ps1` |
| VPC 官方模型 / trial | 需邮件申请 | 见 [`docs/handoff_kaldi.md`](docs/handoff_kaldi.md) |

```powershell
# 打包（生成 dist/speaker-anon-data-v1/*.zip + checksums.sha256，上传到 Release）
powershell -ExecutionPolicy Bypass -File .\scripts\pack_artifacts.ps1

# 队友下载 + 校验 + 解包到 D:\datasets
powershell -ExecutionPolicy Bypass -File .\scripts\fetch_artifacts.ps1 `
    -BaseUrl https://github.com/Olivia498/voice_gogogo/releases/download/v1.0-data
```

**`manifests/*.csv` 是数据与代码之间的接口**，用的是相对路径：

```
utt_id,speaker,semitones,method,orig_rel,anon_rel
1272-128104-0000,1272,2,pv,corpora/librispeech-wav/1272-128104-0000.wav,anonymized/libri-matlab-pv/1272-128104-0000.wav
```

配合 `scripts/export_trials.py` 可导出 Kaldi 需要的 `trials.txt` / `utt2spk` / `wav.*.scp`，
划分与仓库里的 Python 评测完全一致（seed 2022，每人 8 句测试，640 trials）。

## Web 前端

**主前端（青白配色，FastAPI + 原生 HTML）**，只暴露论文的两种方法：

```powershell
.\.venv\Scripts\python.exe web\server.py --port 8000
# 浏览器打开 http://127.0.0.1:8000
```

- 上传音频 → 选 **TD-PSOLA（论文 3.2.1）** 或 **PV-TSM（论文 3.2.2）** → 选 **U{2,3}** 或 **U{3,5}**；
- 输出原始/匿名双播放器、F0 中位数变化、身份相似度、波形与 F0 对比图；
- 页面底部按论文小节说明两种方法。

**备选（Gradio，带录音）**：`python app.py` → http://127.0.0.1:7860。

部署到云服务器：`docker build -t speaker-anon .` 后 `docker run -d -p 8000:8000 --name sa speaker-anon`，
见 [docs/deploy.md](docs/deploy.md)。

### 先给别人试用（不部署）

**① 同一局域网（最简单，实测可用）**

```powershell
.\.venv\Scripts\python.exe app.py --lan
```

启动后会打印本机局域网地址，例如 `http://10.194.232.18:7860`，同一 WiFi/校园网下的人直接浏览器打开。
对方打不开时，用管理员 PowerShell 放行端口：

```powershell
netsh advfirewall firewall add rule name="speaker-anon" dir=in action=allow protocol=TCP localport=7860
```

**② 打包给对方在自己电脑上跑（跨网络也稳）**

```powershell
powershell -ExecutionPolicy Bypass -File .\pack.ps1 -WithModels   # 230 MB，连模型
```

对方解压后跑 `setup.ps1 -SkipModels`，再 `python app.py` 即可。详见 [docs/share.md](docs/share.md)。

**③ 临时公网链接——本机网络下不可行**

- `app.py --share`（Gradio 官方隧道）：需要下载 `frpc`，`cdn-media.huggingface.co` 被墙，直接失败；
- LocalTunnel（loca.lt）：能连上，但实测吞吐约 62 B/s，页面（47 KB）都加载不完。
- 想走公网只有两条路：配代理后用 cloudflared，或用云服务器部署。

## 指标口径

论文用 VPC 的 Kaldi 体系，本项目用等价的轻量实现，**指标定义保持一致**：

| 论文 | 本项目 |
|---|---|
| Kaldi x-vector ASV → EER、`C_llr`、`C_minllr` | speechbrain ECAPA-TDNN → EER、minDCF |
| Kaldi ASR → WER | faster-whisper → WER |
| F0 相关性、`G_VD` | librosa.pyin → 皮尔逊相关系数、音色区分度 |

对齐基准与论文原始数值见 [`docs/paper_notes.md`](docs/paper_notes.md)。
