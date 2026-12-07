"""Colab FastAPI routes for MuseTalk v1.5 visual lip-sync (T4 15GB safe, lazy-installed)."""

from __future__ import annotations

import base64
import binascii
import hashlib
import importlib.util
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from contextlib import nullcontext
from pathlib import Path
from typing import Any, Callable

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

LIPSYNC_JOBS_DIR = Path("/tmp/musetalk_jobs")
LIPSYNC_JOBS_DIR.mkdir(parents=True, exist_ok=True)
_WORKER_ROOT = Path(os.environ.get("WORKER_ROOT") or ("/content" if Path("/content").is_dir() else "/workspace/vdolab_worker"))
MUSETALK_DIR = Path(os.environ.get("MUSETALK_DIR", str(_WORKER_ROOT / "MuseTalk")))
HEX32 = re.compile(r"^[a-f0-9]{32}$")

_Q: queue.Queue[str] = queue.Queue()
_LOCK = threading.Lock()
_WORKER_STARTED = False
_CURRENT: dict[str, Any] = {"job": None, "phase": "ready", "detail": ""}
_RELEASE_GPU_CB: Callable[[str], None] | None = None
_GPU_LOCK: Any = None
_MAX_RETAINED_JOBS = 6
_JOB_TTL_SEC = 3600.0


