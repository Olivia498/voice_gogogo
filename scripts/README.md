# scripts/ — 按流水线顺序编号

每个目录对应流水线上的一个阶段，**编号即执行顺序**。所有 Python 脚本都从仓库根目录运行。

```
01_data  →  02_anonymize  →  03_eval_ecapa / 04_eval_kaldi  →  05_release
                ↑                                                  ↑
            06_env（装环境、自检，最先跑一次即可）              打包发人
```

## 01_data — 准备数据

| 脚本 | 作用 |
|---|---|
| `fetch_models.py` | 下载 ECAPA（79.5 MB）+ Whisper（145 MB）到 `models/` |
| `prepare_libri.py` | LibriSpeech dev-clean 的 **parquet** → wav + `index.csv` |
| `prepare_libri_shards.py` | 同上，支持目录下多分片（train-clean-100 用这个） |
| `prepare_vctk.py` / `fetch_vctk.py` | VCTK 子集展开 / 下载 |
| `fetch_artifacts.ps1` | 从 GitHub Release `v1.0-data` 拉 2.2 GB 语料 + 匿名音频 |
| `make_manifests.py` | MATLAB 产物的绝对路径 manifest → 可移植版本（写进 `manifests/`） |

## 02_anonymize — 生成匿名语音

| 脚本 | 作用 |
|---|---|
| `anonymize_corpus.py` | 批量匿名化一个语料目录，产出与 MATLAB 版同格式的 manifest |
| `demo.py` | 试听/试跑：几条音频跑一遍，出音频 + 三联对比图 + 快速指标 |

## 03_eval_ecapa — ECAPA 口径评测（不需要 Kaldi）

| 脚本 | 作用 |
|---|---|
| `evaluate_vpc.py` | VPC 风格正式评测：EER / minDCF / C_minllr / WER / F0 相关 / GVD |
| `evaluate_manifest.py` | 对 MATLAB 官方实现的匿名语音做同口径评测 |
| `compare_with_ref.py` | Python 移调结果 vs MATLAB TSM Toolbox 参考输出，逐句对比 |
| `plot_privacy_utility.py` | 画 privacy–utility 曲线（论文 Figure 3 简化版） |
| `cfg_wer.py` | 控制实验：WER 与高频能量比，定位失真来源 |
| `export_trials.py` | 导出 Kaldi 用的 trial 列表（与上面评测同一划分） |
| `_export_wer_subset.py` | 导出控制实验的 40 句子集（内部用） |

## 04_eval_kaldi — Kaldi x-vector 口径

| 脚本 | 作用 |
|---|---|
| `kaldi_prep_data.py` | wav 目录 + `index.csv` → Kaldi 的 `data/` 目录 |
| `kaldi_eval_prep.py` | 从 manifest 生成评测 data 目录与 trials |
| `train/train_xvector_libri.sh` | x-vector 训练 |
| `train/train_full.sh` | 全量重训（含踩坑修正） |
| `train/extract_xvectors.sh` | 批量提取 x-vector |
| `xvector_backend.py` | 后端：中心化 → 白化 → LDA → 余弦打分 |
| `score_kaldi_xvector.py` | 用嵌入 + trials 算 EER / minDCF |

## 05_release — 打包分发

| 脚本 | 作用 |
|---|---|
| `pack_artifacts.ps1` | 把语料 + 匿名音频打成发布包 |
| `upload_release_assets.ps1` | 上传到 GitHub Release |

## 06_env — 环境（最先跑一次）

| 脚本 | 作用 |
|---|---|
| `check_env.py` | 环境自检 + 一次 PV 移调冒烟 |
| `selftest_dsp.py` | DSP 单元自测：长度、音高保持、移调正确性 |
| `smoke_eval.py` | 评测栈（ECAPA + Whisper）端到端冒烟 |
| `wsl_setup.ps1`、`wsl/01_setup_kaldi.sh`、`wsl/02_setup_vpc2020.sh` | WSL + Kaldi + VPC 环境安装 |

## 一次性完整流程（示例）

```bash
python scripts/06_env/check_env.py                                  # 0. 环境
python scripts/01_data/fetch_models.py                              # 1. 模型
python scripts/03_eval_ecapa/evaluate_vpc.py --methods all --wer-utts 40   # 2. 评测
python scripts/03_eval_ecapa/plot_privacy_utility.py                # 3. 出图
```
