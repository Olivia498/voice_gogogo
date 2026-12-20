# 仓库导航（先看这一页）

> 仓库有 76 个受控文件，这一页告诉你：**要看什么、什么已经过时、每个脚本干什么**。
> 新增/改名文件时请顺手更新这一页。

---

## 1. 三份"结果"文档，看哪份？

| 文档 | 状态 | 内容 | 什么时候看 |
|---|---|---|---|
| **[`official_results.md`](official_results.md)** | ✅ **主结果** | 四套实现的 ECAPA 口径对照（PV / PV+相位锁定 / WSOLA / 原生 Praat PSOLA），含相位锁定控制实验与机理分析 | 写报告、做 PPT |
| **[`kaldi_results.md`](kaldi_results.md)** | ✅ **交叉验证** | 自训 Kaldi x-vector（251 说话人）给出的同一组对照；与 ECAPA 排序一致 | 证明"换了 ASV 系统结论也不变" |
| [`eval_results.md`](eval_results.md) | 🟡 早期 | 两方法全量评测 + 一处"隐私数字变好其实是跑音 bug"的排查记录 | 想看排查方法论时 |
| [`results.md`](results.md) | ⚠️ **已过时** | 首轮环境验证（纯算法自测 + 快速代理指标） | 只在追溯历史时看 |

> 一句话：**主表用 `official_results.md`，交叉验证用 `kaldi_results.md`**。

## 2. 其他文档

| 文档 | 用途 |
|---|---|
| [`QUICKSTART.md`](QUICKSTART.md) | 队友上手：clone → 装环境 → 浏览器出结果 |
| [`env.md`](env.md) | 环境四个坑（Python 版本、torch、模型下载、编码） |
| [`paper_notes.md`](paper_notes.md) | 论文逐节拆解（公式、参数、指标定义） |
| [`deploy.md`](deploy.md) | 华为云部署步骤 |
| [`vpc-runbook.md`](vpc-runbook.md) | 接进 VPC2020 官方评测（需要注册密码） |
| [`handoff_kaldi.md`](handoff_kaldi.md) | ⚠️ **历史文档**：当时把 Kaldi 评测交出去用的说明；Kaldi 链路现已自建完成，见 `kaldi_results.md` |
| [`share.md`](share.md) | 打包发给别人的注意事项 |

## 3. 脚本职责表（`scripts/`）

### 数据准备

| 脚本 | 作用 |
|---|---|
| `prepare_libri.py` | LibriSpeech dev-clean 的 **parquet** → wav + index.csv |
| `prepare_libri_shards.py` | 同上，但支持目录下**多个分片**（train-clean-100 用这个） |
| `prepare_vctk.py` | 从 VCTK 的 raw_data.zip 里只展开需要的子集 |
| `fetch_vctk.py` | 下载 VCTK（HF 镜像上的 10 GB zip，抗超时） |
| `fetch_models.py` | 下载 ECAPA / Whisper 权重到 `models/` |
| `fetch_artifacts.ps1` | 从 GitHub Release（`v1.0-data`）拉 2.2 GB 语料+匿名音频 |

### 匿名化

| 脚本 | 作用 |
|---|---|
| `anonymize_corpus.py` | 用指定方法批量匿名化一个语料目录，产出与 MATLAB 版同格式的 manifest |
| `make_manifests.py` | 把 MATLAB 产物的绝对路径 manifest 转成可移植版本，写进 `manifests/` |

### 评测（Python 口径）

| 脚本 | 作用 |
|---|---|
| `evaluate_vpc.py` | VPC 风格正式评测：EER / minDCF / C_minllr / WER / F0 相关 / GVD |
| `evaluate_manifest.py` | 对「MATLAB 官方实现」产出的匿名声做同样口径的评测 |
| `compare_with_ref.py` | 把 Python 移调结果与 MATLAB TSM Toolbox 参考输出逐句对比 |
| `plot_privacy_utility.py` | 从 `results.json` 画 privacy–utility 曲线（论文 Figure 3 简化版） |
| `export_trials.py` | 从 manifest 导出 Kaldi 需要的 trial 列表（与 Python 评测同一划分） |
| `cfg_wer.py` | 控制实验：算 WER 与高频能量比，定位失真来源 |
| `_export_wer_subset.py` | 导出控制实验用的 40 句子集（内部脚本，下划线开头） |

