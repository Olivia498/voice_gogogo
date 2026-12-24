const $ = (s) => document.querySelector(s);

const S = {
  method: "td-psola",
  direction: "up",
  span: "35",
  file: null,
  demo: null,
  fixedN: null,
  hasResult: false,
  busy: false,
  labels: {},
};

// ---------- 渲染 ----------
function renderMethods(groups) {
  const box = $("#methods");
  box.innerHTML = "";
  for (const g of groups) {
    const wrap = document.createElement("div");
    wrap.className = "group";
    wrap.innerHTML = `<div class="group-title">${g.name} <small>${g.note || ""}</small></div>`;
    for (const m of g.methods) {
      const el = document.createElement("div");
      el.className = "method" + (m.id === S.method ? " active" : "");
      el.innerHTML = `<span class="dot"></span><div><b>${m.label}</b><small>${m.desc}</small></div>`;
      el.onclick = () => pickMethod(m.id);
      wrap.appendChild(el);
    }
    box.appendChild(wrap);
  }
}

function renderSeg(sel, items, value, onPick) {
  const box = $(sel);
  box.innerHTML = "";
  for (const it of items) {
    const b = document.createElement("button");
    b.textContent = it.label;
    b.className = it.value === value ? "active" : "";
    b.onclick = () => { onPick(it.value); renderSeg(sel, items, it.value, onPick); };
    box.appendChild(b);
  }
}

function pickMethod(id) {
  S.method = id;
  if (window.__META) renderMethods(window.__META.groups);
  if ((S.demo || S.file) && S.hasResult && !S.busy) run();
}

// ---------- 输入 ----------
function setFile(f) {
  S.file = f;
  S.demo = null;
  S.fixedN = null;
  S.hasResult = false;
  $("#dropTitle").textContent = f.name;
  $("#status").textContent = "已选择文件，点击「开始匿名化」";
  $("#status").className = "status";
  // 原声立刻换成刚上传的文件；清掉上一轮的结果
  $("#origAudio").src = URL.createObjectURL(f);
  $("#anonAudio").removeAttribute("src");
  $("#anonAudio").load();
  $("#meta").innerHTML = "";
  $("#plot").hidden = true;
  $("#transBody").innerHTML = "处理后显示「原声转写 vs 处理后转写」。";
}

function loadDemo() {
  fetch("/api/demo").then((r) => r.json()).then((d) => {
    S.demo = d;
    S.file = null;
    S.fixedN = d.n;
    S.direction = "up";
    S.span = String(d.span || "35");
    S.method = S.method || "td-psola";
    $("#dropTitle").textContent = `演示样本 ${d.utt_id}（p257）`;
    $("#origAudio").src = d.orig_url;
    $("#status").textContent = "演示样本已加载：p257_009，原文已就绪，可以开始试听对比。";
    $("#status").className = "status";
    // 重新渲染参数选中态
    fetch("/api/meta").then((r) => r.json()).then((meta) => {
      renderSeg("#directions", meta.directions, S.direction, (v) => { S.direction = v; S.fixedN = null; });
      renderSeg("#spans", meta.spans, S.span, (v) => { S.span = v; S.fixedN = null; });
    });
    run();
  }).catch(() => {
    $("#status").textContent = "演示样本加载失败";
    $("#status").className = "status error";
  });
}

// ---------- 处理 ----------
async function run() {
  if (S.busy) return;
  if (!S.demo && !S.file) {
    $("#status").textContent = "请先上传音频，或点击「加载演示样本」";
    $("#status").className = "status error";
    return;
  }
  S.busy = true;
  $("#run").disabled = true;
  $("#status").textContent = "处理中…";
  $("#status").className = "status";
  const fd = new FormData();
  if (S.demo) fd.append("demo_id", S.demo.utt_id);
  else fd.append("file", S.file);
  fd.append("method", S.method);
  fd.append("direction", S.direction);
  fd.append("span", S.span);
  if (S.fixedN !== null && S.fixedN !== undefined) fd.append("fixed_n", S.fixedN);
  try {
    const r = await fetch("/api/anonymize", { method: "POST", body: fd });
    const data = await r.json();
    if (!r.ok) throw new Error(data.detail || "处理失败");
    applyResult(data);
    $("#status").textContent = "完成，可以在右侧试听。";
    $("#status").className = "status";
  } catch (e) {
    $("#status").textContent = "出错：" + e.message;
    $("#status").className = "status error";
  } finally {
    S.busy = false;
    $("#run").disabled = false;
  }
}

