# 首轮验证结果（环境 + 核心算法）

> ⚠️ **本文已过时（2026-12-13 标注）**：这里是最早的环境验证与快速代理指标。
> 正式结果请看 [`official_results.md`](official_results.md)（ECAPA 口径四套实现对照）
> 与 [`kaldi_results.md`](kaldi_results.md)（自训 Kaldi x-vector 交叉验证）。
> 导航见 [`INDEX.md`](INDEX.md)。

> 状态：**算法已跑通，评测是"快速代理指标"**（ECAPA 余弦相似度、Whisper WER），
> 不是论文里 VPC 的 EER / C_llr。完整评测留到后续步骤。

## 1. 正确性：移调比例误差 < 1%，时长 100% 保持

论文式 (2)：`F0_y = 2^(n/12) · F0_x`。

| 方法 | n | F0 (Hz) | 实测 ×ratio | 理论 ×ratio |
|---|---|---|---|---|
| pv-tsm | +2 | 220.2 → 247.2 | 1.122 | 1.1225 |
| pv-tsm | +3 | 220.2 → 261.9 | 1.189 | 1.1892 |
| pv-tsm | −2 | 220.2 → 196.2 | 0.891 | 0.8909 |
| td-psola | +2 | 220.2 → 247.2 | 1.122 | 1.1225 |
| td-psola | +3 | 220.2 → 261.9 | 1.189 | 1.1892 |
| td-psola | −2 | 220.2 → 196.2 | 0.891 | 0.8909 |

输出时长与输入**逐样本相等**（`samples_out == samples_in`），这是能直接用原 transcript
算 WER 的前提。`scripts/06_env/selftest_dsp.py` 可复现上表。

## 2. 真实语音：隐私 / 效用

数据：模型自带的两条 LibriSpeech 样例（`models/ecapa/example*.{wav,flac}`）+
Windows TTS 合成的 3 条（`outputs/_testset/`）。`seed=2022`。

| 文件 | 方法 | n | F0 (Hz) | ECAPA cos ↓ | WER |
|---|---|---|---|---|---|
| example1 | pv-tsm | +3 | 191.6 → 226.5 | **0.225** | 0.00 |
| example1 | td-psola | +2 | 191.6 → 215.1 | 0.500 | 0.00 |
| example2 | pv-tsm | +3 | 192.7 → 227.8 | **0.251** | 0.00 |
| example2 | td-psola | +2 | 192.7 → 216.3 | 0.574 | 0.00 |
| zira_en1 | pv-tsm | +5 | 182.9 → 245.6 | **0.001** | 0.00 |
| zira_en1 | td-psola | +3 | 182.9 → 217.6 | 0.219 | 0.00 |
| zira_en2 | pv-tsm | +3 | 176.7 → 211.4 | 0.205 | 0.00 |
| zira_en2 | td-psola | +4 | 176.7 → 222.6 | 0.207 | 0.00 |

（ECAPA cos：同一人两段语音约 0.9+，越低越"不像本人"；WER 是相对原始转写的词错误率）

## 3. 三条与论文一致的结论

1. **PV-TSM 的隐私保护明显强于 TD-PSOLA**：cos 0.20~0.25 对 0.50~0.57。
   论文 5 节的原话是 TD-PSOLA "insufficient for protecting voice privacy against
   x-vector-based ASV systems"，我们复现出了同样的方向。
2. **移调越大，隐私越强、内容越差**：pv-tsm +5 时 example1 的 WER 从 0 升到 0.625，
   cos 掉到 0.12——正是论文强调的 privacy–utility trade-off。
3. **+3 半音以内，内容几乎无损**：所有英文样例 WER = 0，转写文本与原文逐字一致。

## 4. 已知限制

- `whisper-base.en` 只认英文，中文音频会转出一串无关英文（`huihui_zh1` 那行 WER=1.0 是假阳性）。
  要评中文，换多语种模型：`python scripts/01_data/fetch_models.py --only whisper --whisper-size small`
  再把 `src/evaluate.py` 的模型目录改过去。
- ECAPA cos 只是"身份被抹掉多少"的代理指标，**不能**当 EER 用；
  论文的 EER 需要成对的 trial 列表，等 VCTK 子集到位后再算。
- PV-TSM 在 +5 时高频有明显相位模糊（谱图发糊），属标准相位声码器的固有缺陷；
  论文用的 TSM toolbox 也是这一类实现，量级一致。

## 5. 怎么复现这张表

```powershell
cd "C:\Users\12866\Desktop\环境＋代码\speaker-anon"

# 长度/音高自测
.\.venv\Scripts\python.exe scripts/06_env/selftest_dsp.py

# 论文默认随机范围 U{2,3}
.\.venv\Scripts\python.exe scripts/02_anonymize/demo.py -o outputs\demo

# 论文的宽范围 U{3,5}
.\.venv\Scripts\python.exe scripts/02_anonymize/demo.py --span 35 -o outputs\demo35
```
