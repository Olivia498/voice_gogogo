"""把本项目的 PV-TSM / TD-PSOLA 接进 VoicePrivacy 2020 的匿名化接口。

VPC 的 B2 基线用 ``local/anon/anonymise_dir_mcadams.py --data_dir=... --anon_suffix=...``，
输出到 ``<data_dir><anon_suffix>/wav/<utt>/<utt>.wav``，然后把 ``wav.scp`` 改写成
sox 管道。本脚本保持同样的签名，所以只要把 ``run.sh`` 里第 12–14 行换成本脚本，
整条官方评测链路（ASV_eval / ASR_eval / trial 列表）就直接跑我们的方法。

用法（在 WSL 的 VPC baseline 目录下）::

    python local/anon/anonymise_dir_tsm.py \
        --data_dir=data/libri_dev --anon_suffix=_anon_tsm \
        --method=td-psola --span=23 --seed=2022

设计要点
--------
* 采样率统一 16 kHz（VPC 的 ASV_eval/ASR_eval 都按 16 kHz 训练）；
* 每句的移调半音数由 ``(seed, utt_id)`` 派生 ⇒ 可复现，且记录进 meta.json；
* 写 PCM16（VPC 的评测脚本按 16-bit 读），文件名与 utt id 严格一致。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import sys

import numpy as np

# 允许从 VPC baseline 目录直接运行：把本仓库的根目录塞进 sys.path
_HERE = pathlib.Path(__file__).resolve()
for _cand in (_HERE.parents[1], _HERE.parents[2],
              pathlib.Path("/mnt/d/yyy/voice_gogogo"),
              pathlib.Path("/mnt/d/yyy/voice_gogogo/scripts").parent):
    if (_cand / "src" / "anonymize.py").is_file():
        sys.path.insert(0, str(_cand))
        break
else:                                        # pragma: no cover
    sys.exit("找不到 voice_gogogo 的 src/ 目录，请用 --repo 指定")

from src import dsp                     # noqa: E402
from src import anonymize as anon       # noqa: E402


def utt_rng(seed: int, utt: str) -> np.random.Generator:
    """(seed, utt) -> 可复现的随机源。

    与 `scripts/evaluate_vpc.py` 用同一个派生式（seed + crc32(utt_id)），
    这样离线评测和官方评测给同一句抽到同一个半音数。
    """
    import zlib

    return np.random.default_rng([seed, zlib.crc32(utt.encode())])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data_dir", required=True)
    ap.add_argument("--anon_suffix", default="_anon_tsm")
    ap.add_argument("--method", default="td-psola", choices=list(anon.METHODS))
    ap.add_argument("--span", default="23", choices=list(anon.SEMITONE_RANGES))
    ap.add_argument("--seed", type=int, default=2022)
    ap.add_argument("--limit", type=int, default=0, help="只处理前 N 句（调试用）")
    args = ap.parse_args()

    data_dir = pathlib.Path(args.data_dir)
    out_dir = pathlib.Path(str(data_dir) + args.anon_suffix)
    (out_dir / "wav").mkdir(parents=True, exist_ok=True)

    wav_scp = data_dir / "wav.scp"
    if not wav_scp.is_file():
        sys.exit(f"missing {wav_scp}")

    utts = []
    # utf-8-sig：Kaldi 的 wav.scp 可能是 Windows 侧生成的、带 BOM 的 UTF-8，
    # 直接按 utf-8 读会把 BOM 混进第一个 utt id（实测踩过）
    for line in wav_scp.read_text(encoding="utf-8-sig").splitlines():
        if not line.strip():
            continue
        utt, path = line.split(maxsplit=1)
        utts.append((utt, path.strip()))
    if args.limit:
        utts = utts[: args.limit]

    meta = {"method": args.method, "span": args.span, "seed": args.seed,
            "engine": anon.ENGINE[args.method], "utts": {}}

    new_lines = []
    for i, (utt, path) in enumerate(utts, 1):
        x, sr = dsp.load_audio(path, dsp.SR)
        rng = utt_rng(args.seed, utt)
        n = anon.sample_semitones(rng, args.span)

        y, info = anon.anonymize(x, sr, method=args.method, semitones=n)
        y = np.asarray(y, dtype=np.float32)
        peak = float(np.max(np.abs(y))) if y.size else 0.0
        if peak > 0.999:                       # 防削波，只调增益
            y = y / peak * 0.99

        out_wav = out_dir / "wav" / utt / f"{utt}.wav"
        out_wav.parent.mkdir(parents=True, exist_ok=True)
        dsp.save_audio(out_wav, y, sr)

        meta["utts"][utt] = {"semitones": n, "alpha": info["alpha"],
                             "samples": int(len(y)), "src": path}
        new_lines.append(f"{utt} sox {out_wav} -t wav -R -b 16 - |")

        if i % 50 == 0 or i == len(utts):
            print(f"{i}/{len(utts)}", flush=True)

    (out_dir / "wav.scp").write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    for name in ("utt2spk", "spk2utt", "text", "segments"):
        src = data_dir / name
        if src.is_file():
            (out_dir / name).write_text(src.read_text(encoding="utf-8"), encoding="utf-8")

    (out_dir / "anon_meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"done -> {out_dir}  ({len(new_lines)} utts)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
