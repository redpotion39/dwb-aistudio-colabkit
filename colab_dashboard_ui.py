"""Clean, zero-build HTML/CSS/JS frontend for the vdoLab / h3Colab Worker Dashboard."""

from __future__ import annotations

DASHBOARD_HTML = r"""<!doctype html>
<html lang="th" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>vdoLab GPU Worker Dashboard</title>
<style>
  :root {
    --bg: #0f1115; --surface: #171a21; --border: #262b36;
    --text: #eceff4; --muted: #9aa3b2; --accent: #3b82f6;
    --ok: #22c55e; --warn: #f59e0b; --err: #ef4444;
  }
  [data-theme="light"] {
    --bg: #f6f7f9; --surface: #ffffff; --border: #dce1e8;
    --text: #111827; --muted: #525d70; --accent: #2563eb;
    --ok: #16a34a; --warn: #d97706; --err: #dc2626;
  }
  * { box-sizing: border-box; }
  body { margin: 0; font: 14px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif; background: var(--bg); color: var(--text); }
  .wrap { max-width: 1120px; margin: 0 auto; padding: 20px 18px 48px; }
  header { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px; padding-bottom: 16px; border-bottom: 1px solid var(--border); }
  h1 { font-size: 18px; margin: 0; font-weight: 700; letter-spacing: -0.01em; }
  .toolbar { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
  button, a.btn {
    border: 1px solid var(--border); background: var(--surface); color: var(--text);
    padding: 7px 12px; border-radius: 6px; font: inherit; font-weight: 500; cursor: pointer; text-decoration: none; display: inline-flex; align-items: center; gap: 6px;
  }
  button.primary, a.btn.primary { background: var(--accent); border-color: var(--accent); color: #fff; }
  button.danger { border-color: var(--err); color: var(--err); }
  button:disabled { opacity: 0.45; cursor: not-allowed; }
  .metrics { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 10px; margin: 16px 0; }
  .stat { background: var(--surface); border: 1px solid var(--border); border-radius: 8px; padding: 12px 14px; }
  .stat .k { font-size: 12px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.04em; }
  .stat .v { font-size: 16px; font-weight: 600; margin-top: 4px; }
  .card { background: var(--surface); border: 1px solid var(--border); border-radius: 8px; padding: 14px 16px; margin-bottom: 14px; }
  .card h2 { font-size: 15px; margin: 0 0 10px; }
  .row { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
  input[type="text"], input[type="password"] {
    flex: 1; min-width: 220px; padding: 8px 10px; border-radius: 6px;
    border: 1px solid var(--border); background: var(--bg); color: var(--text); font: inherit;
  }
  code.cmd {
    display: block; background: var(--bg); border: 1px solid var(--border); border-radius: 6px;
    padding: 9px 11px; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12.5px;
    overflow-x: auto; white-space: pre-wrap; word-break: break-all; margin-top: 8px;
  }
  .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(310px, 1fr)); gap: 12px; }
  .pack { background: var(--surface); border: 1px solid var(--border); border-radius: 8px; padding: 14px; display: flex; flex-direction: column; gap: 8px; }
  .pack-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 8px; }
  .pack-title { font-weight: 600; font-size: 15px; }
  .badge { font-size: 11.5px; font-weight: 600; padding: 2px 8px; border-radius: 999px; border: 1px solid var(--border); white-space: nowrap; }
  .badge.ready { color: var(--ok); border-color: var(--ok); }
  .badge.downloading, .badge.queued { color: var(--warn); border-color: var(--warn); }
  .badge.error { color: var(--err); border-color: var(--err); }
  .muted { color: var(--muted); font-size: 13px; }
  .msg { font-size: 12.5px; color: var(--muted); min-height: 18px; }
  .err-box { color: var(--err); font-size: 13px; margin-top: 6px; }
  .ok-box { color: var(--ok); font-size: 13px; margin-top: 6px; }
  .banner { border: 1px solid var(--warn); background: var(--surface); border-radius: 8px; padding: 10px 14px; margin-top: 16px; font-size: 13px; }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>vdoLab GPU Worker Dashboard</h1>
      <div class="muted" id="subhead">Unified LTX-2.5 · MiniMax H3 · Qwen Image · VoxCPM2 · ACE-Step 1.5 · Lip-Sync</div>
    </div>
    <div class="toolbar">
      <a class="btn" id="btn-comfy" href="#" target="_blank" rel="noopener">ComfyUI (:8188)</a>
      <button id="btn-zip" class="primary">Download Outputs ZIP</button>
      <button id="btn-lang">TH / EN</button>
      <button id="btn-theme">Theme</button>
    </div>
  </header>

  <section class="metrics">
    <div class="stat"><div class="k">GPU</div><div class="v" id="m-gpu">-</div></div>
    <div class="stat"><div class="k">VRAM</div><div class="v" id="m-vram">-</div></div>
    <div class="stat"><div class="k">Disk Free</div><div class="v" id="m-disk">-</div></div>
    <div class="stat"><div class="k">Outputs</div><div class="v" id="m-out">-</div></div>
  </section>

  <section class="card">
    <h2 data-i18n="conn_title">การเชื่อมต่อ (API Token & Local Sync)</h2>
    <div class="row">
      <input type="password" id="api-token" placeholder="API_TOKEN (X-BDUB-Token)">
      <button id="btn-save-api" class="primary" data-i18n="connect">Connect</button>
      <button id="btn-copy-cmd" data-i18n="copy_cmd">Copy run_pipeline cmd</button>
    </div>
    <code class="cmd" id="sync-cmd">...</code>
    <div id="auth-msg" class="msg"></div>
  </section>

  <section class="card">
    <h2 data-i18n="hf_title">Hugging Face Token (โหลดโมเดลเร็ว + ปลดล็อก LTX-2.5 Official INT8)</h2>
    <div class="row">
      <input type="password" id="hf-token" placeholder="hf_xxxxxxxxxxxxxxxxxxxxxxxx">
      <button id="btn-save-hf" class="primary" data-i18n="save">Save</button>
    </div>
    <div id="hf-status" class="msg"></div>
  </section>

  <section>
    <div class="row" style="justify-content:space-between;margin-bottom:10px;">
      <h2 style="margin:0;font-size:15px;" data-i18n="packs_title">เลือกชุดโมเดลที่จะโหลด (Selective Model Packs)</h2>
      <span class="muted" id="queue-hint"></span>
    </div>
    <div class="grid" id="packs-grid"></div>
  </section>

  <div class="banner" data-i18n="destroy_warn">
    คำเตือน Vast.ai: กด Download Outputs ZIP ลงเครื่องก่อนเลิกใช้ แล้วกด Destroy (ไม่ใช่ Stop) เพื่อไม่ให้เสียค่าเก็บดิสก์รายชั่วโมง
  </div>
</div>

<script>
const I18N = {
  th: {
    conn_title: "การเชื่อมต่อ (API Token & Local Sync)",
    connect: "เชื่อมต่อ", copy_cmd: "คัดลอกคำสั่งเชื่อมต่อ",
    hf_title: "Hugging Face Token (โหลดโมเดลเร็ว + ปลดล็อก LTX-2.5 Official INT8)",
    save: "บันทึก", packs_title: "เลือกชุดโมเดลที่จะโหลด (Selective Model Packs)",
    destroy_warn: "คำเตือน Vast.ai: กด Download Outputs ZIP ลงเครื่องก่อนเลิกใช้ แล้วกด Destroy (ไม่ใช่ Stop) เพื่อไม่ให้เสียค่าเก็บดิสก์รายชั่วโมง",
    dl: "โหลดชุดนี้", cancel: "ยกเลิก", retry: "ลองใหม่", ready: "พร้อมใช้",
    queued: "รอคิว", downloading: "กำลังโหลด", idle: "ยังไม่โหลด", error: "ผิดพลาด"
  },
  en: {
    conn_title: "Connection (API Token & Local Sync)",
    connect: "Connect", copy_cmd: "Copy run_pipeline cmd",
    hf_title: "Hugging Face Token (Faster downloads + LTX-2.5 Official INT8)",
    save: "Save", packs_title: "Selective Model Packs",
    destroy_warn: "Vast.ai tip: Download Outputs ZIP before finishing, then Destroy (not Stop) the instance to avoid hourly disk charges.",
    dl: "Download Pack", cancel: "Cancel", retry: "Retry", ready: "Ready",
    queued: "Queued", downloading: "Downloading", idle: "Not Loaded", error: "Error"
  }
};

let lang = localStorage.getItem("vdolab_lang") || "th";
let theme = localStorage.getItem("vdolab_theme") || "dark";
const urlParams = new URLSearchParams(location.search);
let apiToken = urlParams.get("token") || localStorage.getItem("vdolab_api_token") || "";
if (apiToken) localStorage.setItem("vdolab_api_token", apiToken);
if (urlParams.has("token") && history.replaceState) {
  history.replaceState(null, "", location.pathname);
}

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
}

document.documentElement.dataset.theme = theme;
document.getElementById("api-token").value = apiToken;

function t(k) { return (I18N[lang] && I18N[lang][k]) || k; }
function applyI18n() {
  document.querySelectorAll("[data-i18n]").forEach(el => { el.textContent = t(el.dataset.i18n); });
}
applyI18n();

document.getElementById("btn-lang").onclick = () => {
  lang = lang === "th" ? "en" : "th";
  localStorage.setItem("vdolab_lang", lang);
  applyI18n(); refresh();
};
document.getElementById("btn-theme").onclick = () => {
  theme = theme === "dark" ? "light" : "dark";
  localStorage.setItem("vdolab_theme", theme);
  document.documentElement.dataset.theme = theme;
};
document.getElementById("btn-save-api").onclick = () => {
  apiToken = document.getElementById("api-token").value.trim();
  localStorage.setItem("vdolab_api_token", apiToken);
  refresh();
};

function authHeaders(json=false) {
  const h = {};
  if (apiToken) h["X-BDUB-Token"] = apiToken;
  if (json) h["Content-Type"] = "application/json";
  return h;
}

async function apiFetch(path, opts={}) {
  const r = await fetch(path, { ...opts, headers: { ...authHeaders(!!opts.body), ...(opts.headers || {}) } });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.detail || `HTTP ${r.status}`);
  return data;
}

document.getElementById("btn-save-hf").onclick = async () => {
  const tok = document.getElementById("hf-token").value.trim();
  const box = document.getElementById("hf-status");
  try {
    const res = await apiFetch("/v1/dashboard/hf-token", { method: "POST", body: JSON.stringify({ token: tok }) });
    box.className = "ok-box";
    box.textContent = res.message || "Saved HF token";
    document.getElementById("hf-token").value = "";
    refresh();
  } catch (e) {
    box.className = "err-box";
    box.textContent = e.message;
  }
};

document.getElementById("btn-zip").onclick = async () => {
  try {
    const r = await fetch("/v1/dashboard/outputs/zip", { headers: authHeaders(false) });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const blob = await r.blob();
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "vdolab_outputs.zip";
    a.click();
    URL.revokeObjectURL(a.href);
  } catch (e) { alert("ZIP download failed: " + e.message); }
};

document.getElementById("btn-copy-cmd").onclick = () => {
  navigator.clipboard.writeText(document.getElementById("sync-cmd").textContent);
};

async function triggerPack(id, method) {
  try {
    await apiFetch(`/v1/dashboard/packs/${id}/download`, { method });
    refresh();
  } catch (e) { alert(e.message); }
}

async function refresh() {
  const authMsg = document.getElementById("auth-msg");
  try {
    const s = await apiFetch("/v1/dashboard/status");
    authMsg.textContent = "";
    document.getElementById("m-gpu").textContent = s.gpu || "CPU";
    document.getElementById("m-vram").textContent = s.vram_total_mb ? `${(s.vram_used_mb/1024).toFixed(1)} / ${(s.vram_total_mb/1024).toFixed(1)} GB` : "-";
    document.getElementById("m-disk").textContent = `${s.disk_free_gb.toFixed(1)} / ${s.disk_total_gb.toFixed(1)} GB`;
    document.getElementById("m-out").textContent = `${s.output_files} files (${s.output_mb.toFixed(1)} MB)`;

    const bestUrl = s.vast_direct_url || s.tunnel_url || location.origin;
    const tokShow = apiToken || "<API_TOKEN>";
    document.getElementById("sync-cmd").textContent =
      `python run_pipeline.py --url "${bestUrl}" --token "${tokShow}" --save-tunnel --check`;

    const comfyBtn = document.getElementById("btn-comfy");
    const isTunnelHost = /(trycloudflare\.com|ngrok|serveo|pinggy|loca\.lt)$/i.test(location.hostname);
    if (s.comfy_url) {
      comfyBtn.href = s.comfy_url;
      comfyBtn.style.opacity = "1";
      comfyBtn.title = "Open ComfyUI";
    } else if (!isTunnelHost) {
      comfyBtn.href = `${location.protocol}//${location.hostname}:8188`;
      comfyBtn.style.opacity = "1";
      comfyBtn.title = "Open ComfyUI (:8188)";
    } else {
      comfyBtn.removeAttribute("href");
      comfyBtn.style.opacity = "0.45";
      comfyBtn.title = "ComfyUI :8188 requires Vast Direct port (not exposed over single-port tunnel)";
    }

    const hfBox = document.getElementById("hf-status");
    if (s.hf_token_set) {
      hfBox.className = "ok-box";
      hfBox.textContent = `HF Token active: ${s.hf_token_masked}` + (s.hf_user ? ` (${s.hf_user})` : "");
    } else if (!hfBox.textContent) {
      hfBox.className = "msg";
      hfBox.textContent = "No HF_TOKEN saved yet.";
    }

    const grid = document.getElementById("packs-grid");
    grid.innerHTML = "";
    for (const p of (s.packs || [])) {
      const card = document.createElement("div");
      card.className = "pack";
      const stLabel = t(p.status);
      const isBusy = p.status === "queued" || p.status === "downloading";
      const btnHtml = isBusy
        ? `<button class="danger" onclick="triggerPack('${p.id}','DELETE')">${t("cancel")}</button>`
        : (p.status === "ready"
            ? `<button disabled>${t("ready")}</button>`
            : `<button class="primary" onclick="triggerPack('${p.id}','POST')">${p.status === "error" ? t("retry") : t("dl")}</button>`);
      card.innerHTML = `
        <div class="pack-head">
          <div>
            <div class="pack-title">${esc(p.title)}</div>
            <div class="muted">${esc(p.size_gb)} GB · ${esc(p.desc)}</div>
          </div>
          <span class="badge ${esc(p.status)}">${esc(stLabel)}</span>
        </div>
        <div class="msg">${esc(p.detail || "")}</div>
        <div class="row">${btnHtml}</div>
      `;
      grid.appendChild(card);
    }
  } catch (e) {
    authMsg.className = "err-box";
    authMsg.textContent = `Auth / Connection: ${e.message}`;
  }
}

refresh();
setInterval(refresh, 4000);
</script>
</body>
</html>
"""
