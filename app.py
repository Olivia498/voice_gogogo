"""说话人匿名化 Web 前端（Gradio）。

    python app.py                 # http://127.0.0.1:7860
    python app.py --port 8080
    python app.py --host 0.0.0.0  # 云服务器上对外提供服务

功能：上传/录音 → 选算法与移调方式 → 得到匿名音频、试听对比、三联对比图、
实时身份指标（ECAPA 余弦、F0 变化、可选的 Whisper 转写校验）。
"""
from __future__ import annotations

import argparse
import datetime
import pathlib
import sys
import traceback

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import gradio as gr  # noqa: E402

from src import anonymize as anon   # noqa: E402
from src import data, dsp, evaluate, metrics, visualize  # noqa: E402

OUT = ROOT / "outputs" / "web"
OUT.mkdir(parents=True, exist_ok=True)

METHOD_LABEL = {"相位声码器 PV-TSM（论文 3.2.2）": "pv-tsm",
                "原生 TD-PSOLA（Praat，论文 3.2.1）": "td-psola",
                "WSOLA / SOLA（工具箱时域方案，对照）": "sola"}
MODE_LABEL = {"随机 U{2,3} 半音（论文默认）": "23",
              "随机 U{3,5} 半音（论文宽范围）": "35",
              "手动指定": "manual"}


def _pick_semitones(mode: str, manual: int, seed: int) -> int:
    if mode == "manual":
        return int(manual)
    rng = np.random.default_rng(seed)
    return anon.sample_semitones(rng, mode)


def process(audio_path, method_label, mode_label, manual_n, do_text):
    """前端主流程：返回 (匿名音频, 试听对比, 对比图, 指标说明)。"""
    if not audio_path:
        raise gr.Error("请先上传音频或录一段音")

    try:
        x, sr = dsp.load_audio(audio_path, 16000)
    except Exception as exc:  # noqa: BLE001
        raise gr.Error(f"读不了这个文件：{exc}") from exc

    if len(x) < int(0.3 * sr):
        raise gr.Error("音频太短（< 0.3 秒），换一段吧")

    method = METHOD_LABEL[method_label]
    seed = int(np.random.default_rng().integers(0, 2**31))
    n = _pick_semitones(MODE_LABEL[mode_label], manual_n, seed)

    y, info = anon.anonymize(x, sr, method=method, semitones=n)

    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    outdir = OUT / f"{stamp}_{method}_{n:+d}"
    outdir.mkdir(parents=True, exist_ok=True)

    orig_wav = outdir / "orig.wav"
    anon_wav = outdir / "anonymized.wav"
    dsp.save_audio(orig_wav, x, sr)
    dsp.save_audio(anon_wav, y, sr)

    gap = np.zeros(int(0.4 * sr), dtype=np.float32)
    listen = outdir / "listen.wav"
    dsp.save_audio(listen, np.concatenate([x, gap, y, gap]), sr)

    plot_path = outdir / "compare.png"
    visualize.plot_comparison(x, y, sr, plot_path,
                              title=f"{pathlib.Path(audio_path).stem} · {method} · {n:+d} semitones",
                              semitones=n)

    # ---- 指标 -----------------------------------------------------------
    f0_o = visualize.median_f0(x, sr)
    f0_a = visualize.median_f0(y, sr)
    alpha = info["alpha"]
    cos = metrics.cosine(evaluate.embed(x, sr), evaluate.embed(y, sr))

    rows = [
        ("算法", f"`{method}`"),
        ("移调", f"**{n:+d} 半音**（频率比 {alpha:.4f}）"),
        ("时长", f"{len(x)/sr:.2f}s → {len(y)/sr:.2f}s（严格保持）"),
        ("F0 中位数", f"{f0_o:.1f} Hz → {f0_a:.1f} Hz（×{f0_a/max(f0_o,1e-9):.3f}，理论 ×{alpha:.3f}）"),
        ("身份相似度 (ECAPA cos)", f"{cos:.3f}" + ("　← 越接近 0 越不像本人" if cos < 0.5 else "　← 仍偏像本人")),
        ("处理耗时", f"{info['elapsed_ms']:.0f} ms"),
    ]

    if do_text:
        ref = evaluate.transcribe(orig_wav)
        hyp = evaluate.transcribe(anon_wav)
        w = evaluate.wer(ref, hyp)
        rows += [("原始转写", f"`{ref}`"),
                 ("匿名转写", f"`{hyp}`"),
                 ("WER", f"{w*100:.1f}%　← 越低说明内容保留越好")]

    md = "| 指标 | 值 |\n|---|---|\n" + "\n".join(f"| {k} | {v} |" for k, v in rows)
    return str(anon_wav), str(listen), str(plot_path), md


