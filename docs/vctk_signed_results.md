# VCTK 论文变调设置（含升/降调）结果

用同一批 **480 条 VCTK 原声**（40 说话人），按论文 4.2 节的逐句随机移调重跑。
本次把符号也随机化：`n = ±m`，`m ~ U{2,3}` 或 `U{3,5}`。

## 1. 配置

| 配置 | 实现 | 移调 | 升/降 |
|---|---|---|---|
| `vctk-pv23s` | MATLAB TSM Toolbox `pvTSM`（`phaseLocking=0`，synHop=80，win(2048,1)） | ±2–3 | 升 232 / 降 248 |
| `vctk-pv35s` | 同上 | ±3–5 | 升 232 / 降 248 |
| `vctk-psola23s` | Praat PSOLA（同一个移调序列） | ±2–3 | 升 232 / 降 248 |

## 2. 结果（ECAPA-TDNN，640 trials，seed 2022）

| 配置 | o-o | **o-a** | **a-a** | F0 相关 | GVD | WER（40 句） |
|---|---|---|---|---|---|---|
| 原始 | 0.94 % | — | — | — | — | 1.87 % |
| **PV ±2–3** | 0.94 % | **23.12 %** | **38.12 %** | 0.877 | −0.241 | **34.89 %** |
| **PV ±3–5** | 0.94 % | **35.00 %** | **42.81 %** | 0.871 | −0.351 | **46.82 %** |
| **TD-PSOLA ±2–3** | 0.94 % | **1.25 %** | **1.56 %** | 0.969 | −0.051 | 1.58 % |

### 三条主要发现

1. **移调范围越大，隐私越强、可懂度越差**：±2–3 → ±3–5 时 o-a 从 23.12 % 升到 35.00 %，
   WER 从 34.89 % 升到 46.82 %。这正是论文 4.2 节讨论的 privacy–utility trade-off。
2. **符号随机后 a-a > o-a**（PV ±2–3：38.12 % > 23.12 %），与论文 Table 1
   （PV-TSM 2–3 档：o-a 41.05 %，a-a 45.95 %）**方向一致**。
   之前只跑升调时 a-a 低于 o-a，符号随机化后才对上——这是本次改动最关键的修正。
3. **TD-PSOLA 依然几乎没有匿名效果**：o-a 只从 1.25 % 升到 1.56 %，WER 甚至低于原音基线。
   与论文 TD-PSOLA(2,3) 的 3.82 % vs 3.80 % 一致。

## 3. WER 为什么特别高（已查清）

抽 8 条 VCTK 逐条对比转写，问题不在"移调本身"，而在 **TSM Toolbox 的 PV 不开相位锁定**：

| 句子 | n | 原音 WER | PV 匿名后 WER | 匿名转写实际内容 |
|---|---|---|---|---|
| p225_001 | +2 | 0.0 % | 33.3 % | Please call **Sarah**（原：Stella） |
| p225_002 | −2 | 0.0 % | **100 %** | All guys really sense what I've been through. |
| p225_004 | −2 | 0.0 % | **100 %** | Wilson is known as his sake, but it's so appropriate. |
| p225_005 | +3 | 5.0 % | 85.0 % | …Wednesday under my session. |
| p225_006 | −2 | 0.0 % | 47.1 % | When this on the historic trade drops in the air… |
| p225_008 | +3 | 0.0 % | 22.7 % | …with a small thigh bump and it's two ends… |

原音转写几乎全对（`Please call Stella.`），匿名后变成完全无关的句子——这是**相位声码器不开
phase locking 的相位失真**，不是移调量大小的锅。此前的六组控制实验也给了同一结论：
把 `phaseLocking` 打开，WER 立刻从 28.65 % 回到 10.94 %。

> 结论：**论文/TSM Toolbox 的 PV 本身就会大幅损害可懂度**，这一现象在 VCTK 上也被复现；
> 若要用 PV 做匿名化，需要在工具里开启相位锁定（代价是隐私从 23 % 降到约 10 %）。

## 3b. 数据已上传

三套结果已作为 Release 资产发布（tag `v1.0-data`）：

`vctk-pv23s.zip`（64.4 MB）· `vctk-pv35s.zip`（64.4 MB）· `vctk-psola23s.zip`（63.8 MB），
解包后位于 `anonymized/vctk-pv23s` 等目录；`checksums.sha256` 已更新（14 个资产，2931 MB）。

## 4. 复现

```powershell
# MATLAB 生成 PV（符号随机）
matlab -batch "batch_tsm_signed('D:\datasets\vctk-wav','D:\datasets\vctk-pv23s', ...
  'D:\datasets\vctk-pv23s\manifest.csv','pv',2,3,2022,80,0)"

# Python 生成 TD-PSOLA（同一移调序列）
.\.venv\Scripts\python.exe scripts\anonymize_corpus.py `
    --from-manifest D:\datasets\vctk-pv23s\manifest.csv --method td-psola `
    --out D:\datasets\vctk-psola23s --workers 8

# 评测
.\.venv\Scripts\python.exe scripts\evaluate_manifest.py `
    --manifest D:\datasets\vctk-pv23s\manifest.csv --index D:\datasets\vctk-wav\index.csv `
    --n-test 8 --wer-utts 40
```