def _decode_b64_or_400(raw_b64: str, field_name: str) -> bytes:
    try:
        return base64.b64decode(raw_b64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(status_code=400, detail=f"Invalid base64 in {field_name}: {exc}") from exc


def _prune_old_jobs(keep_job_id: str | None = None) -> None:
    """Prune old /tmp/musetalk_jobs directories to prevent Colab disk exhaustion."""
    try:
        with _LOCK:
            active_id = _CURRENT.get("job")
        now = time.time()
        dirs = [p for p in LIPSYNC_JOBS_DIR.iterdir() if p.is_dir() and HEX32.fullmatch(p.name)]
        dirs.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        for idx, d in enumerate(dirs):
            if d.name in (keep_job_id, active_id):
                continue
            age = now - d.stat().st_mtime
            if idx >= _MAX_RETAINED_JOBS or age > _JOB_TTL_SEC:
                shutil.rmtree(d, ignore_errors=True)
    except Exception:
        pass


def _cleanup_job_intermediates(box: Path) -> None:
    """Remove bulky intermediate files after synced.mp4 is finalized."""
    for name in ("source.mp4", "source_audio.bin", "input_norm.mp4", "audio_16k.wav", "latentsync_raw.mp4", "restored.mp4"):
        try:
            (box / name).unlink(missing_ok=True)
        except Exception:
            pass
    for sub in ("musetalk_out", "codeformer_out"):
        shutil.rmtree(box / sub, ignore_errors=True)


def _write_json(path: Path, data: dict[str, Any]) -> None:
    tmp = path.with_name(f".{path.name}.{uuid.uuid4().hex[:8]}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for blk in iter(lambda: fh.read(4 * 1024 * 1024), b""):
            h.update(blk)
    return h.hexdigest()


def lipsync_health_fields() -> dict[str, Any]:
    """Return MuseTalk + LatentSync + CodeFormer lip-sync status fields merged into /health."""
    with _LOCK:
        cur = dict(_CURRENT)
    return {
        "lipsync_supported": True,
        "lipsync_engine": "musetalk_1.5",
        "lipsync_engines": ["musetalk", "latentsync"],
        "codeformer_supported": True,
        "lipsync_installed": (MUSETALK_DIR / "scripts" / "inference.py").is_file(),
        "lipsync_phase": cur["phase"],
        "lipsync_job": cur["job"],
        "lipsync_detail": cur["detail"],
    }


_PREPROCESSING_PY313 = r'''"""Python 3.13-safe MuseTalk preprocessing using face_alignment (no mmcv/mmpose required)."""
import cv2
import face_alignment
import numpy as np
import torch
from tqdm import tqdm

coord_placeholder = (0.0, 0.0, 0.0, 0.0)
_FA = None


def _get_fa():
    global _FA
    if _FA is None:
        dev = "cuda" if torch.cuda.is_available() else "cpu"
        _FA = face_alignment.FaceAlignment(face_alignment.LandmarksType.TWO_D, flip_input=False, device=dev)
    return _FA


def read_imgs(img_list):
    frames = []
    for img_path in tqdm(img_list, desc="reading images"):
        frames.append(cv2.imread(img_path))
    return frames


def get_landmark_and_bbox(img_list, upperbondrange=0):
    frames = read_imgs(img_list)
    fa = _get_fa()
    coords_list = []
    last_bbox = None
    # Detect every frame (or reuse when frames are identical static portraits for 25x speedup).
    prev_hash = None
    for frame in tqdm(frames, desc="detecting faces (face_alignment)"):
        if frame is None:
            coords_list.append(coord_placeholder)
            continue
        # Fast fingerprint for static portrait frames
        f_hash = hash(frame[::16, ::16].tobytes())
        if prev_hash is not None and f_hash == prev_hash and last_bbox is not None:
            coords_list.append(last_bbox)
            continue
        prev_hash = f_hash
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        preds = fa.get_landmarks(rgb)
        if not preds:
            coords_list.append(last_bbox if last_bbox is not None else coord_placeholder)
            continue
        lm = preds[0]  # (68, 2)
        h, w = frame.shape[:2]
        x1 = int(max(0, np.min(lm[:, 0])))
        x2 = int(min(w, np.max(lm[:, 0])))
        # Upper bound around nose bridge (index 29) + shift, matching MuseTalk convention
        half_face_coord = int(lm[29, 1]) + int(upperbondrange)
        y1 = max(0, half_face_coord - (int(np.max(lm[:, 1])) - half_face_coord))
        y2 = int(min(h, np.max(lm[:, 1])))
        # Pad slightly for clean chin/cheek blending
        pad_x = int((x2 - x1) * 0.08)
        pad_y = int((y2 - y1) * 0.06)
        bbox = (max(0, x1 - pad_x), max(0, y1 - pad_y), min(w, x2 + pad_x), min(h, y2 + pad_y))
        last_bbox = bbox
        coords_list.append(bbox)
    return coords_list, frames
'''


def _ensure_musetalk_installed(report: Callable[[str], None]) -> Path:
    """Lazy-clone and download MuseTalk v1.5 weights into /content/MuseTalk on first use."""
    inf_script = MUSETALK_DIR / "scripts" / "inference.py"
    if not inf_script.is_file():
        report("กำลังติดตั้ง MuseTalk v1.5 (ครั้งแรกครั้งเดียว)...")
        MUSETALK_DIR.parent.mkdir(parents=True, exist_ok=True)
        if not MUSETALK_DIR.exists():
            subprocess.run(
                ["git", "clone", "--depth", "1", "https://github.com/TMElyralab/MuseTalk.git", str(MUSETALK_DIR)],
                check=True,
            )

    mt_pkgs = [
        ("diffusers", "diffusers>=0.30.2,<0.37.0"),
        ("accelerate", "accelerate"),
        ("transformers", "transformers>=4.51.0,<4.58.0"),
        ("einops", "einops"),
        ("omegaconf", "omegaconf"),
        ("ffmpeg", "ffmpeg-python"),
        ("moviepy", "moviepy"),
        ("imageio", "imageio"),
        ("imageio_ffmpeg", "imageio-ffmpeg"),
        ("librosa", "librosa"),
        ("scipy", "scipy"),
        ("cv2", "opencv-python-headless"),
        ("face_alignment", "face-alignment"),
        ("huggingface_hub", "huggingface-hub>=0.34.0,<1.0"),
        ("tqdm", "tqdm"),
        ("yaml", "pyyaml"),
    ]
    missing = [spec for mod, spec in mt_pkgs if importlib.util.find_spec(mod) is None]
    if missing:
        report(f"กำลังติดตั้งแพ็กเกจเสริมสำหรับ MuseTalk v1.5 ({len(missing)} ตัว)...")
        proc = subprocess.run(
            [sys.executable, "-m", "pip", "install", "-q", "--prefer-binary", *missing],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"MuseTalk pip install failed ({missing}): {(proc.stderr or proc.stdout)[-400:]}")
    try:
        from colab_lipsync_pro import ensure_diffusers_compat
        ensure_diffusers_compat(report)
    except ImportError:
        pass

    # Patch MuseTalk preprocessing.py to use face_alignment (Python 3.13 compatible, zero mmcv/mmpose).
    prep_py = MUSETALK_DIR / "musetalk" / "utils" / "preprocessing.py"
    if prep_py.is_file() and "face_alignment" not in prep_py.read_text(encoding="utf-8", errors="ignore"):
        prep_py.write_text(_PREPROCESSING_PY313, encoding="utf-8")

    models_dir = MUSETALK_DIR / "models"
    models_dir.mkdir(parents=True, exist_ok=True)
    from huggingface_hub import hf_hub_download, snapshot_download

    if not (models_dir / "musetalkV15" / "unet.pth").is_file():
        report("กำลังดาวน์โหลด MuseTalk v1.5 core weights...")
        snapshot_download(repo_id="TMElyralab/MuseTalk", local_dir=str(models_dir))

    sd_vae_dir = models_dir / "sd-vae"
    if not (sd_vae_dir / "config.json").is_file():
        report("กำลังดาวน์โหลด sd-vae-ft-mse...")
        sd_vae_dir.mkdir(parents=True, exist_ok=True)
        for fname in ("config.json", "diffusion_pytorch_model.bin"):
            hf_hub_download(repo_id="stabilityai/sd-vae-ft-mse", filename=fname, local_dir=str(sd_vae_dir))

    whisper_dir = models_dir / "whisper"
    if not (whisper_dir / "config.json").is_file():
        report("กำลังดาวน์โหลด whisper-tiny...")
        whisper_dir.mkdir(parents=True, exist_ok=True)
        for fname in ("config.json", "pytorch_model.bin", "preprocessor_config.json"):
            hf_hub_download(repo_id="openai/whisper-tiny", filename=fname, local_dir=str(whisper_dir))

    bisent_dir = models_dir / "face-parse-bisent"
    bisent_dir.mkdir(parents=True, exist_ok=True)
    if not (bisent_dir / "79999_iter.pth").is_file():
        report("กำลังดาวน์โหลด face-parse-bisent...")
        hf_hub_download(repo_id="ManyOtherFunctions/face-parse-bisent", filename="79999_iter.pth", local_dir=str(bisent_dir))
    res18 = bisent_dir / "resnet18-5c106cde.pth"
    if not res18.is_file():
        import urllib.request

        urllib.request.urlretrieve("https://download.pytorch.org/models/resnet18-5c106cde.pth", str(res18))
    return MUSETALK_DIR


def _normalize_inputs(box: Path, raw_vid: Path, raw_aud: Path, fps: int) -> tuple[Path, Path]:
    """Normalize input video (constant fps, yuv420p) and audio (16kHz mono WAV + 48kHz master)."""
    norm_vid = box / "input_norm.mp4"
    aud_16k = box / "audio_16k.wav"
    subprocess.run(
        [
            "ffmpeg", "-v", "error", "-y", "-i", str(raw_vid),
            "-r", str(max(12, min(60, int(fps)))),
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-an", str(norm_vid),
        ],
        check=True,
    )
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-i", str(raw_aud), "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(aud_16k)],
        check=True,
    )
    return norm_vid, aud_16k


