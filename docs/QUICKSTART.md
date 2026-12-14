# 队友上手说明（5 分钟跑起来）

> 目标：clone 下来 → 敲两条命令 → 浏览器里能上传音频、看到匿名结果。
> 不需要 GPU，不需要 conda，不需要 MATLAB。

## 0. 你需要什么

| 项 | 要求 |
|---|---|
| 系统 | Windows 10/11（macOS/Linux 见文末） |
| Python | **3.12**（`winget install Python.Python.3.12`）；3.13/3.14 不行 |
| 磁盘 | 约 2.5 GB |
| 网络 | 能访问 pypi 清华镜像 + hf-mirror（脚本已默认） |

## 1. 拿代码

```powershell
git clone https://github.com/Olivia498/voice_gogogo.git
cd voice_gogogo
```

## 2. 一键装环境（首次 5~10 分钟）

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

它会自动：找 Python 3.12 → 装 uv → 建 `.venv` → 按 `requirements.lock` 装 98 个包
→ 下载 ECAPA / Whisper 权重（约 230 MB）→ 跑自检。

看到 `verdict : PV-TSM pitch shift works` 就是成功。

> 模型下载慢是正常的（hf-mirror 限速）。中途断了重新跑同一条命令即可，会接着下。

## 3. 打开界面

```powershell
.\.venv\Scripts\python.exe app.py
```

浏览器打开 <http://127.0.0.1:7860>，上传一段语音（或直接录音）→ 点“开始匿名化”。

页面上能拿到：
- 匿名后的语音；
- 试听对比（先原声、后匿名，中间空 0.4 秒）；
- 波形 / 频谱 / F0 三联对比图；
- 身份相似度（ECAPA 余弦，越低越“不像本人”）、WER 等指标。

## 4. 想自己跑实验

```powershell
# 快速试跑（用仓库自带的两个 LibriSpeech 样例）
.\.venv\Scripts\python.exe scripts/02_anonymize/demo.py

# 换自己的音频（文件或整个文件夹）
.\.venv\Scripts\python.exe scripts/02_anonymize/demo.py -i D:\my_audio

# 正式评测（需要先准备语料，见 docs/eval_results.md）
.\.venv\Scripts\python.exe scripts/01_data/prepare_libri.py
.\.venv\Scripts\python.exe scripts/03_eval_ecapa/evaluate_vpc.py --methods pv-tsm --wer-utts 40
```

## 5. 常见问题

**① 报 `No Python at ...`**
`.venv` 是绑机器的，别从别人那儿拷 `.venv`。删掉 `.venv` 重跑 `setup.ps1`。

**② 模型下载卡住**
`HF_ENDPOINT` 没设或网络抖动。手动跑 `.\.venv\Scripts\python.exe scripts/01_data/fetch_models.py`，断了重跑。

**③ 想不装环境直接看效果**
找组里已经装好的同学，用 `--lan` 模式在局域网共享，或让他打包 `pack.ps1 -WithModels` 给你。

**④ macOS / Linux**
`setup.ps1` 是 PowerShell 的；Linux/macOS 用 `setup.sh`：

```bash
bash setup.sh
source .venv/bin/activate
python app.py
```

## 分工建议

| 方向 | 入口 |
|---|---|
| 前端改版 | `app.py` |
| 核心算法（PV-TSM / SOLA） | `src/dsp.py`、`src/anonymize.py` |
| 评测指标 | `src/metrics.py`、`scripts/03_eval_ecapa/evaluate_vpc.py` |
| 报告素材 | `docs/eval_results.md`、`outputs/*.png` |

改动前先 `python scripts/06_env/check_env.py` 确认环境没坏，改完跑 `python scripts/06_env/selftest_dsp.py` 确认移调比例还对（误差应 < 1%）。
