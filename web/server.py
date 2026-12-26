"""说话人匿名化系统 —— Web 后端（FastAPI）。

    python web/server.py            # http://127.0.0.1:8000
    python web/server.py --port 8000 --host 0.0.0.0

四种方法：论文方法 TD-PSOLA / PV-TSM；本组对照 WSOLA / PVLock。
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import time
import uuid

import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src import anonymize as anon  # noqa: E402
from src import dsp, evaluate, metrics, visualize  # noqa: E402

OUT = ROOT / "outputs" / "web"
OUT.mkdir(parents=True, exist_ok=True)
STATIC = pathlib.Path(__file__).parent / "static"

app = FastAPI(title="说话人匿名化系统", version="2.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
)
app.mount("/static", StaticFiles(directory=str(STATIC)), name="static")

METHODS = {
    "td-psola": "TD-PSOLA",
    "pv-tsm": "PV-TSM",
    "wsola": "WSOLA",
    "pvlock": "PVLock",
}
GROUPS = [
    {"name": "论文方法", "note": "论文 3.2.1 / 3.2.2", "methods": [
        {"id": "td-psola", "label": "TD-PSOLA", "desc": "基音同步叠加，通过基音标记、帧重采样与重叠相加完成音高修改"},
        {"id": "pv-tsm", "label": "PV-TSM", "desc": "相位声码器，利用相位传播与重采样调整语音"},
    ]},
    {"name": "本组对照", "note": "对照实验", "methods": [
        {"id": "wsola", "label": "WSOLA", "desc": "时域对照，基于波形相似对齐实现时频修改"},
        {"id": "pvlock", "label": "PVLock", "desc": "在PV-TSM基础上引入相位锁定，用于对照实验"},
    ]},
]
SPANS = [{"value": "23", "label": "2–3 半音"}, {"value": "35", "label": "3–5 半音"}]
DIRECTIONS = [{"value": "up", "label": "仅升调"}, {"value": "both", "label": "升调或降调"}]


@app.get("/")
def index() -> FileResponse:
    return FileResponse(str(STATIC / "index.html"))


def _praat_f0(x: np.ndarray, sr: int) -> float:
    """用 Praat 取有声段 F0 中位数；失败时退回项目自带 YIN 轨迹。"""
    try:
        import parselmouth

        snd = parselmouth.Sound(np.asarray(x, dtype=np.float32), sampling_frequency=sr)
        vals = snd.to_pitch().selected_array["frequency"]
        vals = vals[vals > 0]
        if vals.size:
            return float(np.median(vals))
    except Exception:  # noqa: BLE001
        pass
    return float(visualize.median_f0(x, sr))


@app.get("/api/meta")
def meta() -> JSONResponse:
    return JSONResponse({"groups": GROUPS, "spans": SPANS, "directions": DIRECTIONS})


@app.get("/api/demo")
def demo() -> JSONResponse:
    p = STATIC / "demo" / "demo.json"
    if not p.exists():
        raise HTTPException(404, "演示样本未生成")
    data = json.loads(p.read_text(encoding="utf-8"))
    data["orig_url"] = "/static/demo/p257_009.wav"
    data["method_labels"] = METHODS
    return JSONResponse(data)


@app.get("/api/results")
def results() -> JSONResponse:
    p = STATIC / "offline_results.json"
    if not p.exists():
        raise HTTPException(404, "没有离线测评数据")
    return JSONResponse(json.loads(p.read_text(encoding="utf-8")))


@app.post("/api/anonymize")
async def anonymize(
    file: UploadFile | None = File(None),
    demo_id: str = Form(""),
    method: str = Form("td-psola"),
    direction: str = Form("up"),
    span: str = Form("35"),
    fixed_n: str = Form(""),
) -> JSONResponse:
    if method not in METHODS:
        raise HTTPException(400, f"未知方法 {method}")

    job = uuid.uuid4().hex[:12]
    src_path = OUT / f"{job}_in.wav"
    reference = None
    transcript = None
    orig_transcript = None
    engine = "whisper"
    if demo_id:
        demo_json = STATIC / "demo" / "demo.json"
        if not demo_json.exists():
            raise HTTPException(400, "演示样本不存在")
        d = json.loads(demo_json.read_text(encoding="utf-8"))
        if demo_id != d["utt_id"]:
            raise HTTPException(400, "未找到该演示样本")
        orig = STATIC / "demo" / f"{d['utt_id']}.wav"
        x, sr = dsp.load_audio(str(orig), 16000)
        reference = d.get("reference")
        transcript = d["transcripts"].get(method)
        engine = "vosk"
        if d.get("n") != int(fixed_n or 0) or method not in d["transcripts"]:
            transcript = None
            reference = None
        else:
            orig_transcript = d["transcripts"].get("orig")
    else:
        if file is None:
            raise HTTPException(400, "请上传音频或加载演示样本")
        src_path.write_bytes(await file.read())
        try:
            x, sr = dsp.load_audio(str(src_path), 16000)
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(400, f"读不出音频：{exc}") from exc

    # 抽半音数：幅度从 {lo..hi} 抽；方向 = 仅升调 / 升/降随机
    if fixed_n:
        n = int(fixed_n)
    else:
        lo, hi = {"23": (2, 3), "35": (3, 5)}.get(span, (3, 5))
        rng = np.random.default_rng()
        mag = int(rng.integers(lo, hi + 1))
        sign = 1 if direction == "up" else int(rng.choice([-1, 1]))
        n = sign * mag

    t0 = time.perf_counter()
    y, info = anon.anonymize(x, sr, method=method, semitones=n, match_rms=True)
    elapsed = (time.perf_counter() - t0) * 1000

    orig_path = OUT / f"{job}_orig.wav"
    anon_path = OUT / f"{job}_anon.wav"
    dsp.save_audio(str(orig_path), x, sr)
    dsp.save_audio(str(anon_path), y, sr)

    # 上传音频：用 Whisper 转写原声与处理后（没有参考文本，用原声转写当基准做对照）
    if not demo_id:
        try:
            orig_transcript = evaluate.transcribe(orig_path)
            transcript = evaluate.transcribe(anon_path)
        except Exception:  # noqa: BLE001
            orig_transcript = transcript = None

    plot_path = OUT / f"{job}_cmp.png"
    visualize.plot_comparison(x, y, sr, str(plot_path),
                              title=f"{METHODS[method]}  {n:+d} semitones")

    f0_o = _praat_f0(x, sr)
    f0_a = _praat_f0(y, sr)
    cos = None
    try:
        cos = float(metrics.cosine(evaluate.embed(x, sr), evaluate.embed(y, sr)))
    except Exception:  # noqa: BLE001
        pass

    semitone_text = f"本次升高 {n} 个半音" if n > 0 else (f"本次降低 {abs(n)} 个半音" if n < 0 else "未移调")
    return JSONResponse({
        "job": job,
        "method": method,
        "method_label": METHODS[method],
        "semitones": n,
        "semitone_text": semitone_text,
        "alpha": round(float(2.0 ** (n / 12.0)), 4),
        "duration_sec": round(len(x) / sr, 2),
        "elapsed_ms": round(elapsed, 1),
        "f0_orig": round(f0_o, 1),
        "f0_anon": round(f0_a, 1),
        "identity_cosine": round(cos, 3) if cos is not None else None,
        "orig_url": f"/files/{orig_path.name}",
        "anon_url": f"/files/{anon_path.name}",
        "plot_url": f"/files/{plot_path.name}",
        "reference": reference,
        "transcript": transcript,
        "orig_transcript": orig_transcript,
        "transcript_engine": engine,
    })


@app.post("/api/platform/anonymize")
async def platform_anonymize(
    request: Request,
    audio: UploadFile = File(...),
    method_id: str = Form(...),
    parameters: str = Form("{}"),
) -> JSONResponse:
    """评测平台（algorithm_research_frontend）约定的 HTTP 适配接口。

    请求是 multipart/form-data：audio（文件）、method_id、parameters（JSON 字符串）。
    成功返回 {"message": "...", "artifacts": [{kind,label,filename,url}, ...]}。
    """
    try:
        params = json.loads(parameters or "{}")
        if not isinstance(params, dict):
            raise ValueError("parameters 必须是 JSON 对象")
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, f"parameters 不是合法 JSON 对象：{exc}") from exc

    method = str(params.get("method", "pv-tsm"))
    span = str(params.get("span", "23"))
    direction = str(params.get("direction", "both"))
    if method not in METHODS:
        raise HTTPException(400, f"未知方法：{method}")
    if span not in ("23", "35"):
        raise HTTPException(400, f"未知移调档位：{span}")
    if direction not in ("up", "both"):
        raise HTTPException(400, f"未知方向：{direction}")

    data = await audio.read()
    if not data:
        raise HTTPException(400, "音频文件为空")

    job = uuid.uuid4().hex[:12]
    src_path = OUT / f"{job}_plat_in.wav"
    src_path.write_bytes(data)
    try:
        x, sr = dsp.load_audio(str(src_path), 16000)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, f"读不出音频：{exc}") from exc

    lo, hi = {"23": (2, 3), "35": (3, 5)}[span]
    seed = str(params.get("seed", "")).strip()
    rng = np.random.default_rng(int(seed)) if seed else np.random.default_rng()
    mag = int(rng.integers(lo, hi + 1))
    sign = 1 if direction == "up" else int(rng.choice([-1, 1]))
    n = sign * mag

    t0 = time.perf_counter()
    y, info = anon.anonymize(x, sr, method=method, semitones=n, match_rms=True)
    elapsed = (time.perf_counter() - t0) * 1000

    orig_path = OUT / f"{job}_plat_orig.wav"
    anon_path = OUT / f"{job}_plat_anon.wav"
    dsp.save_audio(str(orig_path), x, sr)
    dsp.save_audio(str(anon_path), y, sr)
    plot_path = OUT / f"{job}_plat_cmp.png"
    visualize.plot_comparison(x, y, sr, str(plot_path),
                              title=f"{METHODS[method]}  {n:+d} semitones")

    report = {
        "method": method,
        "method_label": METHODS[method],
        "semitones": n,
        "alpha": round(float(2.0 ** (n / 12.0)), 4),
        "duration_sec": round(len(x) / sr, 2),
        "elapsed_ms": round(elapsed, 1),
    }
    report_path = OUT / f"{job}_plat_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    base = str(request.base_url).rstrip("/")
    artifacts = [
        {"kind": "audio", "label": "匿名后语音", "filename": anon_path.name,
         "url": f"{base}/files/{anon_path.name}"},
        {"kind": "image", "label": "原声与匿名语音对比", "filename": plot_path.name,
         "url": f"{base}/files/{plot_path.name}"},
        {"kind": "json", "label": "本次处理参数与结果", "filename": report_path.name,
         "url": f"{base}/files/{report_path.name}"},
    ]
    return JSONResponse({
        "message": f"匿名化完成：{METHODS[method]}，{n:+d} 半音",
        "artifacts": artifacts,
    })


@app.get("/files/{name}")
def get_file(name: str) -> FileResponse:
    p = OUT / pathlib.Path(name).name
    if not p.exists():
        raise HTTPException(404, "文件不存在")
    return FileResponse(str(p))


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
