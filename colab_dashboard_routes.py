"""On-instance Web Dashboard, Selective Model Pack Loader, HF Token manager & Output ZIP routes."""

from __future__ import annotations

import base64
import hashlib
import mimetypes
import os
import queue
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask

try:
    from colab_dashboard_ui import DASHBOARD_HTML
except Exception:
    DASHBOARD_HTML = "<html><body><h1>vdoLab Dashboard</h1></body></html>"


def _worker_root() -> Path:
    return Path(os.environ.get("WORKER_ROOT") or ("/content" if Path("/content").is_dir() else "/workspace/vdolab_worker"))


def _hf_token_path() -> Path:
    return _worker_root() / ".hf_token"


def _read_hf_token() -> str:
    env_tok = (os.environ.get("HF_TOKEN") or "").strip()
    if env_tok:
        return env_tok
    p = _hf_token_path()
    if p.is_file():
        return p.read_text(encoding="utf-8").strip()
    return ""


def _mask_token(tok: str) -> str:
    if not tok:
        return ""
    if len(tok) <= 8:
        return tok[:2] + "..."
    return f"{tok[:4]}...{tok[-4:]}"


PACK_CATALOG: list[dict[str, Any]] = [
    {"id": "qwen_t2i", "title": "Qwen Image (T2I 2K)", "size_gb": 26.8, "desc": "Text-to-Image up to 2K (FP8 ComfyUI)"},
    {"id": "qwen_edit", "title": "Qwen Image Edit (1-10 refs)", "size_gb": 26.8, "desc": "Multi-ref costume/scene editing (shares encoder+VAE with T2I)"},
    {"id": "h3_omni", "title": "MiniMax H3 (Omni + I2V)", "size_gb": 42.5, "desc": "Reference video + audio ref + first/last frame I2V"},
    {"id": "ltx25_msr", "title": "LTX-2.5 + MSR V2", "size_gb": 45.0, "desc": "4-character lock + background + native audio + 2-stage HQ"},
    {"id": "audio_suite", "title": "Audio Suite (VoxCPM2 + ACE-Step)", "size_gb": 14.0, "desc": "Thai 48kHz TTS + ACE-Step 1.5 BGM + MMAudio SFX + BS-RoFormer"},
    {"id": "lipsync_suite", "title": "Lip-Sync Suite (MuseTalk + LatentSync)", "size_gb": 12.0, "desc": "MuseTalk v1.5 + LatentSync v1.6 + CodeFormer"},
]

_PACK_LOCK = threading.Lock()
_PACK_STATE: dict[str, dict[str, Any]] = {
    p["id"]: {"status": "idle", "detail": "", "cancel": False, "gen": 0} for p in PACK_CATALOG
}
_PACK_Q: queue.Queue[tuple[str, int]] = queue.Queue()
_PACK_WORKER_STARTED = False
_HF_USER_CACHE: dict[str, str] = {"token": "", "user": ""}
_GPU_LOCK_REF: Any = None
_RELEASE_GPU_REF: Any = None
_STATUS_CB_REF: Any = None


def _detect_gpu_vram() -> tuple[str, int, int]:
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name,memory.used,memory.total", "--format=csv,noheader,nounits"],
            text=True, stderr=subprocess.DEVNULL, timeout=4,
        ).strip()
        if out:
            parts = [x.strip() for x in out.splitlines()[0].split(",")]
            return parts[0], int(float(parts[1])), int(float(parts[2]))
    except Exception:
        pass
    return "CPU", 0, 0


