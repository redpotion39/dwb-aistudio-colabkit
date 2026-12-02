"""HTTP Tunnel + API_TOKEN connection manager and job reconciler for h3Colab (stdlib only)."""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import urllib.error
import urllib.request
from typing import Any
from uuid import uuid4

import dwb
from live_recipe import checksum, media_paths

_HEALTH_LOCK = threading.Lock()
_HEALTH_CACHE: dict[str, Any] = {"key": None, "ts": 0.0, "res": None, "err": ""}


def _config_path() -> Path:
    override = os.environ.get("DWBKIT_TUNNEL_CONFIG", "").strip()
    if override:
        return Path(override)
    home = Path(os.environ.get("DWBKIT_SETTINGS_DIR") or (Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".config") / "DWBColabKit"))
    return home / "tunnel.json"


def _default_config() -> dict[str, Any]:
    url = (os.environ.get("H3_SERVER_URL") or os.environ.get("BDUB_SERVER_URL") or "").strip().rstrip("/")
    tok = (os.environ.get("H3_API_TOKEN") or os.environ.get("BDUB_API_TOKEN") or "").strip()
    return {"mode": "tunnel" if url else "drive", "server_url": url, "api_token": tok}


def load_tunnel_config() -> dict[str, Any]:
    path = _config_path()
    base = _default_config()
    if path.is_file():
        try:
            saved = dwb.read_json(path)
            if isinstance(saved, dict):
                if saved.get("mode") in ("drive", "tunnel"):
                    base["mode"] = saved["mode"]
                if "server_url" in saved:
                    base["server_url"] = str(saved["server_url"] or "").strip().rstrip("/")
                if "api_token" in saved:
                    base["api_token"] = str(saved["api_token"] or "").strip()
        except (OSError, ValueError):
            pass
    return base


def invalidate_health_cache() -> None:
    with _HEALTH_LOCK:
        _HEALTH_CACHE.update(key=None, ts=0.0, res=None, err="")


def _resolve_bstudio_root(workspace_root: Path | None = None) -> Path:
    """Resolve bstudio sibling directory from BSTUDIO_ROOT env, parent workspace, or fallback."""
    override = os.environ.get("BSTUDIO_ROOT", "").strip()
    if override:
        return Path(override)
    parent = Path(workspace_root) if workspace_root is not None else Path(__file__).resolve().parent.parent
    for name in ("bstudio", "bstuido"):
        cand = parent / name
        if cand.is_dir():
            return cand
    return Path(r"D:\Vproject\bstudio")


def save_tunnel_config(patch: dict[str, Any]) -> dict[str, Any]:
    cfg = load_tunnel_config()
    if "mode" in patch:
        mode = str(patch["mode"]).strip().lower()
        if mode not in ("drive", "tunnel"):
            raise ValueError("โหมดต้องเป็น drive หรือ tunnel")
        cfg["mode"] = mode
    if "server_url" in patch and patch["server_url"] is not None:
        url = str(patch["server_url"]).strip().rstrip("/")
        if url and not (url.startswith("http://") or url.startswith("https://")):
            raise ValueError("URL ต้องขึ้นต้นด้วย https:// หรือ http://")
        cfg["server_url"] = url
    if "api_token" in patch and patch["api_token"] is not None:
        cfg["api_token"] = str(patch["api_token"]).strip()
    if cfg["mode"] == "tunnel" and not cfg["server_url"]:
        raise ValueError("กรุณาใส่ Tunnel URL จาก Colab ก่อนเปิดใช้โหมด Tunnel")
    path = _config_path()
    dwb.save_json(path, cfg)
    invalidate_health_cache()
    if not os.environ.get("DWBKIT_TUNNEL_CONFIG") and not os.environ.get("BSTUDIO_COLAB_HUB_CONFIG") and cfg["mode"] == "tunnel" and cfg["server_url"]:
        bs_hub = _resolve_bstudio_root() / ".cache" / "colab_hub.json"
        if bs_hub.parent.is_dir():
            dwb.save_json(bs_hub, {"server_url": cfg["server_url"], "api_token": cfg["api_token"]})
    return cfg