function applyResult(d) {
  S.hasResult = true;
  S.lastN = d.semitones;
  if (!S.demo) S.fixedN = d.semitones;
  $("#origAudio").src = d.orig_url;
  $("#anonAudio").src = d.anon_url;
  const chips = [
    `<span class="chip hi">${d.semitone_text}</span>`,
    `<span class="chip">方法：${d.method_label}</span>`,
    `<span class="chip">时长：${d.duration_sec} s</span>`,
    `<span class="chip">F0：${d.f0_orig} → ${d.f0_anon} Hz</span>`,
  ];
  if (d.identity_cosine !== null && d.identity_cosine !== undefined) {
    chips.push(`<span class="chip">身份相似度：${d.identity_cosine}</span>`);
  }
  $("#meta").innerHTML = chips.join("");
  if (d.plot_url) {
    $("#plot").src = d.plot_url;
    $("#plot").hidden = false;
  }
  const box = $("#transBody");
  if (d.reference && d.transcript) {
    renderDiff(d.reference, d.transcript, d.method_label, "Vosk", false);
    $("#transBox").open = true;
  } else if (d.orig_transcript && d.transcript) {
    renderDiff(d.orig_transcript, d.transcript, d.method_label, "Whisper base.en", true);
    $("#transBox").open = true;
  } else if (S.demo) {
    box.innerHTML = `<div class="legend">当前参数下没有可用的转写对照（演示转写仅对 +4 半音的样本结果预先生成）。</div>`;
  } else {
    box.innerHTML = `<div class="legend">转写生成失败（模型未加载或音频太短），可稍后重试。</div>`;
  }
}

