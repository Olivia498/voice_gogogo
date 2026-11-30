"""从 raw_data.zip 里展开 VCTK 的一个子集（不整体解压，省磁盘和时间）。

    python scripts/prepare_vctk.py                     # 全部说话人，每人最多 12 句
    python scripts/prepare_vctk.py --speakers 40 --per-speaker 10
    python scripts/prepare_vctk.py --zip D:\\datasets\\vctk\\raw_data.zip

输出（默认 D:\\datasets\\vctk-wav\\）：
    <utt_id>.wav   16 kHz 单声道
    index.csv      utt_id,speaker,text,duration

zip 内部结构可能是 wav48/p225/... 或 wav22/p225/... 或扁平结构，
这里按"路径里含 p<数字> 的目录"识别说话人，txt 里有同名转写就用上。
"""
from __future__ import annotations

import argparse
import csv
import io
import pathlib
import re
import sys
import zipfile

import numpy as np
import soundfile as sf

DEFAULT_ZIP = r"D:\datasets\vctk\raw_data.zip"
DEFAULT_OUT = r"D:\datasets\vctk-wav"
SPK_RE = re.compile(r"(?:^|/)(p\d{3})(?:/|$)")
SR = 16000


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip", default=DEFAULT_ZIP)
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--speakers", type=int, default=0, help="只取前 N 个说话人，0=全部")
    ap.add_argument("--per-speaker", type=int, default=12)
    args = ap.parse_args()

    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(args.zip) as z:
        names = z.namelist()
        wavs = [n for n in names if n.lower().endswith(".wav")]
        # 同名 txt 用来拿转写
        txts = {n[:-4]: n for n in names if n.lower().endswith(".txt") and "p" in n.lower()}
        print(f"zip 内 {len(wavs)} 个 wav，{len(txts)} 个 txt")

        by_spk: dict[str, list[str]] = {}
        for n in wavs:
            m = SPK_RE.search(n)
            if not m:
                continue
            by_spk.setdefault(m.group(1), []).append(n)

        speakers = sorted(by_spk)
        if args.speakers:
            speakers = speakers[: args.speakers]
        print(f"说话人 {len(by_spk)} 个，本次取 {len(speakers)} 个")

        rows = []
        for spk in speakers:
            items = sorted(by_spk[spk])[: args.per_speaker]
            for n in items:
                utt_id = pathlib.Path(n).stem
                wav_path = out / f"{utt_id}.wav"
                data, sr = sf.read(io.BytesIO(z.read(n)), dtype="float32", always_2d=False)
                if data.ndim > 1:
                    data = data.mean(axis=1)
                if sr != SR:
                    import librosa

                    data = librosa.resample(np.asarray(data, dtype=np.float32),
                                            orig_sr=sr, target_sr=SR)
                if not wav_path.exists():
                    sf.write(wav_path, data, SR, subtype="PCM_16")

                text = ""
                key = n[:-4]
                if key in txts:
                    text = z.read(txts[key]).decode("utf-8", "ignore").strip()
                rows.append((utt_id, spk, text, round(len(data) / SR, 3)))

    index = out / "index.csv"
    with open(index, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["utt_id", "speaker", "text", "duration"])
        w.writerows(rows)

    total = sum(r[3] for r in rows)
    print(f"完成：{len(rows)} 句 / {len(speakers)} 说话人 / {total/60:.1f} 分钟音频")
    print(f"  目录 {out}")
    print(f"  索引 {index}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
