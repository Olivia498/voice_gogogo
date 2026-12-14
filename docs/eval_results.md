# 正式评测结果（VPC 风格 · 跨两个语料）

> 用 ECAPA-TDNN 替代论文的 Kaldi x-vector 做 ASV_eval，指标定义保持一致：
> EER、minDCF、C_minllr（PAV 校准）。WER 用 faster-whisper base.en。

## 1. 实验配置

| 项 | LibriSpeech 组 | VCTK 组 |
|---|---|---|
| 语料 | dev-clean，40 说话人 / 2703 句 | 40 说话人 / 480 句 / 43 分钟 |
| 采样率 | 16 kHz（原生） | 16 kHz（从 22 kHz 降采样） |
| Trial 构造 | 每说话人 1 句注册 + 8 句测试；**640 trials**（320 target / 320 nontarget） | 同左 |
| 场景 | o-o / o-a / a-a | 同左 |
| 移调 | 逐句随机 `n ~ U{2,3}`，由 `(seed, utt_id)` 派生，可复现 | 同左 |
| 算法参数 | `hop = 80`、`n_fft = 1024`、Hann 窗 | 同左 |
| 随机种子 | 2022 | 2022 |

## 2. 隐私（ASV，EER 越高越好）

**LibriSpeech dev-clean**

| 场景 | pv-tsm EER | td-psola EER | pv-tsm minDCF | td-psola minDCF | pv-tsm C_minllr | td-psola C_minllr |
|---|---|---|---|---|---|---|
| o-o（基线） | 1.56 % | 1.56 % | 0.0688 | 0.0688 | 0.0528 | 0.0528 |
| **o-a** | **16.25 %** | 11.25 % | 0.7000 | 0.4469 | 0.5050 | 0.3605 |
| **a-a** | **9.38 %** | 6.25 % | 0.5219 | 0.3375 | 0.2884 | 0.2130 |

**VCTK（跨语料验证）**

| 场景 | pv-tsm EER | td-psola EER | pv-tsm minDCF | td-psola minDCF | pv-tsm C_minllr | td-psola C_minllr |
|---|---|---|---|---|---|---|
| o-o（基线） | 0.94 % | 0.94 % | 0.0156 | 0.0156 | 0.0139 | 0.0139 |
| **o-a** | **16.88 %** | 12.50 % | 0.8375 | 0.6625 | 0.4937 | 0.3604 |
| **a-a** | **9.06 %** | 5.00 % | 0.4562 | 0.3438 | 0.2620 | 0.1581 |

## 3. 效用（内容与韵律）

| 指标 | Libri pv | Libri td | VCTK pv | VCTK td |
|---|---|---|---|---|
| F0 相关性（40 句） | 0.903 | **0.917** | 0.847 | **0.956** |
| GVD | −0.284 | −0.202 | −0.301 | −0.237 |
| WER 原始 → 匿名 | 11.46 → 11.74 % | 10.98 → 8.49 % | —（zip 无转写） | — |

隐私–效用曲线：`outputs/privacy_utility.png`

## 4. 与论文的对照

**方向全部一致，且跨语料稳定：**

1. **PV-TSM 的隐私保护强于 TD-PSOLA**。o-a 场景：Libri 16.25% vs 11.25%，VCTK 16.88% vs 12.50%；
   a-a 场景：9.38% vs 6.25%，9.06% vs 5.00%。两个语料给出一致排序。
   对应论文第 5 节 "TD-PSOLA is insufficient for protecting voice privacy against
   x-vector-based ASV systems"。
2. **a-a 比 o-a 更容易被重新识别**（EER 掉 6~7 个百分点，两个语料都是）。
   论文同样报告 B1a 从约 50% 降到 30%，说明"攻击者拿到同一人多条匿名语音后隐私流失"可复现。
3. **PV-TSM 对说话人区分度的破坏更大**（GVD −0.28/−0.30 vs −0.20/−0.24），
   代价是 F0 相关性略低——隐私与韵律保真此消彼长，和论文的 trade-off 叙述一致。
4. **跨语料数值非常接近**（o-a：16.25% vs 16.88%），说明方法本身不依赖特定语料。

**绝对值不能直接比：**

| | 论文 | 本项目 |
|---|---|---|
| ASV 模型 | Kaldi x-vector（LibriSpeech train-clean-360 训练） | ECAPA-TDNN（VoxCeleb 预训练） |
| 基线 o-o EER | 约 4.5 %（Table 1 Orig 列） | 1.56 % / 0.94 % |
| 注册语句 | VPC 协议（多条） | 1 条 |
| 语料划分 | 官方 trial 列表 | 自建 trial |

我们的 ASV 更强、注册更少，EER 绝对值整体偏低。**报告里应强调趋势与相对大小一致**，
不要声称"复现了论文的 34.67%"这类具体数字。

## 5. 已知问题

1. **WER 噪声大**：`base.en` 在干净 LibriSpeech 上基线就约 11%，40 句样本下 ±3 个百分点无统计意义
   （td-psola 那行甚至出现"变好"）。要严谨需换 `small.en` + 200 句 + 文本归一化。
2. **VCTK 组没有 WER**：本次下载的 zip 不含转写文本，只能算隐私指标。
3. **C_minllr 是 PAV 校准后的下界**，不是论文那种开发集拟合的 C_llr；口径已在 `src/metrics.py` 注释写明。
4. **trial 规模偏小**（640 个），EER 的置信区间约 ±2 个百分点，够支撑趋势结论，不足以支撑小数点后两位。

## 6. 复现命令

```powershell
cd "C:\Users\12866\Desktop\环境＋代码\speaker-anon"

# 展开语料（各一次）
.\.venv\Scripts\python.exe scripts/01_data/prepare_libri.py
.\.venv\Scripts\python.exe scripts/01_data/prepare_vctk.py --speakers 40 --per-speaker 12

# 四个实验（各 8~15 分钟）
.\.venv\Scripts\python.exe scripts/03_eval_ecapa/evaluate_vpc.py --methods pv-tsm   --wer-utts 40 -o outputs\eval_pv
.\.venv\Scripts\python.exe scripts/03_eval_ecapa/evaluate_vpc.py --methods td-psola --wer-utts 40 -o outputs\eval_td
.\.venv\Scripts\python.exe scripts/03_eval_ecapa/evaluate_vpc.py --corpus D:\datasets\vctk-wav --methods pv-tsm   --wer-utts 0 -o outputs\eval_vctk_pv
.\.venv\Scripts\python.exe scripts/03_eval_ecapa/evaluate_vpc.py --corpus D:\datasets\vctk-wav --methods td-psola --wer-utts 0 -o outputs\eval_vctk_td

# 出图
.\.venv\Scripts\python.exe scripts/03_eval_ecapa/plot_privacy_utility.py
```
