"""试听/试跑脚本：把几条音频跑一遍匿名化，出音频 + 对比图 + 快速指标。

    # 用模型自带的两个示例
    python scripts/demo.py

    # 跑自己的文件或整个文件夹
    python scripts/demo.py -i D:\\audio\\a.wav D:\\audio\\b.flac
    python scripts/demo.py -i D:\\audio\\clips --methods pv-tsm

    # 固定移调 3 个半音（不随机），只看效果
    python scripts/demo.py -s 3 --no-eval
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import time

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src import anonymize as anon          # noqa: E402
from src import dsp, evaluate, visualize    # noqa: E402

AUDIO_EXT = {".wav", ".flac", ".mp3", ".ogg", ".m4a"}


def collect_inputs(args) -> list[pathlib.Path]:
    if not args.input:
        defaults = sorted((ROOT / "models" / "ecapa").glob("example*.*"))
        return [p for p in defaults if p.suffix.lower() in AUDIO_EXT]

    out: list[pathlib.Path] = []
    for raw in args.input:
        p = pathlib.Path(raw)
        if p.is_dir():
            out.extend(sorted(q for q in p.rglob("*") if q.suffix.lower() in AUDIO_EXT))
        elif p.is_file():
            out.append(p)
        else:
            print(f"[warn] 跳过不存在的路径：{p}")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="说话人匿名化：试听/试跑")
    ap.add_argument("-i", "--input", nargs="*", help="音频文件或文件夹（默认模型自带示例）")
    ap.add_argument("-m", "--methods", default="both",
                    choices=["both", "all", "pv-tsm", "td-psola", "td-sola"],
                    help="both=论文两种；all=再加上 SOLA 对照")
    ap.add_argument("-s", "--semitones", default="auto",
                    help="固定半音数（如 3 / -2），或 auto 按论文随机")
    ap.add_argument("--span", default="23", choices=list(anon.SEMITONE_RANGES),
                    help="随机范围：23 → U{2,3}，35 → U{3,5}（论文 4.2）")
    ap.add_argument("--seed", type=int, default=2022)
    ap.add_argument("-o", "--outdir", default=str(ROOT / "outputs" / "demo"))
    ap.add_argument("--sr", type=int, default=16000)
    ap.add_argument("--no-plot", action="store_true")
    ap.add_argument("--no-listen", action="store_true", help="不生成拼接试听文件")
    ap.add_argument("--no-eval", action="store_true", help="跳过 ECAPA / Whisper（快很多）")
    args = ap.parse_args()

    files = collect_inputs(args)
    if not files:
        print("没有找到可处理的音频。用 -i 指定文件或目录。")
        return 1

    if args.methods == "both":
        methods = ["pv-tsm", "td-psola"]
    elif args.methods == "all":
        methods = ["pv-tsm", "td-psola", "td-sola"]
    else:
        methods = [args.methods]
    rng = np.random.default_rng(args.seed)
    outroot = pathlib.Path(args.outdir)
    outroot.mkdir(parents=True, exist_ok=True)

    print(f"输入 {len(files)} 条 | 方法 {methods} | 采样率 {args.sr} | "
          f"移调 {'随机 U' + args.span if args.semitones == 'auto' else args.semitones} | seed {args.seed}")
    print("=" * 96)

    records = []
    for path in files:
        stem = path.stem
        item_dir = outroot / stem
        item_dir.mkdir(parents=True, exist_ok=True)

        x, sr = dsp.load_audio(path, sr=args.sr)
        dur = len(x) / sr
        dsp.save_audio(item_dir / f"{stem}_orig.wav", x, sr)

        rec = {"source": str(path), "stem": stem, "sr": sr,
               "duration_s": round(dur, 3), "methods": {}}

        f0_orig = visualize.median_f0(x, sr)

        # 原始语音的身份/内容基准（只算一次）
        emb_orig = text_orig = None
        if not args.no_eval:
            emb_orig = evaluate.embed(x, sr)
            text_orig = evaluate.transcribe(item_dir / f"{stem}_orig.wav")

        ys: dict[str, np.ndarray] = {}
        for method in methods:
            n = int(args.semitones) if args.semitones != "auto" else anon.sample_semitones(rng, args.span)
            y, info = anon.anonymize(x, sr, method=method, semitones=n)
            wav_path = item_dir / f"{stem}_{method}.wav"
            dsp.save_audio(wav_path, y, sr)

            f0_anon = visualize.median_f0(y, sr)
            ratio = (f0_anon / f0_orig) if f0_orig and np.isfinite(f0_orig) else float("nan")

            entry = {**info,
                     "out": str(wav_path),
                     "duration_out_s": round(len(y) / sr, 3),
                     "f0_median_orig": round(f0_orig, 2),
                     "f0_median_anon": round(f0_anon, 2),
                     "f0_ratio": round(float(ratio), 4) if np.isfinite(ratio) else None,
                     "f0_ratio_expected": round(info["alpha"], 4)}

            if not args.no_eval:
                emb_a = evaluate.embed(y, sr)
                entry["speaker_cos"] = round(evaluate.cosine(emb_orig, emb_a), 4)
                text_a = evaluate.transcribe(wav_path)
                entry["transcript_orig"] = text_orig
                entry["transcript_anon"] = text_a
                entry["wer"] = round(evaluate.wer(text_orig or "", text_a), 4)

            if not args.no_plot:
                png = item_dir / f"{stem}_{method}_compare.png"
                visualize.plot_comparison(
                    x, y, sr, png,
                    title=f"{stem} · {method} · {n:+d} semitones",
                    semitones=n,
                )
                entry["plot"] = str(png)

            rec["methods"][method] = entry
            records.append({"file": stem, **entry})
            ys[method] = y

            cos_s = f"{entry['speaker_cos']:.3f}" if "speaker_cos" in entry else "  -  "
            wer_s = f"{entry['wer']:.3f}" if "wer" in entry else "  -  "
            print(f"{stem:<12} {method:<9} n={n:+d}  "
                  f"F0 {f0_orig:6.1f}→{f0_anon:6.1f}Hz (×{ratio:.3f}/×{info['alpha']:.3f})  "
                  f"ECAPA cos {cos_s}  WER {wer_s}  {info['elapsed_ms']:.0f}ms")

        if not args.no_eval:
            print(f"{'':12} 原文：{text_orig!r}")
            for method in methods:
                print(f"{'':12} {method:<9}：{rec['methods'][method]['transcript_anon']!r}")

        if not args.no_listen:
            gap = np.zeros(int(0.35 * sr), dtype=np.float32)
            parts = [x, gap]
            for method in methods:
                parts += [ys[method], gap]
            listen = item_dir / f"{stem}_listen.wav"
            dsp.save_audio(listen, np.concatenate(parts), sr)
            rec["listen"] = str(listen)
            print(f"{'':12} 试听：{listen.name}（原始 → " + " → ".join(methods) + "）")
        print("-" * 96)

    meta = outroot / "meta.json"
    meta.write_text(json.dumps({"seed": args.seed, "span": args.span,
                                "methods": methods, "files": records},
                               ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"输出目录：{outroot}")
    print(f"元数据  ：{meta}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