class TunnelClient:
    """Stdlib HTTP client talking to unified bdub+h3 Colab worker protected by X-BDUB-Token."""

    def __init__(self, server_url: str, api_token: str = "", timeout: float = 20.0) -> None:
        self.server_url = str(server_url or "").strip().rstrip("/")
        self.api_token = str(api_token or "").strip()
        self.timeout = float(timeout)

    def _headers(self, json_body: bool = True) -> dict[str, str]:
        h: dict[str, str] = {
            "X-Pinggy-No-Screen": "1",
            "ngrok-skip-browser-warning": "1",
            "bypass-tunnel-reminder": "true",
        }
        if json_body:
            h["Content-Type"] = "application/json"
        if self.api_token:
            h["X-BDUB-Token"] = self.api_token
        return h

    def _request_json(self, method: str, path: str, payload: dict[str, Any] | None = None, timeout: float | None = None) -> dict[str, Any]:
        if not self.server_url:
            raise ValueError("ยังไม่ได้ตั้งค่า Tunnel URL")
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
        req = urllib.request.Request(f"{self.server_url}{path}", data=raw, headers=self._headers(payload is not None), method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout or self.timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="ignore")
            detail = body
            try:
                detail = str(json.loads(body).get("detail") or body)
            except ValueError:
                pass
            raise RuntimeError(f"HTTP {exc.code}: {detail[:220]}") from exc

    def health(self) -> dict[str, Any]:
        return self._request_json("GET", "/health", timeout=4.0)

    def submit_job(self, root: Path, job: dict[str, Any]) -> dict[str, Any]:
        files: dict[str, str] = {}
        if job.get("source"):
            src_mp4 = root / "renders" / f"{job['source']}.mp4"
            if not src_mp4.is_file() or checksum(src_mp4) != job["source_sha256"]:
                raise ValueError("ไม่พบ MP4 ต้นฉบับหรือแฮชไม่ตรง")
            files["source.mp4"] = base64.b64encode(src_mp4.read_bytes()).decode("ascii")
        else:
            for rel in media_paths(job["raw"]):
                asset = root / rel
                if not asset.is_file() or checksum(asset) != Path(rel).stem:
                    raise ValueError(f"ไม่พบไฟล์ภาพ {rel} หรือแฮชไม่ตรง")
                files[rel] = base64.b64encode(asset.read_bytes()).decode("ascii")
        payload = {
            "id": job["id"], "session": job.get("session", ""), "shot": job.get("shot", ""),
            "take": job.get("take", 1), "version": job.get("version", 1), "recipe": job["recipe"],
            "seed": job.get("seed"), "raw": job.get("raw"), "source": job.get("source"),
            "source_sha256": job.get("source_sha256"), "files": files,
        }
        return self._request_json("POST", "/v1/h3/jobs", payload=payload, timeout=90.0)

    def job_status(self, job_id: str) -> dict[str, Any]:
        return self._request_json("GET", f"/v1/h3/jobs/{job_id}", timeout=15.0)

    def download_movie(self, job_id: str, dest: Path, expected_sha256: str, expected_bytes: int) -> None:
        dest.parent.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(f"{self.server_url}/v1/h3/jobs/{job_id}/movie", headers=self._headers(False), method="GET")
        with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as tf:
            part = Path(tf.name)
        try:
            with urllib.request.urlopen(req, timeout=180.0) as resp, part.open("wb") as out:
                while True:
                    chunk = resp.read(256 * 1024)
                    if not chunk:
                        break
                    out.write(chunk)
            if part.stat().st_size != expected_bytes or checksum(part) != expected_sha256:
                raise ValueError("ไฟล์วิดีโอที่ดาวน์โหลดจาก Colab ไม่ครบหรือ SHA-256 ไม่ตรง")
            part.replace(dest)
        finally:
            part.unlink(missing_ok=True)


