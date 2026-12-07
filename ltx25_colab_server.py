"""Standalone FastAPI Colab Worker for LTX-2.5 + MSR Character-Lock Drama."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import queue
import re
import secrets
import shutil
import subprocess
import threading
import time
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from ltx25_recipe import (
    LTX25_FAST_RECIPE,
    LTX25_RECIPES,
    geometry,
    gpu_profile,
    media_paths,
)

API_TOKEN = os.environ.get("BDUB_API_TOKEN", "").strip()
JOBS_DIR = Path("/tmp/ltx25_tunnel_jobs")
JOBS_DIR.mkdir(parents=True, exist_ok=True)
SAFE_REL = re.compile(r"^(?:assets/[a-f0-9]{64}\.png|audio/[a-f0-9]{64}\.(?:wav|mp3|flac))$")
HEX32 = re.compile(r"^[a-f0-9]{32}$")

_Q: queue.Queue[str] = queue.Queue()
_LOCK = threading.Lock()
_WORKER_STARTED = False
_STATE = {"job": None, "phase": "ready", "detail": ""}


def _sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for blk in iter(lambda: fh.read(4 * 1024 * 1024), b""):
            h.update(blk)
    return h.hexdigest()


def _write_json(path: Path, data: dict) -> None:
    tmp = path.with_suffix(".part")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def _detect_gpu() -> tuple[bool, str | None, str]:
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        if out:
            gpu_name = out.splitlines()[0].strip()
            try:
                return True, gpu_profile(gpu_name), gpu_name
            except ValueError as exc:
                return False, None, f"{gpu_name} ({exc})"
    except Exception:
        pass
    return False, None, "CPU"


def verify_token(x_bdub_token: str | None = Header(default=None)):
    if API_TOKEN and not secrets.compare_digest(x_bdub_token or "", API_TOKEN):
        raise HTTPException(status_code=401, detail="Invalid X-BDUB-Token")


def _worker_loop() -> None:
    import ltx25_worker

    comfy_proc = None
    while True:
        job_id = _Q.get()
        box = JOBS_DIR / job_id
        st_path = box / "status.json"
        try:
            job = json.loads((box / "request.json").read_text(encoding="utf-8"))
            ok, gpu_tier, hw_desc = _detect_gpu()
            if not ok or not gpu_tier:
                raise RuntimeError(f"LTX-2.5 requires GPU (found {hw_desc})")
            started_at = time.time()
            st = {
                "id": job_id, "status": "running", "phase": "rendering",
                "gpu": gpu_tier, "started_at": started_at,
                "detail": f"Preparing LTX-2.5 ({job.get('recipe')})",
            }
            _write_json(st_path, st)

            def report(msg: str) -> None:
                st["detail"] = msg
                _write_json(st_path, st)
                with _LOCK:
                    _STATE.update(job=job_id, phase="rendering", detail=msg)
                print(f"[ltx25] {msg}", flush=True)

            t0 = time.monotonic()
            if comfy_proc is None or comfy_proc.poll() is not None:
                comfy_proc = ltx25_worker.start_comfy(gpu_tier, report)
            t_run = time.monotonic()
            prep_sec = round(t_run - t0, 2)
            report(f"Rendering {job.get('shot') or job_id[:8]} via {job.get('recipe') or LTX25_FAST_RECIPE}")
            movie = ltx25_worker.render_job(job, box, gpu_tier)
            proc_sec = round(time.monotonic() - t_run, 2)

            probe = subprocess.check_output(
                ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "json", str(movie)]
            )
            streams = [s["codec_type"] for s in json.loads(probe)["streams"]]
            part = box / "movie.mp4.part"
            shutil.copyfile(movie, part)
            out_mp4 = box / "movie.mp4"
            part.replace(out_mp4)
            clip_sec = max(1.0, float((job.get("raw") or {}).get("seconds") or 5))
            _write_json(st_path, {
                "id": job_id, "status": "done", "phase": "done", "gpu": gpu_tier, "engine": "ltx2.5",
                "recipe": job.get("recipe") or LTX25_FAST_RECIPE,
                "started_at": started_at, "prepare_seconds": prep_sec, "process_seconds": proc_sec,
                "render_seconds": proc_sec, "realtime_factor": round(proc_sec / clip_sec, 2),
                "render_finished_at": time.time(), "bytes": out_mp4.stat().st_size,
                "sha256": _sha256_file(out_mp4), "streams": streams, "detail": f"Done in {proc_sec}s",
            })
        except Exception as exc:
            _write_json(st_path, {
                "id": job_id, "status": "failed", "phase": "failed",
                "error": str(exc)[:400], "detail": str(exc)[:180],
            })
        finally:
            with _LOCK:
                _STATE.update(job=None, phase="ready", detail="")
            _Q.task_done()


def _ensure_worker() -> None:
    global _WORKER_STARTED
    with _LOCK:
        if not _WORKER_STARTED:
            threading.Thread(target=_worker_loop, daemon=True).start()
            _WORKER_STARTED = True


class JobBody(BaseModel):
    id: str
    session: str = ""
    shot: str = ""
    take: int = 1
    version: int = 1
    recipe: str = LTX25_FAST_RECIPE
    seed: int | None = None
    raw: dict
    files: dict[str, str] = Field(default_factory=dict)


app = FastAPI(title="LTX-2.5 Character-Lock Drama Colab Worker")


@app.get("/health")
def health():
    ok, tier, hw_desc = _detect_gpu()
    worker_root = Path(os.environ.get("WORKER_ROOT") or ("/content" if Path("/content").is_dir() else "/workspace/vdolab_worker"))
    cfg_path = worker_root / "ltx25_model_config.json"
    preset = json.loads(cfg_path.read_text(encoding="utf-8")).get("preset", "unknown") if cfg_path.is_file() else "not-initialized"
    with _LOCK:
        cur = dict(_STATE)
    return {
        "status": "ok",
        "auth_required": bool(API_TOKEN),
        "engine": "ltx2.5",
        "model_preset": preset,
        "gpu": hw_desc,
        "h3_supported": ok,
        "ltx25_supported": ok,
        "h3_gpu": tier,
        "default_recipe": LTX25_FAST_RECIPE,
        "recipes": list(LTX25_RECIPES),
        "h3_phase": cur["phase"],
        "h3_job": cur["job"],
        "h3_detail": cur["detail"],
    }


@app.post("/v1/h3/jobs", dependencies=[Depends(verify_token)])
def submit_job(body: JobBody):
    if not HEX32.fullmatch(body.id):
        raise HTTPException(status_code=400, detail="Invalid 32-hex job id")
    if body.recipe not in LTX25_RECIPES:
        raise HTTPException(status_code=400, detail=f"Unsupported LTX-2.5 recipe: {body.recipe}")
    try:
        geometry(body.raw, recipe=body.recipe)
        required_paths = media_paths(body.raw)
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=f"Invalid raw job spec: {exc}") from exc

    missing_files = [p for p in required_paths if p not in body.files]
    if missing_files:
        raise HTTPException(status_code=400, detail=f"Missing uploaded assets: {', '.join(missing_files)}")

    box = JOBS_DIR / body.id
    st_path = box / "status.json"
    if st_path.is_file():
        return json.loads(st_path.read_text(encoding="utf-8"))
    box.mkdir(parents=True, exist_ok=True)
    for rel, b64 in body.files.items():
        if not SAFE_REL.fullmatch(rel):
            raise HTTPException(status_code=400, detail=f"Invalid asset path: {rel}")
        raw_bytes = base64.b64decode(b64, validate=True)
        dest = box / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        if _sha256_bytes(raw_bytes) != dest.stem:
            raise HTTPException(status_code=400, detail=f"Checksum mismatch for {rel}")
        dest.write_bytes(raw_bytes)
    _write_json(box / "request.json", body.model_dump(exclude={"files"}))
    st = {"id": body.id, "status": "queued", "phase": "queued", "detail": "Queued for LTX-2.5"}
    _write_json(st_path, st)
    _ensure_worker()
    _Q.put(body.id)
    return st


@app.get("/v1/h3/jobs/{job_id}", dependencies=[Depends(verify_token)])
def get_job(job_id: str):
    if not HEX32.fullmatch(job_id):
        raise HTTPException(status_code=400, detail="Invalid job id")
    st_path = JOBS_DIR / job_id / "status.json"
    if not st_path.is_file():
        raise HTTPException(status_code=404, detail="Job not found")
    return json.loads(st_path.read_text(encoding="utf-8"))


@app.get("/v1/h3/jobs/{job_id}/movie", dependencies=[Depends(verify_token)])
def download_movie(job_id: str):
    if not HEX32.fullmatch(job_id):
        raise HTTPException(status_code=400, detail="Invalid job id")
    mp4 = JOBS_DIR / job_id / "movie.mp4"
    if not mp4.is_file():
        raise HTTPException(status_code=404, detail="Movie not ready")
    return FileResponse(path=str(mp4), media_type="video/mp4", filename=f"{job_id}.mp4")
