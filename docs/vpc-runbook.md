# 接进 VoicePrivacy 官方评测（runbook）

目标：把本项目的 **PV-TSM / TD-PSOLA** 输出送进 VPC 2020 的官方评测链路
（ASV_eval = Kaldi x-vector + PLDA，ASR_eval，官方 trial 列表），得到可与
论文 Table 1–3 对照的 EER / WER。

环境已经装好：WSL2 + Ubuntu 22.04（`E:\wsl\Ubuntu-22.04`）+ Kaldi（ATLAS 版）。

---

## 0. 前置：官方注册密码

`models.tar.gz`（含 `asv_eval/xvect_01709_1/final.raw`）和
`libri_dev / libri_test / vctk_dev / vctk_test` 只通过 SFTP 发放。
申请邮件模板见 `D:\yyy\docs_requests\vpc-registration-email.md`。

拿到密码后：

```bash
export VPC_PASSWORD='<对方给的密码>'
bash /mnt/d/yyy/wsl-setup/vpc-b2b.sh
```

脚本会依次：装 `sshpass` → 给 `sftp` 包一层自动带密码 → 拉模型与四个语料 →
跑 **B2b（McAdams）** 基线 → 并排打印我们的 `results.txt` 与官方
`baseline/RESULTS_mcadams`。

**自检判据**：两边 EER/WER 差 1 个点以内。对不上就先别信后面任何数字。

---

## 1. 把我们的匿名化插进 VPC（接口已对齐）

VPC 的 B2 基线走：

```bash
python local/anon/anonymise_dir_mcadams.py \
    --data_dir=data/$dset --anon_suffix=$anon_data_suffix \
    --n_coeffs=$n_lpc --mc_coeff=$mc_coeff
```

我们提供同签名的 `scripts/anonymise_dir_vpc.py`：读 `data/$dset/wav.scp`，
写到 `data/$dset$suffix/wav/<utt>/<utt>.wav`，重写 `wav.scp`（sox 管道），
并额外落一份 `anon_meta.json`（每句抽到的半音数、α、样本数、源路径），
保证**逐句随机可复现**（由 `sha256(seed:utt)` 派生）。

在 `baseline/run.sh` 里把这三行换掉即可：

```bash
python /mnt/d/yyy/voice_gogogo/scripts/anonymise_dir_vpc.py \
  --data_dir=data/$dset --anon_suffix=$anon_data_suffix \
  --method=${ANON_METHOD:-td-psola} --span=${ANON_SPAN:-23} --seed=$rand_seed || exit 1
```

（`utils/copy_data_dir.sh` 和 `mkdir -p .../wav` 两行保留不动。）

然后照常：

```bash
cd /root/work/Voice-Privacy-Challenge-2020/baseline
ANON_METHOD=pv-tsm ANON_SPAN=35 bash run.sh --mcadams true
```

> 注意：`--mcadams true` 只是让 `run.sh` 走"信号处理型匿名化"这条分支
> （跳过 x-vector/NSF 那套训练依赖），实际执行的是我们脚本。

---

## 1b. 已验证：不依赖官方数据的那部分已经跑通

在没有密码包的情况下，已经用真实语料（LibriSpeech dev-clean，6 句 / 2 说话人）
把"匿名化 → Kaldi 消费"整条链路验过（脚本：`D:\yyy\wsl-setup\vpc-integration-test.sh`）：

```
$ python3 scripts/anonymise_dir_vpc.py --data_dir .../libri_demo --anon_suffix _anon_tsm \
      --method td-psola --span 23 --seed 2022
done -> .../libri_demo_anon_tsm  (6 utts)

$ head -1 .../libri_demo_anon_tsm/wav.scp
1272-128104-0000 sox .../wav/1272-128104-0000/1272-128104-0000.wav -t wav -R -b 16 - |

$ compute-mfcc-feats --sample-frequency=16000 scp:.../wav.scp ark:/dev/null
LOG (compute-mfcc-feats[5.5.0-5e9d]) Done 6 out of 6 utterances.      # rc=0
```

`pv-tsm` 与 `td-psola` 两种方法的产出都验过同样的路径。也就是说：**拿到密码后
需要做的只是把 `run.sh` 那一行换掉，plumbing 不是风险点**。

WSL 侧手动依赖（已装好，重装时可参考）：

```bash
apt-get install -y python3-numpy python3-soundfile python3-scipy python3-pip
pip3 install -i https://pypi.tuna.tsinghua.edu.cn/simple librosa soxr scipy
# 注意：pip 会装 numpy 2.x，而 apt 的 scipy 1.8 与之不兼容（_ARRAY_API not found）
#       → 必须同时 `pip3 install -U scipy`，否则 pv-tsm 的 librosa.stft 会崩
```

---

## 2. 没有密码时的替代口径（ECAPA，仅趋势）

`scripts/evaluate_vpc.py` 用 speechbrain 的 ECAPA-TDNN 替代 Kaldi x-vector，
自建 trial 列表。**绝对值不可与论文对比**，但排序与折中关系可对齐：

```powershell
.\.venv\Scripts\python.exe scripts\evaluate_vpc.py --methods all --wer-utts 40
```

---

## 3. 已踩过的坑（复现时不用再花时间）

| 现象 | 原因 / 处理 |
|---|---|
| `dsptrf_ 太多参数` 编译失败 | LAPACK 3.10 头文件与 Kaldi 冲突 → 用 ATLAS（`clapack.h` 老接口），并暂时改名 `/usr/include/lapacke.h` |
| `configure` 找不到 MKL | `--mathlib=OPENBLAS --openblas-root=...` 或 `--mathlib=ATLAS --atlas-root=/usr` |
| `pip install` 在 Windows 侧 `Errno 13` | 沙箱不允许 Python 往新建临时子目录写 → 用 `wsl-setup/wheel_install.py`（下 wheel + 解包） |
| speechbrain 报 `RecursionError` | numba 首次 JIT 与 speechbrain 惰性模块叠加 → 已在 `src/evaluate.py` 里加 `_warmup_numba()` |
| `wav.scp` 第一个 utt id 带 `\ufeff` | Windows 侧写入带 BOM → 读写都用 `utf-8-sig` |
| WSL 里访问 GitHub 时通时断 | 用 `https://ghfast.top/https://github.com/...` 镜像；大仓库改用 codeload tarball |
