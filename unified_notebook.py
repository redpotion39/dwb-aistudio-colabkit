"""Unified Colab Notebook builder serving both MiniMax H3 video and bdub Thai TTS/ASR over one Tunnel + API_TOKEN."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

H3_ROUTES_CODE = r'''import base64
import binascii
import hashlib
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

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

_WORKER_ROOT = Path(os.environ.get("WORKER_ROOT") or ("/content" if Path("/content").is_dir() else "/workspace/vdolab_worker"))
sys.path.insert(0, str(_WORKER_ROOT / "dwbkit"))

JOBS_DIR = Path("/tmp/h3_tunnel_jobs")
JOBS_DIR.mkdir(parents=True, exist_ok=True)
SAFE_REL = re.compile(r"^(?:assets/[a-f0-9]{64}\.png|audio/[a-f0-9]{64}\.(?:wav|mp3|flac)|video/[a-f0-9]{64}\.mp4|source\.mp4)$")
HEX32 = re.compile(r"^[a-f0-9]{32}$")

_Q: queue.Queue[str] = queue.Queue()
_STATE_LOCK = threading.Lock()
_COMFY_LOCK = threading.Lock()
_COMFY_PROC = None
_COMFY_LOADED = None
_WORKER_STARTED = False
_CURRENT = {"job": None, "detail": "", "phase": "ready"}
_RELEASE_GPU_CB = None
_GPU_LOCK = None
_MAX_RETAINED_H3_JOBS = 6
_H3_JOB_TTL_SEC = 3600.0


def _sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for blk in iter(lambda: fh.read(4 * 1024 * 1024), b""):
            h.update(blk)
    return h.hexdigest()


def _write_json(path: Path, data: dict) -> None:
    tmp = path.with_name(f".{path.name}.{uuid.uuid4().hex[:8]}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def _prune_h3_jobs(keep_job_id: str | None = None) -> None:
    try:
        with _STATE_LOCK:
            active_id = _CURRENT.get("job")
        now = time.time()
        dirs = [p for p in JOBS_DIR.iterdir() if p.is_dir() and HEX32.fullmatch(p.name)]
        dirs.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        for idx, d in enumerate(dirs):
            if d.name in (keep_job_id, active_id):
                continue
            if idx >= _MAX_RETAINED_H3_JOBS or (now - d.stat().st_mtime) > _H3_JOB_TTL_SEC:
                shutil.rmtree(d, ignore_errors=True)
    except Exception:
        pass


def detect_h3_profile() -> tuple[bool, str | None, bool, str]:
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        if out:
            gpu_name = out.splitlines()[0].strip()
            import live_recipe
            try:
                prof = live_recipe.gpu_profile(gpu_name)
                return True, prof, (prof != "t4"), gpu_name
            except ValueError as exc:
                return False, None, False, f"{gpu_name} ({exc})"
    except Exception:
        pass
    return False, None, False, "CPU"


def h3_health_fields() -> dict:
    ok, prof, upscale, _ = detect_h3_profile()
    with _STATE_LOCK:
        cur = dict(_CURRENT)
    ltx_ok = False
    recipes: list[str] = []
    if ok:
        recipes = ["redcraft_redmix_8-t4-preview-v1"] if prof == "t4" else [
            "redcraft_redmix_8-native-v1",
            "redcraft_redmix_8-7plus1-v1",
            "redcraft_redmix_8-draft544-v1",
            "redcraft_redmix_8-finish1088-v1",
            "pi-h3-dwd-v1",
            "h3-x2-stream-v1",
            "relay_vsr_2x",
        ]
        try:
            import ltx25_recipe
            ltx_ok = True
            recipes.extend(list(ltx25_recipe.LTX25_RECIPES))
        except Exception:
            ltx_ok = False
    return {
        "h3_supported": ok,
        "ltx25_supported": ltx_ok,
        "recipes": recipes,
        "h3_gpu": prof,
        "h3_upscale": upscale,
        "h3_phase": cur["phase"],
        "h3_job": cur["job"],
        "h3_detail": cur["detail"],
    }


def release_h3_comfy() -> bool:
    """Terminate idle ComfyUI process so audio/lip-sync models do not OOM on L4/T4."""
    global _COMFY_PROC, _COMFY_LOADED
    with _STATE_LOCK:
        if _CURRENT.get("phase") == "rendering":
            return False
    with _COMFY_LOCK:
        proc = _COMFY_PROC
        if proc is None:
            _COMFY_LOADED = None
            return False
        try:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=15)
                except Exception:
                    proc.kill()
        except Exception:
            pass
        _COMFY_PROC = None
        _COMFY_LOADED = None
    import gc
    gc.collect()
    return True


def _worker_loop() -> None:
    global _COMFY_PROC, _COMFY_LOADED
    import live_recipe
    import live_worker
    import relay
    try:
        import ltx25_recipe
        import ltx25_worker
    except Exception:
        ltx25_recipe = None
        ltx25_worker = None

    while True:
        job_id = _Q.get()
        box = JOBS_DIR / job_id
        st_path = box / "status.json"
        try:
            job = json.loads((box / "request.json").read_text(encoding="utf-8"))
            ok, gpu, _, hw_desc = detect_h3_profile()
            if not ok or not gpu:
                raise RuntimeError(f"H3/LTX-2.5 ต้องการ NVIDIA GPU (พบ {hw_desc})")
            recipe = job["recipe"]
            is_ltx = bool(ltx25_recipe is not None and recipe in ltx25_recipe.LTX25_RECIPES)
            supported = (live_recipe.T4_RECIPE,) if gpu == "t4" else (
                live_recipe.RECIPE,
                live_recipe.SEVEN_PLUS_ONE_RECIPE,
                live_recipe.DRAFT_544_RECIPE,
                live_recipe.FINISH_1088_RECIPE,
                live_recipe.PI_H3_DWD_RECIPE,
                live_recipe.H3_X2_STREAM_RECIPE,
                relay.RECIPE,
            )
            if not is_ltx and recipe not in supported:
                raise RuntimeError("เทคนี้ใช้ workflow คนละ GPU กับ runtime ปัจจุบัน")
            label_map = {
                relay.RECIPE: "RelayVSR 2×",
                live_recipe.T4_RECIPE: "RedCraft H3 · T4",
                live_recipe.SEVEN_PLUS_ONE_RECIPE: "RedCraft H3 · 7+1 1080p",
                live_recipe.DRAFT_544_RECIPE: "RedCraft H3 · Draft 544p (Save Latent / Longtake)",
                live_recipe.FINISH_1088_RECIPE: "RedCraft H3 · Finish 1088p (2K Refiner)",
                live_recipe.PI_H3_DWD_RECIPE: "pi-H3 2-Step DWD (Fast Draft)",
                live_recipe.H3_X2_STREAM_RECIPE: "MiniMax H3 · X2 Stream 1088p",
                live_recipe.RECIPE: "RedCraft H3",
                "ltx25-msr-fast-v1": "LTX-2.5 MSR Fast",
                "ltx25-msr-hq-v1": "LTX-2.5 MSR HQ",
            }
            label = label_map.get(recipe, recipe)
            started_at = time.time()
            st = {"id": job_id, "status": "running", "phase": "rendering", "gpu": gpu, "started_at": started_at, "detail": f"เตรียม {label}"}
            _write_json(st_path, st)
            with _STATE_LOCK:
                _CURRENT.update(job=job_id, phase="rendering", detail=st["detail"])

            def report(msg: str) -> None:
                st["detail"] = msg
                _write_json(st_path, st)
                with _STATE_LOCK:
                    _CURRENT.update(job=job_id, phase="rendering", detail=msg)
                print(f"[h3] {msg}", flush=True)

            lock_ctx = _GPU_LOCK if _GPU_LOCK is not None else nullcontext()
            with lock_ctx:
                if _RELEASE_GPU_CB is not None:
                    _RELEASE_GPU_CB("h3")
                before = time.monotonic()
                with _STATE_LOCK:
                    cur_proc = _COMFY_PROC
                    cur_loaded = _COMFY_LOADED
                target_slot = "ltx25" if is_ltx else recipe
                if cur_loaded != target_slot or (cur_proc is not None and cur_proc.poll() is not None):
                    report(f"เตรียม {label} · {job.get('shot', '')}")
                    if cur_proc is not None:
                        try:
                            cur_proc.terminate()
                            cur_proc.wait(timeout=60)
                        except Exception:
                            try:
                                cur_proc.kill()
                            except Exception:
                                pass
                    if is_ltx:
                        ltx_tier = ltx25_recipe.gpu_profile(hw_desc)
                        ltx25_worker.ensure_ltx25_setup(progress_cb=lambda d: report(f"{label} · {d}"))
                        new_proc = ltx25_worker.start_comfy(ltx_tier, lambda d: report(f"{label} · {d}"))
                    else:
                        live_worker.install_comfy(recipe)
                        new_proc = live_worker.setup(lambda d: report(f"{label} · {d}"), recipe)
                    with _STATE_LOCK:
                        _COMFY_PROC = new_proc
                        _COMFY_LOADED = target_slot
                run_start = time.monotonic()
                prep_sec = round(run_start - before, 2)
                if is_ltx:
                    report(f"กำลังสร้างวิดีโอ LTX-2.5 · {job.get('shot', '')}")
                    movie = ltx25_worker.render_job(job, box, ltx25_recipe.gpu_profile(hw_desc))
                elif recipe == relay.RECIPE:
                    movie = relay.upscale(job, box, live_worker.COMFY, live_worker.run_graph, report)
                else:
                    report(f"กำลังสร้างวิดีโอ H3 · {job.get('shot', '')}")
                    movie = live_worker.render(job, box)
                proc_sec = round(time.monotonic() - run_start, 2)
                with _STATE_LOCK:
                    _CURRENT.update(phase="finalizing", detail="กำลังตรวจไฟล์ MP4...")
            probe = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "json", str(movie)])
            streams = [s["codec_type"] for s in json.loads(probe)["streams"]]
            require_audio = bool((job.get("raw") or {}).get("ai_audio", True))
            required_streams = {"audio", "video"} if require_audio else {"video"}
            if not required_streams.issubset(streams):
                raise ValueError("MP4 ขาดภาพหรือเสียงจากวิดีโอ")
            part = box / "movie.mp4.part"
            shutil.copyfile(movie, part)
            out_mp4 = box / "movie.mp4"
            part.replace(out_mp4)
            try:
                mirror_dir = _WORKER_ROOT / "outputs" / "videos"
                mirror_dir.mkdir(parents=True, exist_ok=True)
                shutil.copy2(out_mp4, mirror_dir / f"{job.get('shot') or job_id[:8]}_{job_id[:6]}.mp4")
            except Exception:
                pass
            _write_json(st_path, {
                "id": job_id, "status": "done", "phase": "done", "gpu": gpu, "started_at": started_at,
                "prepare_seconds": prep_sec, "process_seconds": proc_sec, "render_seconds": proc_sec,
                "render_finished_at": time.time(), "bytes": out_mp4.stat().st_size,
                "sha256": _sha256_file(out_mp4), "streams": streams, "detail": "เสร็จแล้ว",
            })
        except Exception as exc:
            _write_json(st_path, {"id": job_id, "status": "failed", "phase": "failed", "error": str(exc)[:300], "detail": str(exc)[:180]})
        finally:
            with _STATE_LOCK:
                _CURRENT.update(job=None, phase="ready", detail="")
            _Q.task_done()


def _ensure_worker() -> None:
    global _WORKER_STARTED
    with _STATE_LOCK:
        if not _WORKER_STARTED:
            threading.Thread(target=_worker_loop, daemon=True).start()
            _WORKER_STARTED = True


class H3JobBody(BaseModel):
    id: str
    session: str = ""
    shot: str = ""
    take: int = 1
    version: int = 1
    recipe: str
    seed: int | None = None
    raw: dict | None = None
    source: str | None = None
    source_sha256: str | None = None
    files: dict[str, str] = Field(default_factory=dict)


def build_h3_router(verify_token, release_gpu_cb=None, gpu_lock=None) -> APIRouter:
    global _RELEASE_GPU_CB, _GPU_LOCK
    _RELEASE_GPU_CB = release_gpu_cb
    _GPU_LOCK = gpu_lock
    router = APIRouter(prefix="/v1/h3", dependencies=[Depends(verify_token)])

    @router.post("/jobs")
    def submit_h3_job(body: H3JobBody):
        if not HEX32.fullmatch(body.id):
            raise HTTPException(status_code=400, detail="Invalid 32-hex job id")
        _prune_h3_jobs(keep_job_id=body.id)
        box = JOBS_DIR / body.id
        st_path = box / "status.json"
        if st_path.is_file():
            return json.loads(st_path.read_text(encoding="utf-8"))
        box.mkdir(parents=True, exist_ok=True)
        for rel, b64 in body.files.items():
            if not SAFE_REL.fullmatch(rel):
                raise HTTPException(status_code=400, detail=f"Invalid asset path: {rel}")
            try:
                raw = base64.b64decode(b64, validate=True)
            except (binascii.Error, ValueError) as exc:
                raise HTTPException(status_code=400, detail=f"Invalid base64 for {rel}: {exc}") from exc
            dest = box / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            if (rel.startswith("assets/") or rel.startswith("audio/") or rel.startswith("video/")) and _sha256_bytes(raw) != dest.stem:
                raise HTTPException(status_code=400, detail=f"Checksum mismatch for {rel}")
            if rel == "source.mp4" and body.source_sha256 and _sha256_bytes(raw) != body.source_sha256:
                raise HTTPException(status_code=400, detail="Source MP4 checksum mismatch")
            dest.write_bytes(raw)
        req_data = body.model_dump(exclude={"files"})
        _write_json(box / "request.json", req_data)
        st = {"id": body.id, "status": "queued", "phase": "queued", "detail": "เข้าคิวใน Colab"}
        _write_json(st_path, st)
        _ensure_worker()
        _Q.put(body.id)
        return st

    @router.get("/jobs/{job_id}")
    def get_h3_job(job_id: str):
        if not HEX32.fullmatch(job_id):
            raise HTTPException(status_code=400, detail="Invalid job id")
        st_path = JOBS_DIR / job_id / "status.json"
        if not st_path.is_file():
            raise HTTPException(status_code=404, detail="H3 job not found")
        return json.loads(st_path.read_text(encoding="utf-8"))

    @router.get("/jobs/{job_id}/movie")
    def download_h3_movie(job_id: str):
        if not HEX32.fullmatch(job_id):
            raise HTTPException(status_code=400, detail="Invalid job id")
        mp4 = JOBS_DIR / job_id / "movie.mp4"
        if not mp4.is_file():
            raise HTTPException(status_code=404, detail="Movie not ready")
        return FileResponse(path=str(mp4), media_type="video/mp4", filename=f"{job_id}.mp4")

    return router
'''

UNIFIED_SERVER_CODE = r'''import base64
import binascii
import hashlib
import importlib.util
import io
import os
import re
import secrets
import subprocess
import sys
import tempfile
import threading
import wave
from pathlib import Path

import numpy as np
import soundfile as sf
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

try:
    from colab_ext_helpers import clear_ext_models, run_indextts2_tts, run_roformer_stems, run_voxcpm2_tts, run_whisperx_asr
except ImportError:
    def clear_ext_models(keep: str = "") -> None:
        return None

    def run_indextts2_tts(**_kw):
        raise HTTPException(status_code=501, detail="colab_ext_helpers not installed")

    def run_voxcpm2_tts(**_kw):
        raise HTTPException(status_code=501, detail="colab_ext_helpers not installed")

    def run_roformer_stems(*_a, **_kw):
        raise RuntimeError("colab_ext_helpers not installed")

    def run_whisperx_asr(*_a, **_kw):
        raise RuntimeError("colab_ext_helpers not installed")

try:
    from colab_lipsync_routes import build_lipsync_router, lipsync_health_fields
except ImportError:
    build_lipsync_router = None

    def lipsync_health_fields() -> dict:
        return {"lipsync_supported": False}

try:
    from colab_media_routes import build_media_router, media_health_fields
except ImportError:
    build_media_router = None

    def media_health_fields() -> dict:
        return {"bgm_gen_supported": False, "sfx_supported": False, "foley_supported": False, "enhance_supported": False}

try:
    from h3_tunnel_routes import build_h3_router, h3_health_fields, release_h3_comfy
except ImportError:
    build_h3_router = None

    def h3_health_fields() -> dict:
        return {"h3_supported": False}

    def release_h3_comfy() -> None:
        return None

try:
    from colab_image_routes import build_image_router, image_health_fields, release_qwen_comfy
except ImportError:
    build_image_router = None

    def image_health_fields() -> dict:
        return {"qwen_image_supported": False, "qwen_edit_supported": False}

    def release_qwen_comfy() -> None:
        return None

try:
    from colab_dashboard_routes import build_dashboard_router, dashboard_health_fields
except ImportError:
    build_dashboard_router = None

    def dashboard_health_fields() -> dict:
        return {"dashboard_supported": False}

API_TOKEN = os.environ.get("BDUB_API_TOKEN", "").strip()
REF_DIR = Path("/tmp/bdub_refs")
REF_DIR.mkdir(parents=True, exist_ok=True)
_ASR_MODEL, _STEM_SESSION, _STEM_CFG = None, None, None
_GPU_LOCK = threading.RLock()


def _decode_b64_or_400(raw_b64: str, field_name: str) -> bytes:
    try:
        return base64.b64decode(raw_b64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(status_code=400, detail=f"Invalid base64 in {field_name}: {exc}") from exc


def _release_gpu_models(keep: str = "") -> None:
    """Evict competing GPU models before loading heavy T4 workloads (MuseTalk/VoxCPM2/IndexTTS-2/RoFormer/WhisperX/H3)."""
    global _ASR_MODEL, _STEM_SESSION
    import gc
    if keep != "h3":
        release_h3_comfy()
    if keep != "asr":
        _ASR_MODEL = None
    if keep != "mdx":
        _STEM_SESSION = None
    if keep != "h3":
        release_h3_comfy()
    if keep != "qwen_image":
        release_qwen_comfy()
    clear_ext_models(keep=keep)
    gc.collect()
    try:
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass


def detect_hardware():
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        if out:
            return "cuda", out.splitlines()[0].strip()
    except Exception:
        pass
    return "cpu", "CPU (test mode)"


def _preload_nvidia_cu12_libs():
    import ctypes
    import site

    roots = []
    try:
        roots.extend(site.getsitepackages())
    except Exception:
        pass
    try:
        roots.append(site.getusersitepackages())
    except Exception:
        pass
    lib_dirs = []
    so_files = []
    for root in roots:
        for sub in ("nvidia/cublas/lib", "nvidia/cudnn/lib"):
            d = Path(root) / sub
            if d.is_dir():
                ds = str(d)
                if ds not in lib_dirs:
                    lib_dirs.append(ds)
                so_files.extend(sorted(d.glob("libcublas*.so.12*")))
                so_files.extend(sorted(d.glob("libcudnn*.so*")))
    if lib_dirs:
        cur = os.environ.get("LD_LIBRARY_PATH", "")
        parts = [p for p in cur.split(":") if p]
        for ds in lib_dirs:
            if ds not in parts:
                parts.insert(0, ds)
        os.environ["LD_LIBRARY_PATH"] = ":".join(parts)
    for so_path in so_files:
        try:
            ctypes.CDLL(str(so_path), mode=ctypes.RTLD_GLOBAL)
        except Exception:
            pass


def get_asr(force_cpu: bool = False):
    global _ASR_MODEL
    if _ASR_MODEL is None or force_cpu:
        dev, _ = ("cpu", "CPU fallback") if force_cpu else detect_hardware()
        if dev == "cuda":
            _preload_nvidia_cu12_libs()
        from faster_whisper import WhisperModel
        if dev == "cuda":
            try:
                _ASR_MODEL = WhisperModel("Vinxscribe/biodatlab-whisper-th-large-v3-faster", device="cuda", compute_type="float16")
            except Exception:
                _ASR_MODEL = WhisperModel("large-v3-turbo", device="cuda", compute_type="float16")
        else:
            _ASR_MODEL = WhisperModel("small", device="cpu", compute_type="int8")
    return _ASR_MODEL


def _transcribe_safe(audio_arr, **kwargs):
    try:
        segs, info = get_asr().transcribe(audio_arr, **kwargs)
        return list(segs), info
    except RuntimeError as exc:
        if any(k in str(exc).lower() for k in ("libcublas", "libcudnn", "cuda", "cublas")):
            segs, info = get_asr(force_cpu=True).transcribe(audio_arr, **kwargs)
            return list(segs), info
        raise


def to_48k_mono_wav(src: Path, dst: Path) -> Path:
    proc = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(dst)], capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr)
    return dst


def _decode_16k_mono_f32(path: Path) -> np.ndarray:
    proc = subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-i", str(path), "-ar", "16000", "-ac", "1", "-f", "f32le", "pipe:1"],
        capture_output=True, check=False,
    )
    if proc.returncode != 0 or not proc.stdout:
        raise RuntimeError(f"ffmpeg 16k decode failed: {proc.stderr.decode(errors='ignore')}")
    return np.frombuffer(proc.stdout, dtype=np.float32).copy()


def _get_stem_session():
    global _STEM_SESSION, _STEM_CFG
    if _STEM_SESSION is not None and _STEM_CFG is not None:
        return _STEM_SESSION, _STEM_CFG
    import json as _json
    import urllib.request as _ureq
    try:
        import onnxruntime as ort
    except ImportError:
        dev, _ = detect_hardware()
        pkg = "onnxruntime-gpu" if dev == "cuda" else "onnxruntime"
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", pkg], check=True)
        import onnxruntime as ort
    mdir = Path("/tmp/bdub_models")
    mdir.mkdir(parents=True, exist_ok=True)
    onnx_p = mdir / "UVR-MDX-NET-Inst_HQ_3.onnx"
    if not onnx_p.is_file() or onnx_p.stat().st_size < 10_000_000:
        _ureq.urlretrieve("https://huggingface.co/Blane187/all_public_uvr_models/resolve/main/UVR-MDX-NET-Inst_HQ_3.onnx", onnx_p)
    h = hashlib.md5(onnx_p.read_bytes()).hexdigest()
    meta_p = mdir / "model_data_new.json"
    if not meta_p.is_file():
        _ureq.urlretrieve("https://raw.githubusercontent.com/TRvlvr/application_data/main/mdx_model_data/model_data_new.json", meta_p)
    all_meta = _json.loads(meta_p.read_text(encoding="utf-8"))
    info = all_meta.get(h, {})
    _STEM_CFG = {
        "n_fft": int(info.get("mdx_n_fft_scale_set", 6144)),
        "dim_f": int(info.get("mdx_dim_f_set", 3072)),
        "dim_t": int(2 ** int(info.get("mdx_dim_t_set", 8))),
        "compensate": float(info.get("compensate", 1.035)),
        "primary_stem": str(info.get("primary_stem", "Instrumental")),
    }
    provs = ["CUDAExecutionProvider", "CPUExecutionProvider"] if "CUDAExecutionProvider" in ort.get_available_providers() else ["CPUExecutionProvider"]
    _STEM_SESSION = ort.InferenceSession(str(onnx_p), providers=provs)
    return _STEM_SESSION, _STEM_CFG


def _run_mdx_stems(audio_bytes: bytes, filename: str) -> dict:
    import torch
    sess, cfg = _get_stem_session()
    with tempfile.TemporaryDirectory() as td:
        inp = Path(td) / (Path(filename).name or "mix.wav")
        inp.write_bytes(audio_bytes)
        p44 = subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-i", str(inp), "-ar", "44100", "-ac", "2", "-f", "f32le", "pipe:1"],
            capture_output=True, check=False,
        )
        if p44.returncode != 0 or not p44.stdout:
            raise RuntimeError(f"ffmpeg 44k decode failed: {p44.stderr.decode(errors='ignore')}")
        pcm = np.frombuffer(p44.stdout, dtype=np.float32).reshape(-1, 2).T.copy()
        n_samp = pcm.shape[1]
        n_fft, dim_f, dim_t, hop = cfg["n_fft"], cfg["dim_f"], cfg["dim_t"], 1024
        win = torch.hann_window(n_fft)
        spec = torch.stft(torch.from_numpy(pcm), n_fft=n_fft, hop_length=hop, window=win, return_complex=True).numpy()
        n_bins, n_frames = spec.shape[1], spec.shape[2]
        max_bins = min(dim_f, n_bins)
        step = max(1, dim_t // 2)
        pad_f = max(dim_t - n_frames, 0)
        if n_frames > dim_t and (n_frames - dim_t) % step:
            pad_f = step - ((n_frames - dim_t) % step)
        pspec = np.pad(spec, ((0, 0), (0, 0), (0, pad_f))) if pad_f > 0 else spec
        tot = pspec.shape[2]
        acc = np.zeros_like(pspec, dtype=np.complex64)
        wacc = np.zeros(tot, dtype=np.float32)
        half = dim_t // 2
        taper = np.concatenate([np.linspace(0.05, 1.0, half, dtype=np.float32), np.linspace(1.0, 0.05, dim_t - half, dtype=np.float32)])
        iname = sess.get_inputs()[0].name
        for st in range(0, tot - dim_t + 1, step):
            chk = pspec[:, :max_bins, st : st + dim_t]
            ten = np.zeros((1, 4, dim_f, dim_t), dtype=np.float32)
            ten[0, 0, :max_bins, :], ten[0, 1, :max_bins, :] = chk[0].real, chk[0].imag
            ten[0, 2, :max_bins, :], ten[0, 3, :max_bins, :] = chk[1].real, chk[1].imag
            pred = sess.run(None, {iname: ten})[0]
            pc = np.stack([pred[0, 0, :max_bins, :] + 1j * pred[0, 1, :max_bins, :], pred[0, 2, :max_bins, :] + 1j * pred[0, 3, :max_bins, :]], axis=0).astype(np.complex64)
            acc[:, :max_bins, st : st + dim_t] += pc * taper[None, None, :]
            wacc[st : st + dim_t] += taper
        acc /= np.maximum(wacc, 1e-6)[None, None, :]
        pred_wav = torch.istft(torch.from_numpy(acc[:, :, :n_frames]), n_fft=n_fft, hop_length=hop, window=win, length=n_samp).numpy()
        if cfg["primary_stem"].lower() == "vocals":
            voc = np.clip(pred_wav * cfg["compensate"], -1.0, 1.0)
            me = np.clip(pcm - voc, -1.0, 1.0)
        else:
            me = np.clip(pred_wav * cfg["compensate"], -1.0, 1.0)
            voc = np.clip(pcm - me, -1.0, 1.0)
        me_p, voc_p = Path(td) / "me48.wav", Path(td) / "voc16.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", "44100", "-ac", "2", "-i", "pipe:0", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(me_p)], input=me.T.astype(np.float32).tobytes(), check=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", "44100", "-ac", "2", "-i", "pipe:0", "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(voc_p)], input=voc.T.astype(np.float32).tobytes(), check=True)
        rms = lambda a: round(float(20.0 * np.log10(max(float(np.sqrt(np.mean(a * a))), 1e-7))), 2)
        return {
            "me_48k_wav_b64": base64.b64encode(me_p.read_bytes()).decode("ascii"),
            "vocals_16k_wav_b64": base64.b64encode(voc_p.read_bytes()).decode("ascii"),
            "shot_dur_sec": round(n_samp / 44100.0, 4),
            "me_rms_db": rms(me),
            "vocals_rms_db": rms(voc),
            "provider": "colab_mdx_" + ("cuda" if "CUDAExecutionProvider" in sess.get_providers() else "cpu"),
        }


def wav_duration(wav_bytes: bytes) -> float:
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        return round(wf.getnframes() / float(wf.getframerate()), 4)


def compute_cer(expected: str, actual: str) -> float:
    norm = lambda s: re.sub(r"[\s/.,!?\"'()\-:;…]+", "", s).lower()
    exp, act = norm(expected), norm(actual)
    if not exp:
        return 0.0 if not act else 1.0
    prev = list(range(len(act) + 1))
    for i, ca in enumerate(exp, start=1):
        curr = [i]
        for j, cb in enumerate(act, start=1):
            curr.append(min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + (0 if ca == cb else 1)))
        prev = curr
    return round(prev[-1] / len(exp), 4)


def verify_token(
    x_bdub_token: str | None = Header(default=None, alias="X-BDUB-Token"),
    authorization: str | None = Header(default=None, alias="Authorization"),
):
    supplied = x_bdub_token or ""
    if not supplied and authorization and authorization.lower().startswith("bearer "):
        supplied = authorization[7:].strip()
    if API_TOKEN and (not supplied or not secrets.compare_digest(supplied, API_TOKEN)):
        raise HTTPException(status_code=401, detail="Invalid or missing API token")


class TTSBody(BaseModel):
    text: str = Field(min_length=1)
    voice_id: str = "narrator"
    ref_audio_b64: str | None = None
    ref_text: str = ""
    model_version: str = "v1"
    speed: float = 1.0
    step: int = 32
    cfg: float = 2.0
    align_words: bool = True
    edge_voice: str | None = None
    engine: str = "voxcpm2"
    emo_audio_b64: str | None = None
    emo_vector: list[float] | None = None
    emo_text: str = ""
    target_duration_sec: float | None = None
    voxcpm_cfg: float | None = None
    voxcpm_steps: int | None = None
    voxcpm_instruct: str = ""
    voxcpm_lora_path: str | None = None


class ASRBody(BaseModel):
    audio_b64: str = Field(min_length=1)
    filename: str = "audio.wav"
    language: str = "th"
    expected_text: str | None = None
    diarize: bool = False
    min_speakers: int | None = None
    max_speakers: int | None = None


class StemsBody(BaseModel):
    audio_b64: str = Field(min_length=1)
    filename: str = "mix.wav"
    engine: str = "auto"


app = FastAPI(title="bdub + H3 + LTX-2.5 + Qwen Image Unified Worker")
if build_h3_router is not None:
    app.include_router(build_h3_router(verify_token, _release_gpu_models, _GPU_LOCK))
if build_image_router is not None:
    app.include_router(build_image_router(verify_token, _release_gpu_models, _GPU_LOCK))
if build_lipsync_router is not None:
    app.include_router(build_lipsync_router(verify_token, _release_gpu_models, _GPU_LOCK))
if build_media_router is not None:
    app.include_router(build_media_router(verify_token, _release_gpu_models, _GPU_LOCK))
if build_dashboard_router is not None:
    def _collect_queue_jobs() -> list[dict]:
        items: list[dict] = []
        now = time.time()
        try:
            for d in JOBS_DIR.iterdir():
                if not d.is_dir() or not HEX32.fullmatch(d.name):
                    continue
                st_p = d / "status.json"
                if not st_p.is_file():
                    continue
                st = json.loads(st_p.read_text(encoding="utf-8"))
                req_p = d / "request.json"
                req = json.loads(req_p.read_text(encoding="utf-8")) if req_p.is_file() else {}
                started = st.get("started_at")
                elapsed = st.get("elapsed_sec") or st.get("process_seconds") or (round(now - float(started), 1) if started and st.get("status") in ("running", "rendering") else None)
                items.append({
                    "id": d.name,
                    "kind": "H3",
                    "shot": str(req.get("shot") or d.name[:8]),
                    "recipe": str(req.get("recipe") or ""),
                    "status": str(st.get("status") or "unknown"),
                    "detail": str(st.get("detail") or st.get("error") or ""),
                    "elapsed_sec": elapsed,
                    "bytes": int(st.get("bytes") or 0),
                    "mtime": float(st_p.stat().st_mtime),
                })
        except Exception:
            pass
        order = {"running": 0, "rendering": 0, "queued": 1, "done": 2, "failed": 3}
        items.sort(key=lambda x: (order.get(x["status"], 4), -x["mtime"]))
        return items[:25]

    def _dash_live_status() -> dict:
        return {
            **h3_health_fields(),
            **lipsync_health_fields(),
            **image_health_fields(),
            **media_health_fields(),
            "queue_jobs": _collect_queue_jobs(),
        }
    app.include_router(build_dashboard_router(verify_token, gpu_lock=_GPU_LOCK, release_gpu_cb=_release_gpu_models, status_cb=_dash_live_status))


@app.get("/health")
def health():
    dev, hw = detect_hardware()
    roformer_ok = importlib.util.find_spec("audio_separator") is not None
    whisperx_ok = importlib.util.find_spec("whisperx") is not None
    return {
        "status": "ok", "worker_version": "v2.5.0", "tts_provider": "voxcpm2", "asr_provider": "faster_whisper",
        "indextts2_supported": True, "voxcpm2_supported": True, "stems_supported": True,
        "roformer_supported": roformer_ok, "whisperx_supported": whisperx_ok,
        "device": dev, "gpu": hw, "auth_required": bool(API_TOKEN),
        **h3_health_fields(), **image_health_fields(), **lipsync_health_fields(),
        **media_health_fields(), **dashboard_health_fields(),
    }


@app.post("/v1/tts", dependencies=[Depends(verify_token)])
def tts_endpoint(body: TTSBody):
    eng = (body.engine or "voxcpm2").strip().lower()
    with _GPU_LOCK:
        if eng == "indextts2":
            return run_indextts2_tts(
                text=body.text,
                ref_audio_b64=body.ref_audio_b64,
                emo_audio_b64=body.emo_audio_b64,
                emo_vector=body.emo_vector,
                emo_text=body.emo_text,
                target_duration_sec=body.target_duration_sec,
                release_gpu_cb=_release_gpu_models,
            )
        return run_voxcpm2_tts(
            text=body.text,
            ref_audio_b64=body.ref_audio_b64,
            ref_text=body.ref_text,
            voxcpm_cfg=body.voxcpm_cfg if body.voxcpm_cfg is not None else body.cfg,
            voxcpm_steps=body.voxcpm_steps if body.voxcpm_steps is not None else 10,
            voxcpm_instruct=body.voxcpm_instruct,
            voxcpm_lora_path=body.voxcpm_lora_path,
            release_gpu_cb=_release_gpu_models,
        )


@app.post("/v1/asr", dependencies=[Depends(verify_token)])
def asr_endpoint(body: ASRBody):
    audio_bytes = _decode_b64_or_400(body.audio_b64, "audio_b64")
    with _GPU_LOCK:
        if body.diarize:
            try:
                wx = run_whisperx_asr(
                    audio_bytes,
                    filename=body.filename,
                    language=body.language,
                    diarize=True,
                    min_speakers=body.min_speakers,
                    max_speakers=body.max_speakers,
                    release_gpu_cb=_release_gpu_models,
                )
                cer = compute_cer(body.expected_text, wx["text"]) if body.expected_text is not None else None
                decision = None if cer is None else ("keep_native" if wx["text"] and cer <= 0.18 else "dub_recommended")
                return {**wx, "cer": cer, "decision": decision}
            except Exception as exc:
                print(f"[warn] whisperx fallback to faster-whisper: {exc}", flush=True)
        suffix = Path(body.filename).suffix or ".wav"
        with tempfile.TemporaryDirectory() as td:
            inp = Path(td) / f"in{suffix}"
            inp.write_bytes(audio_bytes)
            seg_iter, info = _transcribe_safe(_decode_16k_mono_f32(inp), language=body.language or None, beam_size=5, word_timestamps=True, vad_filter=True)
            segments, word_timings, texts = [], [], []
            for seg in seg_iter:
                t = (seg.text or "").strip()
                if t:
                    texts.append(t)
                    segments.append({"text": t, "start": round(float(seg.start), 3), "end": round(float(seg.end), 3)})
                for w in getattr(seg, "words", None) or []:
                    wt = (w.word or "").strip()
                    if wt:
                        word_timings.append({"text": wt, "start": round(float(w.start), 3), "end": round(max(float(w.start) + 0.02, float(w.end)), 3)})
    full_text = " ".join(texts).strip()
    cer = compute_cer(body.expected_text, full_text) if body.expected_text is not None else None
    decision = None if cer is None else ("keep_native" if full_text and cer <= 0.18 else "dub_recommended")
    return {"text": full_text, "language": getattr(info, "language", body.language), "segments": segments, "word_timings": word_timings, "cer": cer, "decision": decision}


@app.post("/v1/stems", dependencies=[Depends(verify_token)])
def stems_endpoint(body: StemsBody):
    raw_bytes = _decode_b64_or_400(body.audio_b64, "audio_b64")
    eng = (body.engine or "auto").strip().lower()
    with _GPU_LOCK:
        if eng in ("auto", "roformer"):
            try:
                return run_roformer_stems(raw_bytes, body.filename, release_gpu_cb=_release_gpu_models)
            except Exception as exc:
                if eng == "roformer":
                    raise HTTPException(status_code=500, detail=f"BS-RoFormer failed: {exc}") from exc
                print(f"[warn] roformer fallback to mdx: {exc}", flush=True)
        return _run_mdx_stems(raw_bytes, body.filename)
'''

TUNNEL_LAUNCHER_CODE = r'''#@title 🚀 Start Unified Worker + Tunnel (Cloudflare / Vast.ai)
TUNNEL_PROVIDER = "cloudflare" #@param ["cloudflare", "auto", "direct", "ngrok", "pinggy", "localhost.run"]
HF_TOKEN = "" #@param {type:"string"}
CF_TUNNEL_TOKEN = "" #@param {type:"string"}
CF_TUNNEL_URL = "" #@param {type:"string"}
NGROK_AUTHTOKEN = "" #@param {type:"string"}
NGROK_DOMAIN = "" #@param {type:"string"}
PRELOAD_VOXCPM2 = True #@param {type:"boolean"}

import json
import os
import queue
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

os.environ.setdefault("HF_HUB_ENABLE_HF_TRANSFER", "1")
os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")
os.environ.setdefault("TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD", "1")

_hf_root = Path(os.environ.get("WORKER_ROOT") or ("/content" if Path("/content").is_dir() else "/workspace/vdolab_worker"))
_hf_root.mkdir(parents=True, exist_ok=True)
_hf_tok = (HF_TOKEN or os.environ.get("HF_TOKEN") or os.environ.get("HUGGING_FACE_HUB_TOKEN") or "").strip()
if not _hf_tok:
    try:
        from google.colab import userdata
        _hf_tok = (userdata.get("HF_TOKEN") or "").strip()
    except Exception:
        pass
if not _hf_tok and (_hf_root / ".hf_token").is_file():
    try:
        _hf_tok = (_hf_root / ".hf_token").read_text(encoding="utf-8").strip()
    except Exception:
        pass
if _hf_tok:
    os.environ["HF_TOKEN"] = _hf_tok
    os.environ["HUGGING_FACE_HUB_TOKEN"] = _hf_tok
    try:
        (_hf_root / ".hf_token").write_text(_hf_tok + "\n", encoding="utf-8")
        os.chmod(_hf_root / ".hf_token", 0o600)
    except Exception:
        pass
    print("[HF] HF_TOKEN configured (authenticated high-speed downloads enabled).", flush=True)

if PRELOAD_VOXCPM2:
    try:
        from huggingface_hub import snapshot_download
        print("Preloading openbmb/VoxCPM2 weights (first run only, avoids first-request timeout)...", flush=True)
        snapshot_download(repo_id=os.environ.get("VOXCPM_MODEL_ID", "openbmb/VoxCPM2"))
    except Exception as _exc:
        print(f"[warn] VoxCPM2 preload skipped: {_exc}", flush=True)

subprocess.run(["pkill", "-f", "bdub_colab_server:app"], stderr=subprocess.DEVNULL)
subprocess.run(["pkill", "-f", "cloudflared tunnel"], stderr=subprocess.DEVNULL)
subprocess.run(["pkill", "-f", "nokey@localhost.run"], stderr=subprocess.DEVNULL)
subprocess.run(["pkill", "-f", "a.pinggy.io"], stderr=subprocess.DEVNULL)
subprocess.run(["pkill", "-f", "serveo.net"], stderr=subprocess.DEVNULL)
subprocess.run(["pkill", "-f", "localtunnel"], stderr=subprocess.DEVNULL)
subprocess.run(["pkill", "-f", "ngrok"], stderr=subprocess.DEVNULL)

cf_found = shutil.which("cloudflared")
cf_bin = Path(cf_found) if cf_found else Path("/usr/local/bin/cloudflared")
cf_download_err = None
if not cf_bin.is_file() or cf_bin.stat().st_size < 1_000_000:
    cf_bin = Path("/usr/local/bin/cloudflared")
    cf_url_bin = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64"
    try:
        subprocess.run(
            ["curl", "-fsSL", "--retry", "3", "--retry-delay", "2", "-o", str(cf_bin), cf_url_bin],
            check=True,
        )
        cf_bin.chmod(0o755)
    except Exception as exc:
        try:
            urllib.request.urlretrieve(cf_url_bin, str(cf_bin))
            cf_bin.chmod(0o755)
        except Exception as exc2:
            cf_download_err = f"cloudflared download failed: {exc} / {exc2}"
else:
    try:
        cf_bin.chmod(0o755)
    except Exception:
        pass

WORKER_ROOT = Path(os.environ.get("WORKER_ROOT") or ("/content" if Path("/content").is_dir() else "/workspace/vdolab_worker"))
WORKER_ROOT.mkdir(parents=True, exist_ok=True)
token = (os.environ.get("BDUB_API_TOKEN") or "").strip() or secrets.token_urlsafe(24)
(WORKER_ROOT / ".api_token").write_text(token + "\n", encoding="utf-8")
WORKER_HOST = os.environ.get("WORKER_HOST", "0.0.0.0")
WORKER_PORT = os.environ.get("WORKER_PORT", "8765")
env = dict(
    os.environ,
    BDUB_API_TOKEN=token,
    WORKER_ROOT=str(WORKER_ROOT),
    PYTHONPATH=f"{WORKER_ROOT}:{WORKER_ROOT / 'dwbkit'}",
    TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD="1",
    PYTORCH_CUDA_ALLOC_CONF="expandable_segments:True",
)
import site as _site
_nv_roots = []
try:
    _nv_roots.extend(_site.getsitepackages())
except Exception:
    pass
try:
    _nv_roots.append(_site.getusersitepackages())
except Exception:
    pass
_nv_libs = []
for _r in _nv_roots:
    _nv_base = Path(_r) / "nvidia"
    if _nv_base.is_dir():
        for _ld in sorted(_nv_base.glob("*/lib")):
            if _ld.is_dir() and str(_ld) not in _nv_libs:
                _nv_libs.append(str(_ld))
if _nv_libs:
    _cur_ld = [p for p in env.get("LD_LIBRARY_PATH", "").split(":") if p]
    env["LD_LIBRARY_PATH"] = ":".join(_nv_libs + [p for p in _cur_ld if p not in _nv_libs])
uvicorn_proc = subprocess.Popen(
    [sys.executable, "-m", "uvicorn", "bdub_colab_server:app", "--app-dir", str(WORKER_ROOT), "--host", WORKER_HOST, "--port", WORKER_PORT],
    env=env,
    stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT,
    text=True,
)

uvicorn_logs = []
ready_to_stream = threading.Event()
def _collect_uvicorn():
    if not uvicorn_proc.stdout:
        return
    for ln in uvicorn_proc.stdout:
        if ready_to_stream.is_set():
            print(ln, end="", flush=True)
        else:
            uvicorn_logs.append(ln)


uvicorn_reader = threading.Thread(target=_collect_uvicorn, daemon=True)
uvicorn_reader.start()

for _ in range(90):
    if uvicorn_proc.poll() is not None:
        uvicorn_reader.join(timeout=1)
        raise RuntimeError(f"uvicorn exited early ({uvicorn_proc.returncode}):\n{''.join(uvicorn_logs[-25:])}")
    try:
        with urllib.request.urlopen("http://127.0.0.1:8765/health", timeout=1) as r:
            if r.status == 200:
                break
    except Exception:
        time.sleep(0.5)
else:
    uvicorn_proc.terminate()
    uvicorn_reader.join(timeout=2)
    raise RuntimeError(f"uvicorn did not become healthy:\n{''.join(uvicorn_logs[-25:])}")


_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
_TUNNEL_HEADERS = {
    "User-Agent": "bdub-tunnel-check/1.0",
    "X-Pinggy-No-Screen": "1",
    "ngrok-skip-browser-warning": "1",
    "bypass-tunnel-reminder": "true",
}


def _get_secret(name):
    val = (os.environ.get(name) or "").strip()
    if val:
        return val
    try:
        from google.colab import userdata
        return (userdata.get(name) or "").strip()
    except Exception:
        return ""


def _normalize_tunnel_url(url):
    u = (url or "").strip().rstrip("/")
    if u and not (u.startswith("http://") or u.startswith("https://")):
        u = "https://" + u
    return u


def _verify_public_health(url, attempts=3, delay=1.5):
    target = url.rstrip("/") + "/health"
    tries = max(1, int(attempts))
    for idx in range(tries):
        try:
            req = urllib.request.Request(target, headers=_TUNNEL_HEADERS)
            with urllib.request.urlopen(req, timeout=6) as resp:
                if resp.status == 200:
                    data = json.loads(resp.read().decode("utf-8", errors="replace"))
                    if isinstance(data, dict) and data.get("status") == "ok":
                        return True
        except Exception:
            if idx + 1 < tries:
                time.sleep(delay)
    return False


def _stop_proc(proc):
    if not proc:
        return
    for stream_name in ("stdin", "stdout", "stderr"):
        st = getattr(proc, stream_name, None)
        if st:
            try:
                st.close()
            except Exception:
                pass
    try:
        proc.terminate()
        proc.wait(timeout=4)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def _launch_and_match(cmd, pattern, timeout_sec, label, stop_on_429=False, fixed_url=None, keep_stdin_open=False):
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        stdin=subprocess.PIPE if keep_stdin_open else subprocess.DEVNULL,
        text=True,
        bufsize=1,
    )
    q = queue.Queue()
    drained = threading.Event()

    def _reader():
        if not proc.stdout:
            return
        try:
            for ln in proc.stdout:
                if not drained.is_set():
                    q.put(ln)
        except (ValueError, OSError):
            pass

    threading.Thread(target=_reader, daemon=True).start()
    logs = []
    pending_urls = []
    seen_rate_limit = False
    last_probe = 0.0
    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        try:
            line = q.get(timeout=0.25)
            clean = _ANSI_RE.sub("", line).rstrip()
        except queue.Empty:
            clean = ""
            if proc.poll() is not None:
                break

        force_probe = False
        if clean:
            logs.append(clean)
            if stop_on_429 and ("429" in clean or "Too Many Requests" in clean or "Tunnelstore" in clean or "error code: 1015" in clean):
                seen_rate_limit = True
                break
            if fixed_url:
                if re.search(pattern, clean) and fixed_url not in pending_urls:
                    pending_urls.append(fixed_url)
                    force_probe = True
            else:
                for m in re.finditer(pattern, clean):
                    u = m.group(0)
                    if "dashboard.pinggy.io" in u or "admin.localhost.run" in u:
                        continue
                    if u not in pending_urls:
                        pending_urls.append(u)
                        force_probe = True
            if "Registered tunnel connection" in clean and pending_urls:
                force_probe = True

        now = time.monotonic()
        if pending_urls and (force_probe or (now - last_probe) >= 1.5):
            last_probe = now
            for cand in list(pending_urls):
                if _verify_public_health(cand, attempts=1):
                    drained.set()
                    return proc, cand, logs, False
                logs.append(f"[{label}] waiting for tunnel health on {cand}")
    rc = proc.poll()
    _stop_proc(proc)
    if not seen_rate_limit:
        logs.append(f"[{label}] exited rc={rc}" if rc is not None else f"[{label}] timed out after {timeout_sec}s")
    return None, None, logs, seen_rate_limit


def _start_ngrok(auth_token, domain=""):
    try:
        from pyngrok import conf, ngrok
    except ImportError:
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pyngrok"], check=True)
        from pyngrok import conf, ngrok
    try:
        ngrok.kill()
    except Exception:
        pass
    for old_cfg in (Path.home() / ".config" / "ngrok" / "ngrok.yml", Path.home() / ".ngrok2" / "ngrok.yml"):
        try:
            old_cfg.unlink(missing_ok=True)
        except Exception:
            pass
    pyngrok_cfg = conf.PyngrokConfig(auth_token=auth_token)
    tun = None
    last_exc = None
    connect_kw = {"pyngrok_config": pyngrok_cfg}
    if (domain or "").strip():
        connect_kw["domain"] = domain.strip()
    for attempt in range(2):
        try:
            tun = ngrok.connect(8765, "http", **connect_kw)
            break
        except Exception as exc:
            last_exc = exc
            if attempt == 0:
                print(f"[ngrok] attempt 1 failed ({exc}); cleaning up & retrying in 3s...", flush=True)
                try:
                    ngrok.kill()
                except Exception:
                    pass
                time.sleep(3)
    if tun is None:
        raise RuntimeError(str(last_exc))
    url = str(getattr(tun, "public_url", "") or "").rstrip("/")
    if url.startswith("http://"):
        url = "https://" + url[7:]
    if not url or not _verify_public_health(url):
        try:
            ngrok.disconnect(url)
        except Exception:
            pass
        return None, None

    class _NgrokProc:
        stdin = None
        def terminate(self):
            try:
                ngrok.disconnect(url)
                ngrok.kill()
            except Exception:
                pass
        def wait(self, timeout=None):
            return 0
        def kill(self):
            self.terminate()

    return _NgrokProc(), url


def _resolve_cf_config():
    tok = (CF_TUNNEL_TOKEN or "").strip() or _get_secret("CF_TUNNEL_TOKEN") or _get_secret("CLOUDFLARE_TUNNEL_TOKEN")
    url = _normalize_tunnel_url(
        (CF_TUNNEL_URL or "").strip() or _get_secret("CF_TUNNEL_URL") or _get_secret("CLOUDFLARE_TUNNEL_URL")
    )
    return tok, url


def _resolve_ngrok_token():
    direct = (NGROK_AUTHTOKEN or "").strip()
    if direct:
        return direct, "form"
    for key in ("NGROK_AUTHTOKEN", "NGROK_TOKEN", "NGROK_AUTH_TOKEN", "ngrok_authtoken", "ngrok_token", "NGROK"):
        val = _get_secret(key)
        if val:
            return val, f"Colab Secret ({key})"
    return "", ""


def _resolve_vast_direct_url():
    wport = os.environ.get("WORKER_PORT", "8765")
    ip = (os.environ.get("PUBLIC_IPADDR") or "").strip()
    port = (os.environ.get(f"VAST_TCP_PORT_{wport}") or os.environ.get("VAST_TCP_PORT_8765") or "").strip()
    if ip and port:
        return f"http://{ip}:{port}"
    return ""


def _start_tunnel():
    wport = os.environ.get("WORKER_PORT", "8765")
    pref = (os.environ.get("TUNNEL_PROVIDER") or TUNNEL_PROVIDER or _get_secret("TUNNEL_PROVIDER") or "cloudflare").strip().lower()
    if pref in ("cf", "cf-quick", "trycloudflare"):
        pref = "cloudflare"
    vast_url = _resolve_vast_direct_url()
    if pref in ("direct", "none", "vast"):
        direct_url = vast_url or f"http://{(os.environ.get('PUBLIC_IPADDR') or '127.0.0.1').strip()}:{wport}"
        return None, direct_url, "vast-direct", []
    cf_token, cf_url = _resolve_cf_config()
    ngrok_token, ngrok_src = _resolve_ngrok_token()
    ngrok_domain = (NGROK_DOMAIN or "").strip() or _get_secret("NGROK_DOMAIN")
    all_logs = []
    if cf_download_err:
        all_logs.append(cf_download_err)

    if (cf_token and not cf_url) or (cf_url and not cf_token):
        msg = "[cf-named] ต้องใส่ทั้ง CF_TUNNEL_TOKEN และ CF_TUNNEL_URL — ใช้ Cloudflare Quick Tunnel แทน..."
        print(msg, flush=True)
        all_logs.append(msg)

    if cf_token and cf_url and cf_bin.is_file() and pref in ("auto", "cloudflare", "cf-named"):
        print(f"Trying Cloudflare Named Tunnel ({cf_url})...", flush=True)
        proc, url, logs, _ = _launch_and_match(
            [str(cf_bin), "tunnel", "--no-autoupdate", "--protocol", "http2", "run", "--token", cf_token],
            r"Registered tunnel connection",
            40,
            "cloudflare-named",
            fixed_url=cf_url,
        )
        all_logs.extend(logs[-10:])
        if proc and url:
            return proc, url, "cloudflare-named", all_logs

    if cf_bin.is_file() and pref in ("auto", "cloudflare"):
        for attempt in range(1, 4):
            print(f"Trying Cloudflare Quick Tunnel (attempt {attempt}/3)...", flush=True)
            proc, url, logs, hit_429 = _launch_and_match(
                [str(cf_bin), "tunnel", "--no-autoupdate", "--protocol", "http2", "--url", "http://127.0.0.1:8765"],
                r"https://[a-zA-Z0-9\-]+\.trycloudflare\.com",
                40,
                "cloudflare",
                stop_on_429=True,
            )
            all_logs.extend(logs[-10:])
            if proc and url:
                return proc, url, "cloudflare", all_logs
            if attempt < 3:
                wait_s = 3 * attempt if hit_429 else 2
                why = "returned 429" if hit_429 else "did not pass health check"
                print(f"Cloudflare Quick Tunnel {why}; retrying in {wait_s}s...", flush=True)
                time.sleep(wait_s)
            elif hit_429 and pref == "auto":
                print("Cloudflare Quick Tunnel rate-limited (429); switching to fallback tunnel...", flush=True)

    if pref == "ngrok" and not ngrok_token:
        print("[ngrok] ยังไม่ได้ใส่ NGROK_AUTHTOKEN — สลับไป Tunnel สำรองให้อัตโนมัติ...", flush=True)
        pref = "auto"

    if ngrok_token and pref in ("auto", "ngrok"):
        print(f"Trying ngrok Tunnel (token from {ngrok_src})...", flush=True)
        try:
            proc, url = _start_ngrok(ngrok_token, domain=ngrok_domain)
            if proc and url:
                return proc, url, "ngrok", all_logs
            msg = "[ngrok] health check failed"
            print(msg, flush=True)
            all_logs.append(msg)
        except Exception as exc:
            msg = f"[ngrok] failed: {exc}"
            print(msg, flush=True)
            all_logs.append(msg)

    if shutil.which("ssh") and pref in ("auto", "pinggy"):
        print("Trying Pinggy SSH tunnel (port 443)...", flush=True)
        proc, url, logs, _ = _launch_and_match(
            [
                "ssh", "-p", "443", "-T", "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null",
                "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=4", "-o", "ConnectTimeout=12", "-o", "ExitOnForwardFailure=yes",
                "-R", "0:127.0.0.1:8765", "a.pinggy.io",
            ],
            r"https://[a-zA-Z0-9.\-]+\.pinggy\.(?:link|io|online)",
            22,
            "pinggy",
            keep_stdin_open=True,
        )
        all_logs.extend(logs[-10:])
        if proc and url:
            return proc, url, "pinggy", all_logs

    if shutil.which("ssh") and pref in ("auto", "localhost.run", "lhr"):
        print("Trying localhost.run SSH tunnel...", flush=True)
        proc, url, logs, _ = _launch_and_match(
            [
                "ssh", "-T", "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null",
                "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=4", "-o", "ConnectTimeout=12", "-o", "ExitOnForwardFailure=yes",
                "-R", "80:127.0.0.1:8765", "nokey@localhost.run",
            ],
            r"https://[a-zA-Z0-9.\-]+\.(?:lhr\.life|localhost\.run)",
            22,
            "localhost.run",
            keep_stdin_open=True,
        )
        all_logs.extend(logs[-10:])
        if proc and url:
            return proc, url, "localhost.run", all_logs

    if shutil.which("ssh") and pref in ("auto", "serveo"):
        print("Trying Serveo SSH tunnel (port 443)...", flush=True)
        proc, url, logs, _ = _launch_and_match(
            [
                "ssh", "-p", "443", "-T", "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null",
                "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=4", "-o", "ConnectTimeout=12", "-o", "ExitOnForwardFailure=yes",
                "-R", "80:127.0.0.1:8765", "serveo.net",
            ],
            r"https://[a-zA-Z0-9.\-]+\.(?:serveo\.net|serveousercontent\.com)",
            22,
            "serveo",
            keep_stdin_open=True,
        )
        all_logs.extend(logs[-10:])
        if proc and url:
            return proc, url, "serveo", all_logs

    if shutil.which("npx") and pref in ("auto", "localtunnel", "lt"):
        print("Trying LocalTunnel over HTTPS...", flush=True)
        proc, url, logs, _ = _launch_and_match(
            ["npx", "--yes", "localtunnel", "--port", "8765"],
            r"https://[a-zA-Z0-9.\-]+\.loca\.lt",
            30,
            "localtunnel",
            keep_stdin_open=True,
        )
        all_logs.extend(logs[-10:])
        if proc and url:
            return proc, url, "localtunnel", all_logs

    return None, None, None, all_logs


tunnel_proc, public_url, tunnel_provider, last_logs = _start_tunnel()
if not public_url:
    _stop_proc(uvicorn_proc)
    raise RuntimeError(
        "Failed to obtain public Tunnel URL.\n"
        "Tip: Default is Cloudflare Quick Tunnel (*.trycloudflare.com). If shared Colab IP hits 429, set CF_TUNNEL_TOKEN + CF_TUNNEL_URL (Cloudflare Named Tunnel) or switch TUNNEL_PROVIDER to 'auto'.\n"
        + "\n".join(last_logs[-20:])
    )

try:
    (WORKER_ROOT / ".tunnel_url").write_text(public_url + "\n", encoding="utf-8")
except Exception:
    pass
vast_direct_url = _resolve_vast_direct_url()
print("=" * 64)
print("Unified vdoLab + H3 + LTX-2.5 + Qwen Image Worker [v2.5.0] READY!")
print(f"Tunnel URL : {public_url}")
print(f"Dashboard  : {public_url}/dashboard?token={token}")
if vast_direct_url and vast_direct_url != public_url:
    print(f"Vast Direct: {vast_direct_url}")
    print(f"Vast Dash  : {vast_direct_url}/dashboard?token={token}")
print(f"API_TOKEN  : {token}")
print(f"Provider   : {tunnel_provider}")
print("=" * 64)

for ln in uvicorn_logs:
    print(ln, end="", flush=True)
ready_to_stream.set()

try:
    uvicorn_proc.wait()
finally:
    _stop_proc(tunnel_proc)
    _stop_proc(uvicorn_proc)
'''


def build_unified_notebook(
    h3_root: str | Path,
    title: str = "bdub-h3-unified-colab",
    gpu_type: str = "L4",
) -> dict[str, Any]:
    """Build a single Colab nbformat-4 notebook serving H3 video + bdub TTS/ASR behind API_TOKEN."""
    root = Path(h3_root)
    setup_parts = [
        "import os\n",
        "from pathlib import Path\n",
        "WORKER_ROOT = Path(os.environ.get('WORKER_ROOT') or ('/content' if Path('/content').is_dir() else '/workspace/vdolab_worker'))\n",
        "WORKER_ROOT.mkdir(parents=True, exist_ok=True)\n",
        "dwb_dir = WORKER_ROOT / 'dwbkit'\n",
        "dwb_dir.mkdir(parents=True, exist_ok=True)\n",
    ]
    for name in ("live_recipe.py", "relay.py", "live_worker.py", "ltx25_recipe.py", "ltx25_worker.py"):
        fpath = root / name
        if fpath.is_file():
            src = fpath.read_text(encoding="utf-8-sig")
            setup_parts.append(f"(dwb_dir / {name!r}).write_text({src!r}, encoding='utf-8')\n")
    for ext_name in (
        "colab_lipsync_routes.py", "colab_lipsync_pro.py", "colab_media_routes.py",
        "colab_ext_helpers.py", "colab_image_routes.py", "colab_dashboard_ui.py", "colab_dashboard_routes.py",
    ):
        ext_path = root / ext_name
        if ext_path.is_file():
            ext_src = ext_path.read_text(encoding="utf-8-sig")
            setup_parts.append(f"(WORKER_ROOT / {ext_name!r}).write_text({ext_src!r}, encoding='utf-8')\n")
    setup_parts.append(f"H3_ROUTES = {H3_ROUTES_CODE!r}\n")
    setup_parts.append("(WORKER_ROOT / 'h3_tunnel_routes.py').write_text(H3_ROUTES, encoding='utf-8')\n")
    setup_parts.append(f"SERVER_CODE = {UNIFIED_SERVER_CODE!r}\n")
    setup_parts.append("(WORKER_ROOT / 'bdub_colab_server.py').write_text(SERVER_CODE, encoding='utf-8')\n")
    setup_parts.append("print(f'Wrote Unified H3 + bdub worker files into {WORKER_ROOT}.')\n")

    def cell(code: str) -> dict[str, Any]:
        return {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [], "source": code.splitlines(True)}

    return {
        "nbformat": 4,
        "nbformat_minor": 4,
        "metadata": {
            "accelerator": "GPU",
            "colab": {"name": f"{title}.ipynb", "gpuType": gpu_type, "provenance": []},
            "kernelspec": {"display_name": "Python 3", "name": "python3"},
            "language_info": {"name": "python"},
        },
        "cells": [
            {
                "cell_type": "markdown",
                "metadata": {},
                "source": [
                    "# [v2.5.0] Unified Colab Worker: VoxCPM2 + ACE-Step 1.5 (Thai Songs/Chanting) + MMAudio/TangoFlux SFX + Lip-Sync + H3 (544p/Loop/RelayVSR)\n\n",
                    "รันเซสชันเดียวเชื่อมได้ทั้ง **BStudio Hub (8787)**, **bdub Studio (4198)**, **H3 Video Board (4197)**, **vdoLab** และ **MCP `vproject-audio`** ผ่าน **Cloudflare Tunnel (`trycloudflare.com`)** + `API_TOKEN`\n",
                    "- **T4 GPU (15 GB):** รัน `VoxCPM2` (48kHz ไทย+30 ภาษา + Voice Design/Cloning), `ACE-Step 1.5` (เพลงร้องไทย/บทสวดมนต์+Ref-Audio), `MMAudio`/`TangoFlux` (Text-to-SFX & Foley), `MuseTalk v1.5`, `BS-RoFormer`, `WhisperX`\n",
                    "- **L4 / A100 / H100 / RTX 5090:** รันครบทุกอย่างรวม `LatentSync v1.6`, `CodeFormer`, `Resemble Enhance` และ `H3` (`544p` + `MiniMaxH3Loop` + `RelayVSR 2×`)\n",
                    "- เปิด `HF_HUB_ENABLE_HF_TRANSFER=1` และ `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True` อัตโนมัติเพื่อโหลดโมเดลไวและลด VRAM fragmentation",
                ],
            },
            cell(
                'import os\n'
                'os.environ["HF_HUB_ENABLE_HF_TRANSFER"] = "1"\n'
                'os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"\n'
                'os.environ["TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD"] = "1"\n'
                '!nvidia-smi || echo "No GPU detected - running in CPU test mode (bdub only)"\n'
                '!if ! command -v ffmpeg >/dev/null 2>&1 || ! command -v sox >/dev/null 2>&1 || ! python3 -Im ensurepip --version >/dev/null 2>&1; then apt-get -qq update >/dev/null 2>&1 && apt-get -qq install -y ffmpeg sox libsox-fmt-all python3-venv libsndfile1 >/dev/null 2>&1 || true; fi\n'
                '!python3 -c \'import subprocess,sys,torch; g=subprocess.run(["nvidia-smi","--query-gpu=name","--format=csv,noheader"],capture_output=True,text=True).stdout.upper(); arch=getattr(torch.cuda,"get_arch_list",lambda:[])(); need=("5090" in g or "5080" in g or "B200" in g) and "sm_120" not in arch; print("[Blackwell] Upgrading PyTorch to cu128..." if need else f"[PyTorch] {torch.__version__} OK"); sys.exit(42 if need else 0)\' || pip install -q --upgrade torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu128\n'
                '!pip install -q --prefer-binary "transformers>=4.51.0,<4.58.0" "diffusers>=0.30.2,<0.37.0" "huggingface-hub>=0.34.0,<1.0" hf_transfer gguf sentencepiece protobuf av voxcpm audio-separator faster-whisper soundfile fastapi uvicorn pyngrok pythainlp nvidia-cublas-cu12 nvidia-cudnn-cu12\n'
                "!pip install -q --prefer-binary onnxruntime-gpu || pip install -q --prefer-binary onnxruntime\n"
                "!if [ ! -x /usr/local/bin/cloudflared ]; then curl -fsSL -o /usr/local/bin/cloudflared https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 && chmod +x /usr/local/bin/cloudflared; fi\n"
                "!ffmpeg -version | head -n 2\n"
            ),
            cell("".join(setup_parts)),
            cell(TUNNEL_LAUNCHER_CODE),
        ],
    }


def build_dub_only_notebook(
    h3_root: str | Path,
    title: str = "bdub_voxcpm2_voice_only",
    gpu_type: str = "T4",
) -> dict[str, Any]:
    """Build a lightweight fast-boot Colab notebook for voice-only dubbing (VoxCPM2 + faster-whisper + ngrok)."""
    root = Path(h3_root)
    setup_parts = [
        "import os\n",
        "from pathlib import Path\n",
        "WORKER_ROOT = Path(os.environ.get('WORKER_ROOT') or ('/content' if Path('/content').is_dir() else '/workspace/vdolab_worker'))\n",
        "WORKER_ROOT.mkdir(parents=True, exist_ok=True)\n",
    ]
    for ext_name in ("colab_media_routes.py", "colab_ext_helpers.py"):
        ext_path = root / ext_name
        if ext_path.is_file():
            ext_src = ext_path.read_text(encoding="utf-8-sig")
            setup_parts.append(f"(WORKER_ROOT / {ext_name!r}).write_text({ext_src!r}, encoding='utf-8')\n")
    setup_parts.append(f"SERVER_CODE = {UNIFIED_SERVER_CODE!r}\n")
    setup_parts.append("(WORKER_ROOT / 'bdub_colab_server.py').write_text(SERVER_CODE, encoding='utf-8')\n")
    setup_parts.append("print(f'Wrote lightweight bdub VoxCPM2 voice-only worker files into {WORKER_ROOT}.')\n")

    def cell(code: str) -> dict[str, Any]:
        return {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [], "source": code.splitlines(True)}

    return {
        "nbformat": 4,
        "nbformat_minor": 4,
        "metadata": {
            "accelerator": "GPU",
            "colab": {"name": f"{title}.ipynb", "gpuType": gpu_type, "provenance": []},
            "kernelspec": {"display_name": "Python 3", "name": "python3"},
            "language_info": {"name": "python"},
        },
        "cells": [
            {
                "cell_type": "markdown",
                "metadata": {},
                "source": [
                    "# [v2.5.0] bdub T4 Audio-All-in-One Colab Worker: VoxCPM2 + ACE-Step 1.5 + MMAudio/TangoFlux SFX + faster-whisper\n\n",
                    "โหมดเบาเปิดไวบน **T4 GPU ฟรี** สำหรับงาน **เสียงครบวงจร** (ไม่ลง H3 / MuseTalk / LatentSync)\n",
                    "- **พร้อมใช้ทันที:** `VoxCPM2` (48kHz ไทย+30 ภาษา + Voice Design/Cloning) + `faster-whisper` + `hf_transfer` โหลดไว\n",
                    "- **Lazy-Load เมื่อเรียกใช้ (ไม่กินเวลาบูต/VRAM ก่อนเรียก):** `ACE-Step 1.5` (เพลงร้องไทย/สวดมนต์+Ref-Audio), `MMAudio`/`TangoFlux` (Text-to-SFX & Foley), `Resemble Enhance`\n",
                    "- ใช้ **Cloudflare Tunnel (`trycloudflare.com`, ฟรีไม่ต้องใส่ token)** เป็นค่าเริ่มต้น หรือตั้ง **`CF_TUNNEL_TOKEN` + `CF_TUNNEL_URL`** / **`NGROK_AUTHTOKEN`** ใน Colab Secrets หรือฟอร์มเซลล์สุดท้าย",
                ],
            },
            cell(
                'import os\n'
                'os.environ["HF_HUB_ENABLE_HF_TRANSFER"] = "1"\n'
                'os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"\n'
                'os.environ["TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD"] = "1"\n'
                '!nvidia-smi || echo "No GPU detected - running in CPU test mode"\n'
                '!if ! command -v ffmpeg >/dev/null 2>&1 || ! python3 -Im ensurepip --version >/dev/null 2>&1; then apt-get -qq update >/dev/null 2>&1 && apt-get -qq install -y ffmpeg libsndfile1 python3-venv >/dev/null 2>&1 || true; fi\n'
                '!python3 -c \'import subprocess,sys,torch; g=subprocess.run(["nvidia-smi","--query-gpu=name","--format=csv,noheader"],capture_output=True,text=True).stdout.upper(); arch=getattr(torch.cuda,"get_arch_list",lambda:[])(); need=("5090" in g or "5080" in g or "B200" in g) and "sm_120" not in arch; print("[Blackwell] Upgrading PyTorch to cu128..." if need else f"[PyTorch] {torch.__version__} OK"); sys.exit(42 if need else 0)\' || pip install -q --upgrade torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu128\n'
                '!pip install -q --prefer-binary "transformers>=4.51.0,<4.58.0" voxcpm faster-whisper soundfile fastapi uvicorn pyngrok pythainlp huggingface_hub hf_transfer\n'
                "!if [ ! -x /usr/local/bin/cloudflared ]; then curl -fsSL -o /usr/local/bin/cloudflared https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 && chmod +x /usr/local/bin/cloudflared; fi\n"
                "!ffmpeg -version | head -n 2\n"
            ),
            cell("".join(setup_parts)),
            cell(TUNNEL_LAUNCHER_CODE),
        ],
    }