def tunnel_pulse(cfg: dict[str, Any], session_id: str = "", *, fresh: bool = False) -> tuple[dict[str, Any] | None, str]:
    """Query cached /health and map it to h3Colab's worker pulse shape."""
    url, tok = cfg.get("server_url", ""), cfg.get("api_token", "")
    if not url:
        return None, "ยังไม่ได้ตั้งค่า Tunnel URL"
    cache_key = f"{url}|{tok}"
    now = time.monotonic()
    with _HEALTH_LOCK:
        if not fresh and _HEALTH_CACHE["key"] == cache_key and (now - _HEALTH_CACHE["ts"]) < 3.0:
            res, err = _HEALTH_CACHE["res"], _HEALTH_CACHE["err"]
        else:
            res, err = None, ""
            try:
                res = TunnelClient(url, tok).health()
            except Exception as exc:
                err = str(exc)
            _HEALTH_CACHE.update(key=cache_key, ts=now, res=res, err=err)
    if err or not res:
        return None, err or "ติดต่อ Colab Tunnel ไม่ได้"
    h3_ok = bool(res.get("h3_supported"))
    h3_gpu = res.get("h3_gpu") or ("t4" if "t4" in str(res.get("gpu", "")).lower() else "l4")
    detail = res.get("h3_detail") or f"Tunnel ({res.get('gpu', 'Colab')})"
    phase = "stopped" if not h3_ok else ("rendering" if res.get("h3_phase") == "rendering" else "ready")
    if not h3_ok:
        detail = f"Colab นี้ไม่มี H3 Worker ({res.get('gpu', 'CPU')}) · ใช้ Notebook รวม (H3+bdub)"
    return {
        "worker": "tunnel", "session": session_id, "phase": phase, "gpu": h3_gpu,
        "upscale": bool(res.get("h3_upscale")), "h3_supported": h3_ok,
        "job": res.get("h3_job"), "detail": detail, "time": time.time(),
    }, ("" if h3_ok else detail)


