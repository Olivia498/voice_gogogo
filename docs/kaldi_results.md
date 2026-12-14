# Kaldi x-vector 评测结果

## 1. 训练配置

| 项 | 值 |
|---|---|
| 训练语料 | LibriSpeech **train-clean-100**（6 GB parquet → 28539 条 16 kHz wav） |
| 说话人 | **251 人**（与 dev-clean 的 40 个评测说话人天然不重叠） |
| 网络 | Kaldi `nnet3` x-vector，4.6M 参数，输入 30 维 MFCC，输出 251 类 |
| 训练 | 3 epochs / 101 次迭代，8 个 job 并行，CPU 约 10 小时 |
| 嵌入 | 512 维，句级平均 |
| 后端 | 中心化 → 白化（WCCN 简化）→ LDA 150 维 → 余弦 |

## 2. 结果（40 说话人 / 640 trials）

| 配置 | o-o | o-a | a-a | minDCF(o-a) | C_llr(o-a) |
|---|---|---|---|---|---|
| **基线（不匿名）** | 11.88 % | — | — | — | — |
| **原生 TD-PSOLA** | 11.88 % | **14.69 %** | 12.19 % | 0.513 | 0.405 |
| **WSOLA（时域）** | 11.88 % | **31.56 %** | 16.25 % | 0.966 | 0.843 |
| **PV（论文默认）** | 11.88 % | **38.12 %** | 22.50 % | 0.984 | 0.913 |

（o-o 三种配置都是 11.88 %，因为 o-o 不经过匿名化，共用一个基线。）

### 与 ECAPA 的结论完全一致

| 方法 | ECAPA o-a EER | Kaldi o-a EER | 结论 |
|---|---|---|---|
| TD-PSOLA | 2.50 %（基线 1.56） | 14.69 %（基线 11.88） | **几乎不匿名** |
| WSOLA | 10.94 % | 31.56 % | 中等 |
| PV | 21.56 % | 38.12 % | **最强** |

两套**完全不同**的 ASV 系统（ECAPA-TDNN vs Kaldi x-vector）给出了同样的排序：
**PV > WSOLA > PSOLA**，且 PV 相对基线的提升幅度最大。

## 3. 后端的重要性（关键坑）

直接把 x-vector 拿来算余弦会得到荒谬的结果：

| 后端 | o-o EER | 正样本余弦 | 负样本余弦 |
|---|---|---|---|
| 裸余弦 | 25.94 % | 0.992 | 0.975 |
| 减均值 | 21.88 % | 0.720 | 0.129 |
| 减均值 + L2 | 15.00 % | 0.737 | −0.044 |
| **白化** | 15.31 % | 0.232 | 0.003 |
| **白化 + LDA** | **11.88 %** | — | — |

裸余弦下正负样本都接近 0.99，说明嵌入空间有一个巨大的公共分量把方向圧到一起了。
白化去掉这个公共协方差，LDA 再按说话人可分性投影，EER 从 25.94 % 降到 11.88 %。

## 4. 为什么绝对 EER 仍然偏高

同期 ECAPA（VoxCeleb 预训练、7000+ 说话人）的基线是 1.56 %，我们自训模型是 11.88 %：

1. **说话人数量差 28 倍**（251 vs 7000+）——x-vector 泛化到未见说话人高度依赖说话人规模；
2. **只有 3 个 epoch**；
3. **没有真实 PLDA**（用白化 + LDA 近似），VPC 官方是 PLDA + 自适应。

所以本表的**绝对值不能和论文比**，只能看方法之间的**相对排序**——而排序与 ECAPA 一致，
这本身就是对论文结论的交叉验证。

## 5. 复现命令

```bash
# 1) 训练（约 10 小时，CPU，8 job）
bash scripts/04_eval_kaldi/train/train_full.sh

# 2) 提取嵌入（训练集 + 评测集）
sid/nnet3/xvector/extract_xvectors.sh --nj 8 --cmd run.pl exp/xvec_full data/xxx exp/xvec_xxx
copy-vector scp:exp/xvec_xxx/xvector.scp ark,t:xvec_xxx.txt

# 3) 后端 + 打分
python scripts/04_eval_kaldi/xvector_backend.py \
    --train-scp xvec_train_full.txt \
    --orig-scp xvec_orig.txt --anon-scp xvec_anon.txt \
    --trials trials.txt --out result.json
```

## 6. 踩坑记录

| 坑 | 解决 |
|---|---|
| `cp -r` 复制 recipe 得到断链 | recipe 里 `steps/local/utils/sid` 都是符号链接，要 `cp -rL` |
| `path.sh` 找不到 tools | 工作目录必须在 `$KALDI_ROOT/egs/<语料>/<版本>` 层级 |
| `cmd.sh` 默认 SGE | 改 `run.pl`，本机没有 qsub |
| **`allocate_egs.py` 死循环** | 官方 bug：`while utt_len < length` 在该说话人所有句子都短于 chunk 时永不退出，改成先筛够长的句子再看下一个 |
| `python: No such file` | Ubuntu 22.04 只有 python3，`ln -sf /usr/bin/python3 /usr/local/bin/python` |
| `0.raw` 未生成导致训练全崩 | 手动 `nnet3-init nnet.config 0.raw` 后再跑 stage 8 |
| 提取脚本找不到 | 在 `sid/nnet3/xvector/`，参数是 `<nnet-dir> <data> <out>`，没有 `--model` |
| Python 写的 data 文件 CRLF | Kaldi 要求 LF，`open(..., newline="\n")` |
| 宿主机重启打断训练 | 从 `N.raw` 检查点 `--train-stage N` 续跑 + supervisor 自动拉起 |
| 裸余弦 EER 25.9 % | 必须做白化 + LDA 后端 |
