#!/usr/bin/env bash
# 华为云 ECS（Ubuntu 22.04）一键部署
#
#   bash scripts/deploy_huawei.sh              # 代码已在 /root/speaker-anon
#   APP_DIR=/root/voice_gogogo bash scripts/deploy_huawei.sh
#
# 前提：安全组入方向已放通 8000（控制台 -> 安全组 -> 添加规则 -> TCP 8000）。
set -euo pipefail
export LANG=C

APP_DIR=${APP_DIR:-/root/speaker-anon}
PORT=${PORT:-8000}

echo "== 1/5 安装 Docker =="
if ! command -v docker >/dev/null 2>&1; then
  apt-get update -qq
  apt-get install -y -qq docker.io git
fi
systemctl enable --now docker >/dev/null 2>&1 || true
docker --version

echo "== 2/5 检查代码目录 =="
[ -f "$APP_DIR/Dockerfile" ] || { echo "找不到 $APP_DIR/Dockerfile"; exit 1; }
cd "$APP_DIR"

echo "== 3/5 构建镜像（首次 8~15 分钟：torch + 模型 226 MB） =="
if docker compose version >/dev/null 2>&1; then
  docker compose up -d --build
else
  docker build -t speaker-anon .
  docker rm -f sa >/dev/null 2>&1 || true
  docker run -d --restart unless-stopped -p "$PORT:$PORT" --name sa speaker-anon
fi

echo "== 4/5 放通本机防火墙（云安全组还需在控制台放通 8000） =="
command -v ufw >/dev/null 2>&1 && ufw allow "$PORT"/tcp >/dev/null 2>&1 || true

echo "== 5/5 等待并验证 =="
for i in $(seq 1 40); do
  if curl -fsS --max-time 3 "http://127.0.0.1:$PORT/api/meta" >/dev/null 2>&1; then
    echo "服务已就绪"
    break
  fi
  sleep 3
done
curl -fsS "http://127.0.0.1:$PORT/api/meta" || { echo "健康检查失败，看日志：docker logs sa"; exit 1; }

PUBIP=$(curl -fsS --max-time 5 https://ifconfig.me 2>/dev/null || echo "<ECS公网IP>")
echo
echo "部署完成：http://$PUBIP:$PORT"
echo "常用命令： docker logs -f sa   |   docker restart sa   |   docker compose down"
