"""从 evaluate_vpc.py 的 results.json 画 privacy–utility 曲线（论文 Figure 3 的简化版）。

支持多个结果文件（不同语料 / 不同方法），自动按 `方法@语料` 区分。

    python scripts/plot_privacy_utility.py                     # 默认读 outputs 下四个结果
    python scripts/plot_privacy_utility.py a.json b.json -o outputs/x.png
"""
from __future__ import annotations

import argparse
import json
import pathlib

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

# 中文字体（Windows 自带雅黑；没有就退回 DejaVu 并忽略缺字告警）
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

METHOD_COLOR = {"pv-tsm": "#C44E52", "td-psola": "#4C72B0"}


def load(paths: list[str]) -> dict[str, tuple[str, str, dict]]:
    """→ {标签: (method, corpus, record)}"""
    out: dict[str, tuple[str, str, dict]] = {}
    for p in paths:
        data = json.loads(pathlib.Path(p).read_text(encoding="utf-8"))
        corpus = pathlib.Path(str(data.get("config", {}).get("corpus", "?"))).name or "?"
        for method, rec in data["results"].items():
            out[f"{method}@{corpus}"] = (method, corpus, rec)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("jsons", nargs="*", default=None)
    ap.add_argument("-o", "--out", default="outputs/privacy_utility.png")
    args = ap.parse_args()

    root = pathlib.Path(__file__).resolve().parents[2]
    default = [root / "outputs" / n / "results.json" for n in
               ("eval_pv", "eval_td", "eval_vctk_pv", "eval_vctk_td")]
    paths = args.jsons or [str(p) for p in default]
    paths = [p for p in paths if pathlib.Path(p).exists()]
    if not paths:
        print("找不到 results.json，先跑 scripts/evaluate_vpc.py")
        return 1

    res = load(paths)
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.6), constrained_layout=True)

    markers = {"librispeech-wav": "o", "vctk-wav": "s"}
    for label, (method, corpus, rec) in res.items():
        color = METHOD_COLOR.get(method, "#55A868")
        marker = markers.get(corpus, "^")
        for mode, filled in (("o-a", True), ("a-a", False)):
            v = rec["asv"][mode]
            axes[0].scatter(v["eer_pct"], rec["f0_correlation"], color=color, marker=marker,
                            facecolors=color if filled else "none", s=80,
                            label=f"{method} · {corpus.split('-')[0]} · {mode}")
            axes[0].annotate(f"{v['eer_pct']:.1f}%", (v["eer_pct"], rec["f0_correlation"]),
                             textcoords="offset points", xytext=(7, -11),
                             fontsize=7, color=color)

    axes[0].set_xlabel("EER (%)  ← 越靠右隐私越好")
    axes[0].set_ylabel("F0 correlation  ↑ 越高韵律越保真")
    axes[0].set_title("Privacy vs. Utility")
    axes[0].grid(alpha=0.3)
    axes[0].legend(fontsize=6.5, loc="lower right")

    labels = list(res)
    modes = ["o-o", "o-a", "a-a"]
    width = 0.8 / max(len(labels), 1)
    for i, label in enumerate(labels):
        method, corpus, rec = res[label]
        color = METHOD_COLOR.get(method, "#55A868")
        vals = [rec["asv"][m]["eer_pct"] for m in modes]
        xs = [j + i * width - 0.4 + width / 2 for j in range(len(modes))]
        axes[1].bar(xs, vals, width=width, color=color,
                    alpha=1.0 if "vctk" not in corpus else 0.55,
                    hatch="" if "vctk" not in corpus else "//",
                    label=f"{method} · {corpus.split('-')[0]}")
        for x, v in zip(xs, vals):
            axes[1].text(x, v + 0.3, f"{v:.1f}", ha="center", fontsize=6.5)

    axes[1].set_xticks(range(len(modes)))
    axes[1].set_xticklabels(["o-o (baseline)", "o-a", "a-a"])
    axes[1].set_ylabel("EER (%)")
    axes[1].set_title("三场景 EER（LibriSpeech vs VCTK）")
    axes[1].grid(axis="y", alpha=0.3)
    axes[1].legend(fontsize=7)

    out = pathlib.Path(args.out)
    if not out.is_absolute():
        out = root / out
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=140)
    print("已保存", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
