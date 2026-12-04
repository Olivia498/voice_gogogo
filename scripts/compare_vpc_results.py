"""比对 VPC 结果文件，判定本地复现是否对齐官方数字。

VPC 的 `results.txt` / `RESULTS_mcadams` 格式是分块文本：

    ASV-libri_dev_enrolls-libri_dev_trials_f
      EER: 8.807%
      Cllr (min/act): 0.305/42.903
      ROCCH-EER: 8.686%

本脚本按"系统名"对齐两份文件，逐项比较 EER（百分点差），给出 PASS/FAIL 判定。

    # 自检：官方文件对自己，应当全 PASS
    python scripts/compare_vpc_results.py RESULTS_mcadams RESULTS_mcadams

    # 真判定：我们跑出来的 vs 官方
    python scripts/compare_vpc_results.py exp/results-XXXX/results.txt RESULTS_mcadams

退出码：0 全部在容差内；1 存在超差或缺项（可直接用于 CI / 脚本判定）。
"""
from __future__ import annotations

import argparse
import pathlib
import re
import sys

NAME_RE = re.compile(r"^([A-Za-z][\w\-\.]+)\s*$")
EER_RE = re.compile(r"EER:\s*([\d.]+)\s*%")
CLLR_RE = re.compile(r"Cllr \(min/act\):\s*([\d.]+)\s*/\s*([\d.]+)")
WER_RE = re.compile(r"%WER\s+([\d.]+)")


def parse(path: pathlib.Path) -> dict[str, dict]:
    """-> {system: {'eer': float, 'cllr_min': float, 'wer': float, 'wers': [..]}}

    ASV 块给 EER/Cllr，ASR 块给若干条 %WER（tgsmall / tglarge）；
    取最后一条作为该系统的 WER（VPC 的主报告用的是 tglarge）。
    """
    out: dict[str, dict] = {}
    cur = None
    for raw in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.strip()
        if not line:
            continue
        m = EER_RE.search(line)
        if m and cur:
            out[cur]["eer"] = float(m.group(1))
            continue
        m = CLLR_RE.search(line)
        if m and cur:
            out[cur]["cllr_min"] = float(m.group(1))
            out[cur]["cllr_act"] = float(m.group(2))
            continue
        m = WER_RE.search(line)
        if m and cur:
            out[cur].setdefault("wers", []).append(float(m.group(1)))
            out[cur]["wer"] = float(m.group(1))
            continue
        if line.startswith(("EER", "Cllr", "ROCCH", "linkability")):
            continue
        if ":" not in line and re.fullmatch(r"[\w\-\.]+", line):
            cur = line
            out.setdefault(cur, {})
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("mine", help="本地跑出来的 results.txt")
    ap.add_argument("official", help="官方 RESULTS_* 文件")
    ap.add_argument("--tol", type=float, default=1.0,
                    help="EER 容差（百分点），默认 1.0")
    ap.add_argument("--cllr-tol", type=float, default=0.05,
                    help="Cllr(min) 容差，默认 0.05")
    args = ap.parse_args()

    mine_p, off_p = pathlib.Path(args.mine), pathlib.Path(args.official)
    for p in (mine_p, off_p):
        if not p.is_file():
            sys.exit(f"找不到 {p}")

    mine, off = parse(mine_p), parse(off_p)
    if not mine:
        sys.exit(f"{mine_p} 里没解析到任何系统（格式不对？）")
    if not off:
        sys.exit(f"{off_p} 里没解析到任何系统（格式不对？）")

    keys = sorted(set(mine) | set(off))
    print(f"{'system':52s} {'ours':>8s} {'official':>9s} {'Δ':>7s}  verdict")
    print("-" * 92)

    n_fail = n_miss = n_pass = n_skip = 0
    worst = (0.0, "")
    for k in keys:
        a, b = mine.get(k, {}), off.get(k, {})

        # 先比 EER（ASV 块），没有再比 WER（ASR 块）
        if "eer" in a and "eer" in b:
            metric, unit, tol, av, bv = "EER", "pp", args.tol, a["eer"], b["eer"]
        elif "wer" in a and "wer" in b:
            metric, unit, tol, av, bv = "WER", "pp", args.tol, a["wer"], b["wer"]
        elif a and b:
            print(f"{k:52s} {'—':>8s} {'—':>9s} {'—':>7s}  SKIP(no shared metric)")
            n_skip += 1
            continue
        else:
            side = "ours" if not a else "official"
            print(f"{k:52s} {'—':>8s} {'—':>9s} {'—':>7s}  MISSING({side})")
            n_miss += 1
            continue

        d = av - bv
        ok = abs(d) <= tol
        if abs(d) > worst[0]:
            worst = (abs(d), f"{k} [{metric}]")
        note = ""
        if metric == "EER" and "cllr_min" in a and "cllr_min" in b:
            dc = a["cllr_min"] - b["cllr_min"]
            if abs(dc) > args.cllr_tol:
                ok = False
                note = f"  (Cllr_min Δ{dc:+.3f})"
        print(f"{k:52s} {av:8.3f} {bv:9.3f} {d:+7.3f}  "
              f"{'PASS' if ok else 'FAIL'} [{metric}]{note}")
        n_pass += ok
        n_fail += (not ok)

    print("-" * 92)
    print(f"PASS {n_pass} / FAIL {n_fail} / MISSING {n_miss} / SKIP {n_skip}    "
          f"容差 ±{args.tol} {unit}（Cllr_min ±{args.cllr_tol}）")
    print(f"最大偏差：{worst[0]:.3f}  ({worst[1]})")

    if n_fail or n_miss:
        print("\n判定：未对齐。先别用这批数字下结论——检查数据划分、模型版本、"
              "打分参数（归一化/collar）是否与官方一致。")
        return 1
    print("\n判定：与官方一致 ✅  这批环境可以放心用来评测我们自己的方法。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
