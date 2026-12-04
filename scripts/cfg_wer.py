"""对四组配置输出计算 WER 与高频能量比，判断失真来源。

    python scripts/cfg_wer.py --root D:\\datasets\\cfg_test
"""
from __future__ import annotations

import argparse
import csv
import pathlib
import sys

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src import dsp, evaluate, visualize  # noqa: E402


def hf_ratio(x: np.ndarray, sr: int = 16000, cutoff: float = 6000.0) -> float:
    """6 kHz 以上能量占比——混叠越严重，这个值越高。"""
    if len(x) < 512:
        return float("nan")
    S = np.abs(np.fft.rfft(x * np.hanning(len(x)))) ** 2
    f = np.fft.rfftfreq(len(x), 1 / sr)
    tot = S.sum()
    return float(S[f >= cutoff].sum() / tot) if tot > 0 else float("nan")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=r"D:\datasets\cfg_test")
    ap.add_argument("--meta", default=r"C:\wsl\wer_subset_meta.csv")
    args = ap.parse_args()

    rows = list(csv.DictReader(open(args.meta, encoding="utf-8")))
    print(f"子集 {len(rows)} 句")

    # 原始基线
    wer_o, hf_o, f0_o = [], [], []
    orig_cache = {}
    for i, r in enumerate(rows, 1):
        x, sr = dsp.load_audio(r["path"], 16000)
        orig_cache[r["utt_id"]] = x
        tmp = ROOT / "outputs" / "_w.wav"
        dsp.save_audio(tmp, x, sr)
        wer_o.append(evaluate.wer(r["text"].upper(), evaluate.transcribe(tmp)))
        hf_o.append(hf_ratio(x, sr))
        if i % 10 == 0:
            print(f"  原始 WER {i}/{len(rows)}", flush=True)
    tmp.unlink(missing_ok=True)

    base_wer = float(np.mean(wer_o)) * 100
    base_hf = float(np.nanmean(hf_o))
    print(f"\n原始：WER {base_wer:.2f}%  高频能量比 {base_hf:.4f}\n")

    results = {}
    for cfgdir in sorted(pathlib.Path(args.root).iterdir()):
        if not cfgdir.is_dir():
            continue
        wer, hf, f0r = [], [], []
        for i, r in enumerate(rows, 1):
            f = cfgdir / f"{r['utt_id']}.wav"
            if not f.exists():
                continue
            y, sr = dsp.load_audio(f, 16000)
            tmp = ROOT / "outputs" / "_w.wav"
            dsp.save_audio(tmp, y, sr)
            wer.append(evaluate.wer(r["text"].upper(), evaluate.transcribe(tmp)))
            hf.append(hf_ratio(y, sr))
            x = orig_cache[r["utt_id"]]
            f0a = visualize.f0_track(x, sr)[0]
            f0b = visualize.f0_track(y, sr)[0]
            if np.isfinite(np.nanmedian(f0a)) and np.isfinite(np.nanmedian(f0b)):
                f0r.append(float(np.nanmedian(f0b) / np.nanmedian(f0a)))
            if i % 10 == 0:
                print(f"  [{cfgdir.name}] {i}/{len(rows)}", flush=True)
        tmp.unlink(missing_ok=True)
        results[cfgdir.name] = {
            "wer_pct": round(float(np.mean(wer)) * 100, 2),
            "hf_ratio": round(float(np.nanmean(hf)), 4),
            "f0_ratio": round(float(np.nanmean(f0r)), 4),
            "n": len(wer),
        }

    print(f"\n{'配置':<16}{'WER %':>8}{'Δvs原始':>10}{'高频能量比':>12}{'F0比':>8}")
    print("-" * 58)
    print(f"{'原始':<16}{base_wer:>8.2f}{0:>10.2f}{base_hf:>12.4f}{1.0:>8.4f}")
    for name, r in results.items():
        print(f"{name:<16}{r['wer_pct']:>8.2f}{r['wer_pct'] - base_wer:>10.2f}"
              f"{r['hf_ratio']:>12.4f}{r['f0_ratio']:>8.4f}")

    import json

    out = pathlib.Path(args.root) / "cfg_results.json"
    out.write_text(json.dumps({"baseline": {"wer_pct": round(base_wer, 2), "hf_ratio": round(base_hf, 4)},
                               **results}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n保存 {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
