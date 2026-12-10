#!/usr/bin/env bash
# 全量重训：LibriSpeech train-clean-100，251 说话人 / 28539 句
#
#   bash scripts/kaldi/train_full.sh            # 训练
#   bash scripts/kaldi/train_full.sh --no-train # 只重建数据目录
set -euo pipefail
export LANG=C
KALDI_ROOT=${KALDI_ROOT:-$HOME/kaldi}
W=$KALDI_ROOT/egs/libri_xvec/v1
SRC=/mnt/d/datasets/librispeech-train100
NJ=16

cd "$W"

pkill -f 'xvector' 2>/dev/null || true
sleep 1
rm -rf data/train_full mfcc_full exp/xvec_full

mkdir -p data/train_full
python3 - <<'PY'
import pathlib, collections
src = pathlib.Path("/mnt/d/datasets/librispeech-train100")
out = pathlib.Path("data/train_full")
by = collections.defaultdict(list)
for w in sorted(src.glob("*.wav")):
    by[w.stem.split("-")[0]].append(w)
spks = sorted(by)
with open(out / "wav.scp", "w") as f:
    for s in spks:
        for w in by[s]:
            f.write(f"{w.stem} {w}\n")
with open(out / "utt2spk", "w") as f:
    for s in spks:
        for w in by[s]:
            f.write(f"{w.stem} {s}\n")
with open(out / "spk2utt", "w") as f:
    for s in spks:
        f.write(f"{s} {' '.join(w.stem for w in by[s])}\n")
print("utts", sum(len(v) for v in by.values()), "spk", len(spks))
PY

. ./path.sh
. ./cmd.sh
export train_cmd="run.pl"

echo "== MFCC + VAD =="
steps/make_mfcc.sh --mfcc-config conf/mfcc.conf --nj $NJ --cmd "$train_cmd" \
    data/train_full exp/mfcc_full mfcc_full
sid/compute_vad_decision.sh --nj $NJ --cmd "$train_cmd" \
    data/train_full exp/vad_full mfcc_full
utils/fix_data_dir.sh data/train_full

echo "== 训练 x-vector（全量，约 2 小时） =="
sed -i 's/--num-repeats [0-9]*/--num-repeats 3/' local/nnet3/xvector/run_xvector.sh
sed -i 's/--frames-per-iter [0-9]*/--frames-per-iter 400000/' local/nnet3/xvector/run_xvector.sh
sed -i 's/--use-gpu=true/--use-gpu=false/' local/nnet3/xvector/run_xvector.sh

nohup local/nnet3/xvector/run_xvector.sh --stage 6 --train-stage 0 \
    --data data/train_full --nnet-dir exp/xvec_full --egs-dir exp/xvec_full/egs \
    > train_full.log 2>&1 &
echo "训练已后台启动 PID=$!"
