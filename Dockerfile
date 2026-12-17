# 说话人匿名化演示（SPSC 2022 复现）
# 构建：docker build -t speaker-anon .
# 运行：docker run -d --restart unless-stopped -p 8000:8000 --name sa speaker-anon
#       浏览器打开 http://<服务器IP>:8000
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple \
    HF_ENDPOINT=https://hf-mirror.com \
    HF_HUB_DISABLE_SYMLINKS_WARNING=1

# torch 运行时需要 libgomp；Debian 源换华为云镜像（国内直连 deb.debian.org 会超时）
RUN sed -i 's|deb.debian.org|mirrors.huaweicloud.com|g' /etc/apt/sources.list.d/debian.sources \
 && apt-get update \
 && apt-get install -y --no-install-recommends libgomp1 \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# 先装 CPU 版 torch（Linux 默认轮子会拉 2.5 GB 的 CUDA 依赖，务必指定 cpu 源）
# 显式锁 +cpu 版本，其余依赖走清华源（files.pythonhosted.org 在华为云上偶发超时）
RUN pip install --timeout 120 --retries 10 \
        torch==2.15.0+cpu torchaudio==2.11.1+cpu \
        --index-url https://download.pytorch.org/whl/cpu \
        --extra-index-url https://pypi.tuna.tsinghua.edu.cn/simple

COPY requirements.txt requirements.lock ./
RUN pip install -r requirements.txt

COPY app.py setup.ps1 ./
COPY src ./src
COPY scripts ./scripts
COPY docs ./docs
COPY web ./web

# 模型权重 226 MB 不在 git 里（.gitignore），构建时从镜像站下载；
# 下载失败不阻断构建（页面仍可用，只是没有身份相似度指标），运行时可以 -v 挂载 models 补齐
RUN python scripts/fetch_models.py || echo "模型下载失败：运行时请挂载 models/"

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s \
    CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/api/meta',timeout=4)" || exit 1

CMD ["python", "web/server.py", "--host", "0.0.0.0", "--port", "8000"]
