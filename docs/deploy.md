# 部署到华为云（ECS）

前端是 **FastAPI + 原生 HTML**（`web/server.py`，端口 **8000**），提供四种匿名化方法
（论文方法 TD-PSOLA / PV-TSM，本组对照 WSOLA / PVLock）与两档移调幅度（2–3 / 3–5 半音），
移调方向可选「仅升调」或「升调或降调」；内置演示样本 p257_009 与整批离线测评表。

## 1. 买机器

| 项 | 建议 |
|---|---|
| 规格 | **2 vCPU / 4 GB** 起（纯 CPU 推理；ECAPA 首帧加载约 10 s） |
| 镜像 | Ubuntu 22.04 LTS |
| 系统盘 | 40 GB 起（镜像约 5 GB） |
| 带宽 | 5 Mbps 按流量计费即可 |
| 安全组 | 入方向放通 **8000**（应用）和 **22**（SSH） |

## 2. 上传代码

**方式 A（推荐）：从 GitHub 拉**

```bash
ssh root@<ECS公网IP>
git clone https://github.com/Olivia498/voice_gogogo.git /root/speaker-anon
cd /root/speaker-anon
```

> 仓库是私有的：在服务器上 `git clone` 需要 Personal Access Token，或先在本地
> 打包 `git archive` 后 `scp` 上传。

**方式 B：本地打包上传**（跳过 `.venv`、`outputs`、`dist`）

```powershell
robocopy "C:\Users\12866\Desktop\环境＋代码\speaker-anon" "$env:TEMP\sa" /E /XD .venv outputs dist __pycache__
scp -r "$env:TEMP\sa" root@<ECS公网IP>:/root/speaker-anon
```

模型权重 226 MB 不在 git 里，两条路都是构建时由 `RUN python scripts/fetch_models.py` 自动下载
（走 `HF_ENDPOINT=https://hf-mirror.com`）。想更快：把本地 `models/` 并到 `$env:TEMP\sa\models` 再传，
并把 Dockerfile 里那行 `RUN python scripts/fetch_models.py` 换成 `COPY models ./models`。

## 3. 安装 Docker

```bash
apt-get update && apt-get install -y docker.io git
systemctl enable --now docker
```

（国内如果拉不动基础镜像，可先配镜像加速器 `/etc/docker/daemon.json`。）

## 4. 构建并运行

```bash
cd /root/speaker-anon
docker build -t speaker-anon .            # 首次约 8~15 分钟（torch + 模型下载）
docker run -d --restart unless-stopped -p 8000:8000 --name sa speaker-anon
docker logs -f sa                          # 看到 uvicorn running 即可
```

浏览器打开 `http://<ECS公网IP>:8000`。自测：

```bash
curl -s http://127.0.0.1:8000/api/meta
# {"methods":{"td-psola":"...","pv-tsm":"..."},"spans":["23","35"]}
```

## 5. 不用 Docker 的备选

```bash
cd /root/speaker-anon
apt-get install -y python3.12 python3.12-venv
python3.12 -m venv .venv && . .venv/bin/activate
pip install torch==2.15.0 torchaudio==2.11.1 --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
python scripts/fetch_models.py
nohup python web/server.py --host 0.0.0.0 --port 8000 > server.log 2>&1 &
```

## 6. 常见问题

| 现象 | 原因 / 处理 |
|---|---|
| 浏览器打不开 | 安全组没放通 8000；或 `ufw allow 8000` |
| 首次点击很慢（10 s） | ECAPA / Whisper 懒加载，之后是毫秒级 |
| 容器反复重启 | 内存不足（<2 GB）。看 `docker logs sa`；换 4 GB 实例 |
| 身份相似度显示 `—` | 模型没下载成功（构建时网络失败）。`docker exec sa python scripts/fetch_models.py` 后重启 |
| 想换端口 | `docker run -p 80:8000 ...`，然后访问 `http://IP` |
| 没有 GPU | 不需要，CPU 足够（单句 < 0.2 s，PSOLA 约 0.1 s） |

## 7. 验收清单（对应评分表「华为云部署」10 分）

- [ ] `http://<ECS公网IP>:8000` 能打开青白配色的页面
- [ ] 上传一段音频 → 选 TD-PSOLA / PV-TSM → 选 U{2,3} / U{3,5} → 出匿名音频
- [ ] 双播放器能试听，对比图正常显示
- [ ] 指标卡片有 F0、身份相似度、时长
- [ ] 重启 ECS 后容器自动起来（`--restart unless-stopped`）
- [ ] 截图存档：首页 + 一次完整处理的结果

## 8. 公网访问与文档

- 部署完成后把 `http://<ECS公网IP>:8000` 填进 README 顶部；
- 课程要求「权重上传云盘并在 README 声明链接」：把 `speaker-anon-data-v1` 的 14 个 Release 资产
  或 `models/`（226 MB）传到百度网盘，在 README 里补一行链接。