def reconcile_tunnel_root(root: Path, live_mod: Any, mutations_lock: Any) -> None:
    """Poll/sync tunnel-backed H3 jobs without holding locks across slow network calls."""
    cfg = load_tunnel_config()
    if not cfg.get("server_url"):
        return
    client = TunnelClient(cfg["server_url"], cfg.get("api_token", ""))
    snapshots: list[dict[str, Any]] = []
    with mutations_lock, dwb.locked(root):
        state = live_mod.load(root)
        changed = False
        session = state.get("session")
        in_flight = [j for j in state["jobs"] if j.get("worker") == "tunnel" and j["status"] in ("sending", "running")]
        if session and not in_flight:
            waiting = next((j for j in state["jobs"] if j.get("worker") == "tunnel" and j["session"] == session["id"] and j["status"] == "queued"), None)
            if waiting:
                waiting.update(status="sending", dispatch_at=time.time())
                in_flight.append(waiting)
                changed = True
        if changed:
            live_mod.save(root, state)
        snapshots = [dict(j) for j in in_flight]

    for snap in snapshots:
        jid = snap["id"]
        if not snap.get("published_at"):
            try:
                res = client.submit_job(root, snap)
                with mutations_lock, dwb.locked(root):
                    st = live_mod.load(root)
                    j = next((x for x in st["jobs"] if x["id"] == jid and x["status"] == "sending"), None)
                    if j:
                        j["published_at"] = time.time()
                        j.pop("error", None)
                        if res.get("status") == "running":
                            j["status"] = "running"
                        live_mod.save(root, st)
            except ValueError as exc:
                with mutations_lock, dwb.locked(root):
                    st = live_mod.load(root)
                    j = next((x for x in st["jobs"] if x["id"] == jid), None)
                    if j:
                        j.update(status="failed", error=str(exc)[:300], ended_at=time.time())
                        live_mod.save(root, st)
            except Exception as exc:
                with mutations_lock, dwb.locked(root):
                    st = live_mod.load(root)
                    j = next((x for x in st["jobs"] if x["id"] == jid), None)
                    if j and j.get("error") != str(exc)[:200]:
                        j["error"] = str(exc)[:200]
                        live_mod.save(root, st)
            continue

        try:
            remote = client.job_status(jid)
        except Exception as exc:
            with mutations_lock, dwb.locked(root):
                st = live_mod.load(root)
                j = next((x for x in st["jobs"] if x["id"] == jid), None)
                if j and "HTTP 404" in str(exc):
                    j.update(status="failed", error="ไม่พบงานใน Colab Tunnel (อาจรีสตาร์ทเซสชัน)", ended_at=time.time())
                    live_mod.save(root, st)
            continue

        rstatus = remote.get("status")
        if rstatus == "done":
            dest = root / "renders" / f"{jid}.mp4"
            if not dest.is_file() or checksum(dest) != remote.get("sha256"):
                client.download_movie(jid, dest, str(remote["sha256"]), int(remote["bytes"]))
            with mutations_lock, dwb.locked(root):
                st = live_mod.load(root)
                j = next((x for x in st["jobs"] if x["id"] == jid), None)
                if j and j["status"] != "done":
                    if not {"audio", "video"}.issubset(remote.get("streams") or []):
                        j.update(status="failed", error="ผลลัพธ์ไม่มีทั้งภาพและเสียง", ended_at=time.time())
                    else:
                        j.pop("error", None)
                        j.update(status="done", sha256=remote["sha256"], ended_at=time.time())
                        for k in ("started_at", "render_finished_at", "render_seconds", "prepare_seconds", "process_seconds"):
                            if isinstance(remote.get(k), (int, float)):
                                j[k] = remote[k]
                        cur_sess = st.get("session")
                        if j.get("then_upscale") and cur_sess and j["session"] == cur_sess["id"]:
                            child = live_mod.upscale_job(j, uuid4().hex, cur_sess, "tunnel")
                            st["jobs"].insert(st["jobs"].index(j) + 1, child)
                    live_mod.save(root, st)
        elif rstatus == "failed":
            with mutations_lock, dwb.locked(root):
                st = live_mod.load(root)
                j = next((x for x in st["jobs"] if x["id"] == jid), None)
                if j and j["status"] != "failed":
                    j.update(status="failed", error=str(remote.get("error", "Render failed"))[:300], ended_at=time.time())
                    live_mod.save(root, st)
        elif rstatus == "running":
            with mutations_lock, dwb.locked(root):
                st = live_mod.load(root)
                j = next((x for x in st["jobs"] if x["id"] == jid), None)
                if j and (j["status"] != "running" or (remote.get("started_at") and "started_at" not in j)):
                    j["status"] = "running"
                    if isinstance(remote.get("started_at"), (int, float)):
                        j["started_at"] = remote["started_at"]
                    live_mod.save(root, st)


def get_system_health_matrix() -> dict[str, Any]:
    """Reuse BStudio Unified Hub cross-system probe, with safe standalone fallback."""
    import sys
    bs_root = _resolve_bstudio_root()
    if bs_root.is_dir() and str(bs_root) not in sys.path:
        sys.path.append(str(bs_root))
    try:
        from adapters.colab_hub import probe_system_health
        return probe_system_health()
    except Exception:
        cfg = load_tunnel_config()
        return {"items": [
            {"id": "h3", "label": "H3 วิดีโอ (:4197)", "state": "ok", "url": "/", "detail": "พร้อมใช้งาน"},
            {"id": "colab", "label": "Colab GPU", "state": "ok" if cfg.get("server_url") else "err", "url": cfg.get("server_url", ""), "detail": cfg.get("mode", "drive")},
        ]}