def _pack_is_ready(pack_id: str) -> bool:
    root = _worker_root()
    qwen_m = root / "qwen_comfy" / "models"
    h3_m = root / "dwbkit" / "ComfyUI" / "models"
    if pack_id == "qwen_t2i":
        return (
            (qwen_m / "diffusion_models" / "qwen_image_fp8_e4m3fn.safetensors").exists()
            and (qwen_m / "text_encoders" / "qwen_2.5_vl_7b_fp8_scaled.safetensors").exists()
            and (qwen_m / "vae" / "qwen_image_vae.safetensors").exists()
        )
    if pack_id == "qwen_edit":
        return (
            (qwen_m / "diffusion_models" / "qwen_image_edit_fp8_e4m3fn.safetensors").exists()
            and (qwen_m / "text_encoders" / "qwen_2.5_vl_7b_fp8_scaled.safetensors").exists()
            and (qwen_m / "vae" / "qwen_image_vae.safetensors").exists()
        )
    if pack_id == "h3_omni":
        try:
            dwbkit = str(root / "dwbkit")
            if dwbkit not in sys.path:
                sys.path.insert(0, dwbkit)
            import live_recipe
            return all(
                (h3_m / name).is_file() and (h3_m / name).stat().st_size == size
                for name, _, _, size in live_recipe.WEIGHTS
            )
        except Exception:
            return (h3_m / "diffusion_models" / "redcraftMinimaxH3REDMIX_h3A2AREDMinimax.safetensors").exists()
    if pack_id == "ltx25_msr":
        return (root / "ltx25_model_config.json").is_file()
    if pack_id == "audio_suite":
        return (root / "ACE-Step-1.5").is_dir()
    if pack_id == "lipsync_suite":
        return (root / "MuseTalk").is_dir() or (root / "LatentSync").is_dir()
    return False


def _estimate_needed_gb(pack_id: str) -> float:
    base = next((float(p["size_gb"]) for p in PACK_CATALOG if p["id"] == pack_id), 20.0)
    qwen_m = _worker_root() / "qwen_comfy" / "models"
    shared_encoder = (qwen_m / "text_encoders" / "qwen_2.5_vl_7b_fp8_scaled.safetensors").exists()
    if pack_id in ("qwen_t2i", "qwen_edit") and shared_encoder:
        return 11.0
    return base


def _run_pack_download(pack_id: str) -> None:
    def report(msg: str) -> None:
        with _PACK_LOCK:
            _PACK_STATE[pack_id]["detail"] = msg

    dwbkit = str(_worker_root() / "dwbkit")
    if dwbkit not in sys.path:
        sys.path.insert(0, dwbkit)

    if pack_id == "qwen_t2i":
        import colab_image_routes
        colab_image_routes.ensure_qwen_weights("t2i", progress_cb=report)
    elif pack_id == "qwen_edit":
        import colab_image_routes
        colab_image_routes.ensure_qwen_weights("edit", progress_cb=report)
    elif pack_id == "h3_omni":
        import live_recipe
        import live_worker
        dl_lock = getattr(live_worker, "_MODEL_DOWNLOAD_LOCK", None)
        from contextlib import nullcontext
        with (dl_lock if dl_lock is not None else nullcontext()):
            report("Installing ComfyUI for MiniMax H3...")
            live_worker.install_comfy(live_recipe.RECIPE)
            weights = live_recipe.WEIGHTS
            for name, url, digest, size in weights:
                dest = live_worker.COMFY / "models" / name
                if dest.is_file() and dest.stat().st_size == size and live_recipe.checksum(dest) == digest:
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                partial = dest.with_suffix(".part")
                live_worker._download_with_resume(url, partial, size, report, dest.name)
                if partial.stat().st_size != size or live_recipe.checksum(partial) != digest:
                    partial.unlink(missing_ok=True)
                    raise RuntimeError(f"Checksum mismatch for {dest.name}")
                partial.replace(dest)
    elif pack_id == "ltx25_msr":
        import ltx25_worker
        if hasattr(ltx25_worker, "ensure_ltx25_setup"):
            ltx25_worker.ensure_ltx25_setup(progress_cb=report)
        else:
            raise RuntimeError("ltx25_worker.ensure_ltx25_setup not available in this worker build")
    elif pack_id == "audio_suite":
        from huggingface_hub import snapshot_download
        report("Downloading openbmb/VoxCPM2 weights...")
        snapshot_download(repo_id=os.environ.get("VOXCPM_MODEL_ID", "openbmb/VoxCPM2"), token=_read_hf_token() or None)
        report("Installing ACE-Step 1.5...")
        import colab_media_routes
        colab_media_routes._ensure_acestep_installed()
    elif pack_id == "lipsync_suite":
        import colab_lipsync_routes
        report("Installing MuseTalk v1.5 weights...")
        colab_lipsync_routes._ensure_musetalk_installed(report)
    else:
        raise ValueError(f"Unknown pack: {pack_id}")


