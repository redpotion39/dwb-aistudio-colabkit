"""Modern tabbed zero-build HTML/CSS/JS frontend for the vdoLab / h3Colab Worker Dashboard."""

from __future__ import annotations

DASHBOARD_HTML = r"""<!doctype html>
<html lang="th" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>vdoLab GPU Worker Dashboard</title>
<style>
  :root {
    --bg: #0b0d12; --surface: #131722; --surface2: #191f2d; --border: #252c3d;
    --text: #f1f4f9; --muted: #8f9bb3; --accent: #3b82f6; --gold: #e8d9b5;
    --ok: #22c55e; --warn: #f59e0b; --err: #ef4444;
    --shadow: 0 8px 24px rgba(0,0,0,.35);
  }
  [data-theme="light"] {
    --bg: #f4f6fa; --surface: #ffffff; --surface2: #f8fafc; --border: #dce2ec;
    --text: #0f172a; --muted: #5b667a; --accent: #2563eb; --gold: #926c2a;
    --ok: #16a34a; --warn: #d97706; --err: #dc2626;
    --shadow: 0 4px 16px rgba(15,23,42,.06);
  }
  * { box-sizing: border-box; }
  body { margin: 0; font: 14px/1.55 system-ui, -apple-system, "Segoe UI", sans-serif; background: var(--bg); color: var(--text); }
  .wrap { max-width: 1180px; margin: 0 auto; padding: 18px 18px 56px; }
  header {
    display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 14px;
    padding: 14px 18px; background: var(--surface); border: 1px solid var(--border);
    border-radius: 12px; box-shadow: var(--shadow);
  }
  .brand { display: flex; align-items: center; gap: 12px; }
  .logo {
    width: 38px; height: 38px; border-radius: 10px; display: grid; place-items: center;
    background: linear-gradient(135deg, rgba(232,217,181,.22), rgba(59,130,246,.22));
    border: 1px solid rgba(232,217,181,.38); color: var(--gold); font-weight: 800; font-size: 15px;
  }
  h1 { font-size: 17px; margin: 0; font-weight: 700; letter-spacing: -0.01em; display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  .pill {
    display: inline-flex; align-items: center; gap: 6px; padding: 2px 10px; border-radius: 999px;
    font-size: 11.5px; font-weight: 600; border: 1px solid var(--border); background: var(--surface2);
  }
  .dot { width: 7px; height: 7px; border-radius: 50%; background: var(--muted); }
  .pill.ok .dot { background: var(--ok); box-shadow: 0 0 8px var(--ok); }
  .pill.busy .dot { background: var(--warn); box-shadow: 0 0 8px var(--warn); }
  .pill.err .dot { background: var(--err); }
  .toolbar { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
  button, a.btn {
    border: 1px solid var(--border); background: var(--surface2); color: var(--text);
    padding: 7px 13px; border-radius: 8px; font: inherit; font-size: 13px; font-weight: 500;
    cursor: pointer; text-decoration: none; display: inline-flex; align-items: center; gap: 6px;
    transition: border-color .15s, transform .08s, background .15s;
  }
  button:hover, a.btn:hover { border-color: var(--accent); }
  button:active, a.btn:active { transform: translateY(1px); }
  button.primary, a.btn.primary { background: var(--accent); border-color: var(--accent); color: #fff; }
  button.gold { border-color: rgba(232,217,181,.45); color: var(--gold); }
  button.danger { border-color: var(--err); color: var(--err); }
  button:disabled, a.btn.disabled { opacity: 0.45; pointer-events: none; cursor: not-allowed; }

  .tabs {
    display: flex; flex-wrap: wrap; gap: 6px; margin: 16px 0 14px; padding: 5px;
    background: var(--surface); border: 1px solid var(--border); border-radius: 10px;
  }
  .tab {
    flex: 1 1 auto; justify-content: center; border: none; background: transparent; color: var(--muted);
    padding: 8px 14px; border-radius: 7px; font-weight: 600; font-size: 13px;
  }
  .tab.active { background: var(--surface2); color: var(--text); border: 1px solid var(--border); box-shadow: 0 2px 8px rgba(0,0,0,.18); }
  .tab-pane { display: none; }
  .tab-pane.active { display: block; }

  .metrics { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; margin-bottom: 14px; }
  .stat { background: var(--surface); border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; box-shadow: var(--shadow); }
  .stat .k { font-size: 11.5px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.05em; display: flex; justify-content: space-between; }
  .stat .v { font-size: 17px; font-weight: 700; margin-top: 5px; }
  .bar-track { height: 6px; background: var(--bg); border-radius: 999px; overflow: hidden; margin-top: 9px; border: 1px solid var(--border); }
  .bar-fill { height: 100%; background: var(--accent); border-radius: 999px; transition: width .35s ease; }
  .bar-fill.warn { background: var(--warn); }
  .bar-fill.err { background: var(--err); }

  .card { background: var(--surface); border: 1px solid var(--border); border-radius: 10px; padding: 16px 18px; margin-bottom: 14px; box-shadow: var(--shadow); }
  .card-head { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 10px; }
  .card h2 { font-size: 15px; margin: 0; font-weight: 600; }
  .row { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
  input[type="text"], input[type="password"] {
    flex: 1; min-width: 220px; padding: 8px 11px; border-radius: 8px;
    border: 1px solid var(--border); background: var(--bg); color: var(--text); font: inherit;
  }
  code.cmd {
    display: block; background: var(--bg); border: 1px solid var(--border); border-radius: 8px;
    padding: 10px 12px; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12.5px;
    overflow-x: auto; white-space: pre-wrap; word-break: break-all; margin-top: 8px; color: var(--gold);
  }
  .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 12px; }
  .pack { background: var(--surface); border: 1px solid var(--border); border-radius: 10px; padding: 15px; display: flex; flex-direction: column; gap: 9px; box-shadow: var(--shadow); }
  .pack-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 8px; }
  .pack-title { font-weight: 600; font-size: 15px; }
  .badge { font-size: 11.5px; font-weight: 600; padding: 2px 9px; border-radius: 999px; border: 1px solid var(--border); white-space: nowrap; }
  .badge.ready { color: var(--ok); border-color: rgba(34,197,94,.45); background: rgba(34,197,94,.08); }
  .badge.downloading, .badge.queued { color: var(--warn); border-color: rgba(245,158,11,.45); background: rgba(245,158,11,.08); }
  .badge.error { color: var(--err); border-color: rgba(239,68,68,.45); background: rgba(239,68,68,.08); }
  .muted { color: var(--muted); font-size: 12.5px; }
  .msg { font-size: 12.5px; color: var(--muted); min-height: 18px; margin-top: 6px; }
  .err-box { color: var(--err); font-size: 13px; margin-top: 6px; }
  .ok-box { color: var(--ok); font-size: 13px; margin-top: 6px; }

  .live-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 10px; }
  .live-item { background: var(--bg); border: 1px solid var(--border); border-radius: 8px; padding: 10px 12px; }
  .live-item .lbl { font-size: 11.5px; color: var(--muted); text-transform: uppercase; }
  .live-item .val { font-size: 13.5px; font-weight: 600; margin-top: 3px; word-break: break-word; }

  .file-list { display: flex; flex-direction: column; gap: 8px; }
  .file-row {
    display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px;
    padding: 10px 12px; background: var(--bg); border: 1px solid var(--border); border-radius: 8px;
  }
  .file-meta { display: flex; align-items: center; gap: 12px; min-width: 0; flex: 1; }
  .file-actions { display: flex; align-items: center; gap: 6px; }
  .thumb-box {
    position: relative; width: 52px; height: 52px; border-radius: 8px; overflow: hidden; flex-shrink: 0;
    background: var(--surface2); border: 1px solid var(--border); display: grid; place-items: center; cursor: pointer;
  }
  .thumb-box img { width: 100%; height: 100%; object-fit: cover; display: block; }
  .thumb-play {
    position: absolute; inset: 0; display: grid; place-items: center; background: rgba(0,0,0,.32);
    color: #fff; font-size: 16px; text-shadow: 0 1px 4px rgba(0,0,0,.8);
  }
  .thumb-audio { font-size: 20px; color: var(--gold); }
  .file-title { font-weight: 600; cursor: pointer; word-break: break-all; }
  .file-title:hover { color: var(--accent); text-decoration: underline; }
  .ext-tag {
    font-size: 11px; font-weight: 700; padding: 3px 7px; border-radius: 6px;
    background: var(--surface2); border: 1px solid var(--border); color: var(--gold); text-transform: uppercase;
  }
  .preview-backdrop {
    position: fixed; inset: 0; background: rgba(0,0,0,.78); backdrop-filter: blur(4px);
    display: none; align-items: center; justify-content: center; z-index: 9999; padding: 20px;
  }
  .preview-backdrop.open { display: flex; }
  .preview-modal {
    background: var(--surface); border: 1px solid var(--border); border-radius: 12px;
    max-width: min(92vw, 960px); max-height: 92vh; width: auto; min-width: 320px;
    display: flex; flex-direction: column; overflow: hidden; box-shadow: 0 20px 60px rgba(0,0,0,.6);
  }
  .preview-head {
    display: flex; align-items: center; justify-content: space-between; gap: 12px;
    padding: 12px 16px; border-bottom: 1px solid var(--border);
  }
  .preview-body {
    padding: 16px; display: flex; align-items: center; justify-content: center;
    background: var(--bg); overflow: auto; max-height: calc(92vh - 64px);
  }
  .preview-body img, .preview-body video {
    max-width: 100%; max-height: 76vh; border-radius: 8px; background: #000;
  }
  .preview-body audio { width: min(520px, 80vw); }
  .cap-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); gap: 10px; }
  .banner { border: 1px solid rgba(245,158,11,.45); background: rgba(245,158,11,.06); border-radius: 10px; padding: 11px 14px; margin-top: 16px; font-size: 13px; }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div class="brand">
      <div class="logo">VL</div>
      <div>
        <h1>
          vdoLab GPU Worker Dashboard
          <span class="pill" id="live-pill"><span class="dot"></span><span id="live-pill-txt">Connecting...</span></span>
        </h1>
        <div class="muted" id="subhead">Unified MiniMax H3 (544p · Loop · RelayVSR 2×) · Tela · LTX-2.5 · Qwen Image · VoxCPM2 · ACE-Step 1.5 · Lip-Sync</div>
      </div>
    </div>
    <div class="toolbar">
      <a class="btn" id="btn-comfy" href="#" target="_blank" rel="noopener">ComfyUI (:8188)</a>
      <button id="btn-release-vram" class="gold" data-i18n="free_vram">Free VRAM</button>
      <button id="btn-zip" class="primary">Download Outputs ZIP</button>
      <button id="btn-lang">TH / EN</button>
      <button id="btn-theme">Theme</button>
    </div>
  </header>

  <nav class="tabs" role="tablist">
    <button class="tab active" data-tab="overview" data-i18n="tab_overview">ภาพรวม &amp; คิวงาน</button>
    <button class="tab" data-tab="packs" data-i18n="tab_packs">ชุดโมเดล (Packs)</button>
    <button class="tab" data-tab="outputs" id="tab-btn-outputs" data-i18n="tab_outputs">ไฟล์ผลลัพธ์ (Outputs)</button>
    <button class="tab" data-tab="engines" data-i18n="tab_engines">เอนจิน &amp; คำสั่ง CLI</button>
  </nav>

  <!-- TAB 1: OVERVIEW -->
  <section id="pane-overview" class="tab-pane active">
    <div class="metrics">
      <div class="stat">
        <div class="k"><span>GPU</span><span id="m-gpu-sub">CUDA</span></div>
        <div class="v" id="m-gpu">-</div>
      </div>
      <div class="stat">
        <div class="k"><span>VRAM</span><span id="m-vram-pct">-</span></div>
        <div class="v" id="m-vram">-</div>
        <div class="bar-track"><div class="bar-fill" id="bar-vram" style="width:0%"></div></div>
      </div>
      <div class="stat">
        <div class="k"><span>Disk Free</span><span id="m-disk-pct">-</span></div>
        <div class="v" id="m-disk">-</div>
        <div class="bar-track"><div class="bar-fill" id="bar-disk" style="width:0%"></div></div>
      </div>
      <div class="stat">
        <div class="k"><span>Outputs</span><span id="m-out-sub">Files</span></div>
        <div class="v" id="m-out">-</div>
      </div>
    </div>

    <div class="card">
      <div class="card-head">
        <h2 data-i18n="live_title">สถานะคิวและล็อก GPU แบบเรียลไทม์ (Collision-Safe)</h2>
        <span class="muted" id="last-refresh">-</span>
      </div>
      <div class="live-grid">
        <div class="live-item"><div class="lbl">H3 / Video Worker</div><div class="val" id="live-h3">-</div></div>
        <div class="live-item"><div class="lbl">Lip-Sync Worker</div><div class="val" id="live-ls">-</div></div>
        <div class="live-item"><div class="lbl">Model Pack Loader</div><div class="val" id="live-pack">-</div></div>
      </div>
      <div style="margin-top:12px;">
        <div class="muted" style="margin-bottom:6px;font-weight:600;" data-i18n="queue_list_title">รายการคิวงาน (Queue &amp; Recent Jobs)</div>
        <div class="file-list" id="queue-list"><div class="muted">-</div></div>
      </div>
    </div>

    <div class="card">
      <div class="card-head">
        <h2 data-i18n="recent_done_title">ไฟล์ที่เสร็จแล้วล่าสุด (Completed Files)</h2>
        <button class="btn" id="btn-goto-outputs" data-i18n="view_all_files">ดูทั้งหมด</button>
      </div>
      <div class="file-list" id="overview-outputs"><div class="muted">-</div></div>
    </div>

    <div class="card">
      <div class="card-head"><h2 data-i18n="conn_title">การเชื่อมต่อ (API Token &amp; Local Sync)</h2></div>
      <div class="row">
        <input type="password" id="api-token" placeholder="API_TOKEN (X-BDUB-Token)">
        <button id="btn-save-api" class="primary" data-i18n="connect">เชื่อมต่อ</button>
        <button id="btn-copy-cmd" data-i18n="copy_cmd">คัดลอกคำสั่งเชื่อมต่อ</button>
      </div>
      <code class="cmd" id="sync-cmd">...</code>
      <div id="auth-msg" class="msg"></div>
    </div>

    <div class="card">
      <div class="card-head"><h2 data-i18n="hf_title">Hugging Face Token (โหลดโมเดลเร็ว + ปลดล็อก LTX-2.5 Official INT8)</h2></div>
      <div class="row">
        <input type="password" id="hf-token" placeholder="hf_xxxxxxxxxxxxxxxxxxxxxxxx">
        <button id="btn-save-hf" class="primary" data-i18n="save">บันทึก</button>
      </div>
      <div id="hf-status" class="msg"></div>
    </div>
  </section>

  <!-- TAB 2: PACKS -->
  <section id="pane-packs" class="tab-pane">
    <div class="card" style="padding:12px 16px;">
      <div class="row" style="justify-content:space-between;">
        <h2 style="margin:0;font-size:15px;" data-i18n="packs_title">เลือกชุดโมเดลที่จะโหลด (Selective Model Packs)</h2>
        <span class="muted" id="queue-hint"></span>
      </div>
    </div>
    <div class="grid" id="packs-grid"></div>
  </section>

  <!-- TAB 3: OUTPUTS -->
  <section id="pane-outputs" class="tab-pane">
    <div class="card">
      <div class="card-head">
        <h2 data-i18n="outputs_title">ไฟล์ผลลัพธ์ล่าสุดบนเครื่อง GPU</h2>
        <div class="row">
          <button class="filter-btn primary" data-ext="all">All</button>
          <button class="filter-btn" data-ext="mp4">Video (.mp4)</button>
          <button class="filter-btn" data-ext="wav">Audio (.wav)</button>
          <button class="filter-btn" data-ext="img">Image</button>
        </div>
      </div>
      <div class="file-list" id="outputs-list"><div class="muted">-</div></div>
    </div>
  </section>

  <!-- TAB 4: ENGINES & CLI -->
  <section id="pane-engines" class="tab-pane">
    <div class="card">
      <div class="card-head"><h2 data-i18n="engines_title">ความสามารถของ Worker &amp; จุดเชื่อมต่อ</h2></div>
      <div class="cap-grid" id="cap-grid"></div>
    </div>
    <div class="card">
      <div class="card-head"><h2 data-i18n="cli_title">คำสั่งผลิตงานด่วน (Copy &amp; Run)</h2></div>
      <code class="cmd" id="cli-snippets">...</code>
    </div>
  </section>

  <div class="banner" data-i18n="destroy_warn">
    คำเตือน Vast.ai: กด Download Outputs ZIP ลงเครื่องก่อนเลิกใช้ แล้วกด Destroy (ไม่ใช่ Stop) เพื่อไม่ให้เสียค่าเก็บดิสก์รายชั่วโมง
  </div>
</div>

<div class="preview-backdrop" id="preview-backdrop">
  <div class="preview-modal" onclick="event.stopPropagation()">
    <div class="preview-head">
      <div style="min-width:0;">
        <div id="preview-title" style="font-weight:700;font-size:14px;word-break:break-all;"></div>
        <div id="preview-sub" class="muted"></div>
      </div>
      <div class="file-actions">
        <button id="preview-dl" class="primary">Download</button>
        <button id="preview-close">✕</button>
      </div>
    </div>
    <div class="preview-body" id="preview-body"></div>
  </div>
</div>

<script>
const I18N = {
  th: {
    tab_overview: "ภาพรวม & คิวงาน", tab_packs: "ชุดโมเดล (Packs)", tab_outputs: "ไฟล์ผลลัพธ์ (Outputs)", tab_engines: "เอนจิน & คำสั่ง CLI",
    free_vram: "ล้าง VRAM ว่าง", live_title: "สถานะคิวและล็อก GPU แบบเรียลไทม์ (Collision-Safe)",
    queue_list_title: "รายการคิวงาน (Queue & Recent Jobs)", recent_done_title: "ไฟล์ที่เสร็จแล้วล่าสุด (Completed Files)", view_all_files: "ดูทั้งหมด",
    conn_title: "การเชื่อมต่อ (API Token & Local Sync)", connect: "เชื่อมต่อ", copy_cmd: "คัดลอกคำสั่งเชื่อมต่อ",
    hf_title: "Hugging Face Token (โหลดโมเดลเร็ว + ปลดล็อก LTX-2.5 Official INT8)", save: "บันทึก",
    packs_title: "เลือกชุดโมเดลที่จะโหลด (Selective Model Packs)",
    outputs_title: "ไฟล์ผลลัพธ์ล่าสุดบนเครื่อง GPU", engines_title: "ความสามารถของ Worker & จุดเชื่อมต่อ",
    cli_title: "คำสั่งผลิตงานด่วน (Copy & Run)",
    destroy_warn: "คำเตือน Vast.ai: กด Download Outputs ZIP ลงเครื่องก่อนเลิกใช้ แล้วกด Destroy (ไม่ใช่ Stop) เพื่อไม่ให้เสียค่าเก็บดิสก์รายชั่วโมง",
    dl: "โหลดชุดนี้", cancel: "ยกเลิก", retry: "ลองใหม่", ready: "พร้อมใช้",
    queued: "รอคิว", downloading: "กำลังโหลด", idle: "ยังไม่โหลด", error: "ผิดพลาด", dl_file: "ดาวน์โหลด", preview_file: "พรีวิว"
  },
  en: {
    tab_overview: "Overview & Queue", tab_packs: "Model Packs", tab_outputs: "Outputs", tab_engines: "Engines & CLI",
    free_vram: "Free VRAM", live_title: "Live GPU Queue & Collision-Safe Lock",
    queue_list_title: "Active Queue & Recent Jobs", recent_done_title: "Recent Completed Files", view_all_files: "View All",
    conn_title: "Connection (API Token & Local Sync)", connect: "Connect", copy_cmd: "Copy run_pipeline cmd",
    hf_title: "Hugging Face Token (Faster downloads + LTX-2.5 Official INT8)", save: "Save",
    packs_title: "Selective Model Packs", outputs_title: "Recent Output Files on Worker",
    engines_title: "Worker Capabilities & Endpoints", cli_title: "Quick Production Commands",
    destroy_warn: "Vast.ai tip: Download Outputs ZIP before finishing, then Destroy (not Stop) the instance to avoid hourly disk charges.",
    dl: "Download Pack", cancel: "Cancel", retry: "Retry", ready: "Ready",
    queued: "Queued", downloading: "Downloading", idle: "Not Loaded", error: "Error", dl_file: "Download", preview_file: "Preview"
  }
};

let lang = localStorage.getItem("vdolab_lang") || "th";
let theme = localStorage.getItem("vdolab_theme") || "dark";
let activeTab = localStorage.getItem("vdolab_tab") || "overview";
let outputFilter = "all";
let lastData = null;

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

function switchTab(tabId) {
  activeTab = tabId;
  localStorage.setItem("vdolab_tab", tabId);
  document.querySelectorAll(".tab").forEach(b => b.classList.toggle("active", b.dataset.tab === tabId));
  document.querySelectorAll(".tab-pane").forEach(p => p.classList.toggle("active", p.id === `pane-${tabId}`));
}
document.querySelectorAll(".tab").forEach(b => b.onclick = () => switchTab(b.dataset.tab));
document.getElementById("btn-goto-outputs").onclick = () => switchTab("outputs");
switchTab(activeTab);

document.querySelectorAll(".filter-btn").forEach(b => {
  b.onclick = () => {
    outputFilter = b.dataset.ext;
    document.querySelectorAll(".filter-btn").forEach(x => x.classList.toggle("primary", x === b));
    if (lastData) renderOutputs(lastData.outputs_list || []);
  };
});

document.getElementById("btn-lang").onclick = () => {
  lang = lang === "th" ? "en" : "th";
  localStorage.setItem("vdolab_lang", lang);
  applyI18n();
  refresh();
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

async function downloadAuthedFile(urlPath, fallbackName) {
  const r = await fetch(urlPath, { headers: authHeaders(false) });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  const blob = await r.blob();
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = fallbackName;
  document.body.appendChild(a);
  a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
}

document.getElementById("btn-release-vram").onclick = async () => {
  const msg = document.getElementById("auth-msg");
  try {
    const res = await apiFetch("/v1/dashboard/release-gpu", { method: "POST" });
    msg.className = "ok-box";
    msg.textContent = res.message || "Released idle GPU VRAM";
    refresh();
  } catch (e) {
    msg.className = "err-box";
    msg.textContent = e.message;
  }
};

document.getElementById("btn-save-hf").onclick = async () => {
  const tok = document.getElementById("hf-token").value.trim();
  const box = document.getElementById("hf-status");
  try {
    const res = await apiFetch("/v1/dashboard/hf-token", { method: "POST", body: JSON.stringify({ token: tok }) });
    box.className = "ok-box";
    box.textContent = (res.message || "Saved") + (res.user ? ` (${res.user})` : "");
    document.getElementById("hf-token").value = "";
    refresh();
  } catch (e) {
    box.className = "err-box";
    box.textContent = e.message;
  }
};

document.getElementById("btn-copy-cmd").onclick = async () => {
  const txt = document.getElementById("sync-cmd").textContent;
  await navigator.clipboard.writeText(txt).catch(() => {});
  const box = document.getElementById("auth-msg");
  box.className = "ok-box";
  box.textContent = lang === "th" ? "คัดลอกคำสั่งแล้ว" : "Copied command";
};

document.getElementById("btn-zip").onclick = async () => {
  const box = document.getElementById("auth-msg");
  try {
    await downloadAuthedFile("/v1/dashboard/outputs/zip", "vdolab_outputs.zip");
  } catch (e) {
    box.className = "err-box";
    box.textContent = e.message;
  }
};

async function packAction(id, action) {
  try {
    if (action === "cancel") {
      await apiFetch(`/v1/dashboard/packs/${encodeURIComponent(id)}/download`, { method: "DELETE" });
    } else {
      await apiFetch(`/v1/dashboard/packs/${encodeURIComponent(id)}/download`, { method: "POST" });
    }
    refresh();
  } catch (e) {
    alert(e.message);
  }
}

function _mediaKind(ext) {
  const e = String(ext || "").toLowerCase();
  if (["png", "jpg", "jpeg", "webp", "gif"].includes(e)) return "image";
  if (["mp4", "webm", "mov", "mkv"].includes(e)) return "video";
  if (["wav", "mp3", "flac", "ogg", "m4a"].includes(e)) return "audio";
  return "other";
}

function _mediaUrl(endpoint, rel) {
  const q = new URLSearchParams({ path: rel });
  if (apiToken) q.set("token", apiToken);
  return `${endpoint}?${q.toString()}`;
}

function closePreviewModal() {
  const bd = document.getElementById("preview-backdrop");
  const body = document.getElementById("preview-body");
  bd.classList.remove("open");
  body.innerHTML = "";
}

function openPreviewModal(f) {
  const bd = document.getElementById("preview-backdrop");
  const body = document.getElementById("preview-body");
  const titleEl = document.getElementById("preview-title");
  const subEl = document.getElementById("preview-sub");
  const dlBtn = document.getElementById("preview-dl");
  const kind = _mediaKind(f.ext);
  const url = _mediaUrl("/v1/dashboard/outputs/preview", f.rel);
  titleEl.textContent = f.name;
  subEl.textContent = `${f.group} · ${f.ext.toUpperCase()} · ${f.size_mb} MB`;
  dlBtn.textContent = t("dl_file");
  dlBtn.onclick = () => downloadAuthedFile(`/v1/dashboard/outputs/file?path=${encodeURIComponent(f.rel)}`, f.name);
  if (kind === "image") {
    body.innerHTML = `<img src="${url}" alt="${esc(f.name)}">`;
  } else if (kind === "video") {
    body.innerHTML = `<video src="${url}" controls autoplay loop playsinline></video>`;
  } else if (kind === "audio") {
    body.innerHTML = `<div style="display:flex;flex-direction:column;align-items:center;gap:14px;padding:18px 8px;">
      <div style="font-size:44px;">🎵</div>
      <audio src="${url}" controls autoplay></audio>
    </div>`;
  } else {
    body.innerHTML = `<div class="muted">Preview not supported for .${esc(f.ext)}</div>`;
  }
  bd.classList.add("open");
}

document.getElementById("preview-backdrop").onclick = closePreviewModal;
document.getElementById("preview-close").onclick = closePreviewModal;
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closePreviewModal(); });

function buildFileRow(f) {
  const kind = _mediaKind(f.ext);
  const thumbUrl = _mediaUrl("/v1/dashboard/outputs/thumb", f.rel);
  let thumbHtml = `<span class="ext-tag">${esc(f.ext)}</span>`;
  if (kind === "image") {
    thumbHtml = `<div class="thumb-box" title="${esc(t("preview_file"))}"><img src="${thumbUrl}" loading="lazy" alt=""></div>`;
  } else if (kind === "video") {
    thumbHtml = `<div class="thumb-box" title="${esc(t("preview_file"))}"><img src="${thumbUrl}" loading="lazy" alt=""><span class="thumb-play">▶</span></div>`;
  } else if (kind === "audio") {
    thumbHtml = `<div class="thumb-box" title="${esc(t("preview_file"))}"><span class="thumb-audio">🎵</span></div>`;
  }
  const row = document.createElement("div");
  row.className = "file-row";
  row.innerHTML = `
    <div class="file-meta">
      ${thumbHtml}
      <div style="min-width:0;">
        <div class="file-title">${esc(f.name)}</div>
        <div class="muted">${esc(f.group)} · ${esc(f.ext.toUpperCase())} · ${esc(f.size_mb)} MB</div>
      </div>
    </div>
    <div class="file-actions">
      ${kind !== "other" ? `<button class="btn-prev-file">${esc(t("preview_file"))}</button>` : ""}
      <button class="btn-dl-file">${esc(t("dl_file"))}</button>
    </div>
  `;
  const openPrev = () => openPreviewModal(f);
  const tb = row.querySelector(".thumb-box");
  if (tb) tb.onclick = openPrev;
  const ft = row.querySelector(".file-title");
  if (ft && kind !== "other") ft.onclick = openPrev;
  const pb = row.querySelector(".btn-prev-file");
  if (pb) pb.onclick = openPrev;
  row.querySelector(".btn-dl-file").onclick = () => downloadAuthedFile(`/v1/dashboard/outputs/file?path=${encodeURIComponent(f.rel)}`, f.name);
  return row;
}

function renderQueueAndRecent(d) {
  const qEl = document.getElementById("queue-list");
  const jobs = d.queue_jobs || [];
  if (!jobs.length) {
    qEl.innerHTML = `<div class="muted">${lang === "th" ? "ยังไม่มีคิวงานในรอบนี้" : "No queued or recent jobs yet."}</div>`;
  } else {
    qEl.innerHTML = jobs.slice(0, 12).map(j => {
      const cls = j.status === "done" ? "ready" : (j.status === "failed" ? "error" : "downloading");
      const meta = [j.recipe, j.elapsed_sec ? `${j.elapsed_sec}s` : "", j.bytes ? `${(j.bytes / 1048576).toFixed(1)} MB` : ""].filter(Boolean).join(" · ");
      return `
        <div class="file-row">
          <div class="file-meta">
            <span class="ext-tag">${esc(j.kind || "H3")}</span>
            <div>
              <div style="font-weight:600;">${esc(j.shot)} <span class="muted" style="font-weight:400;">(${esc(j.id.slice(0, 8))})</span></div>
              <div class="muted">${esc(meta)}${j.detail ? " — " + esc(j.detail) : ""}</div>
            </div>
          </div>
          <span class="badge ${esc(cls)}">${esc(j.status)}</span>
        </div>
      `;
    }).join("");
  }

  const ovEl = document.getElementById("overview-outputs");
  const files = (d.outputs_list || []).slice(0, 6);
  const outTabBtn = document.getElementById("tab-btn-outputs");
  if (outTabBtn) outTabBtn.textContent = `${t("tab_outputs")} (${d.output_files || 0})`;
  if (!files.length) {
    ovEl.innerHTML = `<div class="muted">${lang === "th" ? "ยังไม่มีไฟล์ที่เสร็จแล้ว" : "No completed files yet."}</div>`;
  } else {
    ovEl.innerHTML = "";
    for (const f of files) ovEl.appendChild(buildFileRow(f));
  }
}

function renderOutputs(files) {
  const el = document.getElementById("outputs-list");
  const filtered = files.filter(f => {
    if (outputFilter === "all") return true;
    if (outputFilter === "img") return ["png","jpg","jpeg","webp","gif"].includes(f.ext);
    if (outputFilter === "wav") return ["wav","mp3","flac","ogg","m4a"].includes(f.ext);
    return f.ext === outputFilter;
  });
  if (!filtered.length) {
    el.innerHTML = `<div class="muted">${lang === "th" ? "ยังไม่มีไฟล์ผลลัพธ์ในหมวดนี้" : "No output files yet."}</div>`;
    return;
  }
  el.innerHTML = "";
  for (const f of filtered) el.appendChild(buildFileRow(f));
}

function renderCapabilities(d) {
  const wl = d.worker_live || {};
  const recipes = Array.isArray(wl.recipes) ? wl.recipes.join(", ") : "";
  const items = [
    ["Tela INT4 (AnyFlow2 4-Step + Pika LCM + FP16 VAE)", wl.tela_supported ? `READY (${wl.tela_installed ? "installed" : "lazy"} · /v1/tela/jobs)` : "UNAVAILABLE"],
    ["MiniMax H3 (7+1 Sol · Draft544/Longtake · Finish1088 · Loop · RelayVSR 2×)", wl.h3_supported ? `READY (${wl.h3_gpu || "gpu"} · ${recipes || "native"})` : "UNAVAILABLE"],
    ["RIFE v4.26 Frame Interpolation (24 → 30 / 60 fps)", wl.rife_supported ? `READY (${wl.rife_installed ? "installed" : "lazy"} · /v1/jobs/rife)` : "UNAVAILABLE"],
    ["Qwen Image (2K T2I / Multi-Ref Edit)", wl.qwen_image_supported ? `${wl.qwen_edit_loaded ? "LOADED" : "READY (lazy)"} · /v1/jobs/image` : "UNAVAILABLE"],
    ["VoiceStudio (OmniVoice) + F5-TTS-TH", wl.voicestudio_supported ? `${wl.voicestudio_running ? "RUNNING :3900" : "READY (lazy)"} · /v1/tts` : (wl.f5_supported ? "F5-TTS READY" : "Voice Worker Only")],
    ["Whisper ASR / BS-RoFormer Stems / Seed-VC", wl.asr_provider ? `READY (${wl.asr_provider} · /v1/asr, /v1/stems, /v1/vc)` : "Voice Worker Only"],
    ["BGM (ACE-Step 1.5) & SFX (TangoFlux / MMAudio) & Enhance", wl.bgm_gen_supported ? "READY (/v1/jobs/bgm, /v1/jobs/sfx, /v1/enhance)" : "UNAVAILABLE"],
    ["Lip-Sync (MuseTalk 1.5 / LatentSync 1.6 + CodeFormer)", wl.lipsync_supported ? `${wl.lipsync_installed ? "INSTALLED" : "READY (lazy)"} · /v1/lipsync` : "UNAVAILABLE"],
    ["LTX-2.5 + MSR V2", wl.ltx25_supported ? "READY (/v1/h3/jobs)" : "On-demand"]
  ];
  document.getElementById("cap-grid").innerHTML = items.map(([k, v]) => {
    const ok = String(v).startsWith("READY") || String(v).startsWith("LOADED") || String(v).startsWith("RUNNING") || String(v).startsWith("INSTALLED");
    return `<div class="live-item"><div class="lbl">${esc(k)}</div><div class="val" style="color:${ok ? "var(--ok)" : "var(--muted)"};">${esc(v)}</div></div>`;
  }).join("");
  const baseUrl = d.vast_direct_url || d.tunnel_url || location.origin;
  document.getElementById("cli-snippets").textContent = [
    `# 1) Sync Tunnel + Generate Crisp Video (Default: Tela INT4 AnyFlow2 4-Step @ 0.92MP 736x1312)`,
    `python run_pipeline.py --url "${baseUrl}" --token "${apiToken}" --save-tunnel --clips C14 --gen-assets --gen-video`,
    ``,
    `# 2) Upscale 2x via RelayVSR (736x1312 -> 1472x2624 2.6K) + ACE-Step BGM + Assemble 1080p`,
    `python run_pipeline.py --clips C14 --upscale --gen-bgm --assemble`,
    ``,
    `# 3) Alternative: RedCraft 7+1 Direct 1080p (7 steps 544p -> LBH 2D 2x -> 1 step 1088x1920 + Sol Attn)`,
    `python run_pipeline.py --clips C14 --calls C14_G1 --gen-video --recipe redcraft_redmix_8-7plus1-v1`,
    ``,
    `# 4) V2V Targeted Edit (Replace outfit/prop/sign while keeping motion & audio)`,
    `python run_pipeline.py --v2v raw/C14_G1.mp4 --v2v-prompt "Replace jacket with <Picture 1>" --v2v-refs ref.jpg`,
    ``,
    `# 5) News Loop + VoiceStudio/F5 Thai TTS + Subtitles + MuseTalk Lip-Sync`,
    `python make_news_loop.py --style breaking_desk --ref anchor.png --audio-ref --tts-text "ข่าวด่วนวันนี้..." --subtitles --lipsync musetalk --upscale`,
    ``,
    `# 6) API Endpoints Available on This Worker (${wl.worker_role || "worker"} ${wl.worker_version || ""})`,
    `#    Video   : POST /v1/tela/jobs | POST /v1/h3/jobs | POST /v1/jobs/rife (30/60fps)`,
    `#    Image   : POST /v1/jobs/image (Qwen-Image 1K/2K T2I & Multi-Ref Edit)`,
    `#    Voice   : POST /v1/tts | POST /v1/asr | POST /v1/stems | POST /v1/vc/jobs | /v1/voicestudio/*`,
    `#    Audio   : POST /v1/jobs/bgm | POST /v1/jobs/sfx | POST /v1/foley | POST /v1/enhance`,
    `#    LipSync : POST /v1/lipsync (musetalk / latentsync + codeformer)`,
    `#    Control : POST /v1/dashboard/release-gpu | GET /v1/dashboard/outputs/preview | GET /health`
  ].join("\n");
}

function render(d) {
  lastData = d;
  document.getElementById("m-gpu").textContent = d.gpu || "CPU";
  const vramPct = d.vram_total_mb ? Math.min(100, Math.round(d.vram_used_mb * 100 / d.vram_total_mb)) : 0;
  document.getElementById("m-vram").textContent = d.vram_total_mb ? `${d.vram_used_mb} / ${d.vram_total_mb} MB` : "-";
  document.getElementById("m-vram-pct").textContent = d.vram_total_mb ? `${vramPct}%` : "-";
  const bv = document.getElementById("bar-vram");
  bv.style.width = `${vramPct}%`;
  bv.className = "bar-fill" + (vramPct > 88 ? " err" : vramPct > 70 ? " warn" : "");

  const diskUsedPct = d.disk_total_gb ? Math.min(100, Math.round((d.disk_total_gb - d.disk_free_gb) * 100 / d.disk_total_gb)) : 0;
  document.getElementById("m-disk").textContent = `${d.disk_free_gb} / ${d.disk_total_gb} GB`;
  document.getElementById("m-disk-pct").textContent = `${diskUsedPct}% used`;
  const bd = document.getElementById("bar-disk");
  bd.style.width = `${diskUsedPct}%`;
  bd.className = "bar-fill" + (d.disk_free_gb < 15 ? " err" : d.disk_free_gb < 35 ? " warn" : "");

  document.getElementById("m-out").textContent = `${d.output_files} files (${d.output_mb} MB)`;

  const pill = document.getElementById("live-pill");
  const pillTxt = document.getElementById("live-pill-txt");
  pill.className = "pill " + (d.worker_busy ? "busy" : "ok");
  pillTxt.textContent = d.worker_busy ? (lang === "th" ? "กำลังทำงาน (BUSY)" : "BUSY") : (lang === "th" ? "พร้อมรับงาน (IDLE)" : "ONLINE · IDLE");
  document.getElementById("last-refresh").textContent = new Date().toLocaleTimeString();

  const wl = d.worker_live || {};
  document.getElementById("live-h3").textContent = `${wl.h3_phase || "ready"}${wl.h3_job ? " · " + wl.h3_job.slice(0, 8) : ""}${wl.h3_detail ? " — " + wl.h3_detail : ""}`;
  document.getElementById("live-ls").textContent = `${wl.lipsync_phase || "ready"}${wl.lipsync_detail ? " — " + wl.lipsync_detail : ""}`;
  const activePack = (d.packs || []).find(p => p.status === "downloading" || p.status === "queued");
  document.getElementById("live-pack").textContent = activePack ? `${activePack.title}: ${activePack.detail}` : (lang === "th" ? "ว่าง (ไม่ชนคิว)" : "Idle (Lock free)");

  const baseUrl = d.vast_direct_url || d.tunnel_url || location.origin;
  const telaFlag = d.tela_url ? ` --tela-url "${d.tela_url}"` : "";
  document.getElementById("sync-cmd").textContent =
    `python run_pipeline.py --url "${baseUrl}" --token "${apiToken}"${telaFlag} --save-tunnel --check`;

  const comfyBtn = document.getElementById("btn-comfy");
  if (d.comfy_url) {
    comfyBtn.href = d.comfy_url;
    comfyBtn.classList.remove("disabled");
  } else {
    comfyBtn.href = "#";
    comfyBtn.classList.add("disabled");
  }

  const hfEl = document.getElementById("hf-status");
  if (d.hf_token_set) {
    hfEl.className = "ok-box";
    hfEl.textContent = (lang === "th" ? "ตั้งค่าแล้ว: " : "Configured: ") + d.hf_token_masked + (d.hf_user ? ` (${d.hf_user})` : "");
  } else {
    hfEl.className = "msg";
    hfEl.textContent = lang === "th" ? "ยังไม่ได้ตั้งค่า (โหลดแบบไม่ล็อกอินได้ แต่ใส่ token จะไวกว่า)" : "Not set (public models still work, token speeds up downloads)";
  }

  const grid = document.getElementById("packs-grid");
  grid.innerHTML = "";
  let busy = 0;
  for (const p of (d.packs || [])) {
    if (p.status === "queued" || p.status === "downloading") busy++;
    const card = document.createElement("div");
    card.className = "pack";
    const canCancel = p.status === "queued" || p.status === "downloading";
    const btnLabel = p.status === "error" ? t("retry") : t("dl");
    card.innerHTML = `
      <div class="pack-head">
        <div>
          <div class="pack-title">${esc(p.title)}</div>
          <div class="muted">${esc(p.size_gb)} GB · ${esc(p.desc)}</div>
        </div>
        <span class="badge ${esc(p.status)}">${esc(t(p.status))}</span>
      </div>
      <div class="msg">${esc(p.detail || "")}</div>
      <div class="row">
        ${canCancel
          ? `<button class="danger btn-act">${esc(t("cancel"))}</button>`
          : (p.status === "ready" ? "" : `<button class="primary btn-act">${esc(btnLabel)}</button>`)
        }
      </div>
    `;
    const btn = card.querySelector(".btn-act");
    if (btn) btn.onclick = () => packAction(p.id, canCancel ? "cancel" : "download");
    grid.appendChild(card);
  }
  document.getElementById("queue-hint").textContent = busy
    ? (lang === "th" ? `กำลังโหลด/รอคิว ${busy} ชุด (ล็อกไฟล์อัตโนมัติไม่ชน H3)` : `${busy} pack(s) active (collision-locked)`)
    : "";

  renderQueueAndRecent(d);
  renderOutputs(d.outputs_list || []);
  renderCapabilities(d);
}

async function refresh() {
  const msg = document.getElementById("auth-msg");
  try {
    const d = await apiFetch("/v1/dashboard/status");
    msg.textContent = "";
    render(d);
  } catch (e) {
    document.getElementById("live-pill").className = "pill err";
    document.getElementById("live-pill-txt").textContent = "AUTH / OFFLINE";
    msg.className = "err-box";
    msg.textContent = `${e.message} — ${lang === "th" ? "กรุณาวาง API_TOKEN แล้วกดเชื่อมต่อ" : "Enter API_TOKEN and click Connect"}`;
  }
}

refresh();
setInterval(refresh, 4000);
</script>
</body>
</html>
"""
