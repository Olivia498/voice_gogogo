# 说话人匿名化（SPSC 2022 复现）

课程项目，复现论文：

Candy Olivia Mawalim, Shogo Okada, Masashi Unoki.
*Speaker Anonymization by Pitch Shifting Based on Time-Scale Modification.*
SPSC 2022. DOI: 10.21437/SPSC.2022-7

方法不做训练：对语音做时标修改（TSM）后重采样，逐句随机把音高移调 2–5 个半音。

## 评测平台接入（algorithm_research_frontend）

- 方法 ID：`group_n016_speaker_anonymization`
- 平台适配接口：`POST http://120.46.212.205:8000/api/platform/anonymize`
  - multipart 字段：`audio`（音频文件）、`method_id`（本方法 ID）、`parameters`（JSON 字符串）
  - `parameters` 例：`{"method":"pv-tsm","direction":"both","span":"23","seed":42}`；`method` 可取 `td-psola` / `pv-tsm` / `wsola` / `pvlock`，`span` 取 `23` / `35`，`direction` 取 `up` / `both`
  - 返回统一为 `{"message": "...", "artifacts": [...]}`，artifacts 含匿名 wav、对比图 png、json 报告；已允许跨域 (CORS)
- 原网页仍用 `POST /api/anonymize`，与该适配接口并存。

## 在线演示

<http://120.46.212.205:8000>

- 选择匿名化方法：TD-PSOLA、PV-TSM（论文方法）；WSOLA、PVLock（对照）
- 移调方向：仅升调 / 升调或降调；幅度：2–3 或 3–5 半音
- 点击“加载演示样本 p257_009”，可直接对比原声与处理后音频，并显示原文 / Vosk 转写对照
- 支持上传 wav / flac / mp3，以及浏览器录音（录音需在 localhost 或 HTTPS 下使用）

## 运行

需要 Python 3.12；模型权重约 226 MB，首次运行前下载一次。

Windows：

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1
.\.venv\Scripts\python.exe web\server.py --port 8000
```

Linux / macOS：

```bash
bash setup.sh
.venv/bin/python web/server.py --port 8000
```

手动安装：

```bash
pip install -r requirements.txt
python scripts/fetch_models.py
python web/server.py --port 8000
```

浏览器打开 <http://127.0.0.1:8000>。环境自检：`python scripts/check_env.py`。

Docker：

```bash
docker build -t speaker-anon .
docker run -d --restart unless-stopped -p 8000:8000 --name sa speaker-anon
```

`docker build` 时会自动下载模型（走 hf-mirror）。

## 模型权重

- GitHub Release：<https://github.com/Olivia498/voice_gogogo/releases/download/v1.0-weights/models.zip>
  （解压后把 `ecapa/` 与 `whisper-base.en/` 放到 `models/` 下）
- 百度网盘备份（文件夹 `N016-说话人匿名化权重`）：<https://pan.baidu.com/s/1RFxxnLqwI1W_z6DocumT9g?pwd=str3> 提取码 `str3`
  （内含 `models.zip`，约 217 MB）
- 或者直接运行 `python scripts/fetch_models.py`，自动下载到 `models/`

## 目录

```
web/            Web 前端与后端（FastAPI）
src/            匿名化算法与评测代码
scripts/        模型下载、批量匿名化、环境自检、部署脚本
tools/          论文 MATLAB 版 PV / WSOLA / ± 移调脚本 + TSM Toolbox 2.03（tools/TSM）
web/static/demo/  演示样本 p257_009 及四方法结果、转写
web/static/offline_results.json   VCTK 480 句离线测评结果
```

## 离线测评

VCTK 480 句 / 40 说话人，Kaldi M3 x-vector + Vosk 转写（整批语料）：

| 方法 | WER | o-a EER | a-a EER |
| --- | ---: | ---: | ---: |
| 原始 | 12.26 % | 0.83 % | 0.83 % |
| PV-TSM | 66.83 % | 35.00 % | 11.67 % |
| WSOLA | 27.25 % | 37.92 % | 8.33 % |
| PVLock | 14.58 % | 37.50 % | 7.92 % |
| TD-PSOLA | 13.17 % | 3.33 % | 2.08 % |

## 华为云部署

```bash
bash scripts/deploy_huawei.sh
```

需要 Docker；默认代码目录 `/root/speaker-anon`，端口 8000。