def _pack_worker_loop() -> None:
    from contextlib import nullcontext
    while True:
        pack_id, gen = _PACK_Q.get()
        try:
            with _PACK_LOCK:
                st = _PACK_STATE[pack_id]
                if st.get("cancel") or st.get("gen") != gen:
                    if st.get("gen") == gen:
                        st.update(status="idle", detail="Cancelled", cancel=False)
                    continue
                st.update(status="downloading", detail="Waiting for GPU/download lock...")
            lock_ctx = _GPU_LOCK_REF if _GPU_LOCK_REF is not None else nullcontext()
            with lock_ctx:
                with _PACK_LOCK:
                    st = _PACK_STATE[pack_id]
                    if st.get("cancel") or st.get("gen") != gen:
                        if st.get("gen") == gen:
                            st.update(status="idle", detail="Cancelled", cancel=False)
                        continue
                    st.update(status="downloading", detail="Starting download...")
                _run_pack_download(pack_id)
            with _PACK_LOCK:
                _PACK_STATE[pack_id].update(status="ready", detail="Ready", cancel=False)
        except Exception as exc:
            with _PACK_LOCK:
                _PACK_STATE[pack_id].update(status="error", detail=str(exc)[:260], cancel=False)
        finally:
            _PACK_Q.task_done()


def _ensure_pack_worker() -> None:
    global _PACK_WORKER_STARTED
    with _PACK_LOCK:
        if not _PACK_WORKER_STARTED:
            threading.Thread(target=_pack_worker_loop, daemon=True).start()
            _PACK_WORKER_STARTED = True


def _collect_output_files() -> list[tuple[Path, str]]:
    root = _worker_root()
    candidates = [
        (root / "outputs", "outputs"),
        (root / "qwen_comfy" / "output", "comfy_qwen"),
        (root / "dwbkit" / "ComfyUI" / "output", "comfy_h3"),
        (root / "ltx25_comfy" / "output", "comfy_ltx25"),
    ]
    found: list[tuple[Path, str]] = []
    for base, prefix in candidates:
        if not base.is_dir():
            continue
        for f in sorted(base.rglob("*")):
            if f.is_file() and f.suffix.lower() in (".mp4", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".wav", ".mp3", ".flac", ".ogg", ".m4a"):
                found.append((f, f"{prefix}/{f.relative_to(base).as_posix()}"))
    tmp_root = Path(tempfile.gettempdir())
    for pat, prefix in (("bdub_tela-*", "tela"), ("bdub_rife-*", "rife"), ("bdub_lipsync-*", "lipsync")):
        for d in tmp_root.glob(pat):
            if not d.is_dir():
                continue
            for p in d.glob("*.mp4"):
                if p.is_file() and p.stat().st_size > 10_000:
                    found.append((p, f"{prefix}/{d.name}_{p.name}"))
    return found


def _verify_media_token(request: Request, token: str = "") -> None:
    expected = (os.environ.get("BDUB_API_TOKEN") or "").strip()
    if not expected:
        return
    supplied = (token or "").strip()
    if not supplied:
        supplied = (request.headers.get("X-BDUB-Token") or "").strip()
    if not supplied:
        auth = (request.headers.get("Authorization") or "").strip()
        if auth.lower().startswith("bearer "):
            supplied = auth[7:].strip()
    if not supplied or not secrets.compare_digest(supplied, expected):
        raise HTTPException(status_code=401, detail="Invalid or missing API token")


