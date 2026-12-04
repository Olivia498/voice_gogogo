#!/usr/bin/env bash
# 在 WSL 里装 VPC2020 recipe 的 Python 环境与子模块（Kaldi 复用 01 脚本编译好的）
#
#   bash scripts/wsl/02_setup_vpc2020.sh
#
# 预计 20~40 分钟。产物：~/vpc2020（含 venv、env.sh、baseline 脚本）
set -euo pipefail
export LANG=C
export DEBIAN_FRONTEND=noninteractive
ip link set dev eth0 mtu 1400 2>/dev/null || true

echo "== 1/5 克隆 VPC2020 =="
cd ~
if [ ! -d vpc2020 ]; then
    git clone --depth 1 \
        https://github.com/Voice-Privacy-Challenge/Voice-Privacy-Challenge-2020.git vpc2020 \
      || { echo "GitHub 不通，改用代理"; git clone --depth 1 \
             https://ghfast.top/https://github.com/Voice-Privacy-Challenge/Voice-Privacy-Challenge-2020.git vpc2020; }
fi
cd ~/vpc2020
echo "   $(du -sh . | cut -f1)"

echo "== 2/5 复用已编译的 Kaldi（软链，不重复编译） =="
if [ -L kaldi ]; then rm kaldi; elif [ -d kaldi ]; then rmdir kaldi 2>/dev/null || true; fi
ln -sfn ~/kaldi kaldi
ls -l kaldi

echo "== 3/5 逐个克隆子模块（git submodule update 容易卡死） =="
clone_one() {
    local name=$1 url=$2
    if [ -n "$(ls -A "$name" 2>/dev/null | grep -v '^\.git$' || true)" ]; then
        echo "   [skip] $name"; return 0
    fi
    rm -rf "$name"
    for i in 1 2 3; do
        if timeout 300 git clone --depth 1 "$url" "$name" 2>/dev/null && [ -n "$(ls -A "$name")" ]; then
            echo "   [ok] $name ($(du -sh $name | cut -f1))"; return 0
        fi
        echo "   [$name] 第 $i 次失败，重试"; sleep 3
    done
    echo "   [FAIL] $name  —— 可稍后重跑本脚本，已完成的会跳过"
    return 1
}
clone_one anonymization_metrics https://gitlab.inria.fr/magnet/anonymization_metrics.git || true
clone_one cllr                  https://gitlab.eurecom.fr/nautsch/cllr.git || true
clone_one zebra                 https://gitlab.eurecom.fr/nautsch/zebra.git || true
clone_one nii_scripts           https://github.com/nii-yamagishilab/project-CURRENNT-scripts || true
clone_one nii                   https://github.com/nii-yamagishilab/project-CURRENNT-public || true

echo "== 4/5 Python 3.8 环境（Miniconda 走清华镜像） =="
if [ ! -d venv ]; then
    curl -fsSL --retry 3 -o mc.sh \
        https://mirrors.tuna.tsinghua.edu.cn/anaconda/miniconda/Miniconda3-py38_4.10.3-Linux-x86_64.sh
    bash mc.sh -b -p venv
fi
# shellcheck disable=SC1091
. venv/bin/activate
pip config set global.index-url https://pypi.tuna.tsinghua.edu.cn/simple >/dev/null
pip install -q --upgrade pip

# 说明：requirements.txt 里锁的 numba 0.48 在新内核上会段错误，
# 这里直接装一套 py38 可用的较新组合（API 兼容 VPC 脚本）
pip install -q numpy==1.24.4 scipy==1.10.1 pandas==1.5.3 matplotlib==3.7.5 \
    numba==0.58.1 llvmlite==0.41.1 librosa==0.10.1 scikit-learn==1.3.2 \
    seaborn==0.12.2 soundfile==0.12.1 kaldiio==2.15.1 tabulate tikzplotlib
python -c "import numpy,librosa,kaldiio;print('   numpy',numpy.__version__,'librosa',librosa.__version__)"

echo "== 5/5 写 env.sh 并打跳过标记（CURRENNT 基线本复现不需要） =="
cat > env.sh <<'EOF'
export KALDI_ROOT=/root/kaldi
export PATH=$KALDI_ROOT/src/bin:$KALDI_ROOT/src/featbin:$KALDI_ROOT/src/ivectorbin:$KALDI_ROOT/src/latbin:$KALDI_ROOT/src/nnet3bin:$KALDI_ROOT/src/decoderbin:$KALDI_ROOT/tools/openfst/bin:$PATH
export LD_LIBRARY_PATH=$KALDI_ROOT/src/lib:$KALDI_ROOT/tools/openfst/lib:${LD_LIBRARY_PATH:-}
export PYTHONPATH=/root/vpc2020/nii/pyTools:/root/vpc2020/nii_scripts:${PYTHONPATH:-}
export LC_ALL=C.UTF-8
EOF
for m in .done-venv .done-kaldi-tools .done-kaldi-src .done-netcdf .done-boost .done-flac .done-nii; do touch "$m"; done

echo
echo "VPC2020_OK"
echo "用法： source ~/vpc2020/env.sh && source ~/vpc2020/venv/bin/activate"
echo "注意： baseline 用的预训练模型和官方 trial 列表需要向 VPC 组织者申请（邮件见 docs/handoff_kaldi.md）"
