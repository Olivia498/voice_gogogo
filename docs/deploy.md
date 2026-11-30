# 部署到华为云（ECS）

本机没有 Docker / WSL2，所以**镜像在云服务器上构建**，本地只负责跑通代码。

## 1. 买机器

| 项 | 建议 |
|---|---|
| 规格 | **2 vCPU / 4 GB** 起步（纯 CPU 推理，RTF≈0.1，够用）；要演示并发就上 4C8G |
| 镜像 | Ubuntu 22.04 LTS |
| 系统盘 | 40 GB 起（代码 + 模型 230 MB + Python 依赖约 3 GB） |
| 带宽 | 5 Mbps 按流量计费即可，演示阶段很便宜 |
| 安全组 | 放通 **7860**（Gradio）和 **22**（SSH） |

> 按量计费 2C4G 大约 ¥0.3~0.5/小时，演示一整天也就十几块。

## 2. 上传代码

本地执行（把路径换成你的密钥）：

```powershell
scp -r "C:\Users\12866\Desktop\环境＋代码\speaker-anon" root@<ECS公网IP>:/root/
```

`models\` 226 MB 一起传上去，省得云端再下载。传之前可以先排除 `.venv`（Linux 用不了）：

```powershell
robocopy "C:\Users\12866\Desktop\环境＋代码\speaker-anon" "$env:TEMP\sa" /E /XD .venv outputs __pycache__
scp -r "$env:TEMP\sa" root@<ECS公网IP>:/root/speaker-anon
```

## 3. 安装 Docker

```bash
ssh root@<ECS公网IP>
apt-get update && apt-get install -y docker.io
systemctl enable --now docker
```

## 4. 构建并运行

```bash
cd /root/speaker-anon
docker build -t speaker-anon .          # 首次约 5~10 分钟（拉 CPU 版 torch）
docker run -d --restart unless-stopped -p 7860:7860 --name sa speaker-anon
docker logs -f sa                       # 看到 "Running on local URL" 即可
```

浏览器打开 `http://<ECS公网IP>:7860`。

## 5. 不用 Docker 的备选（更省事）

```bash
cd /root/speaker-anon
apt-get install -y python3.12 python3.12-venv
python3.12 -m venv .venv
. .venv/bin/activate
pip install torch==2.15.0 torchaudio==2.11.1 --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
nohup python app.py --host 0.0.0.0 --port 7860 > server.log 2>&1 &
```

## 6. 常见问题

| 现象 | 原因 / 处理 |
|---|---|
| 浏览器打不开 | 安全组没放通 7860；或防火墙 `ufw allow 7860` |
| 首次点击很慢（10 秒） | ECAPA / Whisper 模型懒加载，第二次起是毫秒级 |
| `Killed` | 内存不足（<2 GB），换 4 GB 实例或去掉 `--wer` |
| 中文音频转写乱码 | `whisper-base.en` 只认英文，换 `small` 多语种模型 |
| 想换端口 | `docker run -p 80:7860` 然后用 `http://IP` 访问 |

## 7. 验收清单（对应评分表“部署”那 10 分）

- [ ] 公网 IP:7860 能打开页面
- [ ] 上传一段音频能出结果、能试听
- [ ] 对比图正常显示
- [ ] 重启机器后容器自动起来（`--restart unless-stopped`）
- [ ] 截图存档：页面 + 一次完整处理的结果
