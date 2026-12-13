const $ = (s) => document.querySelector(s);

// ---------- 方法卡 ----------
let method = "td-psola";
let span = "23";

const META = {
  "td-psola": ["TD-PSOLA", "3.2.1 · 基音同步叠加，谐波结构保持好"],
  "pv-tsm": ["PV-TSM", "3.2.2 · 相位声码器，相位重构引入伪影"],
};

fetch("/api/meta")
  .then((r) => r.json())
  .then(() => {
    const box = $("#methods");
    for (const [k, [title, desc]] of Object.entries(META)) {
      const el = document.createElement("div");
      el.className = "method" + (k === method ? " active" : "");
      el.dataset.method = k;
      el.innerHTML = `<span class="dot"></span><div><b>${title}</b><small>${desc}</small></div>`;
      el.addEventListener("click", () => {
        method = k;
        document.querySelectorAll(".method").forEach((m) => m.classList.toggle("active", m.dataset.method === k));
      });
      box.appendChild(el);
    }
  });

document.querySelectorAll(".span-card").forEach((btn) => {
  btn.addEventListener("click", () => {
    span = btn.dataset.span;
    document.querySelectorAll(".span-card").forEach((b) => b.classList.toggle("active", b === btn));
  });
});

// ---------- 上传 ----------
const drop = $("#drop");
const fileInput = $("#file");

drop.addEventListener("dragover", (e) => { e.preventDefault(); drop.classList.add("over"); });
drop.addEventListener("dragleave", () => drop.classList.remove("over"));
drop.addEventListener("drop", (e) => {
  e.preventDefault();
  drop.classList.remove("over");
  if (e.dataTransfer.files.length) {
    fileInput.files = e.dataTransfer.files;
    showFile();
  }
});
fileInput.addEventListener("change", showFile);

function showFile() {
  const f = fileInput.files[0];
  if (!f) return;
  $("#dropText").textContent = `${f.name}（${(f.size / 1024).toFixed(0)} KB）`;
  drop.classList.add("ready");
}

// ---------- 提交 ----------
$("#run").addEventListener("click", async () => {
  const f = fileInput.files[0];
  const status = $("#status");
  if (!f) { status.textContent = "请先选择一个音频文件"; status.className = "status err"; return; }

  const fd = new FormData();
  fd.append("file", f);
  fd.append("method", method);
  fd.append("span", span);

  $("#run").disabled = true;
  status.className = "status";
  status.textContent = "处理中…";

  try {
    const res = await fetch("/api/anonymize", { method: "POST", body: fd });
    if (!res.ok) throw new Error((await res.json()).detail || res.statusText);
    render(await res.json());
    status.textContent = "完成";
  } catch (err) {
    status.className = "status err";
    status.textContent = "失败：" + err.message;
  } finally {
    $("#run").disabled = false;
  }
});

function render(d) {
  $("#empty").classList.add("hidden");
  $("#result").classList.remove("hidden");
  $("#origAudio").src = d.orig_url;
  $("#anonAudio").src = d.anon_url;

  const cos = d.identity_cosine;
  const cells = [
    ["移调 n", `${d.semitones > 0 ? "+" : ""}${d.semitones}`],
    ["音高比 α", d.alpha.toFixed(3)],
    ["F0 中位数", `${d.f0_orig} → ${d.f0_anon} Hz`],
    ["身份相似度", cos === null ? "—" : cos.toFixed(3)],
    ["时长", `${d.duration_sec} s`],
  ];

  $("#metrics").innerHTML = cells
    .map(([k, v]) => {
      let cls = "";
      if (k === "身份相似度" && cos !== null) cls = cos < 0.5 ? "good" : "warn";
      return `<div class="metric"><div class="k">${k}</div><div class="v ${cls}">${v}</div></div>`;
    })
    .join("");

  const img = $("#plot");
  img.src = d.plot_url;
}
