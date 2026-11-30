# 打包给别人

一个 50 KB 的代码包 + 一条命令，对方就能得到和你完全一样的环境。
**不要直接拷整个文件夹**——里面 1.5 GB 有一半是别人的机器用不上的东西。

## 1. 先打包

```powershell
cd "C:\Users\12866\Desktop\环境＋代码\speaker-anon"

# 只发代码和文档（~50 KB），对方自己装依赖、下模型
powershell -ExecutionPolicy Bypass -File .\pack.ps1

# 连同模型一起发（~230 MB），对方省掉十几分钟下载
powershell -ExecutionPolicy Bypass -File .\pack.ps1 -WithModels
```

产物在 `..\dist\speaker-anon-code.zip` 或 `speaker-anon-full.zip`。

包内**不含** `.venv/`、`outputs/`、`__pycache__/`、`*.pyc`。

## 2. 对方怎么装

```powershell
# 解包后进目录
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

前置条件（脚本会自检并给出提示）：

| 需要 | 说明 |
|---|---|
| Windows 10/11 + PowerShell 5.1 | 系统自带，不用装 |
| **Python 3.12** | `winget install Python.Python.3.12`；**3.13/3.14 不行**（numba / torch 的 wheel 没跟上） |
| 网络 | 能访问清华 PyPI 镜像 + `hf-mirror.com`（脚本已默认；内网机器见第 5 节） |
| 磁盘 | 约 2.5 GB（venv 1.3 GB + 模型 0.23 GB + 缓存） |

**不需要**：conda / Anaconda、CUDA、NVIDIA GPU、ffmpeg、MATLAB。

## 3. 为什么不能直接发 `.venv`

实测结论：**venv 绑死了创建它的那台机器**。

```
.venv\pyvenv.cfg
  home = C:\Users\12866\AppData\Local\Programs\Python\Python312
```

这个绝对路径换台机器就不存在，对方的 `python.exe` 一启动就报：

```
No Python at '"C:\Users\someone-else\Python312\python.exe'
```

补充两点：

- 同一台机器上搬目录是**可以**的（venv 的 `sys.prefix` 跟着 exe 路径走，实测搬走后 `import librosa` 正常）；
- venv 里**没有 pip**（uv 建的环境就不装 pip），别指望 `Scripts\pip.exe`，一律用 `python -m uv pip` 或 `python -m pip`（后者得先装 pip）。

所以：**发代码 + 锁文件，不发环境**。

## 4. 对方装的时候容易撞上的四个坑

**① 执行策略拦截**：`无法加载文件 ... 因为在此系统上禁止运行脚本`

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

**② 中文乱码 / 解析报错**（`Unexpected token`）：`setup.ps1` 必须存成 **UTF-8 带 BOM**。
Windows PowerShell 5.1 对无 BOM 的脚本按 GBK 读，中文注释直接被拆成乱码并报语法错误。
我已经存成带 BOM；如果对方用记事本"另存为 ANSI"就会坏掉。

**③ 模型下载特别慢**：hf-mirror 实测约 200 KB/s，230 MB 要十几分钟。
解决：先 `-SkipModels`，或直接把 `models\` 目录拷过去（`pack.ps1 -WithModels` 就是干这个的）。

**④ `av` 版本装错**：faster-whisper 1.2.1 撞上 av ≥ 19 会报
`TypeError: open() got an unexpected keyword argument 'metadata_errors'`。
`requirements.lock` 里已锁 `av==16.1.0`，**别用 `uv pip install faster-whisper` 单独升级**。

## 5. 内网 / 离线机器

```powershell
# 在有网的机器上，把 wheel 全下载下来（约 1.2 GB）
py -3.12 -m uv pip download --python .venv\Scripts\python.exe `
    --index-url https://pypi.tuna.tsinghua.edu.cn/simple -r requirements.lock -d wheels

# 拷到离线机器后
py -3.12 -m uv venv .venv --python 3.12
py -3.12 -m uv pip install --python .venv\Scripts\python.exe `
    --no-index --find-links wheels -r requirements.lock
```

模型同理：`models\` 目录直接拷，`fetch_models.py` 就跳过了。

## 6. 换到 Linux / 华为云

- venv **不能跨操作系统**，必须重建（`python3.12 -m venv .venv` + 同样的 pip 命令）；
- Linux 下没有 Windows 的软链接权限问题，`src/win_compat.py` 的补丁无害但也用不上；
- 国内云主机默认也连不上 PyPI / HuggingFace，同样要挂镜像；
- 最终交付建议直接给 `Dockerfile`（`FROM python:3.12-slim` + 同一条 pip 命令 + 拷 `models/`），
  比你远程教对方装环境省事得多。

## 7. 两个非技术提醒

- **别把别人的语音数据打进包里**。这个项目处理的就是"隐私"，包里带一堆真人录音很讽刺；
  用 `models\ecapa\example1.wav` 这种模型自带的公开样例做演示就够。
- **模型权重可以随包分发**（speechbrain / SysTran 权重公开可下载），但 VoxCeleb 训练数据的许可
  是学术用途，课程作业没问题，商用要自己确认。
