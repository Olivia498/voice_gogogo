#!/usr/bin/env bash
# 用 LibriSpeech（train-clean-100）训练一个 Kaldi x-vector 模型，作为 ASV 评测器。
#
#   bash scripts/kaldi/train_xvector_libri.sh
#
# 说明：VPC2020 官方的 ASV_eval 是用 VoxCeleb1+2（约 300 GB）训练的，拿不到；
# 这里用 LibriSpeech 100 小时训练一个同结构的 x-vector，**训练数据不同**，
# 因此 EER 绝对值不能和论文/官方模型直接比，但足以做"方法间相对比较"。
set -euo pipefail
export LANG=C
export KALDI_ROOT=${KALDI_ROOT:-$HOME/kaldi}
WORK=${WORK:-$KALDI_ROOT/egs/libri_xvec/v1}   # 必须是 egs/<corpus>/<ver> 层级，path.sh 靠相对路径找 tools
RECIPE=$KALDI_ROOT/egs/voxceleb/v2
DATA_SRC=${DATA_SRC:-/mnt/d/datasets/librispeech-train100}   # 28k 条 wav

echo "== 1/5 准备 recipe 副本并关掉 GPU =="
rm -rf "$WORK"
mkdir -p "$WORK"
cd "$WORK"
for d in steps utils conf local sid; do
    [ -d "$d" ] || cp -rL "$RECIPE/$d" .
done
[ -f path.sh ] || cp "$RECIPE/path.sh" .
[ -f cmd.sh ]  || cp "$RECIPE/cmd.sh" .
# 没有 GPU，且把 egs 重复次数调小以缩短时间
sed -i 's/--use-gpu=true/--use-gpu=false/' local/nnet3/xvector/run_xvector.sh
sed -i 's/--num-repeats 50/--num-repeats 3/'   local/nnet3/xvector/run_xvector.sh
grep -n 'use-gpu\|num-repeats' local/nnet3/xvector/run_xvector.sh | head -3

# shellcheck disable=SC1091
. ./path.sh
# 本机没有 SGE，全部用 run.pl
. ./cmd.sh
export train_cmd="run.pl"
export cuda_cmd="run.pl"
export decode_cmd="run.pl"

echo "== 2/5 生成 Kaldi data 目录 =="
if [ ! -f data/train/wav.scp ]; then
    python3 - "$DATA_SRC" data/train <<'PY'
import sys, pathlib
src, out = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
wavs = sorted(src.glob("*.wav"))
spk2u = {}
with open(out / "wav.scp", "w") as f:
    for w in wavs:
        uid = w.stem
        spk = uid.split("-")[0]
        f.write(f"{uid} {w}\n")
        spk2u.setdefault(spk, []).append(uid)
with open(out / "utt2spk", "w") as f:
    for spk, us in spk2u.items():
        for u in us:
            f.write(f"{u} {spk}\n")
with open(out / "spk2utt", "w") as f:
    for spk in sorted(spk2u):
        f.write(f"{spk} {' '.join(sorted(spk2u[spk]))}\n")
print(f"{len(wavs)} utts / {len(spk2u)} speakers")
PY
fi

echo "== 3/5 MFCC + VAD =="
if [ ! -f data/train/feats.scp ]; then
    steps/make_mfcc.sh --mfcc-config conf/mfcc.conf --nj 16 --cmd "$train_cmd" \
        data/train exp/make_mfcc mfcc
    sid/compute_vad_decision.sh --nj 16 --cmd "$train_cmd" \
        data/train exp/make_vad mfcc
    utils/fix_data_dir.sh data/train
fi

echo "== 4/5 训练 x-vector（CPU，约 2~4 小时） =="
local/nnet3/xvector/run_xvector.sh --stage 6 --train-stage 0 \
    --data data/train \
    --nnet-dir exp/xvector_nnet_1a \
    --egs-dir exp/xvector_nnet_1a/egs

echo "== 5/5 完成 =="
ls -l exp/xvector_nnet_1a/final.raw exp/xvector_nnet_1a/extracted_embeddings 2>/dev/null || true
echo "XVECTOR_OK"