### 评测（Kaldi 口径）

| 脚本 | 作用 |
|---|---|
| `kaldi_prep_data.py` | wav 目录 + index.csv → Kaldi 的 `data/` 目录 |
| `kaldi_eval_prep.py` | 从 manifest 生成 Kaldi 评测的 data 目录与 trials |
| `score_kaldi_xvector.py` | 用 Kaldi x-vector 嵌入 + trial 列表算 EER / minDCF |
| `xvector_backend.py` | x-vector 后端：中心化 → 白化 → LDA → 余弦打分 |
| `kaldi/train_xvector_libri.sh` | x-vector 训练第一阶段 |
| `kaldi/train_full.sh` | 全量重训（含踩坑修正） |
| `kaldi/extract_xvectors.sh` | 批量提取 x-vector |

### 自检 / 冒烟

| 脚本 | 作用 |
|---|---|
| `check_env.py` | 环境自检 + 一次 PV 移调冒烟测试 |
| `selftest_dsp.py` | DSP 单元自测：长度、音高保持、移调正确性 |
| `smoke_eval.py` | 评测栈（ECAPA + Whisper）端到端冒烟 |
| `demo.py` | 试听/试跑：几条音频跑一遍，出音频 + 对比图 + 快速指标 |

### 打包 / 发布 / 环境

| 脚本 | 作用 |
|---|---|
| `pack_artifacts.ps1` / `upload_release_assets.ps1` | 打包数据并上传到 GitHub Release |
| `wsl_setup.ps1`、`wsl/01_setup_kaldi.sh`、`wsl/02_setup_vpc2020.sh` | WSL + Kaldi + VPC 环境安装 |

## 4. 数据在哪（不进 git）

| 内容 | 位置 |
|---|---|
| 原始语料（LibriSpeech dev-clean 2703 句、VCTK 480 句） | GitHub Release `v1.0-data`，用 `fetch_artifacts.ps1` 拉 |
| MATLAB 生成的匿名音频（6 套配置） | 同上 |
| 模型权重（ECAPA 79.5 MB + Whisper 145 MB） | `models/`，用 `fetch_models.py` 拉 |
| 评测产物 | `outputs/`（gitignore） |
| 逐句清单 | `manifests/*.csv`（进 git，每行：utt_id / speaker / semitones / 原音与匿名音频路径） |

## 5. 已知的不一致（写报告时注意）

1. **Δ 只往一个方向移**：论文式 (1) 是双向采样（一半降调），当前实现对 `+2/+3`。
2. **两套 PSOLA 命名**：`src/td_psola.py` 是 Praat 参考实现；`src/dsp.py` 里的 `sola_stretch` 是 SOLA/WSOLA 一族，两者不同。
3. **绝对值不可与论文对比**：ASV 用 ECAPA（VoxCeleb 预训练）或自训 x-vector（251 人），都不是 VPC 官方的 x-vector+PLDA；只能比排序。

| 文档 | 用途 |
|---|---|
| [checklist.md](checklist.md) | **大作业要求对照自检**（70+15 分逐项状态、缺口、提交要求） |
| [ctk_signed_results.md](vctk_signed_results.md) | VCTK 论文变调设置（PV ±2–3 / ±3–5、PSOLA ±2–3）与 WER 排查 |
| [compare_with_teammate.md](compare_with_teammate.md) | 与同学自研 PSOLA 的数字对照与差异归因 |
| [presentation_outline.md](presentation_outline.md) | 汇报梳理：复现步骤、关键数字、9 分钟 PPT 分页、可能被问的问题 |
