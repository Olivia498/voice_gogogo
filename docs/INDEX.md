# 仓库导航（先看这一页）

> 这一页告诉你：**现在用哪些、哪些是历史、每个目录放什么**。
> 新增或移动文件时请顺手更新这一页。

---

## 1. 目录结构

```
voice_gogogo/
├── src/                    # 核心代码（算法 + 指标 + 数据索引）
├── scripts/                # 按流水线编号，见 scripts/README.md
│   ├── 01_data/            # 数据准备
│   ├── 02_anonymize/       # 生成匿名语音
│   ├── 03_eval_ecapa/      # ECAPA 口径评测
│   ├── 04_eval_kaldi/      # Kaldi x-vector 口径评测
│   ├── 05_release/         # 打包与发布
│   └── 06_env/             # 环境安装与自检
├── manifests/              # 逐句清单（进 git，2703+480 句 × 多套配置）
├── tools/matlab/           # MATLAB TSM Toolbox 批量移调脚本
├── docs/                   # 现行文档（本页所在）
├── legacy/                 # ⚠️ 第一阶段的历史版本（只作追溯）
├── app.py                  # Gradio 网页前端
├── Dockerfile              # 部署镜像
├── setup.ps1 / setup.sh    # 一键装环境
└── requirements.txt / .lock
```

## 2. 结果看哪份？

| 文档 | 状态 | 内容 |
|---|---|---|
| **[`official_results.md`](official_results.md)** | ✅ **主结果** | 四套实现的 ECAPA 口径对照（PV / PV+相位锁定 / WSOLA / 原生 Praat PSOLA）+ 相位锁定控制实验 + 机理分析 |
| **[`kaldi_results.md`](kaldi_results.md)** | ✅ **交叉验证** | 自训 Kaldi x-vector（251 说话人 / 10 小时训练）给出的同一组对照；排序与 ECAPA 一致 |
| [`eval_results.md`](eval_results.md) | 🟡 早期 | 两方法全量评测；含"隐私数字变好其实是跑音 bug"的排查记录 |
| [`../legacy/results_first_round.md`](../legacy/results_first_round.md) | ⚠️ **历史** | 第一阶段（只有 Python 两方法）的验证结果 |

> 一句话：**主表用 `official_results.md`，交叉验证用 `kaldi_results.md`。**

## 3. 其他文档

| 文档 | 用途 |
|---|---|
| [`QUICKSTART.md`](QUICKSTART.md) | 队友上手：clone → 装环境 → 浏览器出结果 |
| [`env.md`](env.md) | 环境四个坑（Python 版本、torch、模型下载、编码） |
| [`paper_notes.md`](paper_notes.md) | 论文逐节拆解（公式、参数、指标定义） |
| [`deploy.md`](deploy.md) | 华为云部署步骤 |
| [`vpc-runbook.md`](vpc-runbook.md) | 接进 VPC2020 官方评测（需注册密码） |
| [`share.md`](share.md) | 打包发给别人的注意事项 |
| [`../legacy/handoff_kaldi_2025.md`](../legacy/handoff_kaldi_2025.md) | ⚠️ 历史：当时把 Kaldi 评测外包给组员的说明书 |

## 4. 通读顺序（新人 / 助教）

1. 本页 → 2. [`paper_notes.md`](paper_notes.md)（论文要复现什么）→ 3. [`official_results.md`](official_results.md)（做出来什么）
→ 4. [`kaldi_results.md`](kaldi_results.md)（换个 ASV 还成立吗）→ 5. [`QUICKSTART.md`](QUICKSTART.md)（自己跑一遍）
→ 6. [`deploy.md`](deploy.md)（上云）

## 5. 数据在哪（不进 git）

| 内容 | 位置 |
|---|---|
| 原始语料（LibriSpeech dev-clean 2703 句、VCTK 480 句） | GitHub Release `v1.0-data`，用 `scripts/01_data/fetch_artifacts.ps1` 拉 |
| MATLAB 生成的匿名音频（6 套配置） | 同上 |
| 模型权重（ECAPA 79.5 MB + Whisper 145 MB） | `models/`，用 `scripts/01_data/fetch_models.py` 拉 |
| 评测产物 | `outputs/`（gitignore） |
| 逐句清单 | `manifests/*.csv`（进 git：utt_id / speaker / semitones / 原音与匿名音频路径） |

## 6. 已知的不一致（写报告时注意）

1. **Δ 只往一个方向移**：论文式 (1) 是双向采样（一半降调），当前实现只抽 `+2/+3`。
2. **两套 PSOLA**：`src/td_psola.py` 是 Praat 参考实现；`src/dsp.py` 的 `sola_stretch` 是 SOLA/WSOLA 一族，两者不是同一个算法。
3. **绝对值不可与论文对比**：ASV 用 ECAPA（VoxCeleb 预训练）或自训 x-vector（251 人），都不是 VPC 官方 x-vector+PLDA；只能比排序。
