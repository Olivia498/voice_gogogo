# 环境记录

装好即可跑，这份文档是"我当时怎么装的 + 你现在怎么重建"。

> **日常重装不用看下面的手工命令**：直接跑 `setup.ps1` 就行。
> 这一篇留的是原理、参数和踩坑记录，手工排查时对照着看。

## 1. 机器

| 项 | 值 |
|---|---|
| 系统 | Windows 11 (10.0.26200) |
| CPU | 14 逻辑核，CPU-only |
| GPU | 无 NVIDIA GPU（torch 为 `+cpu` 构建） |
| 磁盘 | C: 189 GB 可用 / D: 371 GB 可用 |
| 输入音频 | wav / flac / ogg / mp3 均可（libsndfile 1.2.2 自带 mp3 解码，**不需要额外装 ffmpeg**） |

## 2. Python

系统里装了三个版本：`py -0p` 可见 3.10 / 3.12 / 3.14。

- **用 3.12.10**：torch / numba / librosa 生态支持最稳；
- 不用 3.14：太新，librosa 依赖的 numba、以及 torch 的 wheel 都还没跟上；
- 环境 venv 独立，不污染系统 Python。

## 3. 已安装的包

虚拟环境：`speaker-anon\.venv`（由 uv 0.13.9 创建，`--python 3.12`）

| 包 | 版本 | 用途 |
|---|---|---|
| numpy | 2.2.6 | 全部数值运算 |
| scipy | 1.18.1 | 窗函数、滤波器、重采样备选 |
| librosa | 1.0.1 | STFT / yin / pyin / 频谱绘图 |
| soundfile | 0.14.0 (libsndfile 1.2.2) | 音频读写 |
| soxr | 1.1.0 | 高质量重采样（移调第一步） |
| matplotlib | 3.11.2 | 波形 / 谱图 / F0 曲线 |
| pandas | 3.1.1 | 指标表格 |
| scikit-learn | 1.9.1 | EER 计算、ROC |
| gradio | 6.32.0 | Web 前端 + 云端部署 |
| torch | 2.15.0+cpu | ECAPA / 深度学习推理 |
| torchaudio | 2.11.1+cpu | speechbrain 依赖 |
| speechbrain | 1.1.2 | ECAPA-TDNN 说话人嵌入 |
| faster-whisper | 1.2.1 | ASR，算 WER |
| av | 16.1.0 | 音频解码（**不能升到 19**，见坑④） |
| onnxruntime | 1.32.0 | 传递依赖 |

模型权重（首次已下载，离线可用）：

- `models\ecapa\` —— `speechbrain/spkrec-ecapa-voxceleb`，输出 192 维说话人嵌入；
- `models\whisper-base.en\` —— `Systran/faster-whisper-base.en`，用于 WER。

## 4. 重建命令（换机器时照抄）

```powershell
$dst = "C:\Users\12866\Desktop\环境＋代码\speaker-anon"
py -3.12 -m pip install uv                                        # 装 uv
py -3.12 -m uv venv "$dst\.venv" --python 3.12                    # 建环境
py -3.12 -m uv pip install --python "$dst\.venv\Scripts\python.exe" `
    --index-url https://pypi.tuna.tsinghua.edu.cn/simple -r "$dst\requirements.txt"
py -3.12 -m uv pip install --python "$dst\.venv\Scripts\python.exe" `
    --index-url https://pypi.tuna.tsinghua.edu.cn/simple torch torchaudio speechbrain faster-whisper
```

验证：

```powershell
& "$dst\.venv\Scripts\python.exe" "$dst\scripts/06_env/check_env.py"
```

正常输出结尾是 `verdict : PV-TSM pitch shift works`（220 Hz 升 2 个半音 → 247 Hz，时长不变）。

## 5. 踩过的三个坑（重装时会再遇到）

**① pip 解析卡死。** 在 `py -3.12 -m venv --system-site-packages` 建的环境里
`pip install numpy==2.2.6` 会退化成无限回溯（空转 CPU 10 分钟没进度）。
→ 换 **uv**：同样一批包 10 秒装完。uv 也是后面上华为云时的首选。

**② `OSError: [WinError 1314] 客户端没有所需的特权`。** speechbrain / huggingface_hub
默认用软链接把模型文件链进工作目录，Windows 没开"开发者模式"就失败。
→ 项目里 `src/win_compat.py` 把链接策略替换成普通复制，任何入口先 `from src import win_compat; win_compat.apply()`。
（不复制、不链，直接把 `savedir` 指到已下载的本地目录也一样能跑。）

**③ `huggingface.co` 连不上。** 国内直连超时。
→ 设 `HF_ENDPOINT=https://hf-mirror.com`。注意镜像带宽一般，base.en 约 145 MB 要十几分钟，
下载一次后模型落在 `models\` 下，之后离线加载只要 2~3 秒。

**④ `av` 版本坑。** uv 默认装 av 19.x，而 faster-whisper 1.2.1 调用的是
`av.open(..., metadata_errors="ignore")`，这个参数在 av>=19 已删除，
报 `TypeError: open() got an unexpected keyword argument 'metadata_errors'`。
→ 锁 `av==16.1.0`（14.0.1~16.1.0 有 cp312 Windows 预编译 wheel，14.4.0 没有，会去源码编译然后失败）。

## 6. 常见操作

```powershell
# 激活环境
& "C:\Users\12866\Desktop\环境＋代码\speaker-anon\.venv\Scripts\Activate.ps1"

# 换镜像（临时）
$env:PIP_INDEX_URL = "https://pypi.tuna.tsinghua.edu.cn/simple"

# 静音 HF 的软链接告警
$env:HF_HUB_DISABLE_SYMLINKS_WARNING = "1"
```
