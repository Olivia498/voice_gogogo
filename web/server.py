"""说话人匿名化系统 —— Web 后端（FastAPI）。

    python web/server.py            # http://127.0.0.1:8000
    python web/server.py --port 8000 --host 0.0.0.0

接口：
    POST /api/anonymize   上传音频 + 参数 → 匿名音频、对比图、指标
    GET  /api/results     汇总结果（ECAPA / Kaldi 两套 ASV）
    GET  /files/<name>    取生成的文件
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import time
import uuid

import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src import anonymize as anon  # noqa: E402
from src import dsp, evaluate, metrics, visualize  # noqa: E402

OUT = ROOT / "outputs" / "web"
OUT.mkdir(parents=True, exist_ok=True)
STATIC = pathlib.Path(__file__).parent / "static"

app = FastAPI(title="说话人匿名化系统", version="1.0")
app.mount("/static", StaticFiles(directory=str(STATIC)), name="static")

# 只暴露论文里的两种方法（3.2.1 TD-PSOLA / 3.2.2 PV-TSM）
METHODS = {
    "td-psola": "TD-PSOLA（论文 3.2.1，基音同步叠加）",
    "pv-tsm": "PV-TSM（论文 3.2.2，相位声码器）",
}
# 论文 4.2：逐句随机移调 n ~ U{2,3} 或 U{3,5}
SEMITONE_SPANS = {"23": (2, 3), "35": (3, 5)}


@app.get("/")
def index() -> FileResponse:
    return FileResponse(str(STATIC / "index.html"))


@app.get("/api/meta")
def meta() -> JSONResponse:
    return JSONResponse({"methods": METHODS, "spans": list(SEMITONE_SPANS)})


@app.post("/api/anonymize")
async def anonymize(
    file: UploadFile = File(...),
    method: str = Form("pv-tsm"),
    span: str = Form("23"),
) -> JSONResponse:
    if method not in METHODS:
        raise HTTPException(400, f"未知方法 {method}")

    job = uuid.uuid4().hex[:12]
    src_path = OUT / f"{job}_in.wav"
    src_path.write_bytes(await file.read())

    try:
        x, sr = dsp.load_audio(str(src_path), 16000)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, f"读不出音频：{exc}") from exc

    # 论文 4.2：逐句随机抽一个半音数；用文件名派生 seed，保证同一文件可复现
    lo, hi = SEMITONE_SPANS.get(span, (2, 3))
    seed = int.from_bytes((file.filename or job).encode("utf-8")[:8].ljust(8, b"\0"), "little") % (2**32)
    n = int(np.random.default_rng(seed).integers(lo, hi + 1))

    t0 = time.perf_counter()
    y, info = anon.anonymize(x, sr, method=method, semitones=n, match_rms=True)
    elapsed = (time.perf_counter() - t0) * 1000

    orig_path = OUT / f"{job}_orig.wav"
    anon_path = OUT / f"{job}_anon.wav"
    dsp.save_audio(str(orig_path), x, sr)
    dsp.save_audio(str(anon_path), y, sr)

    plot_path = OUT / f"{job}_cmp.png"
    visualize.plot_comparison(x, y, sr, str(plot_path), title=f"{METHODS[method]}  {n:+d} 半音")

    f0_o = visualize.median_f0(x, sr)
    f0_a = visualize.median_f0(y, sr)
    cos = None
    try:
        cos = float(metrics.cosine(evaluate.embed(x, sr), evaluate.embed(y, sr)))
    except Exception:  # noqa: BLE001
        pass

    return JSONResponse({
        "job": job,
        "method": method,
        "method_label": METHODS[method],
        "semitones": n,
        "alpha": round(float(2.0 ** (n / 12.0)), 4),
        "duration_sec": round(len(x) / sr, 2),
        "elapsed_ms": round(elapsed, 1),
        "f0_orig": round(f0_o, 1),
        "f0_anon": round(f0_a, 1),
        "f0_ratio": round(f0_a / f0_o, 4) if f0_o > 0 else None,
        "identity_cosine": round(cos, 3) if cos is not None else None,
        "orig_url": f"/files/{orig_path.name}",
        "anon_url": f"/files/{anon_path.name}",
        "plot_url": f"/files/{plot_path.name}",
    })


@app.get("/files/{name}")
def get_file(name: str) -> FileResponse:
    p = OUT / pathlib.Path(name).name
    if not p.exists():
        raise HTTPException(404, "文件不存在")
    return FileResponse(str(p))


@app.get("/api/results")
def results() -> JSONResponse:
    """两套 ASV 的汇总结果（来自 docs 里的实验）。"""
    data = {
        "ecapa": {
            "note": "ECAPA-TDNN（VoxCeleb 预训练），640 trials，LibriSpeech dev-clean",
            "baseline_oo": 1.56,
            "rows": [
                {"method": "PV-TSM", "oo": 1.56, "oa": 21.56, "aa": 12.19, "f0": 0.969, "gvd": -0.302, "wer": 28.65},
                {"method": "WSOLA", "oo": 1.56, "oa": 10.94, "aa": 7.81, "f0": 0.962, "gvd": -0.225, "wer": 11.26},
                {"method": "TD-PSOLA", "oo": 1.56, "oa": 2.50, "aa": 2.81, "f0": 0.981, "gvd": -0.072, "wer": 13.15},
                {"method": "PV + 相位锁定", "oo": 1.56, "oa": 10.00, "aa": 7.50, "f0": 0.975, "gvd": -0.211, "wer": 10.94},
            ],
        },
        "kaldi": {
            "note": "Kaldi x-vector（自训 251 说话人），白化+LDA 后端，同 640 trials",
            "baseline_oo": 11.88,
            "rows": [
                {"method": "PV-TSM", "oo": 11.88, "oa": 38.12, "aa": 22.50},
                {"method": "WSOLA", "oo": 11.88, "oa": 31.56, "aa": 16.25},
                {"method": "TD-PSOLA", "oo": 11.88, "oa": 14.69, "aa": 12.19},
            ],
        },
    }
    return JSONResponse(data)

def main() -> None:
    import uvicorn

    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    args = ap.parse_args()
    print(f"服务启动：http://{args.host}:{args.port}")
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()