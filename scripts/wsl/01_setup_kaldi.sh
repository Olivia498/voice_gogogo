#!/usr/bin/env bash
# 在 WSL (Ubuntu 22.04) 里编译 Kaldi —— 已包含本项目踩过的所有坑的修复
#
#   bash scripts/wsl/01_setup_kaldi.sh
#
# 预计 60~90 分钟（18 核）。产物：~/kaldi，可直接被 VPC2020 recipe 复用。
set -euo pipefail
export LANG=C
export DEBIAN_FRONTEND=noninteractive

echo "== 0/6 修 MTU（否则 WSL 里访问 GitHub 会报 GnuTLS recv error） =="
ip link set dev eth0 mtu 1400 2>/dev/null || true
ip link show eth0 | head -1

echo "== 1/6 apt 换清华源并装依赖 =="
sed -i 's|http://archive.ubuntu.com/ubuntu/|https://mirrors.tuna.tsinghua.edu.cn/ubuntu/|g;
        s|http://security.ubuntu.com/ubuntu/|https://mirrors.tuna.tsinghua.edu.cn/ubuntu/|g' \
    /etc/apt/sources.list
apt-get update -qq
apt-get install -y -qq \
    build-essential gfortran cmake git sox libsndfile1-dev zlib1g-dev \
    libatlas-base-dev python3 python3-pip unzip wget curl automake autoconf \
    libtool subversion libssl-dev pkg-config flac

echo "== 2/6 克隆 Kaldi（GitHub 在国内很慢，优先 Gitee 镜像） =="
cd ~
if [ ! -d kaldi ]; then
    git clone --depth 1 https://gitee.com/mirrors/Kaldi.git kaldi 2>/dev/null \
      || git clone --depth 1 https://github.com/kaldi-asr/kaldi.git kaldi
fi
echo "   $(du -sh ~/kaldi | cut -f1)  $(cd ~/kaldi && git log --oneline -1)"

echo "== 3/6 预下载 Kaldi 的依赖包（官方 Makefile 的下载常被截断） =="
cd ~/kaldi/tools
GH=https://ghfast.top
fetch() {  # fetch <目标文件> <github 路径>
    local tgt=$1 gh=$2
    [ -s "$tgt" ] && gzip -t "$tgt" 2>/dev/null && { echo "   [cached] $tgt"; return 0; }
    rm -f "$tgt"
    for base in "$GH" "https://gh-proxy.com" ""; do
        if curl -fsSL --connect-timeout 15 --max-time 180 -o "$tgt" "$base/$gh"; then
            if gzip -t "$tgt" 2>/dev/null; then echo "   [ok] $tgt"; return 0; fi
        fi
    done
    echo "   [warn] $tgt 下载失败，交给 make 自己处理"; rm -f "$tgt"; return 1
}
fetch cub-1.8.0.tar.gz            "https://github.com/NVlabs/cub/archive/refs/tags/1.8.0.tar.gz"
fetch sctk-20159b5.tar.gz         "https://github.com/usnistgov/SCTK/archive/20159b5.tar.gz"

# sph2pipe：官方源可用，但内部目录名和 Kaldi 期望的不一致，需要重打包
if [ ! -d sph2pipe-2.5 ] && ! gzip -t sph2pipe-2.5.tar.gz 2>/dev/null; then
    rm -f sph2pipe-2.5.tar.gz
    curl -fsSL --retry 5 --retry-all-errors --max-time 180 \
         -o sph2pipe-2.5.tar.gz https://www.openslr.org/resources/3/sph2pipe_v2.5.tar.gz || true
fi
if [ -s sph2pipe-2.5.tar.gz ] && ! tar -tzf sph2pipe-2.5.tar.gz >/dev/null 2>&1; then
    rm -f sph2pipe-2.5.tar.gz
fi

echo "== 4/6 编译 tools（串行，-j 会跳过部分步骤） =="
make > /tmp/kaldi_tools_build.log 2>&1 || true
if [ ! -x sph2pipe_v2.5/sph2pipe ]; then
    echo "   手动编译 sph2pipe"
    cd sph2pipe_v2.5 2>/dev/null && gcc -O2 -o sph2pipe sph2pipe.c file_headers.c shorten_x.c -lm && cd ..
fi
for f in openfst/bin/fstinfo sctk/bin/sclite sph2pipe_v2.5/sph2pipe cub/cub/cub.cuh; do
    [ -e "$f" ] && echo "   OK   $f" || echo "   MISS $f"
done

echo "== 5/6 编译 src（约 45 分钟） =="
cd ~/kaldi/src
if [ ! -f kaldi.mk ]; then
    ./configure --shared --use-cuda=no --mathlib=ATLAS
    make depend -j"$(nproc)"
fi
make -j"$(nproc)"

echo "== 6/6 验证 =="
ls -l featbin/compute-mfcc-feats ivectorbin/ivector-extract ivectorbin/compute-eer 2>/dev/null
echo "KALDI_OK  （二进制数：$(find ~/kaldi/src -maxdepth 2 -type f -executable | wc -l)）"
cat <<'EOF'

下一步：
  export KALDI_ROOT=~/kaldi
  export PATH=$KALDI_ROOT/src/featbin:$KALDI_ROOT/src/ivectorbin:$KALDI_ROOT/tools/openfst/bin:$PATH
EOF
