"""Embedded HTML/CSS/JS for the vdoLab Obsidian Ops Studio GPU Worker Dashboard."""

DASHBOARD_HTML = r"""<!doctype html>
<html lang="th" data-theme="dark">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>vdoLab GPU Worker Dashboard · Obsidian Ops Studio</title>
<link rel="preconnect" href="https://fonts.googleapis.com" />
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
<link href="https://fonts.googleapis.com/css2?family=Fira+Code:wght@400;500;600&family=Fira+Sans:wght@400;500;600;700&display=swap" rel="stylesheet" />
<style>
  :root {
    --bg: #0f172a;
    --bg-elev: rgba(27, 35, 54, 0.78);
    --bg-solid: #1b2336;
    --bg-soft: #1e293b;
    --bg-input: #0b1222;
    --border: rgba(148, 163, 184, 0.18);
    --border-strong: rgba(148, 163, 184, 0.34);
    --text: #f8fafc;
    --text-muted: #94a3b8;
    --accent: #22c55e;
    --accent-soft: rgba(34, 197, 94, 0.14);
    --cyan: #38bdf8;
    --cyan-soft: rgba(56, 189, 248, 0.14);
    --amber: #f59e0b;
    --amber-soft: rgba(245, 158, 11, 0.15);
    --red: #ef4444;
    --red-soft: rgba(239, 68, 68, 0.15);
    --purple: #a78bfa;
    --purple-soft: rgba(167, 139, 250, 0.14);
    --ring: #38bdf8;
    --shadow: 0 12px 32px rgba(2, 6, 23, 0.45);
    --sidebar-w: 248px;
    --topbar-h: 62px;
    --radius: 14px;
    --font-sans: 'Fira Sans', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
    --font-mono: 'Fira Code', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  }
  [data-theme="light"] {
    --bg: #f1f5f9;
    --bg-elev: rgba(255, 255, 255, 0.92);
    --bg-solid: #ffffff;
    --bg-soft: #e2e8f0;
    --bg-input: #f8fafc;
    --border: rgba(15, 23, 42, 0.12);
    --border-strong: rgba(15, 23, 42, 0.24);
    --text: #0f172a;
    --text-muted: #475569;
    --accent: #15803d;
    --accent-soft: rgba(21, 128, 61, 0.12);
    --cyan: #0369a1;
    --cyan-soft: rgba(3, 105, 161, 0.12);
    --amber: #b45309;
    --amber-soft: rgba(180, 83, 9, 0.12);
    --red: #b91c1c;
    --red-soft: rgba(185, 28, 28, 0.12);
    --purple: #6d28d9;
    --purple-soft: rgba(109, 40, 217, 0.12);
    --ring: #0369a1;
    --shadow: 0 8px 24px rgba(15, 23, 42, 0.08);
  }
  * { box-sizing: border-box; }
  html, body { margin: 0; padding: 0; background: var(--bg); color: var(--text); font-family: var(--font-sans); font-size: 14px; line-height: 1.5; min-height: 100vh; overflow-x: hidden; }
  body {
    background-image:
      radial-gradient(900px 480px at 15% -10%, rgba(56, 189, 248, 0.09), transparent 60%),
      radial-gradient(800px 420px at 90% 0%, rgba(34, 197, 94, 0.07), transparent 55%);
  }
  [data-theme="light"] body { background-image: none; }
  button, input, select, textarea { font-family: inherit; color: inherit; }
  button, a { cursor: pointer; }
  button:focus-visible, a:focus-visible, input:focus-visible, select:focus-visible, textarea:focus-visible {
    outline: 2px solid var(--ring); outline-offset: 2px;
  }
  .mono { font-family: var(--font-mono); font-variant-numeric: tabular-nums; }
  .num { font-variant-numeric: tabular-nums; }
  .muted { color: var(--text-muted); }
  .hidden { display: none !important; }
  .sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0,0,0,0); }

  /* App Shell */
  .shell { display: flex; min-height: 100vh; }
  .sidebar {
    position: fixed; inset: 0 auto 0 0; width: var(--sidebar-w);
    background: var(--bg-elev); backdrop-filter: blur(18px); -webkit-backdrop-filter: blur(18px);
    border-right: 1px solid var(--border); z-index: 40;
    display: flex; flex-direction: column; padding: 16px 12px;
    transition: transform 200ms ease;
  }
  .brand { display: flex; align-items: center; gap: 10px; padding: 6px 10px 16px; border-bottom: 1px solid var(--border); margin-bottom: 14px; }
  .brand-mark {
    width: 34px; height: 34px; border-radius: 10px;
    background: linear-gradient(135deg, #22c55e, #0ea5e9);
    display: grid; place-items: center; color: #0b1222; flex-shrink: 0;
  }
  .brand-title { font-weight: 700; font-size: 15px; letter-spacing: -0.01em; }
  .brand-sub { font-size: 11px; color: var(--text-muted); }

  .nav-list { display: flex; flex-direction: column; gap: 4px; flex: 1; }
  .nav-item {
    display: flex; align-items: center; gap: 10px; padding: 10px 12px; border-radius: 10px;
    border: 1px solid transparent; background: transparent; color: var(--text-muted);
    font-size: 13.5px; font-weight: 500; text-align: left; width: 100%;
    transition: background 160ms ease, color 160ms ease, border-color 160ms ease;
    min-height: 42px;
  }
  .nav-item:hover { background: rgba(148, 163, 184, 0.1); color: var(--text); }
  .nav-item.active {
    background: var(--accent-soft); color: var(--accent); border-color: rgba(34, 197, 94, 0.28); font-weight: 600;
  }
  .nav-badge {
    margin-left: auto; font-size: 11px; padding: 2px 7px; border-radius: 999px;
    background: rgba(148, 163, 184, 0.16); color: var(--text); font-family: var(--font-mono);
  }
  .nav-item.active .nav-badge { background: rgba(34, 197, 94, 0.22); color: var(--accent); }

  .sidebar-footer {
    border-top: 1px solid var(--border); padding-top: 12px; margin-top: 12px;
    display: flex; flex-direction: column; gap: 8px; font-size: 12px; color: var(--text-muted);
  }
  .sidebar-backdrop {
    display: none; position: fixed; inset: 0; background: rgba(2, 6, 23, 0.6); z-index: 35;
  }

  /* Main Column */
  .main-wrap { flex: 1; margin-left: var(--sidebar-w); display: flex; flex-direction: column; min-width: 0; }

  /* Sticky Top Telemetry Strip */
  .topbar {
    position: sticky; top: 0; z-index: 30; min-height: var(--topbar-h);
    background: var(--bg-elev); backdrop-filter: blur(18px); -webkit-backdrop-filter: blur(18px);
    border-bottom: 1px solid var(--border);
    padding: 8px 20px; display: flex; align-items: center; gap: 12px; flex-wrap: wrap;
  }
  .menu-btn { display: none; }
  .tele-group { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; flex: 1; min-width: 0; }
  .tele-chip {
    display: inline-flex; align-items: center; gap: 8px; padding: 6px 11px;
    border-radius: 10px; background: var(--bg-input); border: 1px solid var(--border);
    font-size: 12.5px; white-space: nowrap;
  }
  .vram-mini { width: 72px; height: 6px; border-radius: 999px; background: rgba(148, 163, 184, 0.2); overflow: hidden; }
  .vram-mini-fill { height: 100%; border-radius: 999px; background: var(--accent); transition: width 260ms ease, background 260ms ease; }
  .pulse-dot { width: 8px; height: 8px; border-radius: 50%; background: var(--accent); flex-shrink: 0; }
  .pulse-dot.busy { background: var(--amber); animation: pulse 1.4s infinite; }
  .pulse-dot.paused { background: var(--text-muted); animation: none; }
  @keyframes pulse { 0%, 100% { opacity: 1; transform: scale(1); } 50% { opacity: 0.4; transform: scale(1.25); } }

  .top-actions { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }

  /* Content */
  .content { padding: 20px 24px 48px; max-width: 1480px; width: 100%; margin: 0 auto; }
  .page-header { display: flex; align-items: flex-end; justify-content: space-between; gap: 12px; flex-wrap: wrap; margin-bottom: 18px; }
  .page-title { margin: 0; font-size: 21px; font-weight: 700; letter-spacing: -0.02em; }
  .page-sub { margin: 3px 0 0; font-size: 13px; color: var(--text-muted); }

  /* Buttons */
  .btn {
    display: inline-flex; align-items: center; justify-content: center; gap: 7px;
    padding: 8px 13px; border-radius: 10px; border: 1px solid var(--border-strong);
    background: var(--bg-soft); color: var(--text); font-size: 13px; font-weight: 500;
    min-height: 36px; transition: background 150ms ease, border-color 150ms ease, transform 120ms ease;
    text-decoration: none; white-space: nowrap;
  }
  .btn:hover { background: rgba(148, 163, 184, 0.22); }
  .btn:active { transform: translateY(1px); }
  .btn:disabled { opacity: 0.45; cursor: not-allowed; }
  .btn-primary { background: var(--accent); color: #052e16; border-color: transparent; font-weight: 600; }
  .btn-primary:hover { filter: brightness(1.08); background: var(--accent); }
  [data-theme="light"] .btn-primary { color: #ffffff; }
  .btn-cyan { background: var(--cyan-soft); color: var(--cyan); border-color: rgba(56, 189, 248, 0.35); }
  .btn-cyan:hover { background: rgba(56, 189, 248, 0.24); }
  .btn-danger { background: var(--red-soft); color: var(--red); border-color: rgba(239, 68, 68, 0.35); }
  .btn-danger:hover { background: rgba(239, 68, 68, 0.25); }
  .btn-ghost { background: transparent; border-color: var(--border); }
  .btn-sm { padding: 5px 10px; font-size: 12px; min-height: 30px; border-radius: 8px; }
  .btn-icon { padding: 7px; min-width: 36px; min-height: 36px; }

  /* Cards & Grids */
  .card {
    background: var(--bg-elev); backdrop-filter: blur(14px); -webkit-backdrop-filter: blur(14px);
    border: 1px solid var(--border); border-radius: var(--radius); padding: 16px 18px;
    box-shadow: var(--shadow);
  }
  .card-hd { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-bottom: 14px; flex-wrap: wrap; }
  .card-title { margin: 0; font-size: 15px; font-weight: 600; display: flex; align-items: center; gap: 8px; }
  .grid-4 { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px; }
  .grid-3 { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; }
  .grid-2 { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; }
  .stack { display: flex; flex-direction: column; gap: 16px; }

  /* KPI */
  .kpi-label { font-size: 12px; color: var(--text-muted); display: flex; align-items: center; gap: 6px; }
  .kpi-val { font-size: 22px; font-weight: 700; margin-top: 6px; letter-spacing: -0.02em; }
  .kpi-sub { font-size: 12px; color: var(--text-muted); margin-top: 4px; }
  .bar { height: 7px; border-radius: 999px; background: rgba(148, 163, 184, 0.16); overflow: hidden; margin-top: 10px; }
  .bar-fill { height: 100%; border-radius: 999px; background: var(--accent); transition: width 300ms ease; }

  /* Badges / Pills */
  .pill {
    display: inline-flex; align-items: center; gap: 5px; padding: 3px 9px; border-radius: 999px;
    font-size: 11.5px; font-weight: 600; font-family: var(--font-mono); white-space: nowrap;
  }
  .pill-ok { background: var(--accent-soft); color: var(--accent); }
  .pill-warn { background: var(--amber-soft); color: var(--amber); }
  .pill-err { background: var(--red-soft); color: var(--red); }
  .pill-info { background: var(--cyan-soft); color: var(--cyan); }
  .pill-purple { background: var(--purple-soft); color: var(--purple); }
  .pill-muted { background: rgba(148, 163, 184, 0.14); color: var(--text-muted); }

  /* Spotlight Active Job */
  .spotlight {
    border: 1px solid rgba(56, 189, 248, 0.35);
    background: linear-gradient(135deg, rgba(30, 41, 59, 0.9), rgba(15, 23, 42, 0.92));
  }
  [data-theme="light"] .spotlight { background: linear-gradient(135deg, #ffffff, #eff6ff); }
  .spotlight.active-run { border-color: rgba(245, 158, 11, 0.45); }
  .indeterminate { position: relative; overflow: hidden; }
  .indeterminate::after {
    content: ""; position: absolute; inset: 0 auto 0 -40%; width: 40%;
    background: linear-gradient(90deg, transparent, var(--amber), transparent);
    animation: slideBar 1.4s infinite linear;
  }
  @keyframes slideBar { 0% { left: -40%; } 100% { left: 100%; } }

  /* Queue Table */
  .q-list { display: flex; flex-direction: column; gap: 8px; }
  .q-row {
    display: grid; grid-template-columns: 84px minmax(0, 1.3fr) minmax(0, 1.6fr) 92px 90px;
    gap: 10px; align-items: center; padding: 10px 12px; border-radius: 10px;
    background: var(--bg-input); border: 1px solid var(--border); font-size: 13px;
  }
  .q-truncate { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

  /* Media Grid */
  .toolbar { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 14px; }
  .seg { display: inline-flex; background: var(--bg-input); border: 1px solid var(--border); border-radius: 10px; padding: 3px; gap: 2px; }
  .seg button {
    border: none; background: transparent; color: var(--text-muted); padding: 6px 12px;
    border-radius: 7px; font-size: 12.5px; font-weight: 500; min-height: 30px;
  }
  .seg button.active { background: var(--bg-soft); color: var(--text); font-weight: 600; }
  .input, .select, .textarea {
    background: var(--bg-input); border: 1px solid var(--border-strong); border-radius: 10px;
    padding: 8px 12px; font-size: 13.5px; color: var(--text); width: 100%;
    transition: border-color 150ms ease;
  }
  .input:focus, .select:focus, .textarea:focus { border-color: var(--cyan); outline: none; }
  .textarea { resize: vertical; min-height: 84px; line-height: 1.5; }

  .media-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(250px, 1fr)); gap: 14px; }
  .media-grid.list-mode { grid-template-columns: 1fr; }
  .media-card {
    background: var(--bg-solid); border: 1px solid var(--border); border-radius: 13px;
    overflow: hidden; display: flex; flex-direction: column;
    transition: border-color 160ms ease, transform 160ms ease;
  }
  .media-card:hover { border-color: var(--border-strong); transform: translateY(-1px); }
  .media-thumb {
    position: relative; aspect-ratio: 16/10; background: #070d19;
    display: flex; align-items: center; justify-content: center; overflow: hidden; cursor: pointer;
  }
  .media-thumb img { width: 100%; height: 100%; object-fit: cover; display: block; }
  .media-play-badge {
    position: absolute; inset: 0; display: grid; place-items: center;
    background: rgba(2, 6, 23, 0.25); transition: background 150ms ease;
  }
  .media-thumb:hover .media-play-badge { background: rgba(2, 6, 23, 0.45); }
  .media-play-circle {
    width: 44px; height: 44px; border-radius: 50%; background: rgba(15, 23, 42, 0.82);
    border: 1px solid rgba(255, 255, 255, 0.28); color: #fff; display: grid; place-items: center;
  }
  .media-type-tag {
    position: absolute; top: 8px; left: 8px; font-size: 10.5px; font-weight: 700;
    padding: 2px 7px; border-radius: 6px; background: rgba(15, 23, 42, 0.82); color: #f8fafc;
    font-family: var(--font-mono); letter-spacing: 0.03em; border: 1px solid rgba(255,255,255,0.14);
  }
  .audio-stage {
    padding: 14px; background: linear-gradient(135deg, rgba(34, 197, 94, 0.12), rgba(56, 189, 248, 0.1));
    display: flex; flex-direction: column; gap: 10px; border-bottom: 1px solid var(--border);
  }
  .audio-stage audio { width: 100%; height: 34px; }
  .media-body { padding: 12px; display: flex; flex-direction: column; gap: 8px; flex: 1; }
  .media-name { font-size: 13px; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .media-meta { font-size: 11.5px; color: var(--text-muted); display: flex; justify-content: space-between; gap: 8px; font-family: var(--font-mono); }
  .media-actions { display: flex; gap: 6px; flex-wrap: wrap; margin-top: auto; padding-top: 4px; }

  .media-grid.list-mode .media-card { flex-direction: row; align-items: center; padding: 8px 12px; gap: 14px; }
  .media-grid.list-mode .media-thumb { width: 96px; height: 60px; aspect-ratio: auto; border-radius: 8px; flex-shrink: 0; }
  .media-grid.list-mode .audio-stage { width: 220px; padding: 6px 8px; border-bottom: none; border-radius: 8px; flex-shrink: 0; }
  .media-grid.list-mode .media-body { flex-direction: row; align-items: center; padding: 0; gap: 14px; min-width: 0; }
  .media-grid.list-mode .media-info-col { flex: 1; min-width: 0; }
  .media-grid.list-mode .media-actions { margin-top: 0; padding-top: 0; flex-shrink: 0; }

  /* Quick Studio */
  .studio-layout { display: grid; grid-template-columns: minmax(0, 1.35fr) minmax(0, 1fr); gap: 16px; align-items: start; }
  .engine-pills { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 16px; }
  .engine-pill {
    display: inline-flex; align-items: center; gap: 7px; padding: 8px 13px; border-radius: 10px;
    border: 1px solid var(--border); background: var(--bg-input); color: var(--text-muted);
    font-size: 13px; font-weight: 500; transition: all 150ms ease;
  }
  .engine-pill:hover { border-color: var(--border-strong); color: var(--text); }
  .engine-pill.active { background: var(--cyan-soft); color: var(--cyan); border-color: rgba(56, 189, 248, 0.45); font-weight: 600; }
  .field { display: flex; flex-direction: column; gap: 6px; margin-bottom: 12px; }
  .field label { font-size: 12.5px; font-weight: 600; color: var(--text-muted); display: flex; justify-content: space-between; }
  .form-row { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
  .picker-box {
    border: 1px dashed var(--border-strong); border-radius: 10px; padding: 10px 12px;
    background: var(--bg-input); display: flex; flex-direction: column; gap: 8px;
  }
  .picker-row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }

  /* Capability Cards & Code Blocks */
  .cap-card {
    background: var(--bg-solid); border: 1px solid var(--border); border-radius: 13px;
    padding: 15px 16px; display: flex; flex-direction: column; gap: 10px;
  }
  .cap-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 8px; }
  .cap-title { font-size: 14.5px; font-weight: 700; }
  .cap-sub { font-size: 12px; color: var(--text-muted); margin-top: 2px; }
  .tag-row { display: flex; gap: 6px; flex-wrap: wrap; }
  .code-box {
    background: #070d19; border: 1px solid var(--border); border-radius: 10px;
    padding: 10px 12px; font-family: var(--font-mono); font-size: 11.5px; line-height: 1.55;
    color: #e2e8f0; overflow-x: auto; white-space: pre-wrap; word-break: break-all; margin: 0;
  }
  [data-theme="light"] .code-box { background: #0f172a; color: #f8fafc; }

  /* Lightbox Modal */
  .modal-backdrop {
    position: fixed; inset: 0; z-index: 80; background: rgba(2, 6, 23, 0.84);
    backdrop-filter: blur(10px); display: flex; align-items: center; justify-content: center; padding: 20px;
  }
  .modal-card {
    background: var(--bg-solid); border: 1px solid var(--border-strong); border-radius: 16px;
    max-width: 1060px; width: 100%; max-height: 92vh; display: flex; flex-direction: column;
    overflow: hidden; box-shadow: 0 24px 60px rgba(0, 0, 0, 0.65);
  }
  .modal-hd {
    padding: 12px 16px; border-bottom: 1px solid var(--border);
    display: flex; align-items: center; justify-content: space-between; gap: 12px;
  }
  .modal-body {
    flex: 1; min-height: 260px; background: #050a14; display: flex; align-items: center;
    justify-content: center; padding: 16px; overflow: auto; position: relative;
  }
  .modal-body img, .modal-body video { max-width: 100%; max-height: 68vh; border-radius: 10px; }
  .modal-body audio { width: min(560px, 100%); }
  .modal-ft {
    padding: 12px 16px; border-top: 1px solid var(--border);
    display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap;
  }

  /* Toast */
  .toast-wrap { position: fixed; right: 20px; bottom: 20px; z-index: 95; display: flex; flex-direction: column; gap: 8px; }
  .toast {
    background: var(--bg-solid); border: 1px solid var(--border-strong); border-radius: 10px;
    padding: 10px 14px; font-size: 13px; box-shadow: var(--shadow); display: flex; align-items: center; gap: 8px;
    max-width: 360px;
  }
  .toast.ok { border-left: 3px solid var(--accent); }
  .toast.err { border-left: 3px solid var(--red); }

  /* Responsive */
  @media (max-width: 1120px) {
    .grid-4 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .studio-layout { grid-template-columns: 1fr; }
  }
  @media (max-width: 860px) {
    .sidebar { transform: translateX(-100%); }
    .sidebar.open { transform: translateX(0); }
    .sidebar-backdrop.open { display: block; }
    .main-wrap { margin-left: 0; }
    .menu-btn { display: inline-flex; }
    .grid-3, .grid-2 { grid-template-columns: 1fr; }
    .q-row { grid-template-columns: 74px minmax(0, 1fr) 82px; }
    .q-hide-sm { display: none; }
    .content { padding: 16px 14px 40px; }
    .media-grid.list-mode .media-card { flex-direction: column; align-items: stretch; }
    .media-grid.list-mode .media-body { flex-direction: column; align-items: stretch; }
  }
  @media (prefers-reduced-motion: reduce) {
    *, *::before, *::after { animation-duration: 0.01ms !important; transition-duration: 0.01ms !important; }
  }
.ab-wrap { position: relative; display: inline-block; max-width: 100%; max-height: 70vh; overflow: hidden; user-select: none; }
.ab-wrap img, .ab-wrap video { display: block; max-width: 100%; max-height: 70vh; object-fit: contain; }
.ab-over { position: absolute; inset: 0; overflow: hidden; clip-path: inset(0 50% 0 0); pointer-events: none; }
.ab-line { position: absolute; top: 0; bottom: 0; left: 50%; width: 2px; background: var(--cyan); pointer-events: none; }
.ab-controls { display: flex; align-items: center; gap: 10px; width: 100%; margin-top: 8px; }
</style>
</head>
<body>
<div class="shell">
  <!-- Left Sidebar -->
  <aside id="sidebar" class="sidebar" aria-label="Primary Navigation">
    <div class="brand">
      <div class="brand-mark" aria-hidden="true">
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polygon points="6 3 20 12 6 21 6 3"/></svg>
      </div>
      <div>
        <div class="brand-title">vdoLab Studio</div>
        <div class="brand-sub" data-i18n="brandSub">GPU Worker Ops</div>
      </div>
    </div>

    <nav class="nav-list">
      <button class="nav-item active" data-view="overview" onclick="switchView('overview')">
        <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9"><rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/></svg>
        <span data-i18n="navOverview">ภาพรวม &amp; คิวงาน</span>
        <span id="navQueueBadge" class="nav-badge">0</span>
      </button>
      <button class="nav-item" data-view="studio" onclick="switchView('studio')">
        <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9"><path d="M12 3v4"/><path d="M12 17v4"/><path d="m4.93 4.93 2.83 2.83"/><path d="m16.24 16.24 2.83 2.83"/><path d="M3 12h4"/><path d="M17 12h4"/><path d="m4.93 19.07 2.83-2.83"/><path d="m16.24 7.76 2.83-2.83"/></svg>
        <span data-i18n="navStudio">Quick Studio</span>
        <span class="nav-badge">7</span>
      </button>
      <button class="nav-item" data-view="outputs" onclick="switchView('outputs')">
        <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9"><rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="9" cy="9" r="2"/><path d="m21 15-3.086-3.086a2 2 0 0 0-2.828 0L6 21"/></svg>
        <span data-i18n="navOutputs">ไฟล์ผลลัพธ์</span>
        <span id="navOutBadge" class="nav-badge">0</span>
      </button>
      <button class="nav-item" data-view="engines" onclick="switchView('engines')">
        <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9"><polyline points="4 17 10 11 4 5"/><line x1="12" y1="19" x2="20" y2="19"/></svg>
        <span data-i18n="navEngines">Engines &amp; คำสั่ง</span>
      </button>
      <button class="nav-item" data-view="packs" onclick="switchView('packs')">
        <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9"><path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"/><polyline points="3.27 6.96 12 12.01 20.73 6.96"/><line x1="12" y1="22.08" x2="12" y2="12"/></svg>
        <span data-i18n="navPacks">Model Packs &amp; ตั้งค่า</span>
      </button>
    </nav>

    <div class="sidebar-footer">
      <div style="display:flex;justify-content:space-between;align-items:center;">
        <span data-i18n="lastSync">อัปเดตล่าสุด</span>
        <span id="lastSyncTime" class="mono">--:--:--</span>
      </div>
      <div style="display:flex;justify-content:space-between;align-items:center;">
        <span>Disk Free</span>
        <span id="sideDisk" class="mono">-- GB</span>
      </div>
    </div>
  </aside>
  <div id="sidebarBackdrop" class="sidebar-backdrop" onclick="toggleSidebar(false)"></div>

  <!-- Main Column -->
  <div class="main-wrap">
    <!-- Sticky Top Telemetry Strip -->
    <header class="topbar">
      <button class="btn btn-icon btn-ghost menu-btn" onclick="toggleSidebar(true)" aria-label="Open menu">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="3" y1="6" x2="21" y2="6"/><line x1="3" y1="12" x2="21" y2="12"/><line x1="3" y1="18" x2="21" y2="18"/></svg>
      </button>

      <div class="tele-group">
        <div class="tele-chip" title="GPU & Live VRAM">
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="var(--cyan)" stroke-width="2"><rect x="4" y="4" width="16" height="16" rx="2"/><rect x="9" y="9" width="6" height="6"/><path d="M9 1v3M15 1v3M9 20v3M15 20v3M20 9h3M20 14h3M1 9h3M1 14h3"/></svg>
          <span id="topGpuName" class="mono" style="font-weight:600;">GPU</span>
          <div class="vram-mini"><div id="topVramBar" class="vram-mini-fill" style="width:0%"></div></div>
          <span id="topVramText" class="mono muted">0 / 0 GB</span>
          <span id="topVramSlot" class="pill pill-muted mono" style="font-size:10px;padding:1px 6px;">idle</span>
        </div>

        <div class="tele-chip" id="topJobChip">
          <span id="topPulse" class="pulse-dot"></span>
          <span id="topJobText" data-i18n="statusIdle">พร้อมทำงาน</span>
        </div>
      </div>

      <div class="top-actions">
        <button id="pollBtn" class="btn btn-sm btn-ghost" onclick="togglePolling()" title="Pause / Resume live updates">
          <svg id="pollIcon" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="6" y="4" width="4" height="16"/><rect x="14" y="4" width="4" height="16"/></svg>
          <span id="pollLabel">LIVE</span>
        </button>
        <button class="btn btn-sm btn-ghost" onclick="fetchStatus(true)" title="Refresh now" aria-label="Refresh">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 12a9 9 0 1 1-2.64-6.36"/><polyline points="21 3 21 9 15 9"/></svg>
        </button>
        <button id="releaseGpuBtn" class="btn btn-sm btn-danger" onclick="releaseGpu()">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 6h18"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6"/><path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/></svg>
          <span>Release GPU</span>
        </button>
        <button id="langBtn" class="btn btn-sm btn-ghost mono" onclick="toggleLang()">TH</button>
        <button id="themeBtn" class="btn btn-sm btn-icon btn-ghost" onclick="toggleTheme()" aria-label="Toggle theme" title="Toggle Dark/Light">
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/></svg>
        </button>
      </div>
    </header>

    <main class="content">
      <!-- Auth Gate Banner (only shown if token missing/401) -->
      <div id="authCard" class="card hidden" style="margin-bottom:18px;border-color:rgba(245,158,11,0.45);">
        <div class="card-hd" style="margin-bottom:8px;">
          <h2 class="card-title" data-i18n="authTitle">ใส่ Worker API Token เพื่อเชื่อมต่อ</h2>
        </div>
        <div style="display:flex;gap:10px;flex-wrap:wrap;">
          <input id="tokenInput" class="input mono" style="max-width:420px;" type="password" placeholder="WORKER_TOKEN / MEDIA_WORKER_TOKEN" />
          <button class="btn btn-primary" onclick="saveApiToken()" data-i18n="btnConnect">เชื่อมต่อ</button>
        </div>
      </div>

      <!-- VIEW 1: OVERVIEW & LIVE QUEUE -->
      <section id="view-overview" class="stack">
        <div class="page-header">
          <div>
            <h1 class="page-title" data-i18n="ovTitle">ภาพรวมเครื่อง &amp; คิวงานสด</h1>
            <p class="page-sub" data-i18n="ovSub">ติดตาม VRAM, คิวงานทุก Engine และพรีวิวไฟล์ล่าสุดได้ทันที</p>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap;">
            <button class="btn btn-primary" onclick="switchView('studio')">
              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polygon points="6 3 20 12 6 21 6 3"/></svg>
              <span data-i18n="btnOpenStudio">เปิด Quick Studio</span>
            </button>
            <button class="btn" onclick="switchView('outputs')" data-i18n="btnAllOutputs">ดูไฟล์ทั้งหมด</button>
          </div>
        </div>

        <!-- KPI Row -->
        <div class="grid-4">
          <div class="card">
            <div class="kpi-label">GPU &amp; VRAM</div>
            <div id="kpiVram" class="kpi-val mono">0 / 0 GB</div>
            <div id="kpiGpuName" class="kpi-sub">--</div>
            <div class="bar"><div id="kpiVramBar" class="bar-fill" style="width:0%"></div></div>
          </div>
          <div class="card">
            <div class="kpi-label" data-i18n="kpiDisk">พื้นที่ดิสก์คงเหลือ</div>
            <div id="kpiDisk" class="kpi-val mono">-- GB</div>
            <div id="kpiDiskSub" class="kpi-sub">--</div>
            <div class="bar"><div id="kpiDiskBar" class="bar-fill" style="width:0%;background:var(--cyan);"></div></div>
          </div>
          <div class="card">
            <div class="kpi-label" data-i18n="kpiQueue">สถานะคิวงาน</div>
            <div id="kpiQueueVal" class="kpi-val">Idle</div>
            <div id="kpiQueueSub" class="kpi-sub">0 active · 0 total</div>
          </div>
          <div class="card">
            <div class="kpi-label" data-i18n="kpiOutputs">ไฟล์ผลลัพธ์พร้อมพรีวิว</div>
            <div id="kpiOutVal" class="kpi-val mono">0</div>
            <div id="kpiOutSub" class="kpi-sub">0 MB</div>
          </div>
        </div>

        <!-- Active Job Spotlight -->
        <div id="spotlightCard" class="card spotlight">
          <div class="card-hd" style="margin-bottom:8px;">
            <h2 class="card-title">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="var(--cyan)" stroke-width="2"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>
              <span data-i18n="spotTitle">งานที่กำลังรันอยู่ (Active Job Spotlight)</span>
            </h2>
            <span id="spotBadge" class="pill pill-ok">IDLE</span>
          </div>
          <div id="spotBody" class="muted" style="font-size:13.5px;"></div>
        </div>

        <!-- Recent Jobs Timeline -->
        <div class="card">
          <div class="card-hd">
            <h2 class="card-title">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="8" y1="6" x2="21" y2="6"/><line x1="8" y1="12" x2="21" y2="12"/><line x1="8" y1="18" x2="21" y2="18"/><line x1="3" y1="6" x2="3.01" y2="6"/><line x1="3" y1="12" x2="3.01" y2="12"/><line x1="3" y1="18" x2="3.01" y2="18"/></svg>
              <span data-i18n="recentJobs">ประวัติและคิวงานล่าสุด (ทุก Engine)</span>
            </h2>
            <span id="queueCountPill" class="pill pill-muted">0 jobs</span>
          </div>
          <div id="queueList" class="q-list"></div>
        </div>

        <!-- Recent Outputs Strip -->
        <div class="card">
          <div class="card-hd">
            <h2 class="card-title">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="9" cy="9" r="2"/><path d="m21 15-3.086-3.086a2 2 0 0 0-2.828 0L6 21"/></svg>
              <span data-i18n="recentFiles">ไฟล์ผลลัพธ์ล่าสุด (กดพรีวิวได้ทันที)</span>
            </h2>
            <button class="btn btn-sm" onclick="switchView('outputs')" data-i18n="btnViewAll">ดูทั้งหมด</button>
          </div>
          <div id="recentOutputsGrid" class="media-grid"></div>
        </div>
      </section>

      <!-- VIEW 2: QUICK STUDIO -->
      <section id="view-studio" class="stack hidden">
        <div class="page-header">
          <div>
            <h1 class="page-title">Quick Studio</h1>
            <p class="page-sub" data-i18n="studioSub">สั่งรัน 7 Engine หลักจากหน้าเว็บโดยตรง พร้อมเลือกไฟล์จาก Outputs มา Chain งานต่อได้ทันที</p>
          </div>
        </div>

        <div class="engine-pills" id="studioEnginePills">
          <button class="engine-pill active" data-eng="tts" onclick="selectStudioEngine('tts')">VoiceStudio TTS</button>
          <button class="engine-pill" data-eng="bgm" onclick="selectStudioEngine('bgm')">BGM ACE-Step 1.5</button>
          <button class="engine-pill" data-eng="sfx" onclick="selectStudioEngine('sfx')">SFX TangoFlux</button>
          <button class="engine-pill" data-eng="image" onclick="selectStudioEngine('image')">Image Studio (Qwen / H3 / Sakura)</button>
          <button class="engine-pill" data-eng="img_upscale" onclick="selectStudioEngine('img_upscale')">Image Upscale (VOSR2 / Fast SR)</button>
          <button class="engine-pill" data-eng="h3" onclick="selectStudioEngine('h3')">MiniMax H3 Video (pi-H3 / X2)</button>
          <button class="engine-pill" data-eng="tela" onclick="selectStudioEngine('tela')">Tela INT4 Video</button>
          <button class="engine-pill" data-eng="lipsync" onclick="selectStudioEngine('lipsync')">LatentSync v1.6 Lip-Sync</button>
          <button class="engine-pill" data-eng="rife" onclick="selectStudioEngine('rife')">RIFE 30/60fps (NVENC)</button>
        </div>

        <div class="studio-layout">
          <div class="card">
            <div class="card-hd">
              <h2 id="studioFormTitle" class="card-title">VoiceStudio TTS</h2>
              <span id="studioEndpointBadge" class="pill pill-info">POST /v1/tts</span>
            </div>
            <div id="studioDescBox" class="muted" style="font-size:12.5px;margin-bottom:12px;padding:8px 10px;border-radius:8px;background:rgba(148,163,184,0.08);line-height:1.5;"></div>
            <form id="studioForm" onsubmit="runStudioJob(event)">
              <div id="studioFields"></div>
              <div style="display:flex;gap:10px;align-items:center;margin-top:14px;flex-wrap:wrap;">
                <button id="studioRunBtn" type="submit" class="btn btn-primary">
                  <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><polygon points="6 3 20 12 6 21 6 3"/></svg>
                  <span data-i18n="btnRunNow">เริ่มสร้างงาน (Run)</span>
                </button>
                <span id="studioHint" class="muted" style="font-size:12.5px;"></span>
              </div>
            </form>
          </div>

          <div class="card">
            <div class="card-hd">
              <h2 class="card-title" data-i18n="studioResultTitle">ผลลัพธ์และสถานะงาน</h2>
              <span id="studioStatusPill" class="pill pill-muted">READY</span>
            </div>
            <div id="studioResultBox" class="stack" style="gap:12px;">
              <div class="muted" style="font-size:13px;" data-i18n="studioEmpty">เลือก Engine ด้านซ้าย กรอกข้อมูลแล้วกด Run — ผลลัพธ์จะพรีวิวที่นี่และบันทึกเข้า Outputs อัตโนมัติ</div>
            </div>
          </div>
        </div>
      </section>

      <!-- VIEW 3: OUTPUTS GALLERY -->
      <section id="view-outputs" class="stack hidden">
        <div class="page-header">
          <div>
            <h1 class="page-title" data-i18n="outTitle">คลังไฟล์ผลลัพธ์ (Outputs Gallery)</h1>
            <p class="page-sub" data-i18n="outSub">พรีวิวรูป วิดีโอ เพลง และเสียงพากย์ได้ทันทีโดยไม่ต้องดาวน์โหลด พร้อมส่งต่อเข้า Quick Studio</p>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap;">
            <button class="btn btn-cyan" onclick="downloadAllZip()">
              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>
              <span>Download All ZIP</span>
            </button>
            <button class="btn" onclick="fetchStatus(true)" data-i18n="btnRefresh">รีเฟรช</button>
          </div>
        </div>

        <div class="toolbar">
          <div class="seg" role="tablist" aria-label="Media type filter">
            <button class="active" data-filter="all" onclick="setMediaFilter('all')" data-i18n="fltAll">ทั้งหมด</button>
            <button data-filter="video" onclick="setMediaFilter('video')">Video</button>
            <button data-filter="image" onclick="setMediaFilter('image')">Image</button>
            <button data-filter="audio" onclick="setMediaFilter('audio')">Audio</button>
          </div>
          <input id="outSearch" class="input" style="max-width:280px;" type="search" placeholder="ค้นหาชื่อไฟล์หรือโฟลเดอร์..." oninput="renderOutputs()" />
          <div class="seg" style="margin-left:auto;">
            <button id="viewGridBtn" class="active" onclick="setOutViewMode('grid')">Grid</button>
            <button id="viewListBtn" onclick="setOutViewMode('list')">List</button>
          </div>
        </div>

        <div id="outputsGrid" class="media-grid"></div>
      </section>

      <!-- VIEW 4: ENGINES & CLI COMMANDS -->
      <section id="view-engines" class="stack hidden">
        <div class="page-header">
          <div>
            <h1 class="page-title" data-i18n="engTitle">Engines, ฟีเจอร์ทั้งหมด &amp; ชุดคำสั่ง</h1>
            <p class="page-sub" data-i18n="engSub">ตรวจสอบความสามารถที่พร้อมใช้งานจริง พร้อมปุ่ม Copy ทั้ง Python CLI และ cURL API (ใส่ URL &amp; Token ให้แล้ว)</p>
          </div>
          <div class="seg">
            <button id="cmdModeCli" class="active" onclick="setCmdMode('cli')">Python CLI</button>
            <button id="cmdModeCurl" onclick="setCmdMode('curl')">HTTP API (cURL)</button>
          </div>
        </div>

        <div id="enginesGroups" class="stack"></div>
      </section>

      <!-- VIEW 5: MODEL PACKS & SETUP -->
      <section id="view-packs" class="stack hidden">
        <div class="page-header">
          <div>
            <h1 class="page-title" data-i18n="packsTitle">Model Packs &amp; ตั้งค่าการเชื่อมต่อ</h1>
            <p class="page-sub" data-i18n="packsSub">จัดการ Hugging Face Token, ดาวน์โหลด Model Packs แบบเลือกได้ และดู Endpoint ของเครื่อง</p>
          </div>
        </div>

        <div class="grid-2">
          <div class="card">
            <div class="card-hd">
              <h2 class="card-title">Hugging Face Token</h2>
              <span id="hfStatusPill" class="pill pill-muted">NOT SET</span>
            </div>
            <p class="muted" style="margin:0 0 12px;font-size:13px;" data-i18n="hfDesc">ใช้สำหรับโหลดโมเดลที่ต้องยืนยันสิทธิ์ (เช่น VoxCPM2 / Gated repos)</p>
            <div style="display:flex;gap:8px;flex-wrap:wrap;">
              <input id="hfInput" class="input mono" style="flex:1;min-width:200px;" type="password" placeholder="hf_xxxxxxxxxxxxxxxx" />
              <button class="btn btn-primary" onclick="saveHfToken()" data-i18n="btnSave">บันทึก</button>
            </div>
          </div>

          <div class="card">
            <div class="card-hd">
              <h2 class="card-title" data-i18n="connTitle">Worker Endpoints &amp; Token</h2>
            </div>
            <div id="connList" class="stack" style="gap:8px;font-size:12.5px;"></div>
          </div>
        </div>

        <div class="card">
          <div class="card-hd">
            <h2 class="card-title">Selective Model Packs</h2>
          </div>
          <div id="packsGrid" class="grid-3"></div>
        </div>

        <div class="card" style="margin-top:14px;">
          <div class="card-hd">
            <div>
              <h2 class="card-title">Diagnostic Logs (Auto-Redacted)</h2>
              <div class="muted" style="font-size:12px;">ไว้ตรวจสอบ Log สดของ Worker / ComfyUI / Tela โดยระบบจะซ่อน Bearer, hf_ และ API Token ให้อัตโนมัติ</div>
            </div>
            <button class="btn btn-sm btn-cyan" onclick="loadRedactedLogs()">โหลด Log ล่าสุด</button>
          </div>
          <pre id="diagLogsPre" class="mono muted" style="max-height:260px;overflow:auto;font-size:11.5px;background:rgba(0,0,0,0.28);padding:10px;border-radius:8px;white-space:pre-wrap;">กดปุ่ม "โหลด Log ล่าสุด" เพื่อดึง log ที่กรอง secret แล้ว</pre>
        </div>
      </section>
    </main>
  </div>
</div>

<!-- Lightbox Modal -->
<div id="lightbox" class="modal-backdrop hidden" role="dialog" aria-modal="true" aria-labelledby="lbTitle" onclick="if(event.target===this) closeLightbox()">
  <div class="modal-card">
    <div class="modal-hd">
      <div style="min-width:0;">
        <div id="lbTitle" class="mono" style="font-weight:600;font-size:14px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;"></div>
        <div id="lbMeta" class="muted mono" style="font-size:12px;"></div>
      </div>
      <div style="display:flex;gap:6px;align-items:center;">
        <select id="lbCompareSel" class="input mono" style="font-size:11px;padding:3px 6px;max-width:190px;display:none;" onchange="renderLightbox()" title="Compare Before/After Split Slider"></select>
        <button class="btn btn-sm btn-ghost" onclick="stepLightbox(-1)" title="Previous (Left Arrow)">&larr;</button>
        <button class="btn btn-sm btn-ghost" onclick="stepLightbox(1)" title="Next (Right Arrow)">&rarr;</button>
        <button class="btn btn-sm btn-ghost" onclick="closeLightbox()" title="Close (Esc)">&times;</button>
      </div>
    </div>
    <div id="lbBody" class="modal-body"></div>
    <div class="modal-ft">
      <div style="display:flex;gap:8px;flex-wrap:wrap;">
        <button id="lbStudioBtn" class="btn btn-sm btn-cyan" onclick="useCurrentInStudio()">Use in Studio</button>
        <button class="btn btn-sm" onclick="copyCurrentPath()">Copy Path</button>
        <button id="lbDelBtn" class="btn btn-sm btn-danger" onclick="deleteCurrentOutput()">Delete</button>
      </div>
      <button id="lbDownloadBtn" class="btn btn-sm btn-primary" onclick="downloadCurrentOutput()">Download</button>
    </div>
  </div>
</div>

<div id="toasts" class="toast-wrap" aria-live="polite"></div>

<script>
const I18N = {
  th: {
    brandSub: "GPU Worker Ops",
    navOverview: "ภาพรวม & คิวงาน",
    navStudio: "Quick Studio",
    navOutputs: "ไฟล์ผลลัพธ์",
    navEngines: "Engines & คำสั่ง",
    navPacks: "Model Packs & ตั้งค่า",
    lastSync: "อัปเดตล่าสุด",
    statusIdle: "พร้อมทำงาน",
    statusBusy: "กำลังประมวลผล",
    authTitle: "ใส่ Worker API Token เพื่อเชื่อมต่อ",
    btnConnect: "เชื่อมต่อ",
    ovTitle: "ภาพรวมเครื่อง & คิวงานสด",
    ovSub: "ติดตาม VRAM, คิวงานทุก Engine และพรีวิวไฟล์ล่าสุดได้ทันที",
    btnOpenStudio: "เปิด Quick Studio",
    btnAllOutputs: "ดูไฟล์ทั้งหมด",
    kpiDisk: "พื้นที่ดิสก์คงเหลือ",
    kpiQueue: "สถานะคิวงาน",
    kpiOutputs: "ไฟล์ผลลัพธ์พร้อมพรีวิว",
    spotTitle: "งานที่กำลังรันอยู่ (Active Job Spotlight)",
    recentJobs: "ประวัติและคิวงานล่าสุด (ทุก Engine)",
    recentFiles: "ไฟล์ผลลัพธ์ล่าสุด (กดพรีวิวได้ทันที)",
    btnViewAll: "ดูทั้งหมด",
    studioSub: "สั่งรัน 7 Engine หลักจากหน้าเว็บโดยตรง พร้อมเลือกไฟล์จาก Outputs มา Chain งานต่อได้ทันที",
    btnRunNow: "เริ่มสร้างงาน (Run)",
    studioResultTitle: "ผลลัพธ์และสถานะงาน",
    studioEmpty: "เลือก Engine ด้านซ้าย กรอกข้อมูลแล้วกด Run — ผลลัพธ์จะพรีวิวที่นี่และบันทึกเข้า Outputs อัตโนมัติ",
    outTitle: "คลังไฟล์ผลลัพธ์ (Outputs Gallery)",
    outSub: "พรีวิวรูป วิดีโอ เพลง และเสียงพากย์ได้ทันทีโดยไม่ต้องดาวน์โหลด พร้อมส่งต่อเข้า Quick Studio",
    btnRefresh: "รีเฟรช",
    fltAll: "ทั้งหมด",
    engTitle: "Engines, ฟีเจอร์ทั้งหมด & ชุดคำสั่ง",
    engSub: "ตรวจสอบความสามารถที่พร้อมใช้งานจริง พร้อมปุ่ม Copy ทั้ง Python CLI และ cURL API (ใส่ URL & Token ให้แล้ว)",
    packsTitle: "Model Packs & ตั้งค่าการเชื่อมต่อ",
    packsSub: "จัดการ Hugging Face Token, ดาวน์โหลด Model Packs แบบเลือกได้ และดู Endpoint ของเครื่อง",
    hfDesc: "ใช้สำหรับโหลดโมเดลที่ต้องยืนยันสิทธิ์ (เช่น VoxCPM2 / Gated repos)",
    btnSave: "บันทึก",
    connTitle: "Worker Endpoints & Token",
    idleMsg: "GPU ว่างและพร้อมรับงานทุก Engine — กดเปิด Quick Studio เพื่อทดลองสร้างสื่อได้ทันที",
    noJobs: "ยังไม่มีประวัติคิวงานในเซสชันนี้",
    noFiles: "ไม่พบไฟล์ผลลัพธ์ในหมวดนี้",
    confirmDel: "ต้องการลบไฟล์นี้ถาวรใช่ไหม?"
  },
  en: {
    brandSub: "GPU Worker Ops",
    navOverview: "Overview & Queue",
    navStudio: "Quick Studio",
    navOutputs: "Outputs",
    navEngines: "Engines & CLI",
    navPacks: "Model Packs & Setup",
    lastSync: "Last sync",
    statusIdle: "Idle & Ready",
    statusBusy: "Running Job",
    authTitle: "Enter Worker API Token to connect",
    btnConnect: "Connect",
    ovTitle: "Overview & Live Queue",
    ovSub: "Monitor GPU VRAM, unified multi-engine queue, and preview outputs instantly",
    btnOpenStudio: "Open Quick Studio",
    btnAllOutputs: "All Outputs",
    kpiDisk: "Disk Free Space",
    kpiQueue: "Queue State",
    kpiOutputs: "Previewable Outputs",
    spotTitle: "Active Job Spotlight",
    recentJobs: "Recent Jobs Timeline (All Engines)",
    recentFiles: "Recent Outputs (Instant Preview)",
    btnViewAll: "View All",
    studioSub: "Run all 7 core engines directly from the browser and chain files straight from Outputs",
    btnRunNow: "Run Job",
    studioResultTitle: "Result & Live Progress",
    studioEmpty: "Pick an engine on the left, configure inputs, and click Run — results auto-save to Outputs.",
    outTitle: "Outputs Media Gallery",
    outSub: "Preview images, videos, BGM, and voice tracks inline without downloading",
    btnRefresh: "Refresh",
    fltAll: "All",
    engTitle: "Engines, Capabilities & Commands",
    engSub: "Live engine readiness, presets, and 1-click copyable Python CLI & cURL commands",
    packsTitle: "Model Packs & Connection",
    packsSub: "Manage Hugging Face token, selective model downloads, and worker endpoints",
    hfDesc: "Required for gated Hugging Face checkpoints (e.g. VoxCPM2)",
    btnSave: "Save",
    connTitle: "Worker Endpoints & Token",
    idleMsg: "All GPU engines are idle and ready — open Quick Studio to trigger a job directly.",
    noJobs: "No jobs recorded in this session yet.",
    noFiles: "No output files match the current filter.",
    confirmDel: "Permanently delete this output file?"
  }
};

const STATE = {
  token: "",
  lang: localStorage.getItem("vdolab_lang") || "th",
  theme: localStorage.getItem("vdolab_theme") || "dark",
  view: "overview",
  polling: true,
  pollTimer: null,
  status: null,
  outputs: [],
  filteredOutputs: [],
  mediaFilter: "all",
  outViewMode: "grid",
  cmdMode: "cli",
  lbIndex: -1,
  studioEngine: "tts",
  studioPreselect: { image: "", video: "", audio: "" },
  studioBusy: false
};

function t(key) { return (I18N[STATE.lang] && I18N[STATE.lang][key]) || key; }

function applyI18n() {
  document.documentElement.lang = STATE.lang;
  document.getElementById("langBtn").textContent = STATE.lang.toUpperCase();
  document.querySelectorAll("[data-i18n]").forEach(el => {
    const k = el.getAttribute("data-i18n");
    if (I18N[STATE.lang][k]) el.textContent = I18N[STATE.lang][k];
  });
}

function applyTheme() {
  document.documentElement.setAttribute("data-theme", STATE.theme);
}

function toggleLang() {
  STATE.lang = STATE.lang === "th" ? "en" : "th";
  localStorage.setItem("vdolab_lang", STATE.lang);
  applyI18n();
  if (STATE.status) renderAll();
}

function toggleTheme() {
  STATE.theme = STATE.theme === "dark" ? "light" : "dark";
  localStorage.setItem("vdolab_theme", STATE.theme);
  applyTheme();
}

function toggleSidebar(open) {
  document.getElementById("sidebar").classList.toggle("open", open);
  document.getElementById("sidebarBackdrop").classList.toggle("open", open);
}

function switchView(v) {
  STATE.view = v;
  document.querySelectorAll("main > section").forEach(s => s.classList.add("hidden"));
  const target = document.getElementById("view-" + v);
  if (target) target.classList.remove("hidden");
  document.querySelectorAll(".nav-item").forEach(b => b.classList.toggle("active", b.dataset.view === v));
  toggleSidebar(false);
  if (v === "studio") renderStudioForm();
  if (v === "engines") renderEngines();
  if (v === "outputs") renderOutputs();
}

function toast(msg, kind = "ok") {
  const wrap = document.getElementById("toasts");
  const el = document.createElement("div");
  el.className = "toast " + kind;
  el.textContent = msg;
  wrap.appendChild(el);
  setTimeout(() => { el.style.opacity = "0"; setTimeout(() => el.remove(), 220); }, 3200);
}

function esc(s) {
  return String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;" }[c]));
}

function authHeaders(extra = {}) {
  const h = { ...extra };
  if (STATE.token) h["X-BDUB-Token"] = STATE.token;
  return h;
}

function mediaKind(ext) {
  const e = String(ext || "").toLowerCase();
  if (["mp4","mov","webm","mkv","gif"].includes(e)) return "video";
  if (["png","jpg","jpeg","webp"].includes(e)) return "image";
  if (["wav","mp3","flac","ogg","m4a"].includes(e)) return "audio";
  return "other";
}

function mediaUrl(endpoint, rel) {
  const qs = new URLSearchParams({ path: rel });
  if (STATE.token) qs.set("token", STATE.token);
  return endpoint + "?" + qs.toString();
}

function initToken() {
  const qs = new URLSearchParams(window.location.search);
  const qTok = (qs.get("token") || "").trim();
  if (qTok) {
    STATE.token = qTok;
    localStorage.setItem("vdolab_token", qTok);
    try { history.replaceState({}, "", window.location.pathname); } catch (_) {}
  } else {
    STATE.token = localStorage.getItem("vdolab_token") || "";
  }
}

function saveApiToken() {
  const v = document.getElementById("tokenInput").value.trim();
  if (!v) return;
  STATE.token = v;
  localStorage.setItem("vdolab_token", v);
  document.getElementById("authCard").classList.add("hidden");
  fetchStatus(true);
}

async function apiFetch(url, opts = {}) {
  const res = await fetch(url, { ...opts, headers: authHeaders(opts.headers || {}) });
  if (res.status === 401) {
    document.getElementById("authCard").classList.remove("hidden");
    throw new Error("Unauthorized (401) - check Worker Token");
  }
  return res;
}

async function fetchStatus(manual = false) {
  try {
    const res = await apiFetch("/v1/dashboard/status");
    if (!res.ok) throw new Error("HTTP " + res.status);
    STATE.status = await res.json();
    STATE.outputs = STATE.status.outputs_list || [];
    document.getElementById("authCard").classList.add("hidden");
    document.getElementById("lastSyncTime").textContent = new Date().toLocaleTimeString([], { hour12: false });
    renderAll();
    if (manual) toast(STATE.lang === "th" ? "อัปเดตสถานะแล้ว" : "Status refreshed");
  } catch (err) {
    if (manual) toast(String(err.message || err), "err");
  }
}

function togglePolling() {
  STATE.polling = !STATE.polling;
  updatePollUi();
  if (STATE.polling) fetchStatus(false);
}

function updatePollUi() {
  const lbl = document.getElementById("pollLabel");
  const pulse = document.getElementById("topPulse");
  if (!STATE.polling || document.hidden) {
    lbl.textContent = "PAUSED";
    pulse.classList.add("paused");
  } else {
    lbl.textContent = "LIVE";
    pulse.classList.remove("paused");
  }
}

async function releaseGpu() {
  const btn = document.getElementById("releaseGpuBtn");
  btn.disabled = true;
  try {
    const res = await apiFetch("/v1/dashboard/release-gpu", { method: "POST" });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || "Release failed");
    toast(data.message || "Released GPU VRAM");
    fetchStatus(false);
  } catch (err) {
    toast(String(err.message || err), "err");
  } finally {
    btn.disabled = false;
  }
}

function renderAll() {
  const st = STATE.status;
  if (!st) return;

  const usedGb = (st.vram_used_mb || 0) / 1024;
  const totGb = (st.vram_total_mb || 0) / 1024;
  const vPct = totGb > 0 ? Math.min(100, Math.round((usedGb / totGb) * 100)) : 0;
  const vColor = vPct > 85 ? "var(--red)" : (vPct > 65 ? "var(--amber)" : "var(--accent)");

  document.getElementById("topGpuName").textContent = (st.gpu || "GPU").replace(/^NVIDIA\s+/i, "");
  document.getElementById("topVramText").textContent = `${usedGb.toFixed(1)} / ${totGb.toFixed(1)} GB (${vPct}%)`;
  const slotEl = document.getElementById("topVramSlot");
  if (slotEl) slotEl.textContent = st.active_vram_slot || "idle";
  const topBar = document.getElementById("topVramBar");
  topBar.style.width = vPct + "%";
  topBar.style.background = vColor;

  const jobs = st.queue_jobs || [];
  const activeJobs = jobs.filter(j => ["running","queued","rendering"].includes(j.status));
  const pulse = document.getElementById("topPulse");
  pulse.classList.toggle("busy", activeJobs.length > 0 || !!st.worker_busy);
  document.getElementById("topJobText").textContent = activeJobs.length > 0
    ? `${activeJobs[0].kind}: ${activeJobs[0].shot || activeJobs[0].status}`
    : (st.worker_busy ? t("statusBusy") : t("statusIdle"));

  document.getElementById("navQueueBadge").textContent = activeJobs.length > 0 ? activeJobs.length : jobs.length;
  document.getElementById("navOutBadge").textContent = st.output_files || 0;
  document.getElementById("sideDisk").textContent = `${st.disk_free_gb || 0} GB`;

  // KPIs
  document.getElementById("kpiVram").textContent = `${usedGb.toFixed(1)} / ${totGb.toFixed(1)} GB`;
  document.getElementById("kpiGpuName").textContent = st.gpu || "CPU";
  const kpiBar = document.getElementById("kpiVramBar");
  kpiBar.style.width = vPct + "%";
  kpiBar.style.background = vColor;

  const dFree = st.disk_free_gb || 0;
  const dTot = st.disk_total_gb || 1;
  const dUsedPct = Math.min(100, Math.round(((dTot - dFree) / dTot) * 100));
  document.getElementById("kpiDisk").textContent = `${dFree} GB`;
  document.getElementById("kpiDiskSub").textContent = `${dUsedPct}% used of ${dTot} GB`;
  document.getElementById("kpiDiskBar").style.width = dUsedPct + "%";

  document.getElementById("kpiQueueVal").textContent = activeJobs.length > 0 ? `${activeJobs.length} Running` : t("statusIdle");
  document.getElementById("kpiQueueSub").textContent = `${activeJobs.length} active · ${jobs.length} recent`;
  document.getElementById("kpiOutVal").textContent = `${st.output_files || 0} files`;
  document.getElementById("kpiOutSub").textContent = `${st.output_mb || 0} MB total`;

  renderSpotlight(activeJobs, st.worker_busy);
  renderQueue(jobs);
  renderRecentOutputs();
  if (STATE.view === "outputs") renderOutputs();
  if (STATE.view === "engines") renderEngines();
  if (STATE.view === "packs") renderPacks();
}

function renderSpotlight(activeJobs, busy) {
  const card = document.getElementById("spotlightCard");
  const badge = document.getElementById("spotBadge");
  const body = document.getElementById("spotBody");
  if (activeJobs.length > 0) {
    const j = activeJobs[0];
    card.classList.add("active-run");
    badge.className = "pill pill-warn";
    badge.textContent = String(j.status || "RUNNING").toUpperCase();
    const age = j.created_at ? Math.max(0, Math.round(Date.now()/1000 - j.created_at)) + "s" : "";
    body.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:8px;">
        <div><span class="pill pill-info">${esc(j.kind)}</span> <strong style="margin-left:6px;color:var(--text);">${esc(j.shot || j.id)}</strong> <span class="muted mono" style="margin-left:6px;">${esc(j.recipe || "")}</span></div>
        <span class="mono muted">${esc(age)}</span>
      </div>
      <div style="font-size:12.5px;color:var(--text-muted);margin-bottom:8px;">${esc(j.detail || "Processing on GPU...")}</div>
      <div class="bar indeterminate" style="margin-top:0;"></div>
    `;
  } else {
    card.classList.remove("active-run");
    badge.className = busy ? "pill pill-warn" : "pill pill-ok";
    badge.textContent = busy ? "BUSY" : "IDLE";
    body.textContent = t("idleMsg");
  }
}

function renderQueue(jobs) {
  const el = document.getElementById("queueList");
  document.getElementById("queueCountPill").textContent = `${jobs.length} jobs`;
  if (!jobs.length) {
    el.innerHTML = `<div class="muted" style="padding:10px 2px;">${esc(t("noJobs"))}</div>`;
    return;
  }
  el.innerHTML = jobs.slice(0, 15).map(j => {
    const st = String(j.status || "queued").toLowerCase();
    const cls = st === "done" ? "pill-ok" : (st === "failed" ? "pill-err" : (["running","rendering"].includes(st) ? "pill-warn" : "pill-muted"));
    const meta = j.elapsed_sec ? `${j.elapsed_sec}s` : (j.bytes ? `${(j.bytes/1048576).toFixed(1)} MB` : "--");
    return `
      <div class="q-row">
        <span class="pill pill-info">${esc(j.kind || "JOB")}</span>
        <div class="q-truncate"><strong>${esc(j.shot || j.id)}</strong> <span class="muted mono" style="font-size:11.5px;">${esc(j.recipe || "")}</span></div>
        <div class="q-truncate muted q-hide-sm" style="font-size:12px;">${esc(j.detail || "-")}</div>
        <div class="mono muted q-hide-sm" style="font-size:12px;text-align:right;">${esc(meta)}</div>
        <div style="text-align:right;"><span class="pill ${cls}">${esc(st.toUpperCase())}</span></div>
      </div>
    `;
  }).join("");
}

function buildMediaCardHtml(item, idxInList, compact = false) {
  const kind = mediaKind(item.ext);
  const prevUrl = mediaUrl("/v1/dashboard/outputs/preview", item.rel);
  const thumbUrl = mediaUrl("/v1/dashboard/outputs/thumb", item.rel);
  const dlUrl = mediaUrl("/v1/dashboard/outputs/file", item.rel);
  const safeRel = esc(item.rel).replace(/'/g, "\\'");

  let visual = "";
  if (kind === "image") {
    visual = `
      <div class="media-thumb" onclick="openLightboxByRel('${safeRel}')">
        <img src="${esc(thumbUrl)}" alt="${esc(item.name)}" loading="lazy" />
        <span class="media-type-tag">${esc(item.ext.toUpperCase())}</span>
      </div>`;
  } else if (kind === "video") {
    visual = `
      <div class="media-thumb" onclick="openLightboxByRel('${safeRel}')">
        <img src="${esc(thumbUrl)}" alt="${esc(item.name)}" loading="lazy" onerror="this.style.display='none'" />
        <span class="media-type-tag">${esc(item.ext.toUpperCase())}</span>
        <div class="media-play-badge"><div class="media-play-circle">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor"><polygon points="7 4 20 12 7 20 7 4"/></svg>
        </div></div>
      </div>`;
  } else if (kind === "audio") {
    visual = `
      <div class="audio-stage">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
          <span class="pill pill-purple">${esc(item.ext.toUpperCase())} AUDIO</span>
          <button class="btn btn-sm btn-ghost" onclick="openLightboxByRel('${safeRel}')">Expand</button>
        </div>
        <audio controls preload="none" src="${esc(prevUrl)}"></audio>
      </div>`;
  } else {
    visual = `<div class="media-thumb" onclick="openLightboxByRel('${safeRel}')"><span class="pill pill-muted">${esc(item.ext.toUpperCase())}</span></div>`;
  }

  return `
    <article class="media-card">
      ${visual}
      <div class="media-body">
        <div class="media-info-col">
          <div class="media-name" title="${esc(item.name)}">${esc(item.name)}</div>
          <div class="media-meta"><span>${esc(item.group)}</span><span>${item.size_mb} MB</span></div>
        </div>
        <div class="media-actions">
          <button class="btn btn-sm btn-cyan" onclick="openLightboxByRel('${safeRel}')">Preview</button>
          <button class="btn btn-sm" onclick="downloadOutput('${safeRel}', '${esc(item.name).replace(/'/g, "\\'")}')">DL</button>
          ${compact ? "" : `<button class="btn btn-sm btn-ghost" onclick="sendToStudio('${safeRel}','${kind}')">Studio</button>`}
          ${compact ? "" : `<button class="btn btn-sm btn-ghost" onclick="copyText('${safeRel}')">Copy</button>`}
          ${compact ? "" : `<button class="btn btn-sm btn-danger" onclick="deleteOutput('${safeRel}')">Del</button>`}
        </div>
      </div>
    </article>
  `;
}

function renderRecentOutputs() {
  const el = document.getElementById("recentOutputsGrid");
  const list = STATE.outputs.slice(0, 6);
  if (!list.length) {
    el.innerHTML = `<div class="muted">${esc(t("noFiles"))}</div>`;
    return;
  }
  el.innerHTML = list.map((it, i) => buildMediaCardHtml(it, i, true)).join("");
}

function setMediaFilter(f) {
  STATE.mediaFilter = f;
  document.querySelectorAll("[data-filter]").forEach(b => b.classList.toggle("active", b.dataset.filter === f));
  renderOutputs();
}

function setOutViewMode(m) {
  STATE.outViewMode = m;
  document.getElementById("viewGridBtn").classList.toggle("active", m === "grid");
  document.getElementById("viewListBtn").classList.toggle("active", m === "list");
  renderOutputs();
}

function renderOutputs() {
  const q = (document.getElementById("outSearch").value || "").trim().toLowerCase();
  const list = STATE.outputs.filter(it => {
    const k = mediaKind(it.ext);
    if (STATE.mediaFilter !== "all" && k !== STATE.mediaFilter) return false;
    if (q && !(it.name.toLowerCase().includes(q) || it.group.toLowerCase().includes(q))) return false;
    return true;
  });
  STATE.filteredOutputs = list;
  const grid = document.getElementById("outputsGrid");
  grid.classList.toggle("list-mode", STATE.outViewMode === "list");
  if (!list.length) {
    grid.innerHTML = `<div class="card muted">${esc(t("noFiles"))}</div>`;
    return;
  }
  grid.innerHTML = list.map((it, i) => buildMediaCardHtml(it, i, false)).join("");
}

function openLightboxByRel(rel) {
  const pool = STATE.filteredOutputs.length ? STATE.filteredOutputs : STATE.outputs;
  let idx = pool.findIndex(x => x.rel === rel);
  if (idx < 0) {
    STATE.filteredOutputs = STATE.outputs;
    idx = STATE.outputs.findIndex(x => x.rel === rel);
  }
  if (idx < 0) return;
  STATE.lbIndex = idx;
  const cmpSel = document.getElementById("lbCompareSel");
  if (cmpSel) cmpSel.value = "";
  renderLightbox();
  document.getElementById("lightbox").classList.remove("hidden");
}

function renderLightbox() {
  const pool = STATE.filteredOutputs.length ? STATE.filteredOutputs : STATE.outputs;
  const item = pool[STATE.lbIndex];
  if (!item) return;
  const kind = mediaKind(item.ext);
  const prevUrl = mediaUrl("/v1/dashboard/outputs/preview", item.rel);
  const dlUrl = mediaUrl("/v1/dashboard/outputs/file", item.rel);

  document.getElementById("lbTitle").textContent = item.name;
  document.getElementById("lbMeta").textContent = `${item.group} · ${item.ext.toUpperCase()} · ${item.size_mb} MB · (${STATE.lbIndex + 1}/${pool.length})`;

  const body = document.getElementById("lbBody");
  const cmpSel = document.getElementById("lbCompareSel");
  const prevCmp = cmpSel ? cmpSel.value : "";
  if (cmpSel && (kind === "image" || kind === "video")) {
    const peers = STATE.outputs.filter(x => x.rel !== item.rel && mediaKind(x.ext) === kind);
    if (peers.length) {
      cmpSel.style.display = "";
      cmpSel.innerHTML = `<option value="">Compare A/B...</option>` + peers.map(p => `<option value="${esc(p.rel)}"${p.rel === prevCmp ? " selected" : ""}>vs ${esc(p.name)}</option>`).join("");
    } else {
      cmpSel.style.display = "none";
      cmpSel.value = "";
    }
  } else if (cmpSel) {
    cmpSel.style.display = "none";
    cmpSel.value = "";
  }

  const cmpRel = cmpSel && cmpSel.style.display !== "none" ? cmpSel.value : "";
  if (cmpRel && (kind === "image" || kind === "video")) {
    const cmpUrl = mediaUrl("/v1/dashboard/outputs/preview", cmpRel);
    const tag = kind === "video" ? `<video id="abVidB" muted playsinline loop src="${esc(cmpUrl)}"></video>` : `<img src="${esc(cmpUrl)}" alt="B" />`;
    const tagA = kind === "video" ? `<video id="abVidA" muted playsinline loop src="${esc(prevUrl)}"></video>` : `<img src="${esc(prevUrl)}" alt="A" />`;
    const playBtn = kind === "video" ? `<button class="btn btn-sm btn-cyan" onclick="toggleAbPlay()">Play/Pause Sync</button>` : "";
    body.innerHTML = `<div style="display:flex;flex-direction:column;align-items:center;width:100%;">
      <div class="ab-wrap">${tag}<div id="abOver" class="ab-over">${tagA}</div><div id="abLine" class="ab-line"></div></div>
      <div class="ab-controls">${playBtn}<span class="mono muted" style="font-size:11px;">A</span><input type="range" min="0" max="100" value="50" style="flex:1;" oninput="setAbSplit(this.value)" /><span class="mono muted" style="font-size:11px;">B</span></div>
    </div>`;
    return;
  }

  if (kind === "image") {
    body.innerHTML = `<img src="${esc(prevUrl)}" alt="${esc(item.name)}" />`;
  } else if (kind === "video") {
    body.innerHTML = `<video controls autoplay playsinline src="${esc(prevUrl)}"></video>`;
  } else if (kind === "audio") {
    body.innerHTML = `<div style="text-align:center;width:100%;padding:24px;"><div class="pill pill-purple" style="margin-bottom:14px;">${esc(item.ext.toUpperCase())} AUDIO PREVIEW</div><br/><audio controls autoplay src="${esc(prevUrl)}"></audio></div>`;
  } else {
    body.innerHTML = `<div class="muted">Preview not supported for .${esc(item.ext)}</div>`;
  }
}

function setAbSplit(val) {
  const pct = Math.max(0, Math.min(100, Number(val) || 50));
  const ov = document.getElementById("abOver");
  const ln = document.getElementById("abLine");
  if (ov) ov.style.clipPath = `inset(0 ${100 - pct}% 0 0)`;
  if (ln) ln.style.left = pct + "%";
}

function toggleAbPlay() {
  const a = document.getElementById("abVidA");
  const b = document.getElementById("abVidB");
  if (!a || !b) return;
  if (a.paused) { b.currentTime = a.currentTime; a.play(); b.play(); }
  else { a.pause(); b.pause(); }
}

async function loadRedactedLogs() {
  const pre = document.getElementById("diagLogsPre");
  if (!pre) return;
  pre.textContent = "Loading redacted logs...";
  try {
    const res = await apiFetch("/v1/dashboard/logs?tail=120");
    const data = await res.json();
    pre.textContent = (data.lines && data.lines.length) ? data.lines.join("\n") : "(ยังไม่มีไฟล์ log ใน worker)";
  } catch (err) {
    pre.textContent = "Failed to load logs: " + err.message;
  }
}

function stepLightbox(dir) {
  const pool = STATE.filteredOutputs.length ? STATE.filteredOutputs : STATE.outputs;
  if (!pool.length) return;
  STATE.lbIndex = (STATE.lbIndex + dir + pool.length) % pool.length;
  renderLightbox();
}

function closeLightbox() {
  document.getElementById("lightbox").classList.add("hidden");
  document.getElementById("lbBody").innerHTML = "";
}

function currentLbItem() {
  const pool = STATE.filteredOutputs.length ? STATE.filteredOutputs : STATE.outputs;
  return pool[STATE.lbIndex] || null;
}

function useCurrentInStudio() {
  const it = currentLbItem();
  if (!it) return;
  closeLightbox();
  sendToStudio(it.rel, mediaKind(it.ext));
}

function copyCurrentPath() {
  const it = currentLbItem();
  if (it) copyText(it.rel);
}

async function deleteCurrentOutput() {
  const it = currentLbItem();
  if (!it) return;
  const ok = await deleteOutput(it.rel);
  if (ok) closeLightbox();
}

async function deleteOutput(rel) {
  if (!confirm(`${t("confirmDel")}\n${rel}`)) return false;
  try {
    const res = await apiFetch("/v1/dashboard/outputs/file?path=" + encodeURIComponent(rel), { method: "DELETE" });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || "Delete failed");
    toast("Deleted " + rel);
    await fetchStatus(false);
    return true;
  } catch (err) {
    toast(String(err.message || err), "err");
    return false;
  }
}

async function downloadBlobFromApi(url, filename) {
  try {
    toast("Downloading " + filename + "...");
    const res = await apiFetch(url);
    if (!res.ok) throw new Error("HTTP " + res.status);
    const blob = await res.blob();
    const objUrl = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = objUrl;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(objUrl), 5000);
  } catch (err) {
    toast("Download failed: " + (err.message || err), "err");
  }
}

function downloadOutput(rel, name) {
  downloadBlobFromApi("/v1/dashboard/outputs/file?path=" + encodeURIComponent(rel), name || rel.split("/").pop());
}

function downloadCurrentOutput() {
  const it = currentLbItem();
  if (it) downloadOutput(it.rel, it.name);
}

function downloadAllZip() {
  downloadBlobFromApi("/v1/dashboard/outputs/zip", "vdolab_outputs.zip");
}

function copyText(txt) {
  navigator.clipboard.writeText(txt).then(() => toast("Copied!")).catch(() => toast("Copy failed", "err"));
}

/* ================= QUICK STUDIO ================= */
function sendToStudio(rel, kind) {
  if (kind === "image") {
    STATE.studioPreselect.image = rel;
    STATE.studioEngine = "tela";
  } else if (kind === "video") {
    STATE.studioPreselect.video = rel;
    STATE.studioEngine = "rife";
  } else if (kind === "audio") {
    STATE.studioPreselect.audio = rel;
    STATE.studioEngine = "lipsync";
  }
  switchView("studio");
  toast("Loaded into Quick Studio: " + rel.split("/").pop());
}

function selectStudioEngine(eng) {
  STATE.studioEngine = eng;
  document.querySelectorAll("#studioEnginePills .engine-pill").forEach(b => b.classList.toggle("active", b.dataset.eng === eng));
  renderStudioForm();
}

function outputOptionsHtml(kind, selectedRel) {
  const items = STATE.outputs.filter(x => mediaKind(x.ext) === kind);
  let html = `<option value="">-- เลือกจาก Outputs (${items.length}) --</option>`;
  items.forEach(it => {
    const sel = it.rel === selectedRel ? "selected" : "";
    html += `<option value="${esc(it.rel)}" ${sel}>${esc(it.name)} (${it.group} · ${it.size_mb} MB)</option>`;
  });
  return html;
}

function renderStudioForm() {
  const e = STATE.studioEngine;
  const titleMap = {
    tts: ["VoiceStudio TTS", "POST /v1/tts", "สร้างเสียงพากย์ภาษาไทย/อังกฤษ (VoiceStudio ไว / VoxCPM2 48kHz / Edge TTS) สำหรับนำไปพากย์ทับหรือต่อเข้า Lip-Sync"],
    bgm: ["BGM ACE-Step 1.5", "POST /v1/jobs/bgm", "แต่งเพลงพื้นหลัง (BGM) จาก Prompt และ BPM โดยไม่มีลิขสิทธิ์ เหมาะสำหรับรองพื้นคลิปสั้นและมินิดราม่า"],
    sfx: ["SFX TangoFlux / MMAudio", "POST /v1/jobs/sfx", "สร้างเสียงประกอบฉาก (SFX / Ambience) เช่น เสียงแก้วกาแฟ เสียงฝน หรือบรรยากาศร้าน"],
    image: ["Image Studio / Multi-Ref Edit", "POST /v1/jobs/image", "สร้างภาพ Keyframe หรือแก้ไขภาพอ้างอิง เลือกได้ 3 Engine: Qwen FP8 (มาตรฐาน), MiniMax-H3-Image W4A8 (คมถึง 16MP แชร์ Encoder 15.7GB กับวิดีโอ), หรือ Sakura 2.1 GGUF (4-8 steps เร็ว 3×)"],
    img_upscale: ["Image Upscale (VOSR 2.0 / Fast SR)", "POST /v1/jobs/image/upscale", "ขยายความละเอียดภาพนิ่ง: VOSR 2.0 (1-step Generative เติมผิว/ผม/ตัวอักษรโดยไม่ต้องเขียน Prompt พร้อม Wavelet กันสีเพี้ยน) หรือ Fast SR (4x-ClearRealityV1 9MB ไว คงหน้าคนเดิม 100%)"],
    h3: ["MiniMax H3 Video (ComfyUI)", "POST /v1/h3/jobs", "สร้างวิดีโอ I2V/FL2VA ด้วย MiniMax H3: เลือก pi-H3 2-Step DWD (Draft เร็วสุด ข้าม Video VAE), H3 X2 Stream (1-Pass 1088p INT8 + NVENC), หรือ RedCraft 8-Step และเปิด Silent Fast เพื่อตัด Audio VAE 605MB เมื่อจะพากย์ทับทีหลัง"],
    tela: ["Tela INT4 AnyFlow2 Video", "POST /v1/tela/jobs", "เอนจิน C++20/CUDA สำหรับเจนวิดีโอ H3 INT4 ความเร็วสูง (รองรับ Seamless Loop FL2VA สำหรับฉากวนลูป)"],
    lipsync: ["LatentSync v1.6 Lip-Sync (512px)", "POST /v1/lipsync", "ขยับปากตัวละครในวิดีโอให้ตรงกับไฟล์เสียงพากย์ใหม่ (LatentSync v1.6 512px คมชัด หรือ MuseTalk v1.5 เร็ว)"],
    rife: ["RIFE v4.26 FPS Upscale (NVENC)", "POST /v1/jobs/rife", "เพิ่มเฟรมเรตวิดีโอเป็น 30/48/60 fps ให้ภาพลื่นไหล พร้อมเข้ารหัส GPU h264_nvenc อัตโนมัติ (fallback libx264 บน A100/H100/CPU)"]
  };
  document.getElementById("studioFormTitle").textContent = titleMap[e][0];
  document.getElementById("studioEndpointBadge").textContent = titleMap[e][1];
  const descEl = document.getElementById("studioDescBox");
  if (descEl) descEl.textContent = titleMap[e][2] || "";

  const box = document.getElementById("studioFields");
  if (e === "tts") {
    box.innerHTML = `
      <div class="field"><label>Text / บทพากย์</label><textarea id="f_text" class="textarea" required placeholder="พิมพ์ข้อความภาษาไทยหรืออังกฤษ...">สวัสดีครับ ระบบพากย์เสียงและวิดีโอพร้อมทำงานเต็มประสิทธิภาพแล้วครับ</textarea></div>
      <div class="form-row">
        <div class="field"><label>Engine</label><select id="f_tts_eng" class="select"><option value="voicestudio">VoiceStudio (Fast)</option><option value="voxcpm">VoxCPM2 (48kHz)</option><option value="edge">Edge TTS</option></select></div>
        <div class="field"><label>Voice</label><select id="f_voice" class="select"><option value="alloy">alloy</option><option value="nova">nova</option><option value="shimmer">shimmer</option><option value="echo">echo</option><option value="onyx">onyx</option></select></div>
      </div>
      <div class="form-row">
        <div class="field"><label>Language</label><select id="f_lang" class="select"><option value="th">Thai (th)</option><option value="en">English (en)</option></select></div>
        <div class="field"><label>Speed</label><input id="f_speed" class="input mono" type="number" step="0.05" min="0.5" max="1.5" value="1.0" /></div>
      </div>`;
  } else if (e === "bgm") {
    box.innerHTML = `
      <div class="field"><label>Style / Prompt</label><textarea id="f_prompt" class="textarea" required>cinematic warm Parisian solo piano and soft cello, elegant old money drama</textarea></div>
      <div class="form-row">
        <div class="field"><label>Duration (sec)</label><input id="f_dur" class="input mono" type="number" min="5" max="180" value="15" /></div>
        <div class="field"><label>BPM</label><input id="f_bpm" class="input mono" type="number" min="50" max="180" value="88" /></div>
      </div>
      <div class="field"><label><input id="f_inst" type="checkbox" checked /> Instrumental only (ไม่มีเสียงร้อง)</label></div>`;
  } else if (e === "sfx") {
    box.innerHTML = `
      <div class="field"><label>SFX Prompt</label><textarea id="f_prompt" class="textarea" required>soft Parisian cafe ambience, porcelain espresso cup clink on saucer</textarea></div>
      <div class="form-row">
        <div class="field"><label>Duration (sec)</label><input id="f_dur" class="input mono" type="number" min="2" max="20" value="5" /></div>
        <div class="field"><label>Engine</label><select id="f_sfx_eng" class="select"><option value="tangoflux">TangoFlux (Fast)</option><option value="mmaudio">MMAudio</option></select></div>
      </div>`;
  } else if (e === "image") {
    box.innerHTML = `
      <div class="field"><label>Prompt</label><textarea id="f_prompt" class="textarea" required>Cinematic editorial 35mm portrait of a stylish woman in a cream trench coat in Paris, golden morning light</textarea></div>
      <div class="form-row">
        <div class="field"><label>Image Engine</label><select id="f_img_eng" class="select">
          <option value="qwen_image">Qwen-Image FP8 (24 steps · มาตรฐาน)</option>
          <option value="minimax_h3">MiniMax-H3-Image W4A8 (6 steps · 16MP แชร์ Encoder)</option>
          <option value="sakura_gguf">Sakura Qwen 2.1 Turbo GGUF (4-8 steps · เร็ว 3×)</option>
        </select></div>
        <div class="field"><label>Mode</label><select id="f_img_mode" class="select"><option value="generate">Text-to-Image (generate)</option><option value="edit" ${STATE.studioPreselect.image ? "selected" : ""}>Image Edit (with Ref)</option></select></div>
      </div>
      <div class="form-row">
        <div class="field"><label>Aspect &amp; Resolution</label><div style="display:flex;gap:6px;"><select id="f_ar" class="select"><option value="9:16">9:16</option><option value="16:9">16:9</option><option value="1:1">1:1</option></select><select id="f_res" class="select"><option value="1K">1K</option><option value="2K">2K</option></select></div></div>
        <div class="field"><label>Steps (6=H3/Sakura, 24=Qwen)</label><input id="f_img_steps" class="input mono" type="number" min="4" max="50" value="8" /></div>
      </div>
      <div class="field"><label>Reference Image (Optional for Edit)</label>
        <div class="picker-box">
          <select id="f_pick_img" class="select">${outputOptionsHtml("image", STATE.studioPreselect.image)}</select>
          <input id="f_file_img" type="file" accept="image/*" class="input" />
        </div>
      </div>`;
  } else if (e === "img_upscale") {
    box.innerHTML = `
      <div class="field"><label>Source Image (.png / .jpg)</label>
        <div class="picker-box">
          <select id="f_pick_img" class="select">${outputOptionsHtml("image", STATE.studioPreselect.image)}</select>
          <input id="f_file_img" type="file" accept="image/*" class="input" />
        </div>
      </div>
      <div class="form-row">
        <div class="field"><label>Upscaler Engine</label><select id="f_up_eng" class="select">
          <option value="vosr2">VOSR 2.0 (1-Step AI เติมผิว/ผม/ตัวอักษร ไม่ต้องเขียน Prompt)</option>
          <option value="fast_sr">Fast SR (4x-ClearRealityV1 9MB · ไวมาก คงหน้า 100%)</option>
        </select></div>
        <div class="field"><label>Scale &amp; Color Alignment</label><div style="display:flex;gap:6px;">
          <select id="f_up_scale" class="select"><option value="2" selected>2×</option><option value="4">4×</option></select>
          <select id="f_up_color" class="select"><option value="wavelet" selected>Wavelet (แนะนำ)</option><option value="adain">AdaIN</option><option value="none">None</option></select>
        </div></div>
      </div>`;
  } else if (e === "h3") {
    box.innerHTML = `
      <div class="field"><label>Video Prompt</label><textarea id="f_prompt" class="textarea" required>Cinematic medium close-up, soft natural lighting, gentle camera push-in, calm breathing and natural blink</textarea></div>
      <div class="form-row">
        <div class="field"><label>Recipe / Engine</label><select id="f_h3_recipe" class="select">
          <option value="pi-h3-dwd-v1">pi-H3 2-Step DWD (Draft เร็วสุด · ข้าม Video VAE)</option>
          <option value="h3-x2-stream-v1">H3 X2 Stream 1088p (1-Pass INT8 VAE + NVENC)</option>
          <option value="redcraft_redmix_8-native-v1" selected>RedCraft 8-Step Native (มาตรฐานคุณภาพสูง)</option>
          <option value="redcraft_redmix_8-7plus1-v1">RedCraft 7+1 1080p (7 step 544p + 1 step 1080p)</option>
        </select></div>
        <div class="field"><label>Aspect &amp; Duration</label><div style="display:flex;gap:6px;">
          <select id="f_h3_ar" class="select"><option value="9:16" selected>9:16</option><option value="16:9">16:9</option><option value="1:1">1:1</option></select>
          <select id="f_h3_sec" class="select"><option value="4">4s</option><option value="5" selected>5s</option><option value="8">8s</option><option value="10">10s</option></select>
        </div></div>
      </div>
      <div class="field"><label>First Frame Image (Required)</label>
        <div class="picker-box">
          <select id="f_pick_img" class="select">${outputOptionsHtml("image", STATE.studioPreselect.image)}</select>
          <input id="f_file_img" type="file" accept="image/*" class="input" />
        </div>
      </div>
      <div class="field"><label><input id="f_h3_silent" type="checkbox" /> <b>Silent Fast (ai_audio=False)</b> — ตัด Audio VAE 605MB + ข้าม decode เสียง (เร็วขึ้น ประหยัด VRAM สำหรับคลิปที่จะไปพากย์ทับ)</label></div>`;
  } else if (e === "tela") {
    box.innerHTML = `
      <div class="field"><label>Video Prompt</label><textarea id="f_prompt" class="textarea" required>Cinematic medium close-up of &lt;Subject 1&gt; smiling calmly in a Parisian cafe, morning sunlight, natural camera movement</textarea></div>
      <div class="form-row">
        <div class="field"><label>Preset</label><select id="f_preset" class="select"><option value="anyflow2_4step">AnyFlow2 4-Step (Recommended)</option><option value="anyflow2_6step">AnyFlow2 6-Step (HQ)</option><option value="pika_lcm">Pika LCM</option></select></div>
        <div class="field"><label>Duration / Megapixels</label><div style="display:flex;gap:6px;"><select id="f_sec" class="select"><option value="4">4s</option><option value="5" selected>5s</option><option value="6">6s</option></select><select id="f_mp" class="select"><option value="0.92" selected>0.92 MP (736x1312)</option><option value="0.5">0.50 MP (544p)</option></select></div></div>
      </div>
      <div class="field"><label>Reference Image (Subject 1 / Loop Anchor)</label>
        <div class="picker-box">
          <select id="f_pick_img" class="select">${outputOptionsHtml("image", STATE.studioPreselect.image)}</select>
          <input id="f_file_img" type="file" accept="image/*" class="input" />
        </div>
      </div>
      <div class="field"><label><input id="f_tela_loop" type="checkbox" /> Seamless Loop (FL2VA: First Frame = Last Frame, uses Pika LCM)</label></div>`;
  } else if (e === "lipsync") {
    box.innerHTML = `
      <div class="field"><label>Source Video (.mp4)</label>
        <div class="picker-box">
          <select id="f_pick_vid" class="select">${outputOptionsHtml("video", STATE.studioPreselect.video)}</select>
          <input id="f_file_vid" type="file" accept="video/*" class="input" />
        </div>
      </div>
      <div class="field"><label>Voice Audio (.wav / .mp3)</label>
        <div class="picker-box">
          <select id="f_pick_aud" class="select">${outputOptionsHtml("audio", STATE.studioPreselect.audio)}</select>
          <input id="f_file_aud" type="file" accept="audio/*" class="input" />
        </div>
      </div>
      <div class="form-row">
        <div class="field"><label>Engine</label><select id="f_ls_eng" class="select"><option value="latentsync" selected>LatentSync v1.6 (512px · Recommended)</option><option value="musetalk">MuseTalk v1.5 (Fast 256px)</option></select></div>
        <div class="field"><label>FPS</label><input id="f_fps" class="input mono" type="number" value="25" min="15" max="60" /></div>
      </div>`;
  } else if (e === "rife") {
    box.innerHTML = `
      <div class="field"><label>Source Video (.mp4)</label>
        <div class="picker-box">
          <select id="f_pick_vid" class="select">${outputOptionsHtml("video", STATE.studioPreselect.video)}</select>
          <input id="f_file_vid" type="file" accept="video/*" class="input" />
        </div>
      </div>
      <div class="field"><label>Target FPS</label>
        <select id="f_rfps" class="select"><option value="30">30 fps (Smooth)</option><option value="48">48 fps (2x Cinema)</option><option value="60">60 fps (Ultra Smooth)</option></select>
      </div>`;
  }
}

async function sha256HexFromB64(b64) {
  const bin = atob(b64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  if (window.crypto && crypto.subtle) {
    const buf = await crypto.subtle.digest("SHA-256", bytes);
    return Array.from(new Uint8Array(buf), b => b.toString(16).padStart(2, "0")).join("");
  }
  // Pure-JS SHA-256 fallback for plain HTTP (non-TLS Vast.ai direct IP)
  const K = [1116352408,1899447441,3049323471,3921009573,961987163,1508970993,2453635748,2870763221,3624381080,310598401,607225278,1426881987,1925078388,2162078206,2614888103,3248222580,3835390401,4022224774,264347078,604807628,770255983,1249150122,1555081692,1996064986,2554220882,2821834349,2952996808,3210313671,3336571891,3584528711,113926993,338241895,666307205,773529912,1294757372,1396182291,1695183700,1986661051,2177026350,2456956037,2730485921,2820302411,3259730800,3345764771,3516065817,3600352804,4094571909,275423344,430227734,506948616,659060556,883997877,958139571,1322822218,1537002063,1747873779,1955562222,2024104815,2227730452,2361852424,2428436474,2756734187,3204031479,3329325298];
  const H = [1779033703,3144134277,1013904242,2773480762,1359893119,2600822924,528734635,1541459225];
  const l = bytes.length, bitLen = l * 8, padLen = ((l + 9 + 63) & ~63);
  const m = new Uint8Array(padLen); m.set(bytes); m[l] = 0x80;
  const dv = new DataView(m.buffer);
  dv.setUint32(padLen - 8, Math.floor(bitLen / 4294967296), false);
  dv.setUint32(padLen - 4, bitLen >>> 0, false);
  const w = new Uint32Array(64);
  for (let i = 0; i < padLen; i += 64) {
    for (let j = 0; j < 16; j++) w[j] = dv.getUint32(i + j * 4, false);
    for (let j = 16; j < 64; j++) {
      const s0 = ((w[j-15]>>>7)|(w[j-15]<<25)) ^ ((w[j-15]>>>18)|(w[j-15]<<14)) ^ (w[j-15]>>>3);
      const s1 = ((w[j-2]>>>17)|(w[j-2]<<15)) ^ ((w[j-2]>>>19)|(w[j-2]<<13)) ^ (w[j-2]>>>10);
      w[j] = (w[j-16] + s0 + w[j-7] + s1) >>> 0;
    }
    let [a,b,c,d,e,f,g,h] = H;
    for (let j = 0; j < 64; j++) {
      const S1 = ((e>>>6)|(e<<26)) ^ ((e>>>11)|(e<<21)) ^ ((e>>>25)|(e<<7));
      const ch = (e & f) ^ (~e & g);
      const t1 = (h + S1 + ch + K[j] + w[j]) >>> 0;
      const S0 = ((a>>>2)|(a<<30)) ^ ((a>>>13)|(a<<19)) ^ ((a>>>22)|(a<<10));
      const maj = (a & b) ^ (a & c) ^ (b & c);
      const t2 = (S0 + maj) >>> 0;
      h=g; g=f; f=e; e=(d+t1)>>>0; d=c; c=b; b=a; a=(t1+t2)>>>0;
    }
    H[0]=(H[0]+a)>>>0; H[1]=(H[1]+b)>>>0; H[2]=(H[2]+c)>>>0; H[3]=(H[3]+d)>>>0;
    H[4]=(H[4]+e)>>>0; H[5]=(H[5]+f)>>>0; H[6]=(H[6]+g)>>>0; H[7]=(H[7]+h)>>>0;
  }
  return H.map(x => x.toString(16).padStart(8, "0")).join("");
}

function fileToB64(file) {
  return new Promise((resolve, reject) => {
    const fr = new FileReader();
    fr.onload = () => resolve(String(fr.result || "").split(",").pop());
    fr.onerror = reject;
    fr.readAsDataURL(file);
  });
}

async function resolveInputB64(pickId, fileId) {
  const fEl = document.getElementById(fileId);
  if (fEl && fEl.files && fEl.files[0]) return await fileToB64(fEl.files[0]);
  const pEl = document.getElementById(pickId);
  if (pEl && pEl.value) {
    const res = await apiFetch("/v1/dashboard/outputs/b64?path=" + encodeURIComponent(pEl.value));
    if (!res.ok) throw new Error("Failed to read selected output: " + pEl.value);
    const data = await res.json();
    return data.data_b64;
  }
  return "";
}

async function saveOutputB64(filename, b64) {
  const res = await apiFetch("/v1/dashboard/outputs/save", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ filename, data_b64: b64 })
  });
  if (!res.ok) throw new Error("Failed to save studio output");
  return await res.json();
}

function arrayBufferToB64(buf) {
  const bytes = new Uint8Array(buf);
  let bin = "";
  const chunk = 0x8000;
  for (let i = 0; i < bytes.length; i += chunk) {
    bin += String.fromCharCode.apply(null, bytes.subarray(i, i + chunk));
  }
  return btoa(bin);
}

function setStudioStatus(pillText, pillCls, html) {
  const p = document.getElementById("studioStatusPill");
  p.textContent = pillText;
  p.className = "pill " + pillCls;
  document.getElementById("studioResultBox").innerHTML = html;
}

async function pollUntil(url, checkDone, timeoutMs = 420000) {
  const end = Date.now() + timeoutMs;
  while (Date.now() < end) {
    await new Promise(r => setTimeout(r, 2500));
    const res = await apiFetch(url);
    const data = await res.json();
    const st = String(data.status || "").toLowerCase();
    setStudioStatus(st.toUpperCase() || "RUNNING", "pill-warn", `<div class="muted mono">${esc(data.detail || data.stage || "Running on GPU...")}</div><div class="bar indeterminate"></div>`);
    if (checkDone(st, data)) return data;
    if (["error","failed"].includes(st)) throw new Error(data.error || data.detail || "Job failed");
  }
  throw new Error("Timed out waiting for job");
}

function renderStudioSavedResult(saved, kind) {
  const prevUrl = mediaUrl("/v1/dashboard/outputs/preview", saved.rel);
  const safeRel = esc(saved.rel).replace(/'/g, "\\'");
  let preview = "";
  if (kind === "audio") preview = `<audio controls autoplay style="width:100%;" src="${esc(prevUrl)}"></audio>`;
  else if (kind === "image") preview = `<img src="${esc(prevUrl)}" style="width:100%;max-height:360px;object-fit:contain;border-radius:10px;background:#050a14;" />`;
  else if (kind === "video") preview = `<video controls autoplay playsinline style="width:100%;max-height:380px;border-radius:10px;background:#050a14;" src="${esc(prevUrl)}"></video>`;

  setStudioStatus("DONE", "pill-ok", `
    ${preview}
    <div class="mono muted" style="font-size:12px;">Saved: ${esc(saved.rel)} (${saved.size_mb} MB)</div>
    <div style="display:flex;gap:8px;flex-wrap:wrap;">
      <button class="btn btn-sm btn-cyan" onclick="openLightboxByRel('${safeRel}')">Open Lightbox</button>
      ${kind === "image" ? `<button class="btn btn-sm" onclick="sendToStudio('${safeRel}','image')">Send to Tela Video</button>` : ""}
      ${kind === "audio" ? `<button class="btn btn-sm" onclick="sendToStudio('${safeRel}','audio')">Send to Lip-Sync</button>` : ""}
      ${kind === "video" ? `<button class="btn btn-sm" onclick="sendToStudio('${safeRel}','video')">Send to RIFE / Lip-Sync</button>` : ""}
    </div>
  `);
}

async function runStudioJob(ev) {
  ev.preventDefault();
  if (STATE.studioBusy) return;
  STATE.studioBusy = true;
  document.getElementById("studioRunBtn").disabled = true;
  const e = STATE.studioEngine;
  const ts = Math.floor(Date.now() / 1000);
  setStudioStatus("SUBMITTING", "pill-warn", `<div class="muted">Sending job to GPU worker...</div><div class="bar indeterminate"></div>`);

  try {
    if (e === "tts") {
      const payload = {
        text: document.getElementById("f_text").value,
        engine: document.getElementById("f_tts_eng").value,
        voicestudio_voice: document.getElementById("f_voice").value,
        language: document.getElementById("f_lang").value,
        speed: parseFloat(document.getElementById("f_speed").value || "1.0")
      };
      const res = await apiFetch("/v1/tts", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
      if (!res.ok) throw new Error(await res.text());
      const buf = await res.arrayBuffer();
      const saved = await saveOutputB64(`studio_tts_${ts}.wav`, arrayBufferToB64(buf));
      await fetchStatus(false);
      renderStudioSavedResult(saved, "audio");
    } else if (e === "bgm") {
      const payload = {
        prompt: document.getElementById("f_prompt").value,
        duration_sec: parseFloat(document.getElementById("f_dur").value || "15"),
        bpm: parseInt(document.getElementById("f_bpm").value || "88", 10),
        instrumental: document.getElementById("f_inst").checked
      };
      const sub = await (await apiFetch("/v1/jobs/bgm", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) })).json();
      const done = await pollUntil(`/v1/jobs/${sub.job_id}`, st => st === "done");
      const b64 = (done.result && (done.result.audio_wav_b64 || done.result.wav_b64)) || "";
      if (!b64) throw new Error("No audio returned");
      const saved = await saveOutputB64(`studio_bgm_${ts}.wav`, b64);
      await fetchStatus(false);
      renderStudioSavedResult(saved, "audio");
    } else if (e === "sfx") {
      const payload = {
        prompt: document.getElementById("f_prompt").value,
        duration_sec: parseFloat(document.getElementById("f_dur").value || "5"),
        engine: document.getElementById("f_sfx_eng").value
      };
      const sub = await (await apiFetch("/v1/jobs/sfx", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) })).json();
      const done = await pollUntil(`/v1/jobs/${sub.job_id}`, st => st === "done");
      const b64 = (done.result && (done.result.audio_wav_b64 || done.result.wav_b64)) || "";
      if (!b64) throw new Error("No SFX audio returned");
      const saved = await saveOutputB64(`studio_sfx_${ts}.wav`, b64);
      await fetchStatus(false);
      renderStudioSavedResult(saved, "audio");
    } else if (e === "image") {
      const refB64 = await resolveInputB64("f_pick_img", "f_file_img");
      const mode = document.getElementById("f_img_mode").value;
      const eng = document.getElementById("f_img_eng").value;
      const payload = {
        mode: refB64 ? "edit" : mode,
        engine: eng,
        prompt: document.getElementById("f_prompt").value,
        aspect_ratio: document.getElementById("f_ar").value,
        resolution: document.getElementById("f_res").value,
        steps: parseInt(document.getElementById("f_img_steps").value || "8", 10),
        images_b64: refB64 ? [refB64] : []
      };
      const sub = await (await apiFetch("/v1/jobs/image", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) })).json();
      const done = await pollUntil(`/v1/jobs/image/${sub.job_id}`, st => st === "done");
      const resObj = done.result || {};
      const b64 = resObj.image_png_b64 || resObj.image_b64 || (resObj.images_b64 && resObj.images_b64[0]) || "";
      if (!b64) throw new Error("No image returned");
      const saved = await saveOutputB64(`studio_${eng}_${ts}.png`, b64);
      await fetchStatus(false);
      renderStudioSavedResult(saved, "image");
    } else if (e === "img_upscale") {
      const imgB64 = await resolveInputB64("f_pick_img", "f_file_img");
      if (!imgB64) throw new Error("Please select or upload a Source Image");
      const eng = document.getElementById("f_up_eng").value;
      const payload = {
        image_b64: imgB64,
        engine: eng,
        upscale: parseInt(document.getElementById("f_up_scale").value || "2", 10),
        color_alignment: document.getElementById("f_up_color").value
      };
      const resObj = await (await apiFetch("/v1/jobs/image/upscale", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) })).json();
      const b64 = resObj.image_png_b64 || "";
      if (!b64) throw new Error("No upscaled image returned");
      const saved = await saveOutputB64(`studio_${eng}_${payload.upscale}x_${ts}.png`, b64);
      await fetchStatus(false);
      renderStudioSavedResult(saved, "image");
    } else if (e === "h3") {
      const imgB64 = await resolveInputB64("f_pick_img", "f_file_img");
      if (!imgB64) throw new Error("MiniMax H3 Video requires a First Frame Image");
      const jid = Array.from(crypto.getRandomValues(new Uint8Array(16)), b => b.toString(16).padStart(2, "0")).join("");
      const digest = await sha256HexFromB64(imgB64);
      const fname = `assets/${digest}.png`;
      const silentFast = !!(document.getElementById("f_h3_silent") && document.getElementById("f_h3_silent").checked);
      const recipe = document.getElementById("f_h3_recipe").value;
      const payload = {
        id: jid,
        session: "dashboard_studio",
        shot: `studio_${ts}`,
        take: 1,
        version: 1,
        recipe,
        seed: Math.floor(Math.random() * 2147483647),
        raw: {
          prompt: document.getElementById("f_prompt").value,
          aspect_ratio: document.getElementById("f_h3_ar").value,
          seconds: parseInt(document.getElementById("f_h3_sec").value || "5", 10),
          first_frame: fname,
          references: [],
          ai_audio: !silentFast
        },
        files: { [fname]: imgB64 }
      };
      await apiFetch("/v1/h3/jobs", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
      await pollUntil(`/v1/h3/jobs/${jid}`, st => st === "done", 1800000);
      const vidRes = await apiFetch(`/v1/h3/jobs/${jid}/movie`);
      const saved = await saveOutputB64(`studio_h3_${ts}.mp4`, arrayBufferToB64(await vidRes.arrayBuffer()));
      await fetchStatus(false);
      renderStudioSavedResult(saved, "video");
    } else if (e === "tela") {
      const refB64 = await resolveInputB64("f_pick_img", "f_file_img");
      const isLoop = !!(document.getElementById("f_tela_loop") && document.getElementById("f_tela_loop").checked);
      if (isLoop && !refB64) throw new Error("Seamless Loop (FL2VA) requires a Reference Image");
      const payload = {
        mode: isLoop ? "fl2va" : (refB64 ? "ref2va" : "t2va"),
        prompt: document.getElementById("f_prompt").value,
        preset: isLoop ? "pika_lcm" : document.getElementById("f_preset").value,
        seconds: parseInt(document.getElementById("f_sec").value || "5", 10),
        megapixels: parseFloat(document.getElementById("f_mp").value || "0.92"),
        aspect_ratio: "9:16",
        ref_images_b64: (!isLoop && refB64) ? [refB64] : [],
        first_frame_b64: isLoop ? refB64 : null,
        last_frame_b64: isLoop ? refB64 : null
      };
      const sub = await (await apiFetch("/v1/tela/jobs", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) })).json();
      const jid = sub.job_id || sub.id;
      await pollUntil(`/v1/tela/jobs/${jid}`, st => st === "done" || st === "completed", 600000);
      const vidRes = await apiFetch(`/v1/tela/jobs/${jid}/video`);
      const saved = await saveOutputB64(`studio_tela_${ts}.mp4`, arrayBufferToB64(await vidRes.arrayBuffer()));
      await fetchStatus(false);
      renderStudioSavedResult(saved, "video");
    } else if (e === "lipsync") {
      const vidB64 = await resolveInputB64("f_pick_vid", "f_file_vid");
      const audB64 = await resolveInputB64("f_pick_aud", "f_file_aud");
      if (!vidB64 || !audB64) throw new Error("Please select or upload both Video and Audio");
      const payload = { video_b64: vidB64, audio_b64: audB64, engine: document.getElementById("f_ls_eng").value, fps: parseInt(document.getElementById("f_fps").value || "24", 10) };
      const sub = await (await apiFetch("/v1/lipsync", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) })).json();
      const jid = sub.id || sub.job_id;
      await pollUntil(`/v1/lipsync/${jid}`, st => st === "done" || st === "completed", 480000);
      const vidRes = await apiFetch(`/v1/lipsync/${jid}/video`);
      const saved = await saveOutputB64(`studio_lipsync_${ts}.mp4`, arrayBufferToB64(await vidRes.arrayBuffer()));
      await fetchStatus(false);
      renderStudioSavedResult(saved, "video");
    } else if (e === "rife") {
      const vidB64 = await resolveInputB64("f_pick_vid", "f_file_vid");
      if (!vidB64) throw new Error("Please select or upload a Video");
      const payload = { video_b64: vidB64, target_fps: parseFloat(document.getElementById("f_rfps").value || "30") };
      const sub = await (await apiFetch("/v1/jobs/rife", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) })).json();
      const jid = sub.job_id || sub.id;
      await pollUntil(`/v1/jobs/rife/${jid}`, st => st === "done" || st === "completed", 300000);
      const vidRes = await apiFetch(`/v1/jobs/rife/${jid}/video`);
      const saved = await saveOutputB64(`studio_rife_${payload.target_fps}fps_${ts}.mp4`, arrayBufferToB64(await vidRes.arrayBuffer()));
      await fetchStatus(false);
      renderStudioSavedResult(saved, "video");
    }
    toast("Studio job completed!");
  } catch (err) {
    setStudioStatus("ERROR", "pill-err", `<div style="color:var(--red);font-size:13px;">${esc(err.message || err)}</div>`);
    toast(String(err.message || err), "err");
  } finally {
    STATE.studioBusy = false;
    document.getElementById("studioRunBtn").disabled = false;
  }
}

/* ================= ENGINES & COMMANDS ================= */
function setCmdMode(m) {
  STATE.cmdMode = m;
  document.getElementById("cmdModeCli").classList.toggle("active", m === "cli");
  document.getElementById("cmdModeCurl").classList.toggle("active", m === "curl");
  renderEngines();
}

function renderEngines() {
  const st = STATE.status || {};
  const wl = st.worker_live || {};
  const base = window.location.origin;
  const tok = STATE.token || "YOUR_TOKEN";

  const statusBadge = (supported, loaded, onDemand = false) => {
    if (loaded) return ["LOADED", "pill-ok"];
    if (supported) return ["READY", "pill-info"];
    if (onDemand) return ["ON-DEMAND", "pill-muted"];
    return ["UNAVAILABLE", "pill-err"];
  };

  const groups = [
    {
      title: "Video Generation",
      items: [
        {
          name: "Tela INT4 (MiniMax H3 · AnyFlow2 4-Step)",
          sub: "Primary fast video engine · 736x1312 (0.92 MP) · FP16 Video VAE · ~2.0-2.6m / 5s",
          badge: statusBadge(wl.tela_supported, wl.tela_loaded),
          vram: "~14-18 GB",
          tags: ["anyflow2_4step", "anyflow2_6step", "pika_lcm", "--encode-cache on"],
          cli: `python run_pipeline.py --url "${base}" --token "${tok}" --save-tunnel --clips C14 --gen-video --engine auto`,
          curl: `curl -X POST "${base}/v1/tela/jobs" -H "X-BDUB-Token: ${tok}" -H "Content-Type: application/json" -d '{"prompt":"Cinematic Parisian cafe shot","preset":"anyflow2_4step","seconds":5,"megapixels":0.92}'`
        },
        {
          name: "ComfyUI MiniMax H3 (Loop / 7+1 1088p / RelayVSR 2x)",
          sub: "Seamless Loop, 7+1 Latent 2x 1088p, Longtake Draft/Finish & 2.6K Upscale",
          badge: statusBadge(wl.h3_supported, wl.h3_phase === "running"),
          vram: "~16-22 GB",
          tags: ["7plus1-v1", "draft544-v1", "finish1088-v1", "--loop", "RelayVSR 2x"],
          cli: `python run_pipeline.py --url "${base}" --token "${tok}" --clips C14 --gen-video --recipe redcraft_redmix_8-7plus1-v1 --upscale`,
          curl: `curl -X GET "${base}/v1/h3/status" -H "X-BDUB-Token: ${tok}"`
        }
      ]
    },
    {
      title: "Image Generation",
      items: [
        {
          name: "Qwen-Image & Qwen-Image-Edit (FP8 1K / 2K)",
          sub: "Multi-reference character wardrobe, scene lock & 1K/2K editorial stills",
          badge: statusBadge(wl.qwen_edit_supported || wl.image_gen_supported, wl.qwen_edit_loaded),
          vram: "~15 GB (auto-evict)",
          tags: ["generate", "edit (1-10 refs)", "1K (864x1536)", "2K"],
          cli: `python run_pipeline.py --url "${base}" --token "${tok}" --clips C14 --gen-images`,
          curl: `curl -X POST "${base}/v1/jobs/image" -H "X-BDUB-Token: ${tok}" -H "Content-Type: application/json" -d '{"mode":"generate","prompt":"Editorial portrait in Paris","aspect_ratio":"9:16","resolution":"1K"}'`
        }
      ]
    },
    {
      title: "Voice & Audio Suite",
      items: [
        {
          name: "VoiceStudio & VoxCPM2 Thai TTS / ASR / Stems / VC",
          sub: "Thai & EN voice synthesis, Whisper ASR, BS-RoFormer stems & Seed-VC",
          badge: statusBadge(wl.voicestudio_supported || wl.tts_supported || wl.asr_supported, wl.voicestudio_running),
          vram: "~2-6 GB",
          tags: ["/v1/tts", "/v1/asr", "/v1/stems", "/v1/vc", "48kHz"],
          cli: `python make_news_loop.py --style breaking_desk --ref anchor.png --tts-text "ข่าวด่วนวันนี้..." --lipsync musetalk`,
          curl: `curl -X POST "${base}/v1/tts" -H "X-BDUB-Token: ${tok}" -H "Content-Type: application/json" -d '{"text":"สวัสดีครับ","engine":"voicestudio","language":"th"}' --output tts.wav`
        },
        {
          name: "ACE-Step 1.5 (BGM) & TangoFlux / MMAudio (SFX)",
          sub: "Cinematic background music, foley & ambient sound effects",
          badge: statusBadge(wl.bgm_gen_supported || wl.sfx_supported, false),
          vram: "~6-10 GB",
          tags: ["/v1/jobs/bgm", "/v1/jobs/sfx", "/v1/foley", "/v1/enhance"],
          cli: `python run_pipeline.py --url "${base}" --token "${tok}" --clips C14 --gen-bgm`,
          curl: `curl -X POST "${base}/v1/jobs/bgm" -H "X-BDUB-Token: ${tok}" -H "Content-Type: application/json" -d '{"prompt":"cinematic warm Parisian piano","duration_sec":15,"instrumental":true}'`
        }
      ]
    },
    {
      title: "Lip-Sync & Post-Processing",
      items: [
        {
          name: "LatentSync v1.6 (512px) & MuseTalk v1.5",
          sub: "High-res 512px diffusion lip-sync (default) + MuseTalk fast fallback + CodeFormer",
          badge: statusBadge(wl.lipsync_supported, wl.lipsync_phase === "running"),
          vram: "~8-12 GB",
          tags: ["latentsync (512px)", "musetalk", "CodeFormer"],
          cli: `python run_pipeline.py --url "${base}" --token "${tok}" --clips C14 --lipsync latentsync`,
          curl: `curl -X GET "${base}/v1/lipsync/status" -H "X-BDUB-Token: ${tok}"`
        },
        {
          name: "RIFE v4.26 Frame Interpolation (24 → 30 / 48 / 60 fps)",
          sub: "GPU optical-flow FPS boost with scene-cut guard & audio stream copy",
          badge: statusBadge(wl.rife_supported, false),
          vram: "~2 GB",
          tags: ["30fps", "48fps", "60fps", "128px-pad"],
          cli: `python -c "import colab_client; colab_client.UnifiedColabClient().interpolate_rife('in.mp4','out_30.mp4',target_fps=30)"`,
          curl: `curl -X POST "${base}/v1/jobs/rife" -H "X-BDUB-Token: ${tok}" -H "Content-Type: application/json" -d '{"video_b64":"<BASE64_MP4>","target_fps":30}'`
        }
      ]
    }
  ];

  document.getElementById("enginesGroups").innerHTML = groups.map(g => `
    <div class="stack" style="gap:10px;">
      <h2 style="margin:0;font-size:15px;color:var(--cyan);letter-spacing:0.01em;">${esc(g.title)}</h2>
      <div class="grid-2">
        ${g.items.map(it => {
          const cmd = STATE.cmdMode === "cli" ? it.cli : it.curl;
          return `
            <div class="cap-card">
              <div class="cap-head">
                <div>
                  <div class="cap-title">${esc(it.name)}</div>
                  <div class="cap-sub">${esc(it.sub)}</div>
                </div>
                <span class="pill ${it.badge[1]}">${esc(it.badge[0])}</span>
              </div>
              <div class="tag-row">
                <span class="pill pill-muted">VRAM ${esc(it.vram)}</span>
                ${it.tags.map(tg => `<span class="pill pill-muted">${esc(tg)}</span>`).join("")}
              </div>
              <div style="position:relative;">
                <pre class="code-box">${esc(cmd)}</pre>
                <button class="btn btn-sm" style="position:absolute;top:6px;right:6px;" onclick='copyText(${JSON.stringify(cmd)})'>Copy</button>
              </div>
            </div>`;
        }).join("")}
      </div>
    </div>
  `).join("");
}

/* ================= MODEL PACKS & SETUP ================= */
function renderPacks() {
  const st = STATE.status || {};
  const hfPill = document.getElementById("hfStatusPill");
  if (st.hf_token_set) {
    hfPill.className = "pill pill-ok";
    hfPill.textContent = st.hf_user ? `SET (${st.hf_user})` : `SET (${st.hf_token_masked})`;
  } else {
    hfPill.className = "pill pill-muted";
    hfPill.textContent = "NOT SET";
  }

  const conns = [
    ["Dashboard URL", window.location.origin + "/dashboard"],
    ["Tunnel URL", st.tunnel_url || window.location.origin],
    ["Direct URL", st.vast_direct_url || "-"],
    ["ComfyUI URL", st.comfy_url || "-"],
    ["API Token", STATE.token ? STATE.token.slice(0, 6) + "..." + STATE.token.slice(-4) : "-"]
  ];
  document.getElementById("connList").innerHTML = conns.map(([k, v]) => `
    <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:7px 10px;border-radius:8px;background:var(--bg-input);border:1px solid var(--border);">
      <span class="muted">${esc(k)}</span>
      <div style="display:flex;align-items:center;gap:6px;min-width:0;">
        <span class="mono" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:240px;">${esc(v)}</span>
        ${v !== "-" ? `<button class="btn btn-sm btn-ghost" onclick='copyText(${JSON.stringify(k === "API Token" ? STATE.token : v)})'>Copy</button>` : ""}
      </div>
    </div>
  `).join("");

  const packs = st.packs || [];
  document.getElementById("packsGrid").innerHTML = packs.map(p => {
    const cls = p.status === "ready" ? "pill-ok" : (p.status === "downloading" || p.status === "queued" ? "pill-warn" : (p.status === "error" ? "pill-err" : "pill-muted"));
    const busy = p.status === "downloading" || p.status === "queued";
    return `
      <div class="cap-card">
        <div class="cap-head">
          <div>
            <div class="cap-title">${esc(p.title)}</div>
            <div class="cap-sub">${esc(p.desc)}</div>
          </div>
          <span class="pill ${cls}">${esc(String(p.status || "idle").toUpperCase())}</span>
        </div>
        <div class="muted mono" style="font-size:12px;">~${p.size_gb} GB · ${esc(p.detail || "Ready to install")}</div>
        <div style="display:flex;gap:8px;margin-top:auto;">
          ${busy
            ? `<button class="btn btn-sm btn-danger" onclick="cancelPack('${esc(p.id)}')">Cancel</button>`
            : `<button class="btn btn-sm ${p.status === "ready" ? "" : "btn-primary"}" onclick="downloadPack('${esc(p.id)}')">${p.status === "ready" ? "Verify / Re-sync" : "Download Pack"}</button>`}
        </div>
      </div>`;
  }).join("");
}

async function saveHfToken() {
  const token = document.getElementById("hfInput").value.trim();
  if (!token) return;
  try {
    const res = await apiFetch("/v1/dashboard/hf-token", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ token }) });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed");
    document.getElementById("hfInput").value = "";
    toast(data.message || "HF Token saved");
    fetchStatus(false);
  } catch (err) {
    toast(String(err.message || err), "err");
  }
}

async function downloadPack(id) {
  try {
    const res = await apiFetch(`/v1/dashboard/packs/${encodeURIComponent(id)}/download`, { method: "POST" });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed");
    toast("Queued pack: " + id);
    fetchStatus(false);
  } catch (err) {
    toast(String(err.message || err), "err");
  }
}

async function cancelPack(id) {
  try {
    await apiFetch(`/v1/dashboard/packs/${encodeURIComponent(id)}/download`, { method: "DELETE" });
    toast("Cancelled pack: " + id);
    fetchStatus(false);
  } catch (err) {
    toast(String(err.message || err), "err");
  }
}

/* ================= INIT & EVENTS ================= */
document.addEventListener("keydown", e => {
  if (document.getElementById("lightbox").classList.contains("hidden")) return;
  if (e.key === "Escape") closeLightbox();
  if (e.key === "ArrowLeft") stepLightbox(-1);
  if (e.key === "ArrowRight") stepLightbox(1);
});

document.addEventListener("visibilitychange", () => {
  updatePollUi();
  if (!document.hidden && STATE.polling) fetchStatus(false);
});

initToken();
applyTheme();
applyI18n();
fetchStatus(false);
STATE.pollTimer = setInterval(() => {
  if (STATE.polling && !document.hidden) fetchStatus(false);
}, 4000);
</script>
</body>
</html>
"""
