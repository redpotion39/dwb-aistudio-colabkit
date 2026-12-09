"""Colab/Vast.ai FastAPI routes for Qwen-Image (T2I up to 2K) & Qwen-Image-Edit (1-10 refs) via ComfyUI."""

from __future__ import annotations

import base64
import binascii
import gc
import io
import json
import math
import os
import random
import re
import shutil
import site
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid
from contextlib import nullcontext
from pathlib import Path
from typing import Any, Callable

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

_RELEASE_GPU_CB: Callable[[str], None] | None = None
_GPU_LOCK: Any = None
_WORKER_ROOT = Path(os.environ.get("WORKER_ROOT") or ("/content" if Path("/content").is_dir() else "/workspace/vdolab_worker"))
_COMFY_API = "http://127.0.0.1:8188"
_COMFY_PROC: subprocess.Popen | None = None
_IMAGE_JOBS: dict[str, dict[str, Any]] = {}
_IMAGE_JOBS_LOCK = threading.Lock()
_MAX_RETAINED_JOBS = 12
_JOB_TTL_SEC = 900.0
_REQS_SKIP = {"torch", "torchvision", "torchaudio"}
_QWEN_ISOLATED_PKGS = (
    "comfy-aimdo",
    "comfy-kitchen",
    "comfyui-frontend-package",
    "comfyui-workflow-templates",
    "comfyui-embedded-docs",
    "av",
)

QWEN_TEXT_ENCODER = ("Comfy-Org/Qwen-Image_ComfyUI", "split_files/text_encoders/qwen_2.5_vl_7b_fp8_scaled.safetensors", "text_encoders")
QWEN_VAE = ("Comfy-Org/Qwen-Image_ComfyUI", "split_files/vae/qwen_image_vae.safetensors", "vae")
QWEN_T2I_UNET = ("Comfy-Org/Qwen-Image_ComfyUI", "split_files/diffusion_models/qwen_image_fp8_e4m3fn.safetensors", "diffusion_models")
QWEN_EDIT_UNET = ("Comfy-Org/Qwen-Image-Edit_ComfyUI", "split_files/diffusion_models/qwen_image_edit_fp8_e4m3fn.safetensors", "diffusion_models")

ASPECT_PRESETS: dict[str, tuple[int, int]] = {
    "1:1": (1, 1),
    "16:9": (16, 9),
    "9:16": (9, 16),
    "4:3": (4, 3),
    "3:4": (3, 4),
    "3:2": (3, 2),
    "2:3": (2, 3),
}


def _gpu_guard():
    return _GPU_LOCK if _GPU_LOCK is not None else nullcontext()


def _worker_root() -> Path:
    return Path(os.environ.get("WORKER_ROOT") or ("/content" if Path("/content").is_dir() else "/workspace/vdolab_worker"))


def _comfy_dir() -> Path:
    return _worker_root() / "qwen_comfy"


def _hf_token() -> str | None:
    tok = (os.environ.get("HF_TOKEN") or "").strip()
    if tok:
        return tok
    tok_file = _worker_root() / ".hf_token"
    if tok_file.is_file():
        return tok_file.read_text(encoding="utf-8").strip() or None
    return None