def build_ui() -> gr.Blocks:
    examples = [str(p) for p in sorted((ROOT / "models" / "ecapa").glob("example*.*"))]

    with gr.Blocks(title="说话人匿名化 · SPSC 2022 复现") as demo:
        gr.Markdown(
            "## 说话人匿名化（Speaker Anonymization）\n"
            "复现 *Speaker Anonymization by Pitch Shifting Based on Time-Scale Modification*"
            "（Mawalim et al., SPSC 2022）。\n"
            "把语音音高随机移调 2~5 个半音以抹掉说话人身份，同时保持内容可懂。"
            "**全程无需训练，纯信号处理。**"
        )

        with gr.Row():
            with gr.Column(scale=1):
                audio_in = gr.Audio(sources=["upload", "microphone"], type="filepath",
                                    label="输入语音（wav / flac / mp3 / ogg）")
                method = gr.Radio(list(METHOD_LABEL), value=list(METHOD_LABEL)[0],
                                  label="匿名化算法")
                mode = gr.Radio(list(MODE_LABEL), value=list(MODE_LABEL)[0],
                                label="移调方式")
                with gr.Accordion("手动移调量", open=False):
                    manual = gr.Slider(-6, 6, value=3, step=1, label="半音数（正=升调）")
                do_text = gr.Checkbox(value=True, label="同时做内容校验（Whisper 转写 + WER，慢 3~5 秒）")
                run = gr.Button("开始匿名化", variant="primary")

            with gr.Column(scale=1):
                audio_out = gr.Audio(label="匿名后语音", type="filepath")
                audio_cmp = gr.Audio(label="试听对比：原始 → 匿名", type="filepath")
                metrics_md = gr.Markdown("处理结果会显示在这里")

        gr.Markdown("### 波形 / 频谱 / F0 对比")
        plot = gr.Image(label="对比图", type="filepath")

        if examples:
            gr.Examples(examples=[[e] for e in examples], inputs=[audio_in],
                        label="示例音频（模型自带 LibriSpeech 样例）")

        gr.Markdown(
            "---\n"
            "**怎么看结果**：试听文件里先放原始、再放匿名，中间空 0.4 秒。"
            "身份相似度（ECAPA cos）掉到 0.5 以下说明身份被明显抹掉；"
            "WER 低说明内容没被破坏。"
        )

        run.click(process, inputs=[audio_in, method, mode, manual, do_text],
                  outputs=[audio_out, audio_cmp, plot, metrics_md])

    return demo


def lan_urls(port: int) -> list[str]:
    """列出本机的局域网地址，方便同一 WiFi 下别人访问。"""
    import socket

    urls: list[str] = []
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if ip.startswith(("127.", "169.254.")):
                continue
            if ip not in [u.split("//")[1].split(":")[0] for u in urls]:
                urls.append(f"http://{ip}:{port}")
    except OSError:
        pass
    return urls


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=7860)
    ap.add_argument("--lan", action="store_true",
                    help="监听 0.0.0.0，让同一局域网的其他人访问")
    ap.add_argument("--share", action="store_true",
                    help="生成临时公网链接（*.gradio.live，有效期 72 小时）")
    args = ap.parse_args()

    host = "0.0.0.0" if args.lan else args.host
    demo = build_ui()

    if args.lan:
        print("\n局域网访问地址（同一 WiFi/路由器下可用）：")
        for u in lan_urls(args.port):
            print("   ", u)
        print("如果对方打不开：以管理员身份运行  "
              f"netsh advfirewall firewall add rule name=\"speaker-anon\" "
              f"dir=in action=allow protocol=TCP localport={args.port}\n")

    demo.launch(server_name=host, server_port=args.port, share=args.share,
                show_error=True, inbrowser=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
