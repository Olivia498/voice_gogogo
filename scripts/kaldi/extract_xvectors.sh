#!/usr/bin/env bash
# 用训练好的 x-vector 模型给一组音频提取嵌入（供 Python 打分）。
#
#   bash scripts/kaldi/extract_xvectors.sh <data_dir> <out_dir> [model]
#   bash scripts/kaldi/extract_xvectors.sh data/eval_anon exp/xvec_anon
set -euo pipefail
export LANG=C
DATA=${1:?需要 data 目录（含 wav.scp/utt2spk）}
OUT=${2:?需要输出目录}
MODEL=${3:-exp/xvector_nnet_1a/final.raw}
NJ=${NJ:-8}

. ./path.sh
. ./cmd.sh
export train_cmd="run.pl"

[ -f "$MODEL" ] || { echo "找不到模型 $MODEL"; exit 1; }

if [ ! -f "$DATA/feats.scp" ]; then
    steps/make_mfcc.sh --mfcc-config conf/mfcc.conf --nj "$NJ" --cmd "$train_cmd" \
        "$DATA" "$OUT/make_mfcc" "$OUT/mfcc"
    sid/compute_vad_decision.sh --nj "$NJ" --cmd "$train_cmd" \
        "$DATA" "$OUT/make_vad" "$OUT/mfcc"
    utils/fix_data_dir.sh "$DATA"
fi

steps/nnet3/xvector/extract_xvectors.sh --nj "$NJ" --cmd "$train_cmd" \
    --model "$MODEL" "$DATA" "$OUT"

echo "XVEC_OK $OUT/xvector.scp"