def _decode_b64_or_400(raw_b64: str, field_name: str) -> bytes:
    try:
        return base64.b64decode(raw_b64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(status_code=400, detail=f"Invalid base64 in {field_name}: {exc}") from exc


def resolve_dimensions(aspect_ratio: str = "9:16", resolution: str = "1K", width: int | None = None, height: int | None = None) -> tuple[int, int]:
    """Compute 16-aligned width/height up to 2K (2048px max edge)."""
    if width and height:
        w = max(256, min(2048, round(int(width) / 16) * 16))
        h = max(256, min(2048, round(int(height) / 16) * 16))
        return w, h
    aw, ah = ASPECT_PRESETS.get(aspect_ratio, (9, 16))
    target_px = (1856 * 1856) if str(resolution).upper() == "2K" else (1152 * 1152)
    scale = math.sqrt(target_px / (aw * ah))
    w = max(512, min(2048, round((aw * scale) / 16) * 16))
    h = max(512, min(2048, round((ah * scale) / 16) * 16))
    return w, h


def build_qwen_t2i_graph(
    prompt: str,
    *,
    negative_prompt: str = "",
    width: int = 896,
    height: int = 1536,
    steps: int = 24,
    cfg: float = 4.0,
    seed: int = 42,
    filename_prefix: str = "qwen_t2i",
) -> dict[str, Any]:
    """Build a native ComfyUI API graph for Qwen-Image FP8 Text-to-Image."""
    return {
        "unet": {"class_type": "UNETLoader", "inputs": {"unet_name": Path(QWEN_T2I_UNET[1]).name, "weight_dtype": "fp8_e4m3fn"}},
        "sampling": {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": ["unet", 0], "shift": 3.1}},
        "clip": {"class_type": "CLIPLoader", "inputs": {"clip_name": Path(QWEN_TEXT_ENCODER[1]).name, "type": "qwen_image", "device": "default"}},
        "vae": {"class_type": "VAELoader", "inputs": {"vae_name": Path(QWEN_VAE[1]).name}},
        "pos": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["clip", 0], "text": prompt}},
        "neg": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["clip", 0], "text": negative_prompt}},
        "latent": {"class_type": "EmptySD3LatentImage", "inputs": {"width": width, "height": height, "batch_size": 1}},
        "sampler": {
            "class_type": "KSampler",
            "inputs": {
                "model": ["sampling", 0],
                "positive": ["pos", 0],
                "negative": ["neg", 0],
                "latent_image": ["latent", 0],
                "seed": seed,
                "steps": steps,
                "cfg": cfg,
                "sampler_name": "euler",
                "scheduler": "simple",
                "denoise": 1.0,
            },
        },
        "decode": {"class_type": "VAEDecode", "inputs": {"samples": ["sampler", 0], "vae": ["vae", 0]}},
        "save": {"class_type": "SaveImage", "inputs": {"images": ["decode", 0], "filename_prefix": filename_prefix}},
    }


