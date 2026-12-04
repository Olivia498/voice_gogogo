"""导出用于控制实验的 40 句（与之前 WER 评测同一批），并生成 MATLAB 侧清单。"""
import csv
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src import data

utts = data.load_index(r"D:\datasets\librispeech-wav")
enroll, tests, pairs = data.build_trials(utts, n_test_per_spk=8, seed=2022)
subset = [t for t in tests if t.text][:40]

out = pathlib.Path(r"C:\wsl\wer_subset.txt")
with open(out, "w", encoding="utf-8") as f:
    for t in subset:
        f.write(f"{t.utt_id}\t{t.path}\t{t.text}\n")

meta = pathlib.Path(r"C:\wsl\wer_subset_meta.csv")
with open(meta, "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["utt_id", "path", "text"])
    for t in subset:
        w.writerow([t.utt_id, t.path, t.text])

print(f"写出 {len(subset)} 句 -> {out}")