// ---------- 转写对照 ----------
function norm(w) { return w.toLowerCase().replace(/[^a-z0-9']/g, ""); }

function diffTokens(ref, hyp) {
  const a = ref.trim().split(/\s+/).filter(Boolean);
  const b = hyp.trim().split(/\s+/).filter(Boolean);
  const n = a.length, m = b.length;
  const dp = Array.from({ length: n + 1 }, () => new Uint16Array(m + 1));
  for (let i = n - 1; i >= 0; i--) {
    for (let j = m - 1; j >= 0; j--) {
      dp[i][j] = norm(a[i]) === norm(b[j])
        ? dp[i + 1][j + 1] + 1
        : Math.max(dp[i + 1][j], dp[i][j + 1]);
    }
  }
  const ra = a.map((w) => ({ w, ok: false }));
  const hb = b.map((w) => ({ w, ok: false }));
  let i = 0, j = 0;
  while (i < n && j < m) {
    if (norm(a[i]) === norm(b[j])) { ra[i].ok = true; hb[j].ok = true; i++; j++; }
    else if (dp[i + 1][j] >= dp[i][j + 1]) i++;
    else j++;
  }
  return { ra, hb };
}

function renderDiff(ref, hyp, method, engine, uploaded) {
  const { ra, hb } = diffTokens(ref, hyp);
  const span = (arr, cls) => arr.map((t) => `<span class="tok ${t.ok ? "ok" : cls}">${t.w}</span>`).join(" ");
  const refLab = uploaded ? `原声转写（${engine}）` : "原文（VCTK 参考）";
  const hypLab = uploaded
    ? `处理后转写（${engine}，${method}）`
    : `Vosk 转写（${method}，+4 半音）`;
  const leg = uploaded
    ? "两段都是 ASR 转写：红色删除线 = 原声转写里未被识别（漏/错）；琥珀底 = 处理后多出的词。"
    : "灰色 = 匹配；红色删除线 = 原文中未被识别（漏/错）；琥珀底 = 转写多出的词。";
  $("#transBody").innerHTML = `
    <div class="trow"><div class="lab">${refLab}</div><div class="txt">${span(ra, "miss")}</div></div>
    <div class="trow"><div class="lab">${hypLab}</div><div class="txt">${span(hb, "extra")}</div></div>
    <div class="legend">${leg}</div>`;
}

// ---------- 离线测评 ----------
async function loadOffline() {
  const r = await fetch("/api/results");
  const d = await r.json();
  $("#offlineNote").textContent = d.note +
    " 试听区展示的是当前这句话的音频、时长与实际移调量。";
  const table = $("#offlineTable");
  const head = `<thead><tr><th>方法</th><th>WER</th><th>o-a EER</th><th>a-a EER</th></tr></thead>`;
  const f = (v) => (v === null || v === undefined ? "—" : Number(v).toFixed(2) + " %");
  let body = `<tr class="base"><td>原始（不匿名）</td><td class="num">${f(d.baseline.wer)}</td>
    <td class="num">${f(d.baseline.oo)}</td><td class="num">${f(d.baseline.oo)}</td></tr>`;
  for (const row of d.rows) {
    body += `<tr><td>${row.method}</td><td class="num">${f(row.wer)}</td>
      <td class="num">${f(row.oa)}</td><td class="num">${f(row.aa)}</td></tr>`;
  }
  table.innerHTML = head + "<tbody>" + body + "</tbody>";
  $("#logPre").textContent = d.logs || "";
}

// ---------- 录音（浏览器麦克风 → 16 kHz 单声道 WAV） ----------
const REC = { recorder: null, stream: null, chunks: [], startedAt: 0, timer: null };

function encodeWav16(pcm, sr) {
  const n = pcm.length;
  const buf = new ArrayBuffer(44 + n * 2);
  const dv = new DataView(buf);
  const w = (o, s) => { for (let i = 0; i < s.length; i++) dv.setUint8(o + i, s.charCodeAt(i)); };
  w(0, "RIFF"); dv.setUint32(4, 36 + n * 2, true); w(8, "WAVE"); w(12, "fmt ");
  dv.setUint32(16, 16, true); dv.setUint16(20, 1, true); dv.setUint16(22, 1, true);
  dv.setUint32(24, sr, true); dv.setUint32(28, sr * 2, true);
  dv.setUint16(32, 2, true); dv.setUint16(34, 16, true); w(36, "data");
  dv.setUint32(40, n * 2, true);
  let o = 44;
  for (let i = 0; i < n; i++) {
    const s = Math.max(-1, Math.min(1, pcm[i]));
    dv.setInt16(o, s < 0 ? s * 0x8000 : s * 0x7fff, true); o += 2;
  }
  return new Blob([buf], { type: "audio/wav" });
}

function stopRecUI() {
  clearInterval(REC.timer); REC.timer = null;
  $("#recBtn").textContent = "● 录音";
  $("#recBtn").classList.remove("recording");
  $("#recTip").hidden = true;
}

async function toggleRec() {
  if (REC.recorder && REC.recorder.state === "recording") { REC.recorder.stop(); return; }
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    $("#recTip").textContent = "当前浏览器不支持录音。"; $("#recTip").hidden = false; return;
  }
  try {
    REC.stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch (e) {
    $("#recTip").textContent = "无法使用麦克风：" + (e.name === "NotAllowedError"
      ? "没有授权（公网 HTTP 页面浏览器会禁止麦克风，请在本机 127.0.0.1 或 HTTPS 下使用）"
      : e.message);
    $("#recTip").hidden = false; return;
  }
  REC.chunks = [];
  REC.recorder = new MediaRecorder(REC.stream);
  REC.recorder.ondataavailable = (e) => { if (e.data.size) REC.chunks.push(e.data); };
  REC.recorder.onstop = async () => {
    REC.stream.getTracks().forEach((t) => t.stop());
    stopRecUI();
    try {
      const blob = new Blob(REC.chunks, { type: REC.recorder.mimeType || "audio/webm" });
      const ctx = new AudioContext();
      const audio = await ctx.decodeAudioData(await blob.arrayBuffer());
      ctx.close();
      const off = new OfflineAudioContext(1, Math.max(1, Math.ceil(audio.duration * 16000)), 16000);
      const src = off.createBufferSource();
      src.buffer = audio; src.connect(off.destination); src.start();
      const rendered = await off.startRendering();
      const wav = encodeWav16(rendered.getChannelData(0), 16000);
      const stamp = new Date().toISOString().slice(11, 19).replace(/:/g, "");
      setFile(new File([wav], `录音_${stamp}.wav`, { type: "audio/wav" }));
      $("#status").textContent = "录音完成，已作为原声。点击「开始匿名化」。";
    } catch (e) {
      $("#recTip").textContent = "录音转码失败：" + e.message;
      $("#recTip").hidden = false;
    }
  };
  REC.recorder.start();
  $("#recBtn").textContent = "■ 停止录音";
  $("#recBtn").classList.add("recording");
  REC.startedAt = Date.now();
  $("#recTip").hidden = false;
  $("#recTip").textContent = "录音中… 0.0 s";
  REC.timer = setInterval(() => {
    $("#recTip").textContent = `录音中… ${((Date.now() - REC.startedAt) / 1000).toFixed(1)} s`;
  }, 100);
}

// ---------- 事件 ----------
window.addEventListener("DOMContentLoaded", async () => {
  const meta = await fetch("/api/meta").then((r) => r.json());
  window.__META = meta;
  meta.groups.forEach((g) => g.methods.forEach((m) => { S.labels[m.label] = m.id; }));
  renderMethods(meta.groups);
  renderSeg("#directions", meta.directions, S.direction, (v) => { S.direction = v; S.fixedN = null; });
  renderSeg("#spans", meta.spans, S.span, (v) => { S.span = v; S.fixedN = null; });

  $("#file").onchange = (e) => { if (e.target.files[0]) setFile(e.target.files[0]); };
  const drop = $("#drop");
  drop.ondragover = (e) => { e.preventDefault(); drop.classList.add("dragover"); };
  drop.ondragleave = () => drop.classList.remove("dragover");
  drop.ondrop = (e) => {
    e.preventDefault(); drop.classList.remove("dragover");
    if (e.dataTransfer.files[0]) setFile(e.dataTransfer.files[0]);
  };
  $("#demoBtn").onclick = loadDemo;
  $("#recBtn").onclick = toggleRec;
  $("#run").onclick = run;
  $("#logBtn").onclick = () => $("#logDialog").showModal();
  $("#logClose").onclick = () => $("#logDialog").close();
  loadOffline();
  if (new URLSearchParams(location.search).has("demo")) loadDemo();
});
