const $ = (s) => document.querySelector(s);

// ---------- 配色 ----------
const themeSel = $("#theme");
const savedTheme = localStorage.getItem("sa-theme") || "gold";
document.body.dataset.theme = savedTheme;
themeSel.value = savedTheme;
themeSel.addEventListener("change", () => {
  document.body.dataset.theme = themeSel.value;
  localStorage.setItem("sa-theme", themeSel.value);
});

// ---------- 标签页 ----------
document.querySelectorAll(".tab").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".panel").forEach((p) => p.classList.remove("active"));
    btn.classList.add("active");
    $("#tab-" + btn.dataset.tab).classList.add("active");
    if (btn.dataset.tab === "results") loadResults();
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

// ---------- 方法列表 ----------
fetch("/api/meta")
  .then((r) => r.json())
  .then((d) => {
    const sel = $("#method");
    for (const [k, label] of Object.entries(d.methods)) {
      const o = document.createElement("option");
      o.value = k;
      o.textContent = label;
      sel.appendChild(o);
    }
  });

$("#manual").addEventListener("input", (e) => { $("#manualOut").value = e.target.value; });

// ---------- 提交 ----------
$("#run").addEventListener("click", async () => {
  const f = fileInput.files[0];
  const status = $("#status");
  if (!f) { status.textContent = "请先选择一个音频文件"; status.className = "status err"; return; }

  const fd = new FormData();
  fd.append("file", f);
  fd.append("method", $("#method").value);
  fd.append("span", $("#span").value);
  fd.append("manual_n", $("#manual").value);

  $("#run").disabled = true;
  status.className = "status";
  status.textContent = "处理中……（PV/PSOLA 约 1~2 秒）";

  try {
    const res = await fetch("/api/anonymize", { method: "POST", body: fd });
    if (!res.ok) throw new Error((await res.json()).detail || res.statusText);
    const d = await res.json();
    render(d);
    status.textContent = `完成，用时 ${d.elapsed_ms} ms`;
  } catch (err) {
    status.className = "status err";
    status.textContent = "失败：" + err.message;
  } finally {
    $("#run").disabled = false;
  }
});

function render(d) {
  $("#players").classList.remove("hidden");
  $("#origAudio").src = d.orig_url;
  $("#anonAudio").src = d.anon_url;

  const m = [
    { k: "移调", v: `${d.semitones > 0 ? "+" : ""}${d.semitones} 半音`, cls: "" },
    { k: "音高比 α", v: d.alpha, cls: "" },
    { k: "F0", v: `${d.f0_orig} → ${d.f0_anon} Hz`, cls: "" },
    { k: "身份相似度", v: d.identity_cosine ?? "—", cls: d.identity_cosine !== null && d.identity_cosine < 0.5 ? "good" : "warn" },
    { k: "时长", v: `${d.duration_sec} s`, cls: "" },
  ];
  $("#metrics").innerHTML = m
    .map((x) => `<div class="metric"><div class="k">${x.k}</div><div class="v ${x.cls}">${x.v}</div></div>`)
    .join("");

  const img = $("#plot");
  img.src = d.plot_url;
  img.classList.remove("hidden");
}

// ---------- 结果表 ----------
let resultsLoaded = false;

async function loadResults() {
  if (resultsLoaded) return;
  const data = await (await fetch("/api/results")).json();
  resultsLoaded = true;

  $("#noteEcapa").textContent = data.ecapa.note;
  $("#noteKaldi").textContent = data.kaldi.note;

  $("#tableEcapa").innerHTML = buildTable(data.ecapa.rows, ["method", "oo", "oa", "aa", "f0", "gvd", "wer"]);
  $("#tableKaldi").innerHTML = buildTable(data.kaldi.rows, ["method", "oo", "oa", "aa"]);
}

const HEAD = { method: "方法", oo: "o-o", oa: "o-a", aa: "a-a", f0: "F0 相关", gvd: "GVD", wer: "WER" };
const PCT = new Set(["oo", "oa", "aa", "wer"]);
const RAW3 = new Set(["f0", "gvd"]);

function buildTable(rows, keys) {
  // o-a / a-a 越高越"隐私"，标出每列最大值
  const best = {};
  for (const k of ["oa", "aa"]) {
    if (keys.includes(k)) {
      best[k] = Math.max(...rows.map((r) => Number(r[k])));
    }
  }

  const head = `<thead><tr>${keys.map((k) => `<th>${HEAD[k] || k}</th>`).join("")}</tr></thead>`;
  const body = rows
    .map((r) => {
      const tds = keys.map((k) => {
        const v = r[k];
        if (k === "method") return `<td>${v}</td>`;
        if (typeof v !== "number") return `<td>—</td>`;
        const cls = best[k] !== undefined && v === best[k] ? ' class="best"' : "";
        const txt = RAW3.has(k) ? v.toFixed(3) : `${v.toFixed(2)} %`;
        return `<td${cls}>${txt}</td>`;
      });
      return `<tr>${tds.join("")}</tr>`;
    })
    .join("");
  return head + `<tbody>${body}</tbody>`;
}