def _ensure_video_thumb(src: Path) -> Path:
    thumb_dir = Path(tempfile.gettempdir()) / "vdolab_thumbs"
    thumb_dir.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha1(f"{src.resolve()}:{src.stat().st_mtime_ns}:{src.stat().st_size}".encode("utf-8")).hexdigest()[:20]
    thumb = thumb_dir / f"{key}.jpg"
    if thumb.is_file() and thumb.stat().st_size > 500:
        return thumb
    subprocess.run(
        [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-ss", "0.5", "-i", str(src),
            "-vf", "scale=320:-2", "-frames:v", "1", "-q:v", "4",
            str(thumb),
        ],
        check=False,
        timeout=15,
    )
    if not (thumb.is_file() and thumb.stat().st_size > 500):
        subprocess.run(
            [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-i", str(src),
                "-vf", "scale=320:-2", "-frames:v", "1", "-q:v", "4",
                str(thumb),
            ],
            check=False,
            timeout=15,
        )
    return thumb


class HFTokenBody(BaseModel):
    token: str = Field(min_length=4)


class SaveOutputBody(BaseModel):
    filename: str = Field(min_length=1, max_length=160)
    data_b64: str = Field(min_length=4)


def dashboard_health_fields() -> dict[str, Any]:
    return {"dashboard_supported": True, "dashboard_path": "/dashboard"}


