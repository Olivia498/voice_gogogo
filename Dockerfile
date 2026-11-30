# 说话人匿名化演示（SPSC 2022 复现）
# 构建：docker build -t speaker-anon .
# 运行：docker run -p 7860:7860 -v %cd%/models:/app/models speaker-anon
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_ENDPOINT=https://hf-mirror.com \
    HF_HUB_DISABLE_SYMLINKS_WARNING=1

# torch 运行时需要 libgomp
RUN apt-get update \
 && apt-get install -y --no-install-recommends libgomp1 \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# 先装 CPU 版 torch（Linux 默认轮子会拉 2.5 GB 的 CUDA 依赖，务必指定 cpu 源）
RUN pip install torch==2.15.0 torchaudio==2.11.1 \
        --index-url https://download.pytorch.org/whl/cpu

COPY requirements.txt requirements.lock ./
RUN pip install -r requirements.txt

COPY app.py setup.ps1 ./
COPY src ./src
COPY scripts ./scripts
COPY docs ./docs

# 模型权重 226 MB：镜像里带一份，也可以运行时用 -v 挂载覆盖
COPY models ./models

EXPOSE 7860
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s \
    CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:7860',timeout=4)" || exit 1

CMD ["python", "app.py", "--host", "0.0.0.0", "--port", "7860"]
