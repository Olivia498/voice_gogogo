#!/usr/bin/env bash
# speaker-anon 一键安装（Linux / macOS）
#   bash setup.sh
set -euo pipefail
cd "$(dirname "$0")"

MIRROR="${PIP_INDEX_URL:-https://pypi.tuna.tsinghua.edu.cn/simple}"
export HF_ENDPOINT="${HF_ENDPOINT:-https://hf-mirror.com}"
export HF_HUB_DISABLE_SYMLINKS_WARNING=1

echo "==> 找 Python 3.12"
PY=""
for c in python3.12 python3 python; do
  if command -v "$c" >/dev/null 2>&1; then
    v="$("$c" -c 'import sys;print(f"{sys.version_info[0]}.{sys.version_info[1]}")')"
    if [ "$v" = "3.12" ]; then PY="$c"; break; fi
  fi
done
if [ -z "$PY" ]; then
  echo "找不到 Python 3.12。Ubuntu: sudo apt install python3.12 python3.12-venv"
  echo "macOS: brew install python@3.12"
  exit 1
fi
echo "    using $PY"

echo "==> 建虚拟环境"
[ -d .venv ] || "$PY" -m venv .venv
# shellcheck disable=SC1091
. .venv/bin/activate

echo "==> 安装依赖（CPU 版 torch 走官方 cpu 源，避免拉 2.5 GB CUDA）"
pip install -q -U pip -i "$MIRROR"
pip install -q torch==2.15.0 torchaudio==2.11.1 --index-url https://download.pytorch.org/whl/cpu \
  || echo "   [warn] torch CPU 源失败，退回默认源"
pip install -q -r requirements.txt -i "$MIRROR"

echo "==> 下载模型权重（约 230 MB）"
python scripts/01_data/fetch_models.py || echo "   [warn] 模型下载未完成，稍后重跑 scripts/01_data/fetch_models.py"

echo "==> 环境自检"
python scripts/06_env/check_env.py

echo
echo "完成。启动界面："
echo "  source .venv/bin/activate && python app.py"