def _run_musetalk_job(job: dict[str, Any], box: Path, report: Callable[[str], None]) -> Path:
    """Execute MuseTalk v1.5 or LatentSync v1.6 (+ optional CodeFormer) and return output MP4 path."""
    engine = str(job.get("engine") or "musetalk").strip().lower()
    restore_face = bool(job.get("restore_face", False))
    if _RELEASE_GPU_CB is not None:
        _RELEASE_GPU_CB(engine)
    fps = int(job.get("fps") or 25)
    batch_size = max(1, min(32, int(job.get("batch_size") or 8)))
    bbox_shift = int(job.get("bbox_shift") or 0)
    papercut_mode = bool(job.get("papercut_mode", False))

    raw_vid = box / "source.mp4"
    raw_aud = box / "source_audio.bin"
    norm_vid, aud_16k = _normalize_inputs(box, raw_vid, raw_aud, fps=fps)

    if engine == "latentsync":
        from colab_lipsync_pro import run_latentsync_job

        raw_synced = run_latentsync_job(norm_vid, aud_16k, box / "latentsync_raw.mp4", report)
    else:
        mt_dir = _ensure_musetalk_installed(report)
        out_dir = box / "musetalk_out"
        out_dir.mkdir(parents=True, exist_ok=True)
        cfg_yaml = box / "inference_config.yaml"
        cfg_lines = [
            "task_0:",
            f'  video_path: "{norm_vid}"',
            f'  audio_path: "{aud_16k}"',
            f"  bbox_shift: {bbox_shift}",
        ]
        cfg_yaml.write_text("\n".join(cfg_lines) + "\n", encoding="utf-8")

        cmd = [
            sys.executable, "-m", "scripts.inference",
            "--inference_config", str(cfg_yaml),
            "--result_dir", str(out_dir),
            "--unet_model_path", str(mt_dir / "models" / "musetalkV15" / "unet.pth"),
            "--unet_config", str(mt_dir / "models" / "musetalkV15" / "musetalk.json"),
            "--version", "v15",
            "--fps", str(fps),
            "--batch_size", str(batch_size),
            "--use_float16",
        ]
        if papercut_mode:
            # Gentle cheek/jaw padding preserves stylized 2D/2.5D papercut face outlines.
            cmd.extend(["--left_cheek_width", "60", "--right_cheek_width", "60", "--extra_margin", "12"])

        report(f"กำลังรัน MuseTalk v1.5 (fps={fps}, batch={batch_size}, papercut={papercut_mode})...")
        env = dict(
            os.environ,
            PYTORCH_CUDA_ALLOC_CONF="expandable_segments:True",
            TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD="1",
            PYTHONUNBUFFERED="1",
        )
        proc = subprocess.Popen(
            cmd,
            cwd=str(mt_dir),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        tail_lines: list[str] = []
        pct_re = re.compile(r"(\d{1,3})%\|")
        last_rep = time.monotonic()
        if proc.stdout:
            for line in proc.stdout:
                clean = line.strip()
                if clean:
                    tail_lines.append(clean)
                    if len(tail_lines) > 40:
                        tail_lines.pop(0)
                    m = pct_re.search(clean)
                    if m and (time.monotonic() - last_rep >= 3.0):
                        report(f"MuseTalk v1.5: {clean[:120]}")
                        last_rep = time.monotonic()
        rc = proc.wait()
        if rc != 0:
            err_tail = "\n".join(tail_lines[-15:])[-500:]
            raise RuntimeError(f"MuseTalk inference failed (rc={rc}): {err_tail}")

        mp4s = sorted(out_dir.rglob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
        if not mp4s:
            raise RuntimeError("MuseTalk finished without producing an output .mp4 file")
        raw_synced = mp4s[0]

    if restore_face:
        from colab_lipsync_pro import restore_faces_codeformer

        raw_synced = restore_faces_codeformer(raw_synced, box / "restored.mp4", report)

    final_mp4 = box / "synced.mp4"
    tmp_mp4 = box / f".synced.{uuid.uuid4().hex[:8]}.mp4"
    # Remux original high-quality audio (e.g. ElevenLabs / VoxCPM2) onto the lip-synced video stream.
    subprocess.run(
        [
            "ffmpeg", "-v", "error", "-y",
            "-i", str(raw_synced), "-i", str(raw_aud),
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "copy", "-c:a", "aac", "-ar", "48000", "-b:a", "192k",
            "-shortest", "-movflags", "+faststart", str(tmp_mp4),
        ],
        check=True,
    )
    tmp_mp4.replace(final_mp4)
    _cleanup_job_intermediates(box)
    return final_mp4


def _worker_loop() -> None:
    while True:
        job_id = _Q.get()
        box = LIPSYNC_JOBS_DIR / job_id
        st_path = box / "status.json"
        try:
            job = json.loads((box / "request.json").read_text(encoding="utf-8"))
            started = time.time()

            def report(msg: str) -> None:
                _write_json(st_path, {"id": job_id, "status": "running", "phase": "running", "started_at": started, "detail": msg})
                with _LOCK:
                    _CURRENT.update(job=job_id, phase="running", detail=msg)
                print(f"[musetalk] {msg}", flush=True)

            lock_ctx = _GPU_LOCK if _GPU_LOCK is not None else nullcontext()
            with lock_ctx:
                out_mp4 = _run_musetalk_job(job, box, report)
            elapsed = round(time.time() - started, 2)
            done_eng = "latentsync" if str(job.get("engine") or "").lower() == "latentsync" else "musetalk_1.5"
            _write_json(
                st_path,
                {
                    "id": job_id, "status": "done", "phase": "done", "engine": done_eng,
                    "restore_face": bool(job.get("restore_face", False)),
                    "started_at": started, "elapsed_sec": elapsed,
                    "bytes": out_mp4.stat().st_size, "sha256": _sha256_file(out_mp4), "detail": "เสร็จแล้ว",
                },
            )
        except Exception as exc:
            _write_json(
                st_path,
                {"id": job_id, "status": "failed", "phase": "failed", "error": str(exc)[:400], "detail": str(exc)[:180]},
            )
        finally:
            with _LOCK:
                _CURRENT.update(job=None, phase="ready", detail="")
            _Q.task_done()


def _ensure_worker() -> None:
    global _WORKER_STARTED
    with _LOCK:
        if not _WORKER_STARTED:
            threading.Thread(target=_worker_loop, daemon=True).start()
            _WORKER_STARTED = True


class LipSyncPayload(BaseModel):
    """JSON payload for POST /v1/lipsync."""

    video_b64: str = Field(min_length=1)
    audio_b64: str = Field(min_length=1)
    video_filename: str = "input.mp4"
    audio_filename: str = "speech.wav"
    engine: str = "musetalk"
    restore_face: bool = False
    fps: int = 25
    batch_size: int = 8
    bbox_shift: int = 0
    papercut_mode: bool = False


def build_lipsync_router(
    verify_token: Callable[..., Any],
    release_gpu_cb: Callable[[str], None] | None = None,
    gpu_lock: Any = None,
) -> APIRouter:
    """Create FastAPI router exposing /v1/lipsync endpoints protected by verify_token."""
    global _RELEASE_GPU_CB, _GPU_LOCK
    _RELEASE_GPU_CB = release_gpu_cb
    _GPU_LOCK = gpu_lock
    router = APIRouter(prefix="/v1/lipsync", tags=["lipsync"])

    @router.post("", dependencies=[Depends(verify_token)])
    def submit_lipsync(payload: LipSyncPayload) -> dict[str, Any]:
        vid_bytes = _decode_b64_or_400(payload.video_b64, "video_b64")
        aud_bytes = _decode_b64_or_400(payload.audio_b64, "audio_b64")
        _ensure_worker()
        job_id = uuid.uuid4().hex
        _prune_old_jobs(keep_job_id=job_id)
        box = LIPSYNC_JOBS_DIR / job_id
        box.mkdir(parents=True, exist_ok=True)
        (box / "source.mp4").write_bytes(vid_bytes)
        (box / "source_audio.bin").write_bytes(aud_bytes)
        eng = (payload.engine or "musetalk").strip().lower()
        meta = {
            "id": job_id, "engine": eng, "restore_face": bool(payload.restore_face),
            "fps": payload.fps, "batch_size": payload.batch_size,
            "bbox_shift": payload.bbox_shift, "papercut_mode": payload.papercut_mode,
        }
        _write_json(box / "request.json", meta)
        _write_json(box / "status.json", {"id": job_id, "status": "queued", "phase": "queued", "detail": f"รอคิว {eng}"})
        _Q.put(job_id)
        return {"id": job_id, "status": "queued", "engine": eng}

    @router.get("/{job_id}", dependencies=[Depends(verify_token)])
    def get_lipsync_status(job_id: str) -> dict[str, Any]:
        if not HEX32.fullmatch(job_id):
            raise HTTPException(status_code=400, detail="Invalid job_id")
        st_path = LIPSYNC_JOBS_DIR / job_id / "status.json"
        if not st_path.is_file():
            raise HTTPException(status_code=404, detail="Lip-sync job not found")
        return json.loads(st_path.read_text(encoding="utf-8"))

    @router.get("/{job_id}/video", dependencies=[Depends(verify_token)])
    def download_lipsync_video(job_id: str) -> FileResponse:
        if not HEX32.fullmatch(job_id):
            raise HTTPException(status_code=400, detail="Invalid job_id")
        out_mp4 = LIPSYNC_JOBS_DIR / job_id / "synced.mp4"
        if not out_mp4.is_file():
            raise HTTPException(status_code=404, detail="Lip-synced video not ready")
        return FileResponse(str(out_mp4), media_type="video/mp4", filename=f"lipsync_{job_id[:8]}.mp4")

    return router