def build_dashboard_router(
    verify_token,
    gpu_lock: Any = None,
    release_gpu_cb: Any = None,
    status_cb: Any = None,
) -> APIRouter:
    global _GPU_LOCK_REF, _RELEASE_GPU_REF, _STATUS_CB_REF
    _GPU_LOCK_REF = gpu_lock
    _RELEASE_GPU_REF = release_gpu_cb
    _STATUS_CB_REF = status_cb
    router = APIRouter()

    @router.get("/", response_class=HTMLResponse)
    @router.get("/dashboard", response_class=HTMLResponse)
    def dashboard_page():
        return HTMLResponse(content=DASHBOARD_HTML)

    @router.get("/v1/dashboard/status", dependencies=[Depends(verify_token)])
    def dashboard_status():
        root = _worker_root()
        root.mkdir(parents=True, exist_ok=True)
        du = shutil.disk_usage(root)
        gpu, vram_used, vram_total = _detect_gpu_vram()
        tok = _read_hf_token()
        tunnel_file = root / ".tunnel_url"
        tunnel_url = tunnel_file.read_text(encoding="utf-8").strip() if tunnel_file.is_file() else ""
        ip = (os.environ.get("PUBLIC_IPADDR") or "").strip()
        wport = os.environ.get("WORKER_PORT", "8765")
        vport = (os.environ.get(f"VAST_TCP_PORT_{wport}") or os.environ.get("VAST_TCP_PORT_8765") or "").strip()
        cport = (os.environ.get("VAST_TCP_PORT_8188") or "").strip()
        tport = (os.environ.get("VAST_TCP_PORT_8766") or "").strip()
        vast_direct = f"http://{ip}:{vport}" if (ip and vport) else ""
        comfy_url = f"http://{ip}:{cport}" if (ip and cport) else ""
        tela_url = f"http://{ip}:{tport}" if (ip and tport) else ""

        outputs = _collect_output_files()
        out_bytes = sum(p.stat().st_size for p, _ in outputs)
        recent_outputs = []
        for p, rel in sorted(outputs, key=lambda item: item[0].stat().st_mtime, reverse=True)[:40]:
            st_f = p.stat()
            recent_outputs.append({
                "name": p.name,
                "rel": rel,
                "group": rel.split("/", 1)[0],
                "ext": p.suffix.lower().lstrip("."),
                "size_mb": round(st_f.st_size / (1024**2), 2),
                "mtime": int(st_f.st_mtime),
            })

        packs_out = []
        with _PACK_LOCK:
            for meta in PACK_CATALOG:
                pid = meta["id"]
                st = dict(_PACK_STATE[pid])
                if st["status"] in ("idle", "error") and _pack_is_ready(pid):
                    st["status"] = "ready"
                    st["detail"] = "Installed"
                packs_out.append({**meta, "status": st["status"], "detail": st["detail"]})

        worker_live = _STATUS_CB_REF() if callable(_STATUS_CB_REF) else {}
        queue_jobs: list[dict[str, Any]] = list(worker_live.get("queue_jobs") or [])
        seen_jids = {str(j.get("id") or "") for j in queue_jobs}

        # Collect live Tela, RIFE, Image, Media (BGM/SFX), LipSync, and H3 jobs so Overview Queue shows everything running
        for mod_name, dict_attr, kind in (
            ("colab_tela_routes", "_TELA_JOBS", "TELA"),
            ("colab_rife_routes", "_RIFE_JOBS", "RIFE"),
            ("colab_image_routes", "_IMAGE_JOBS", "IMAGE"),
            ("colab_media_routes", "_ASYNC_JOBS", "AUDIO"),
        ):
            mod = sys.modules.get(mod_name)
            store = getattr(mod, dict_attr, None) if mod is not None else None
            if isinstance(store, dict):
                for jid, rec in list(store.items()):
                    if not isinstance(rec, dict) or str(jid) in seen_jids:
                        continue
                    seen_jids.add(str(jid))
                    raw_st = str(rec.get("status") or "queued")
                    norm_st = "done" if raw_st in ("completed", "done") else ("failed" if raw_st in ("failed", "error") else raw_st)
                    queue_jobs.append({
                        "id": str(jid),
                        "kind": kind,
                        "shot": str(rec.get("mode") or rec.get("target_fps") or rec.get("kind") or jid[:8]),
                        "recipe": str(rec.get("checkpoint") or rec.get("stage") or kind.lower()),
                        "status": norm_st,
                        "detail": str(rec.get("detail") or rec.get("stage") or rec.get("error") or ""),
                        "bytes": int(rec.get("size_bytes") or 0),
                        "created_at": float(rec.get("created_at") or 0.0),
                    })

        ls_mod = sys.modules.get("colab_lipsync_routes")
        ls_dir = getattr(ls_mod, "LIPSYNC_JOBS_DIR", None) if ls_mod is not None else None
        if ls_dir and Path(ls_dir).is_dir():
            import json as _json
            for st_f in sorted(Path(ls_dir).glob("*/status.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:10]:
                try:
                    rec = _json.loads(st_f.read_text(encoding="utf-8"))
                    jid = str(rec.get("id") or st_f.parent.name)
                    if jid in seen_jids:
                        continue
                    seen_jids.add(jid)
                    raw_st = str(rec.get("status") or "queued")
                    norm_st = "done" if raw_st in ("completed", "done") else ("failed" if raw_st in ("failed", "error") else raw_st)
                    queue_jobs.append({
                        "id": jid,
                        "kind": "LIPSYNC",
                        "shot": str(rec.get("engine") or "musetalk"),
                        "recipe": str(rec.get("phase") or "lipsync"),
                        "status": norm_st,
                        "detail": str(rec.get("detail") or rec.get("error") or ""),
                        "bytes": int(rec.get("bytes") or 0),
                        "created_at": float(st_f.stat().st_mtime),
                    })
                except Exception:
                    pass

        h3_jobs_dir = root / "dwbkit" / "jobs"
        if h3_jobs_dir.is_dir():
            import json as _json
            for st_f in sorted(h3_jobs_dir.glob("*/status.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:10]:
                try:
                    rec = _json.loads(st_f.read_text(encoding="utf-8"))
                    jid = str(rec.get("id") or st_f.parent.name)
                    if jid in seen_jids:
                        continue
                    seen_jids.add(jid)
                    queue_jobs.append({
                        "id": jid,
                        "kind": "H3",
                        "shot": str(rec.get("shot") or jid[:8]),
                        "recipe": str(rec.get("recipe") or "h3"),
                        "status": str(rec.get("status") or "queued"),
                        "detail": str(rec.get("detail") or rec.get("error") or ""),
                        "bytes": int(rec.get("bytes") or 0),
                        "elapsed_sec": rec.get("proc_sec") or rec.get("elapsed_sec"),
                        "created_at": float(rec.get("started_at") or st_f.stat().st_mtime),
                    })
                except Exception:
                    pass

        queue_jobs.sort(key=lambda j: float(j.get("created_at") or 0.0), reverse=True)
        any_job_active = any(str(j.get("status") or "") in ("running", "queued", "rendering") for j in queue_jobs)

        h3_phase = str(worker_live.get("h3_phase") or "ready")
        ls_phase = str(worker_live.get("lipsync_phase") or "ready")
        pack_busy = any(p["status"] == "downloading" for p in packs_out)
        worker_busy = (h3_phase not in ("ready", "idle", "")) or (ls_phase not in ("ready", "idle", "")) or pack_busy or any_job_active

        active_slot = "idle"
        if h3_phase not in ("ready", "idle", ""):
            active_slot = "h3_video"
        elif ls_phase not in ("ready", "idle", ""):
            active_slot = "lipsync"
        else:
            running_job = next((j for j in queue_jobs if str(j.get("status") or "") in ("running", "rendering")), None)
            if running_job:
                active_slot = str(running_job.get("kind") or "worker").lower()
            elif vram_used > 1024:
                active_slot = "loaded_model"

        hf_user = _HF_USER_CACHE["user"] if tok and _HF_USER_CACHE["token"] == tok else ""
        return {
            "gpu": gpu,
            "vram_used_mb": vram_used,
            "vram_total_mb": vram_total,
            "active_vram_slot": active_slot,
            "disk_free_gb": round(du.free / (1024**3), 2),
            "disk_total_gb": round(du.total / (1024**3), 2),
            "hf_token_set": bool(tok),
            "hf_token_masked": _mask_token(tok),
            "hf_user": hf_user,
            "tunnel_url": tunnel_url,
            "vast_direct_url": vast_direct,
            "comfy_url": comfy_url,
            "tela_url": tela_url,
            "output_files": len(outputs),
            "output_mb": round(out_bytes / (1024**2), 2),
            "outputs_list": recent_outputs,
            "queue_jobs": queue_jobs[:20],
            "worker_busy": worker_busy,
            "worker_live": worker_live,
            "packs": packs_out,
        }

    @router.get("/v1/dashboard/logs", dependencies=[Depends(verify_token)])
    def dashboard_logs(tail: int = 120):
        from model_paths_shared import redact_secrets

        root = _worker_root()
        lines: list[str] = []
        for cand in (root / "bootstrap.log", root / "dwbkit" / "comfy.log", root / "tela.log"):
            if cand.is_file():
                try:
                    raw_lines = cand.read_text(encoding="utf-8", errors="replace").splitlines()[-max(10, min(500, tail)):]
                    lines.append(f"=== {cand.name} ===")
                    lines.extend(redact_secrets(ln) for ln in raw_lines)
                except OSError:
                    pass
        return {"lines": lines}

    @router.post("/v1/dashboard/hf-token", dependencies=[Depends(verify_token)])
    def save_hf_token(body: HFTokenBody):
        tok = body.token.strip()
        if not tok.startswith("hf_"):
            raise HTTPException(status_code=400, detail="Hugging Face token must start with 'hf_'")
        user = ""
        try:
            from huggingface_hub import whoami
            info = whoami(token=tok)
            user = str(info.get("name") or info.get("fullname") or "")
        except ImportError:
            pass
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"HF token verification failed: {exc}") from exc

        root = _worker_root()
        root.mkdir(parents=True, exist_ok=True)
        _hf_token_path().write_text(tok + "\n", encoding="utf-8")
        os.environ["HF_TOKEN"] = tok
        _HF_USER_CACHE.update(token=tok, user=user)
        return {"ok": True, "hf_token_masked": _mask_token(tok), "user": user, "message": f"Saved HF token ({_mask_token(tok)})"}

    @router.post("/v1/dashboard/packs/{pack_id}/download", dependencies=[Depends(verify_token)])
    def enqueue_pack(pack_id: str):
        if pack_id not in _PACK_STATE:
            raise HTTPException(status_code=404, detail=f"Unknown pack: {pack_id}")
        root = _worker_root()
        root.mkdir(parents=True, exist_ok=True)
        free_gb = shutil.disk_usage(root).free / (1024**3)
        needed_gb = _estimate_needed_gb(pack_id)
        if free_gb < needed_gb + 2.0:
            raise HTTPException(
                status_code=400,
                detail=f"พื้นที่ไม่พอ: ต้องการ {needed_gb + 2.0:.1f} GB แต่เหลือ {free_gb:.1f} GB",
            )
        with _PACK_LOCK:
            cur = _PACK_STATE[pack_id]["status"]
            if cur in ("queued", "downloading"):
                return {"id": pack_id, "status": cur}
            next_gen = int(_PACK_STATE[pack_id].get("gen", 0)) + 1
            _PACK_STATE[pack_id].update(status="queued", detail="Queued for download...", cancel=False, gen=next_gen)
        _ensure_pack_worker()
        _PACK_Q.put((pack_id, next_gen))
        return {"id": pack_id, "status": "queued"}

    @router.delete("/v1/dashboard/packs/{pack_id}/download", dependencies=[Depends(verify_token)])
    def cancel_pack(pack_id: str):
        if pack_id not in _PACK_STATE:
            raise HTTPException(status_code=404, detail=f"Unknown pack: {pack_id}")
        with _PACK_LOCK:
            next_gen = int(_PACK_STATE[pack_id].get("gen", 0)) + 1
            _PACK_STATE[pack_id].update(cancel=True, gen=next_gen)
            if _PACK_STATE[pack_id]["status"] == "queued":
                _PACK_STATE[pack_id].update(status="idle", detail="Cancelled")
        return {"id": pack_id, "status": "cancelled"}

    @router.post("/v1/dashboard/release-gpu", dependencies=[Depends(verify_token)])
    def release_gpu_vram():
        if _GPU_LOCK_REF is not None and hasattr(_GPU_LOCK_REF, "acquire"):
            if not _GPU_LOCK_REF.acquire(blocking=False):
                raise HTTPException(status_code=409, detail="GPU is currently busy with an active job")
            try:
                if callable(_RELEASE_GPU_REF):
                    _RELEASE_GPU_REF("dashboard")
            finally:
                _GPU_LOCK_REF.release()
        elif callable(_RELEASE_GPU_REF):
            _RELEASE_GPU_REF("dashboard")
        return {"ok": True, "message": "Released idle GPU models"}

    @router.get("/v1/dashboard/outputs/file", dependencies=[Depends(verify_token)])
    def download_output_file(path: str):
        for src, rel in _collect_output_files():
            if rel == path:
                return FileResponse(str(src), filename=src.name)
        raise HTTPException(status_code=404, detail="Output file not found")

    @router.delete("/v1/dashboard/outputs/file", dependencies=[Depends(verify_token)])
    def delete_output_file(path: str):
        for src, rel in _collect_output_files():
            if rel == path:
                try:
                    src.unlink(missing_ok=True)
                    return {"ok": True, "deleted": rel}
                except Exception as exc:
                    raise HTTPException(status_code=500, detail=f"Failed to delete file: {exc}") from exc
        raise HTTPException(status_code=404, detail="Output file not found")

    @router.get("/v1/dashboard/outputs/b64", dependencies=[Depends(verify_token)])
    def read_output_file_b64(path: str):
        for src, rel in _collect_output_files():
            if rel == path:
                if src.stat().st_size > 120 * 1024 * 1024:
                    raise HTTPException(status_code=413, detail="File too large for base64 transfer (>120 MB)")
                mime, _ = mimetypes.guess_type(src.name)
                return {
                    "ok": True,
                    "rel": rel,
                    "name": src.name,
                    "mime": mime or "application/octet-stream",
                    "data_b64": base64.b64encode(src.read_bytes()).decode("ascii"),
                }
        raise HTTPException(status_code=404, detail="Output file not found")

    @router.post("/v1/dashboard/outputs/save", dependencies=[Depends(verify_token)])
    def save_studio_output(body: SaveOutputBody):
        safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(body.filename).name).strip("._")
        if not safe_name or "." not in safe_name:
            raise HTTPException(status_code=400, detail="Invalid filename")
        ext = Path(safe_name).suffix.lower()
        if ext not in (".mp4", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".wav", ".mp3", ".flac", ".ogg", ".m4a"):
            raise HTTPException(status_code=400, detail=f"Unsupported extension: {ext}")
        raw_b64 = body.data_b64.strip()
        if "," in raw_b64 and raw_b64.lower().startswith("data:"):
            raw_b64 = raw_b64.split(",", 1)[1]
        try:
            raw_bytes = base64.b64decode(raw_b64)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid base64 payload: {exc}") from exc
        out_dir = _worker_root() / "outputs"
        out_dir.mkdir(parents=True, exist_ok=True)
        dest = out_dir / safe_name
        dest.write_bytes(raw_bytes)
        return {
            "ok": True,
            "name": dest.name,
            "rel": f"outputs/{dest.name}",
            "size_mb": round(len(raw_bytes) / (1024**2), 2),
        }

    @router.get("/v1/dashboard/outputs/preview")
    def preview_output_file(request: Request, path: str, token: str = ""):
        _verify_media_token(request, token)
        for src, rel in _collect_output_files():
            if rel == path:
                mime, _ = mimetypes.guess_type(src.name)
                return FileResponse(str(src), media_type=mime or "application/octet-stream")
        raise HTTPException(status_code=404, detail="Output file not found")

    @router.get("/v1/dashboard/outputs/thumb")
    def thumb_output_file(request: Request, path: str, token: str = ""):
        _verify_media_token(request, token)
        for src, rel in _collect_output_files():
            if rel == path:
                ext = src.suffix.lower()
                if ext in {".png", ".jpg", ".jpeg", ".webp", ".gif"}:
                    mime, _ = mimetypes.guess_type(src.name)
                    return FileResponse(str(src), media_type=mime or "image/png")
                if ext in {".mp4", ".mov", ".webm", ".mkv"}:
                    thumb = _ensure_video_thumb(src)
                    if thumb.is_file() and thumb.stat().st_size > 500:
                        return FileResponse(str(thumb), media_type="image/jpeg")
                raise HTTPException(status_code=404, detail="No thumbnail available")
        raise HTTPException(status_code=404, detail="Output file not found")

    @router.get("/v1/dashboard/outputs/zip", dependencies=[Depends(verify_token)])
    def download_outputs_zip():
        files = _collect_output_files()
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".zip", prefix="vdolab_out_")
        tmp_path = Path(tmp.name)
        tmp.close()
        with zipfile.ZipFile(tmp_path, "w", compression=zipfile.ZIP_STORED) as zf:
            for src, arcname in files:
                zf.write(src, arcname=arcname)
        return FileResponse(
            str(tmp_path),
            media_type="application/zip",
            filename="vdolab_outputs.zip",
            background=BackgroundTask(lambda p=tmp_path: p.unlink(missing_ok=True)),
        )

    return router
