"""把 MATLAB 产物的绝对路径 manifest 转成可移植版本，写进仓库 manifests/。

组员 clone 仓库后拿到的是相对路径，配合 Release 里下载的数据包即可直接跑。

    python scripts/make_manifests.py --root D:\\datasets --out manifests
"""
from __future__ import annotations

import argparse
import csv
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]

CONFIGS = [
    # (config 名, 语料目录名, 方法, 说明)
    ("libri-matlab-pv", "librispeech-wav", "pv", "MATLAB 官方 PV（无相位锁定）"),
    ("libri-matlab-pvlock", "librispeech-wav", "pv-lock", "MATLAB PV + identity phase locking"),
    ("libri-matlab-wsola", "librispeech-wav", "wsola", "MATLAB WSOLA（论文的时域方案）"),
    ("vctk-matlab-pv", "vctk-wav", "pv", "MATLAB 官方 PV（无相位锁定）"),
    ("vctk-matlab-pvlock", "vctk-wav", "pv-lock", "MATLAB PV + identity phase locking"),
    ("vctk-matlab-wsola", "vctk-wav", "wsola", "MATLAB WSOLA（时域，工具箱实现）"),
    ("libri-psola", "librispeech-wav", "td-psola", "原生 TD-PSOLA（Praat/parselmouth）"),
    ("vctk-psola", "vctk-wav", "td-psola", "原生 TD-PSOLA（Praat/parselmouth）"),
    ("vctk-pv23s", "vctk-wav", "pv", "MATLAB PV ±2-3（论文变调设置）"),
    ("vctk-pv35s", "vctk-wav", "pv", "MATLAB PV ±3-5（论文变调设置）"),
    ("vctk-psola23s", "vctk-wav", "td-psola", "TD-PSOLA ±2-3（论文变调设置）"),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=r"D:\datasets")
    ap.add_argument("--out", default=str(ROOT / "manifests"))
    args = ap.parse_args()

    root = pathlib.Path(args.root)
    outdir = pathlib.Path(args.out)
    outdir.mkdir(parents=True, exist_ok=True)

    index = []
    for cfg, corpus, method, desc in CONFIGS:
        src = root / cfg / "manifest.csv"
        if not src.exists():
            print(f"[skip] {cfg}: 没有 manifest.csv")
            continue

        rows = []
        with open(src, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                rows.append({
                    "utt_id": r["utt_id"],
                    "speaker": r["speaker"],
                    "semitones": r["semitones"],
                    "method": r["method"],
                    # 相对路径：数据包根目录下的布局
                    "orig_rel": f"corpora/{corpus}/{r['utt_id']}.wav",
                    "anon_rel": f"anonymized/{cfg}/{r['utt_id']}.wav",
                })

        dst = outdir / f"{cfg}.csv"
        with open(dst, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)

        n_semi = {}
        for r in rows:
            n_semi[r["semitones"]] = n_semi.get(r["semitones"], 0) + 1
        index.append({
            "config": cfg,
            "corpus": corpus,
            "method": method,
            "description": desc,
            "n_utts": len(rows),
            "semitones_hist": dict(sorted(n_semi.items())),
            "manifest": f"manifests/{cfg}.csv",
        })
        print(f"[ok] {cfg}: {len(rows)} 条 -> {dst.name}")

    (outdir / "index.json").write_text(
        json.dumps({"layout": {
            "corpora/<corpus>/<utt_id>.wav": "原始音频（16 kHz 单声道）",
            "anonymized/<config>/<utt_id>.wav": "MATLAB TSM Toolbox 生成的匿名音频",
            "manifests/<config>.csv": "utt_id,speaker,semitones,method,orig_rel,anon_rel",
        }, "configs": index}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n写出 {len(index)} 个 manifest -> {outdir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
