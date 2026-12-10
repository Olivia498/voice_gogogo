# Kaldi x-vector 评测（进行中）

## 已完成

| 环节 | 状态 | 说明 |
|---|---|---|
| Kaldi 编译 | ✅ | WSL2 + Ubuntu 22.04，`~/kaldi`，507 个二进制 |
| 训练语料 | ✅ | LibriSpeech train-clean-100（6 GB parquet → 28539 条 wav） |
| MFCC + VAD | ✅ | 与 VPC recipe 相同的 `conf/mfcc.conf`（30 维，25 ms 帧） |
| x-vector 训练 | ✅ | 50 说话人 / 4887 句，3 epochs，CPU 约 45 分钟 |
| 嵌入提取 | ✅ | `sid/nnet3/xvector/extract_xvectors.sh`（注意不是 `steps/` 下） |
| 打分 | ✅ | x-vector + cosine → EER / minDCF / minCllr |

## 当前数字（仅链路验证，不可作为结论）

LibriSpeech，40 说话人 / 640 trials（native TD-PSOLA 匿名）：

| 场景 | EER | minDCF | minCllr |
|---|---|---|---|
| o-o | 31.25 % | 0.853 | 0.756 |
| o-a | 30.31 % | 0.900 | 0.762 |
| a-a | 28.44 % | 0.850 | 0.732 |

**为什么这么差**：

1. **训练集太小**：50 说话人 / 4887 句，而 VoxCeleb 是 7000+ 人 / 120 万句；
2. **只有 3 个 epoch、16 次迭代**（CPU 时间限制）；
3. **没有 PLDA/LDA 后端**，直接余弦打分；
4. 与 ECAPA 的绝对 EER（基线 1.56 %）不在一个量级，**只能比较趋势**。

即便如此，趋势和 ECAPA 一致：**o-o（31.25 %）与 o-a（30.31 %）几乎相同** ——
说明原生 TD-PSOLA 没有破坏身份信息。

## 下一步（按优先级）

1. **等 VPC2020 官方模型**（需组织者邮件发放密码）：直接得到与论文同口径的
   `libri_dev/libri_test/vctk_dev/vctk_test` 与预训练 ASV/ASR 模型，这是唯一能与论文数字对比的路径；
2. 用全量 251 说话人 / 24700 句重训 + PLDA 后端（预计 4~6 小时）；
3. 说话人平均 x-vector + 余弦归一化（S-norm），能明显降 EER。

## 踩坑记录

| 坑 | 解决 |
|---|---|
| `cp -r` 复制 recipe 得到断链 | recipe 里 `steps/local/utils/sid` 都是符号链接，要 `cp -rL` |
| `path.sh` 找不到 tools | 工作目录必须在 `$KALDI_ROOT/egs/<语料>/<版本>` 层级 |
| `cmd.sh` 默认 SGE | 改 `run.pl`，本机没有 qsub |
| egs 分配器报 "Ran out of speakers" | 参数按数据量缩：`--num-repeats`、`--frames-per-iter` 要与总帧数匹配 |
| `python: No such file` | Ubuntu 22.04 只有 python3，`ln -sf /usr/bin/python3 /usr/local/bin/python` |
| `0.raw` 未生成导致训练全崩 | 手动 `nnet3-init nnet.config 0.raw` 后再跑 stage 8 |
| 提取脚本找不到 | 在 `sid/nnet3/xvector/`，参数是 `<nnet-dir> <data> <out>`，没有 `--model` |
| Python 写的 data 文件 CRLF | Kaldi 要求 LF，`open(..., newline="\n")` |
