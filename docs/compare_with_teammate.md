# 与同学结果的对照

仓库里有两条同学的分支：

| 分支 | 作者 | 内容 |
|---|---|---|
| `chore/repo-tidy` | chenqinlincd | 仓库整理：`docs/INDEX.md` 导航、`app.py` 加 sola 档、README 仓库地图 |
| `feat/td-psola-kaldi` | chenqinlincd | 自研 TD-PSOLA（修跑音）、VPC runbook、`anonymise_dir_vpc.py`、`compare_vpc_results.py` |

## 1. 数字对照（同一语料、同一 trial、ECAPA 口径）

| 方法 | 本项目（Praat PSOLA） | 同学版本（自研 PSOLA） | 差异 |
|---|---|---|---|
| pv-tsm | 16.25 % | **16.25 %** | 一致 ✔ |
| td-sola / WSOLA | 11.25 %（sola）/ 10.94 %（MATLAB WSOLA） | **11.25 %** | 一致 ✔ |
| **td-psola** | **2.50 %** | **10.00 %** | **差 7.5 pp ✗** |
| F0 相关（td-psola） | 0.981 | 0.783 | 差 0.2 |
| GVD（td-psola） | −0.072 | −0.206 | — |

pv-tsm 和时域对照方法**逐位一致**（同一份代码、同一 trial、同一 seed），说明实验口径完全相同。
只有 TD-PSOLA 分歧。

## 2. 分歧的原因：走音会虚高隐私

两条线索：

1. **F0 相关**：Praat 版 0.981，自研版 0.783。PSOLA 的输出音高就等于合成步进，
   步进一旦偏离真实基音周期，输出就"走音"；走音本身会让 ASV 更难认，
   于是 **EER 被 artifacts 抬高**，看起来"更隐私"。
2. 同学自己在 `docs/eval_results.md` 里也记录过同一现象：
   > 修复前是 11.88 % / 6.88 %、F0 相关 0.697——隐私看着更高，其实是移调量偏了 0.5–3 %

   修完（0.783）比修前（0.697）好，但仍低于 Praat 的 0.981。

## 3. 哪个更接近论文？

论文 Table 1 的 TD-PSOLA(2,3) 在 o-a 是 **3.82 %**，而 Orig 是 **3.80 %** ——
**几乎零提升**。这正是"TD-PSOLA 不足"的字面含义。

| 实现 | o-a EER（ECAPA） | 相对基线（1.56 %） | 与论文 3.82 % vs 3.80 % 的关系 |
|---|---|---|---|
| Praat PSOLA | 2.50 % | +0.94 pp | **同向：几乎没有提升** ✔ |
| 自研 PSOLA（同学） | 10.00 % | +8.44 pp | 提升明显，偏离论文 |

所以本项目的结论是：**Praat 版更接近论文所述的"TD-PSOLA 基本不改变 ASV 判定"**；
同学版本的高低差主要来自尚未完全消除的走音。两者都保留在仓库里，文档中标注清楚。

## 4. 两边互补的地方

| 能力 | 我们 | 同学 |
|---|---|---|
| 原生 PSOLA（Praat 参考实现） | ✅ | — |
| 自研 PSOLA（逐帧自相关实测周期） | — | ✅ |
| MATLAB 官方 TSM Toolbox（PV/WSOLA） | ✅ | — |
| Kaldi x-vector 自训 + 白化/LDA 后端 | ✅ | — |
| VPC 官方链路插拔（`anonymise_dir_vpc.py`） | — | ✅ |
| 跑音诊断脚本（`diag_f0.py`） | — | ✅ |
| 仓库导航（`docs/INDEX.md`） | — | ✅ |

合起来正好覆盖"方法复现 + 评测 + 工程化"三块。