def build_qwen_edit_graph(
    prompt: str,
    image_names: list[str],
    *,
    negative_prompt: str = "",
    width: int | None = None,
    height: int | None = None,
    steps: int = 24,
    cfg: float = 4.0,
    seed: int = 42,
    filename_prefix: str = "qwen_edit",
) -> dict[str, Any]:
    """Build a native ComfyUI API graph for Qwen-Image-Edit FP8 (1-3 direct image slots; extra refs composited)."""
    if not image_names:
        raise ValueError("Qwen-Image-Edit requires at least 1 reference image")
    nodes: dict[str, Any] = {
        "unet": {"class_type": "UNETLoader", "inputs": {"unet_name": Path(QWEN_EDIT_UNET[1]).name, "weight_dtype": "fp8_e4m3fn"}},
        "sampling": {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": ["unet", 0], "shift": 3.0}},
        "cfgnorm": {"class_type": "CFGNorm", "inputs": {"model": ["sampling", 0], "strength": 1.0}},
        "clip": {"class_type": "CLIPLoader", "inputs": {"clip_name": Path(QWEN_TEXT_ENCODER[1]).name, "type": "qwen_image", "device": "default"}},
        "vae": {"class_type": "VAELoader", "inputs": {"vae_name": Path(QWEN_VAE[1]).name}},
    }
    edit_inputs: dict[str, Any] = {"clip": ["clip", 0], "vae": ["vae", 0], "prompt": prompt}
    neg_inputs: dict[str, Any] = {"clip": ["clip", 0], "vae": ["vae", 0], "prompt": negative_prompt}
    for idx, fname in enumerate(image_names[:3], start=1):
        nid = f"img{idx}"
        nodes[nid] = {"class_type": "LoadImage", "inputs": {"image": fname}}
        edit_inputs[f"image{idx}"] = [nid, 0]
        neg_inputs[f"image{idx}"] = [nid, 0]
    nodes["pos"] = {"class_type": "TextEncodeQwenImageEditPlus", "inputs": edit_inputs}
    nodes["neg"] = {"class_type": "TextEncodeQwenImageEditPlus", "inputs": neg_inputs}
    if width and height:
        nodes["latent"] = {"class_type": "EmptySD3LatentImage", "inputs": {"width": width, "height": height, "batch_size": 1}}
    else:
        nodes["latent"] = {"class_type": "VAEEncode", "inputs": {"pixels": ["img1", 0], "vae": ["vae", 0]}}
    nodes["sampler"] = {
        "class_type": "KSampler",
        "inputs": {
            "model": ["cfgnorm", 0],
            "positive": ["pos", 0],
            "negative": ["neg", 0],
            "latent_image": ["latent", 0],
            "seed": seed,
            "steps": steps,
            "cfg": cfg,
            "sampler_name": "euler",
            "scheduler": "simple",
            "denoise": 1.0,
        },
    }
    nodes["decode"] = {"class_type": "VAEDecode", "inputs": {"samples": ["sampler", 0], "vae": ["vae", 0]}}
    nodes["save"] = {"class_type": "SaveImage", "inputs": {"images": ["decode", 0], "filename_prefix": filename_prefix}}
    return nodes


def _pack_extra_refs(images_bytes: list[bytes], input_dir: Path, prefix: str) -> list[str]:
    """Save 1-10 input images into ComfyUI/input; if >3 images, tile refs 3..N into a clean grid sheet."""
    from PIL import Image

    input_dir.mkdir(parents=True, exist_ok=True)
    saved: list[str] = []
    if len(images_bytes) <= 3:
        for idx, raw in enumerate(images_bytes, start=1):
            fname = f"{prefix}_ref{idx}.png"
            Image.open(io.BytesIO(raw)).convert("RGB").save(input_dir / fname, format="PNG")
            saved.append(fname)
        return saved

    for idx in range(2):
        fname = f"{prefix}_ref{idx + 1}.png"
        Image.open(io.BytesIO(images_bytes[idx])).convert("RGB").save(input_dir / fname, format="PNG")
        saved.append(fname)

    extras = [Image.open(io.BytesIO(b)).convert("RGB") for b in images_bytes[2:10]]
    cols = min(4, max(2, math.ceil(math.sqrt(len(extras)))))
    rows = math.ceil(len(extras) / cols)
    cell = 512
    sheet = Image.new("RGB", (cols * cell, rows * cell), (18, 18, 18))
    for i, im in enumerate(extras):
        im.thumbnail((cell, cell))
        r, c = divmod(i, cols)
        sheet.paste(im, (c * cell + (cell - im.width) // 2, r * cell + (cell - im.height) // 2))
    grid_name = f"{prefix}_ref3_grid.png"
    sheet.save(input_dir / grid_name, format="PNG")
    saved.append(grid_name)
    return saved


def _venv_python(venv_dir: Path) -> Path:
    win_py = venv_dir / "Scripts" / "python.exe"
    return win_py if win_py.is_file() else (venv_dir / "bin" / "python")


def _probe_venv(py: Path, expr: str = "import pip") -> bool:
    if not py.is_file():
        return False
    try:
        return subprocess.run([str(py), "-c", expr], capture_output=True, timeout=15).returncode == 0
    except Exception:
        return False


def _bridge_system_site(venv_dir: Path) -> None:
    try:
        dirs = [p for p in site.getsitepackages() if Path(p).is_dir()]
        for cand in venv_dir.glob("lib/python*/site-packages"):
            (cand / "_system_site.pth").write_text("\n".join(dirs) + "\n", encoding="utf-8")
    except Exception:
        pass


def _qwen_python() -> str:
    """Return a verified isolated --system-site-packages Python for qwen_comfy."""
    venv_dir = _worker_root() / "qwen_venv"
    py = _venv_python(venv_dir)
    if _probe_venv(py, "import pip"):
        return str(py)
    if venv_dir.exists():
        shutil.rmtree(venv_dir, ignore_errors=True)
        (_worker_root() / ".deps_qwen_comfy.ok").unlink(missing_ok=True)
    for cmd in (
        [sys.executable, "-m", "venv", "--system-site-packages", str(venv_dir)],
        (["uv", "venv", "--system-site-packages", "--seed", "--python", sys.executable, str(venv_dir)] if shutil.which("uv") else []),
        [sys.executable, "-m", "venv", "--system-site-packages", "--without-pip", str(venv_dir)],
    ):
        if not cmd:
            continue
        try:
            subprocess.run(cmd, check=True)
            py = _venv_python(venv_dir)
            if not _probe_venv(py, "import pip"):
                _bridge_system_site(venv_dir)
            if _probe_venv(py, "import pip"):
                return str(py)
        except Exception:
            pass
        shutil.rmtree(venv_dir, ignore_errors=True)
    return sys.executable


def _ensure_qwen_deps(comfy: Path) -> str:
    py_exec = _qwen_python()
    marker = _worker_root() / ".deps_qwen_comfy.ok"
    req_path = comfy / "requirements.txt"
    if (marker.is_file() and _probe_venv(Path(py_exec), "import yaml, aiohttp, pip")) or not req_path.is_file():
        return py_exec
    raw_lines = [ln.strip() for ln in req_path.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.strip().startswith("#")]
    req_lines: list[str] = []
    isolated_pkgs: list[str] = []
    for ln in raw_lines:
        pkg = re.split(r"[=<>!~;\[]", ln, maxsplit=1)[0].strip().lower()
        if pkg in _REQS_SKIP:
            continue
        req_lines.append(ln)
        if pkg in _QWEN_ISOLATED_PKGS:
            isolated_pkgs.append(ln)
    tmp_req = _worker_root() / ".qwen_comfy_reqs.txt"
    tmp_req.parent.mkdir(parents=True, exist_ok=True)
    tmp_req.write_text("\n".join(req_lines) + "\n", encoding="utf-8")
    try:
        subprocess.run([py_exec, "-m", "pip", "install", "-q", "-r", str(tmp_req)], check=True)
        if isolated_pkgs and py_exec != sys.executable:
            subprocess.run(
                [py_exec, "-m", "pip", "install", "-q", "--no-deps", "--force-reinstall", *isolated_pkgs],
                check=True,
            )
        if not _probe_venv(Path(py_exec), "import yaml"):
            subprocess.run([py_exec, "-m", "pip", "install", "-q", "--ignore-installed", "pyyaml"], check=True)
        marker.write_text("ok\n", encoding="utf-8")
    finally:
        tmp_req.unlink(missing_ok=True)
    return py_exec


def ensure_qwen_weights(mode: str = "both", progress_cb: Callable[[str], None] | None = None) -> dict[str, str]:
    """Ensure ComfyUI and requested Qwen-Image FP8 weights are installed (symlinked, no duplicates)."""
    from huggingface_hub import hf_hub_download

    os.environ["HF_HUB_ENABLE_HF_TRANSFER"] = "1"
    comfy = _comfy_dir()
    if not (comfy / ".git").is_dir():
        if progress_cb:
            progress_cb("Cloning ComfyUI for Qwen Image...")
        comfy.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "clone", "--depth", "1", "https://github.com/Comfy-Org/ComfyUI.git", str(comfy)], check=True)
    _ensure_qwen_deps(comfy)

    specs = [QWEN_TEXT_ENCODER, QWEN_VAE]
    if mode in ("t2i", "both"):
        specs.append(QWEN_T2I_UNET)
    if mode in ("edit", "both"):
        specs.append(QWEN_EDIT_UNET)

    tok = _hf_token()
    installed: dict[str, str] = {}
    for repo_id, filename, subdir in specs:
        target_dir = comfy / "models" / subdir
        target_dir.mkdir(parents=True, exist_ok=True)
        local_name = Path(filename).name
        out_path = target_dir / local_name
        if not (out_path.exists() and out_path.stat().st_size > 1_000_000):
            if progress_cb:
                progress_cb(f"Downloading {local_name}...")
            cached = Path(hf_hub_download(repo_id=repo_id, filename=filename, token=tok)).resolve()
            if out_path.is_symlink() or out_path.exists():
                out_path.unlink()
            out_path.symlink_to(cached)
        installed[local_name] = str(out_path)
    return installed


def release_qwen_comfy() -> None:
    global _COMFY_PROC
    proc = _COMFY_PROC
    _COMFY_PROC = None
    if proc is not None:
        try:
            proc.terminate()
            proc.wait(timeout=12)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
    gc.collect()


def _comfy_req(path: str, data: dict | None = None) -> dict:
    req = urllib.request.Request(
        _COMFY_API + path,
        data=json.dumps(data).encode("utf-8") if data is not None else None,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _wait_port_free(port: int = 8188, timeout: float = 15.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.5)
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return
        time.sleep(0.4)


def _ensure_comfy_running() -> None:
    global _COMFY_PROC
    try:
        info = _comfy_req("/object_info")
        if "TextEncodeQwenImageEditPlus" in info and "ModelSamplingAuraFlow" in info:
            return
    except Exception:
        pass
    release_qwen_comfy()
    subprocess.run(["pkill", "-f", "qwen_comfy/main.py"], stderr=subprocess.DEVNULL)
    subprocess.run(["pkill", "-f", "ComfyUI/main.py"], stderr=subprocess.DEVNULL)
    subprocess.run(["pkill", "-f", "ltx25_comfy/main.py"], stderr=subprocess.DEVNULL)
    _wait_port_free(8188, timeout=15.0)
    comfy = _comfy_dir()
    py_exec = _ensure_qwen_deps(comfy)
    listen_host = os.environ.get("COMFY_HOST", os.environ.get("WORKER_HOST", "127.0.0.1"))
    log_path = comfy.parent / "comfy_qwen.log"
    cmd = [py_exec, str(comfy / "main.py"), "--listen", listen_host, "--port", "8188", "--disable-auto-launch"]
    try:
        from model_paths_shared import write_shared_model_paths_yaml
        shared_yaml = write_shared_model_paths_yaml(_worker_root())
        cmd.extend(["--extra-model-paths-config", str(shared_yaml)])
    except Exception:
        pass
    with log_path.open("wb") as lf:
        _COMFY_PROC = subprocess.Popen(cmd, cwd=str(comfy), stdout=lf, stderr=subprocess.STDOUT)
    for _ in range(90):
        if _COMFY_PROC.poll() is not None:
            tail = log_path.read_text(encoding="utf-8", errors="replace")[-600:] if log_path.is_file() else ""
            raise RuntimeError(f"ComfyUI exited early (rc={_COMFY_PROC.returncode}): {tail}")
        try:
            info = _comfy_req("/object_info")
            missing = {"UNETLoader", "ModelSamplingAuraFlow", "TextEncodeQwenImageEditPlus"} - set(info.keys())
            if missing:
                raise RuntimeError(f"ComfyUI missing Qwen Image nodes: {', '.join(sorted(missing))}")
            return
        except RuntimeError:
            raise
        except Exception:
            time.sleep(2.0)
    raise RuntimeError("ComfyUI did not become ready within 180s")


def _extract_comfy_error(status_obj: dict[str, Any]) -> str:
    for item in status_obj.get("messages") or []:
        if isinstance(item, (list, tuple)) and len(item) >= 2 and item[0] == "execution_error":
            info = item[1] if isinstance(item[1], dict) else {}
            node = info.get("node_type") or info.get("node_id") or "unknown"
            msg = str(info.get("exception_message") or info.get("exception_type") or "").strip()
            if msg:
                return f"{node}: {msg[:350]}"
    return str(status_obj)[:350]


def _run_image_graph(workflow: dict[str, Any]) -> bytes:
    comfy = _comfy_dir()
    prompt_id = _comfy_req("/prompt", {"prompt": workflow})["prompt_id"]
    deadline = time.monotonic() + 600.0
    while time.monotonic() < deadline:
        hist = _comfy_req(f"/history/{prompt_id}").get(prompt_id)
        if not hist:
            time.sleep(1.5)
            continue
        status_obj = hist.get("status") or {}
        if status_obj.get("status_str") == "error":
            raise RuntimeError(f"ComfyUI Qwen Image render failed: {_extract_comfy_error(status_obj)}")
        imgs = ((hist.get("outputs") or {}).get("save") or {}).get("images") or []
        for item in reversed(imgs):
            out = (comfy / "output" / item.get("subfolder", "") / item["filename"]).resolve()
            if out.is_file():
                # Mirror to unified outputs directory for Dashboard ZIP download
                mirror_dir = _worker_root() / "outputs" / "images"
                mirror_dir.mkdir(parents=True, exist_ok=True)
                shutil.copy2(out, mirror_dir / out.name)
                return out.read_bytes()
        raise RuntimeError("ComfyUI completed without output PNG")
    raise TimeoutError("Qwen Image generation timed out after 600s")


def image_health_fields() -> dict[str, Any]:
    """Return Qwen-Image capability flags merged into /health."""
    comfy_models = _comfy_dir() / "models"
    t2i_ready = (comfy_models / "diffusion_models" / Path(QWEN_T2I_UNET[1]).name).exists()
    edit_ready = (comfy_models / "diffusion_models" / Path(QWEN_EDIT_UNET[1]).name).exists()
    return {
        "qwen_image_supported": True,
        "qwen_edit_supported": True,
        "qwen_image_loaded": t2i_ready,
        "qwen_edit_loaded": edit_ready,
        "qwen_image_max_refs": 10,
        "qwen_image_resolutions": ["1K", "2K"],
        "image_engines": ["qwen_image", "minimax_h3", "sakura_gguf"],
        "vosr2_supported": True,
    }


class ImageGenPayload(BaseModel):
    prompt: str = Field(min_length=1)
    negative_prompt: str = ""
    engine: str = Field(default="qwen_image", pattern="^(qwen_image|minimax_h3|sakura_gguf)$")
    aspect_ratio: str = "9:16"
    resolution: str = "1K"
    width: int | None = None
    height: int | None = None
    steps: int = Field(default=24, ge=4, le=50)
    cfg: float = Field(default=4.0, ge=1.0, le=12.0)
    seed: int | None = None


class ImageEditPayload(BaseModel):
    prompt: str = Field(min_length=1)
    images_b64: list[str] = Field(min_length=1, max_length=10)
    negative_prompt: str = ""
    engine: str = Field(default="qwen_image", pattern="^(qwen_image|minimax_h3|sakura_gguf)$")
    aspect_ratio: str | None = None
    resolution: str = "1K"
    width: int | None = None
    height: int | None = None
    steps: int = Field(default=24, ge=4, le=50)
    cfg: float = Field(default=4.0, ge=1.0, le=12.0)
    seed: int | None = None


class AsyncImageJobPayload(BaseModel):
    mode: str = Field(default="generate", pattern="^(generate|edit)$")
    engine: str = Field(default="qwen_image", pattern="^(qwen_image|minimax_h3|sakura_gguf)$")
    prompt: str = Field(min_length=1)
    images_b64: list[str] = Field(default_factory=list, max_length=10)
    negative_prompt: str = ""
    aspect_ratio: str = "9:16"
    resolution: str = "1K"
    width: int | None = None
    height: int | None = None
    steps: int = Field(default=24, ge=4, le=50)
    cfg: float = Field(default=4.0, ge=1.0, le=12.0)
    seed: int | None = None


class ImageUpscalePayload(BaseModel):
    image_b64: str = Field(min_length=16)
    engine: str = Field(default="vosr2", pattern="^(vosr2|fast_sr)$")
    upscale: int = Field(default=2, ge=1, le=4)
    color_alignment: str = Field(default="wavelet", pattern="^(wavelet|adain|none)$")
    seed: int = 42


def _execute_generate(body: ImageGenPayload) -> dict[str, Any]:
    w, h = resolve_dimensions(body.aspect_ratio, body.resolution, body.width, body.height)
    seed = int(body.seed) if body.seed is not None else random.randint(1, 2**31 - 1)
    engine = str(body.engine or "qwen_image")
    with _gpu_guard():
        if _RELEASE_GPU_CB is not None:
            _RELEASE_GPU_CB(engine)
        if engine == "minimax_h3":
            import colab_h3_image
            colab_h3_image.link_or_copy_shared_clip(_comfy_dir() / "models", _worker_root() / "dwbkit" / "ComfyUI" / "models")
            _ensure_comfy_running()
            wf = colab_h3_image.build_h3_image_graph(
                body.prompt, width=w, height=h, steps=min(body.steps, 20), seed=seed,
                filename_prefix=f"h3_t2i_{uuid.uuid4().hex[:8]}",
            )
        elif engine == "sakura_gguf":
            import colab_image_extras
            _ensure_comfy_running()
            wf = colab_image_extras.build_sakura_gguf_graph(
                body.prompt, negative_prompt=body.negative_prompt, width=w, height=h,
                steps=min(body.steps, 20), cfg=min(body.cfg, 4.0), seed=seed,
                filename_prefix=f"sakura_t2i_{uuid.uuid4().hex[:8]}",
            )
        else:
            ensure_qwen_weights("t2i")
            _ensure_comfy_running()
            wf = build_qwen_t2i_graph(
                body.prompt,
                negative_prompt=body.negative_prompt,
                width=w,
                height=h,
                steps=body.steps,
                cfg=body.cfg,
                seed=seed,
                filename_prefix=f"qwen_t2i_{uuid.uuid4().hex[:8]}",
            )
        png_bytes = _run_image_graph(wf)
    return {
        "image_png_b64": base64.b64encode(png_bytes).decode("ascii"),
        "width": w,
        "height": h,
        "seed": seed,
        "engine": engine,
    }


def _execute_edit(body: ImageEditPayload) -> dict[str, Any]:
    raw_imgs = [_decode_b64_or_400(b, f"images_b64[{i}]") for i, b in enumerate(body.images_b64)]
    w = h = None
    if body.width and body.height:
        w, h = resolve_dimensions("1:1", body.resolution, body.width, body.height)
    elif body.aspect_ratio:
        w, h = resolve_dimensions(body.aspect_ratio, body.resolution)
    seed = int(body.seed) if body.seed is not None else random.randint(1, 2**31 - 1)
    engine = str(body.engine or "qwen_image")
    prefix = f"{engine}_edit_{uuid.uuid4().hex[:8]}"
    with _gpu_guard():
        if _RELEASE_GPU_CB is not None:
            _RELEASE_GPU_CB(engine)
        if engine == "minimax_h3":
            import colab_h3_image
            colab_h3_image.link_or_copy_shared_clip(_comfy_dir() / "models", _worker_root() / "dwbkit" / "ComfyUI" / "models")
            _ensure_comfy_running()
            img_names = _pack_extra_refs(raw_imgs, _comfy_dir() / "input", prefix)
            wf = colab_h3_image.build_h3_image_graph(
                body.prompt, ref_image_names=img_names, width=w or 1024, height=h or 1024,
                steps=min(body.steps, 20), seed=seed, filename_prefix=prefix,
            )
        elif engine == "sakura_gguf":
            import colab_image_extras
            _ensure_comfy_running()
            img_names = _pack_extra_refs(raw_imgs, _comfy_dir() / "input", prefix)
            wf = colab_image_extras.build_sakura_gguf_graph(
                body.prompt, negative_prompt=body.negative_prompt, ref_image_names=img_names,
                width=w or 768, height=h or 1344, steps=min(body.steps, 20), cfg=min(body.cfg, 4.0),
                seed=seed, filename_prefix=prefix,
            )
        else:
            ensure_qwen_weights("edit")
            _ensure_comfy_running()
            img_names = _pack_extra_refs(raw_imgs, _comfy_dir() / "input", prefix)
            wf = build_qwen_edit_graph(
                body.prompt,
                img_names,
                negative_prompt=body.negative_prompt,
                width=w,
                height=h,
                steps=body.steps,
                cfg=body.cfg,
                seed=seed,
                filename_prefix=prefix,
            )
        png_bytes = _run_image_graph(wf)
    return {
        "image_png_b64": base64.b64encode(png_bytes).decode("ascii"),
        "width": w,
        "height": h,
        "seed": seed,
        "num_refs": len(raw_imgs),
        "engine": f"{engine}_edit" if engine == "qwen_image" else engine,
    }


def _pil_upscale_fallback(raw_img: bytes, factor: int) -> bytes:
    import io
    from PIL import Image, ImageFilter

    img = Image.open(io.BytesIO(raw_img)).convert("RGB")
    new_size = (max(1, img.width * factor), max(1, img.height * factor))
    up = img.resize(new_size, Image.Resampling.LANCZOS).filter(
        ImageFilter.UnsharpMask(radius=1.2, percent=110, threshold=3)
    )
    buf = io.BytesIO()
    up.save(buf, format="PNG")
    return buf.getvalue()


def _execute_upscale(body: ImageUpscalePayload) -> dict[str, Any]:
    raw_img = _decode_b64_or_400(body.image_b64, "image_b64")
    prefix = f"{body.engine}_up_{uuid.uuid4().hex[:8]}"
    used_engine = body.engine
    with _gpu_guard():
        if _RELEASE_GPU_CB is not None:
            _RELEASE_GPU_CB(body.engine)
        import colab_image_extras
        try:
            _ensure_comfy_running()
            in_dir = _comfy_dir() / "input"
            in_dir.mkdir(parents=True, exist_ok=True)
            in_name = f"{prefix}_in.png"
            (in_dir / in_name).write_bytes(raw_img)
            if body.engine == "fast_sr":
                wf = colab_image_extras.build_fast_sr_upscale_graph(in_name, filename_prefix=prefix)
            else:
                wf = colab_image_extras.build_vosr2_upscale_graph(
                    in_name, upscale=body.upscale, color_alignment=body.color_alignment,
                    seed=body.seed, filename_prefix=prefix,
                )
            png_bytes = _run_image_graph(wf)
        except Exception as exc:
            print(f"[warn] ComfyUI upscale ({body.engine}) unavailable ({exc}); falling back to Lanczos", flush=True)
            png_bytes = _pil_upscale_fallback(raw_img, int(body.upscale or 2))
            used_engine = f"{body.engine}_lanczos_fallback"
    return {
        "image_png_b64": base64.b64encode(png_bytes).decode("ascii"),
        "upscale": body.upscale,
        "engine": used_engine,
    }


def _prune_jobs() -> None:
    now = time.time()
    keys = sorted(_IMAGE_JOBS.keys(), key=lambda k: _IMAGE_JOBS[k].get("created_at", 0.0), reverse=True)
    for idx, k in enumerate(keys):
        if _IMAGE_JOBS[k].get("status") == "running":
            continue
        if idx >= _MAX_RETAINED_JOBS or (now - float(_IMAGE_JOBS[k].get("created_at", now))) > _JOB_TTL_SEC:
            _IMAGE_JOBS.pop(k, None)


def build_image_router(verify_token, release_gpu_cb=None, gpu_lock=None) -> APIRouter:
    global _RELEASE_GPU_CB, _GPU_LOCK
    _RELEASE_GPU_CB = release_gpu_cb
    _GPU_LOCK = gpu_lock
    router = APIRouter()

    @router.post("/v1/image/generate", dependencies=[Depends(verify_token)])
    def image_generate(body: ImageGenPayload):
        return _execute_generate(body)

    @router.post("/v1/image/edit", dependencies=[Depends(verify_token)])
    def image_edit(body: ImageEditPayload):
        return _execute_edit(body)

    @router.post("/v1/jobs/image", dependencies=[Depends(verify_token)])
    def submit_image_job(body: AsyncImageJobPayload):
        if body.mode == "edit" and not body.images_b64:
            raise HTTPException(status_code=400, detail="mode='edit' requires at least 1 image in images_b64")
        jid = uuid.uuid4().hex[:16]
        with _IMAGE_JOBS_LOCK:
            _prune_jobs()
            _IMAGE_JOBS[jid] = {"job_id": jid, "status": "queued", "mode": body.mode, "created_at": time.time()}

        def _worker():
            with _IMAGE_JOBS_LOCK:
                _IMAGE_JOBS[jid]["status"] = "running"
            try:
                if body.mode == "edit":
                    res = _execute_edit(ImageEditPayload(
                        prompt=body.prompt, images_b64=body.images_b64, negative_prompt=body.negative_prompt,
                        engine=body.engine, aspect_ratio=body.aspect_ratio, resolution=body.resolution,
                        width=body.width, height=body.height, steps=body.steps, cfg=body.cfg, seed=body.seed,
                    ))
                else:
                    res = _execute_generate(ImageGenPayload(
                        prompt=body.prompt, negative_prompt=body.negative_prompt, engine=body.engine,
                        aspect_ratio=body.aspect_ratio, resolution=body.resolution, width=body.width,
                        height=body.height, steps=body.steps, cfg=body.cfg, seed=body.seed,
                    ))
                with _IMAGE_JOBS_LOCK:
                    _IMAGE_JOBS[jid].update(status="done", result=res)
            except Exception as exc:
                with _IMAGE_JOBS_LOCK:
                    _IMAGE_JOBS[jid].update(status="error", error=str(exc)[:400])

        threading.Thread(target=_worker, daemon=True).start()
        return {"job_id": jid, "status": "queued"}

    @router.post("/v1/jobs/image/upscale", dependencies=[Depends(verify_token)])
    def upscale_image_endpoint(body: ImageUpscalePayload):
        return _execute_upscale(body)

    @router.get("/v1/jobs/image/{job_id}", dependencies=[Depends(verify_token)])
    def get_image_job(job_id: str):
        with _IMAGE_JOBS_LOCK:
            job = _IMAGE_JOBS.get(job_id)
            if not job:
                raise HTTPException(status_code=404, detail="Unknown image job")
            return dict(job)

    return router
