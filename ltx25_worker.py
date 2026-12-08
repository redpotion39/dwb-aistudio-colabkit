"""ComfyUI runner and benchmark metrics for LTX-2.5 + MSR character lock."""

from __future__ import annotations

import json
import os
import re
import shutil
import site
import socket
import subprocess
import sys
import time
import urllib.error
from pathlib import Path
from urllib.request import Request, urlopen

from ltx25_recipe import (
    LTX25_FAST_RECIPE,
    LTX25_HQ_RECIPE,
    make_ltx25_graph,
    media_paths,
)

WORKER_ROOT = Path(os.environ.get("WORKER_ROOT") or ("/content" if Path("/content").is_dir() else "/workspace/vdolab_worker"))
COMFY = WORKER_ROOT / "ltx25_comfy"
API = "http://127.0.0.1:8188"
CFG_PATH = WORKER_ROOT / "ltx25_model_config.json"
_REQS_SKIP = {"torch", "torchvision", "torchaudio"}
_LTX_ISOLATED_PKGS = (
    "comfy-aimdo",
    "comfy-kitchen",
    "comfyui-frontend-package",
    "comfyui-workflow-templates",
    "comfyui-embedded-docs",
    "av",
)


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


def _ltx_python() -> str:
    venv_dir = WORKER_ROOT / "ltx25_venv"
    win_py = venv_dir / "Scripts" / "python.exe"
    py = win_py if win_py.is_file() else (venv_dir / "bin" / "python")
    if _probe_venv(py, "import pip"):
        return str(py)
    if venv_dir.exists():
        shutil.rmtree(venv_dir, ignore_errors=True)
    for cmd in (
        [sys.executable, "-m", "venv", "--system-site-packages", str(venv_dir)],
        (["uv", "venv", "--system-site-packages", "--seed", "--python", sys.executable, str(venv_dir)] if shutil.which("uv") else []),
        [sys.executable, "-m", "venv", "--system-site-packages", "--without-pip", str(venv_dir)],
    ):
        if not cmd:
            continue
        try:
            subprocess.run(cmd, check=True)
            py = win_py if win_py.is_file() else (venv_dir / "bin" / "python")
            if not _probe_venv(py, "import pip"):
                _bridge_system_site(venv_dir)
            if _probe_venv(py, "import pip"):
                return str(py)
        except Exception:
            pass
        shutil.rmtree(venv_dir, ignore_errors=True)
    return sys.executable


def _wait_port_free(port: int = 8188, timeout: float = 15.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.5)
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return
        time.sleep(0.4)


def _comfy_req(path: str, data: dict | None = None) -> dict:
    req = Request(
        API + path,
        data=json.dumps(data).encode("utf-8") if data is not None else None,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"ComfyUI HTTP {exc.code} on {path}: {body[:800]}") from exc


def _hf_token() -> str:
    tok = (os.environ.get("HF_TOKEN") or "").strip()
    if tok:
        return tok
    tok_file = WORKER_ROOT / ".hf_token"
    if tok_file.is_file():
        return tok_file.read_text(encoding="utf-8").strip()
    return ""


def ensure_ltx25_setup(
    preset: str = "auto",
    *,
    enable_msr: bool = True,
    enable_upscaler: bool = True,
    progress_cb=None,
) -> dict:
    """Lazy-install ComfyUI + custom nodes + LTX-2.5 weights on demand (for Unified Worker & Dashboard)."""
    if CFG_PATH.is_file() and (COMFY / "main.py").is_file():
        return load_model_config()

    def rep(msg: str) -> None:
        if progress_cb:
            progress_cb(msg)

    os.environ["HF_HUB_ENABLE_HF_TRANSFER"] = "1"
    hf_tok = _hf_token()
    if hf_tok:
        os.environ["HF_TOKEN"] = hf_tok

    if not (COMFY / ".git").is_dir():
        rep("Cloning ComfyUI for LTX-2.5...")
        COMFY.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "clone", "--depth", "1", "https://github.com/Comfy-Org/ComfyUI.git", str(COMFY)], check=True)
    py_exec = _ltx_python()
    req_lines: list[str] = []
    isolated_pkgs: list[str] = []
    for ln in (COMFY / "requirements.txt").read_text(encoding="utf-8").splitlines():
        s = ln.strip()
        if not s or s.startswith("#"):
            continue
        pkg = re.split(r"[=<>!~;\[]", s, maxsplit=1)[0].strip().lower()
        if pkg in _REQS_SKIP:
            continue
        req_lines.append(s)
        if pkg in _LTX_ISOLATED_PKGS:
            isolated_pkgs.append(s)
    tmp_req = WORKER_ROOT / ".ltx25_comfy_reqs.txt"
    tmp_req.parent.mkdir(parents=True, exist_ok=True)
    tmp_req.write_text("\n".join(req_lines) + "\n", encoding="utf-8")
    try:
        subprocess.run([py_exec, "-m", "pip", "install", "-q", "-r", str(tmp_req)], check=True)
        if isolated_pkgs and py_exec != sys.executable:
            subprocess.run([py_exec, "-m", "pip", "install", "-q", "--no-deps", "--force-reinstall", *isolated_pkgs], check=True)
        if not _probe_venv(Path(py_exec), "import yaml"):
            subprocess.run([py_exec, "-m", "pip", "install", "-q", "--ignore-installed", "pyyaml"], check=True)
    finally:
        tmp_req.unlink(missing_ok=True)

    custom_repos = [
        ("ComfyUI-VideoHelperSuite", "https://github.com/Kosinkadink/ComfyUI-VideoHelperSuite.git"),
        ("ComfyUI-GGUF", "https://github.com/city96/ComfyUI-GGUF.git"),
        ("ComfyUI-LTX2.5-MSR", "https://github.com/liconstudio/ComfyUI-LTX2.5-MSR.git"),
    ]
    for name, url in custom_repos:
        dest = COMFY / "custom_nodes" / name
        if not (dest / ".git").is_dir():
            rep(f"Cloning {name}...")
            subprocess.run(["git", "clone", "--depth", "1", url, str(dest)], check=True)
        req = dest / "requirements.txt"
        if req.is_file():
            subprocess.run([py_exec, "-m", "pip", "install", "-q", "-r", str(req)], check=True)

    try:
        gpu_name = subprocess.check_output(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], text=True).splitlines()[0].strip()
    except Exception:
        gpu_name = "CPU"
    is_big_gpu = any(k in gpu_name.upper() for k in ("A100", "H100", "H200", "4090", "5090", "A6000"))

    from huggingface_hub import auth_check, hf_hub_download

    has_official = False
    if hf_tok:
        try:
            auth_check("Lightricks/LTX-2.5", token=hf_tok)
            has_official = True
        except Exception:
            has_official = False

    chosen = preset
    if chosen == "auto":
        chosen = "official_int8" if has_official else ("gguf_q8" if is_big_gpu else "gguf_q4")

    def _dl(repo_id: str, filename: str, target_dir: Path, token: str | None = None) -> str:
        target_dir.mkdir(parents=True, exist_ok=True)
        local_name = Path(filename).name
        out_path = target_dir / local_name
        if out_path.exists() and out_path.stat().st_size > 1_000_000:
            return local_name
        rep(f"Downloading {local_name}...")
        cached = Path(hf_hub_download(repo_id=repo_id, filename=filename, token=token or None)).resolve()
        if out_path.is_symlink() or out_path.exists():
            out_path.unlink()
        out_path.symlink_to(cached)
        return local_name

    models_root = COMFY / "models"
    if chosen == "official_int8" and has_official:
        unet_name = _dl("Lightricks/LTX-2.5", "diffusion_models/ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors", models_root / "diffusion_models", hf_tok)
        clip_name = _dl("Lightricks/LTX-2.5", "text_encoders/gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors", models_root / "text_encoders", hf_tok)
        use_gguf = False
    else:
        gguf_file = "distilled/ltx-2.5-22b-distilled-Q8_0.gguf" if chosen == "gguf_q8" else "distilled/ltx-2.5-22b-distilled-UD-Q4_K_XL.gguf"
        unet_name = _dl("unsloth/LTX-2.5-GGUF", gguf_file, models_root / "unet", hf_tok or None)
        clip_name = (
            _dl("Lightricks/LTX-2.5", "text_encoders/gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors", models_root / "text_encoders", hf_tok)
            if has_official
            else _dl("unsloth/LTX-2.5-GGUF", "text_encoders/gemma4-12b-with-proj-ltx-2.5-bf16.safetensors", models_root / "text_encoders", None)
        )
        use_gguf = True

    video_vae = _dl("unsloth/LTX-2.5-GGUF", "vae/ltx-2.5-video-vae-conv-bf16.safetensors", models_root / "vae", None)
    audio_vae = _dl("unsloth/LTX-2.5-GGUF", "vae/ltx-2.5-audio-vae-bf16.safetensors", models_root / "vae", None)
    lora_name = _dl("LiconStudio/LTX-2.5-Multiple-Subject-Reference", "LTX-2.5-Licon-MSR-V2.safetensors", models_root / "loras", None) if enable_msr else ""
    upscaler_name = _dl("unsloth/LTX-2.5-GGUF", "latent_upscale_models/ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors", models_root / "latent_upscale_models", None) if enable_upscaler else ""

    cfg = {
        "preset": chosen, "use_gguf": use_gguf, "unet_name": unet_name, "clip_name": clip_name,
        "video_vae": video_vae, "audio_vae": audio_vae, "lora_name": lora_name,
        "upscaler_name": upscaler_name, "gpu_name": gpu_name,
    }
    CFG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CFG_PATH.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    return cfg


def load_model_config() -> dict:
    if not CFG_PATH.is_file():
        raise RuntimeError(f"Missing {CFG_PATH} — run Cell 1 first.")
    return json.loads(CFG_PATH.read_text(encoding="utf-8"))


def _extract_comfy_error(record: dict) -> str:
    messages = (record.get("status") or {}).get("messages") or []
    for item in messages:
        if isinstance(item, (list, tuple)) and len(item) >= 2 and item[0] == "execution_error":
            info = item[1] if isinstance(item[1], dict) else {}
            node_type = info.get("node_type") or info.get("node_id") or "unknown"
            exc_msg = str(info.get("exception_message") or info.get("exception_type") or "").strip()
            if exc_msg:
                return f"{node_type}: {exc_msg[:400]}"
    return f"ComfyUI LTX-2.5 render failed — check {WORKER_ROOT / 'ltx25_comfy.log'}"


def start_comfy(gpu_tier: str, report) -> subprocess.Popen:
    cfg = load_model_config()
    report("กำลังเปิด ComfyUI สำหรับ LTX-2.5")
    subprocess.run(["pkill", "-f", "ltx25_comfy/main.py"], stderr=subprocess.DEVNULL)
    subprocess.run(["pkill", "-f", "qwen_comfy/main.py"], stderr=subprocess.DEVNULL)
    subprocess.run(["pkill", "-f", "dwbkit/ComfyUI/main.py"], stderr=subprocess.DEVNULL)
    _wait_port_free(8188, timeout=15.0)

    log = WORKER_ROOT / "ltx25_comfy.log"
    listen_host = os.environ.get("COMFY_HOST", os.environ.get("WORKER_HOST", "127.0.0.1"))
    cmd = [_ltx_python(), str(COMFY / "main.py"), "--listen", listen_host, "--port", "8188", "--disable-auto-launch"]
    if gpu_tier == "t4":
        cmd.extend(["--lowvram", "--disable-pinned-memory", "--reserve-vram", "1.0"])
    elif gpu_tier == "l4":
        cmd.extend(["--reserve-vram", "1.0"])
    with log.open("wb") as stream:
        proc = subprocess.Popen(cmd, cwd=COMFY, stdout=stream, stderr=subprocess.STDOUT)
    try:
        for _ in range(150):
            if proc.poll() is not None:
                tail = log.read_text(encoding="utf-8", errors="replace")[-600:] if log.is_file() else ""
                raise RuntimeError(f"ComfyUI exited early (rc={proc.returncode}): {tail}")
            try:
                types = _comfy_req("/object_info")
            except (OSError, RuntimeError):
                time.sleep(2)
                continue
            needed = {
                "UnetLoaderGGUF" if cfg.get("use_gguf", True) else "UNETLoader",
                "CLIPLoader", "VAELoader", "CLIPTextEncode",
                "EmptyLTXVLatentVideo", "LTXVEmptyLatentAudio", "LTXVConcatAVLatent",
                "LTXVSeparateAVLatent", "LTXVConditioning", "LTXVCropGuides",
                "LTXVAudioVAEDecode", "LTXVAudioVAEEncode", "LTXVImgToVideoInplace",
                "ManualSigmas", "CFGGuider", "VAEDecodeTiled", "VHS_VideoCombine",
            }
            if cfg.get("lora_name"):
                needed.update({"ComfyUILTX25MSRICLoRALoader", "ComfyUILTX25MSRMultiReferenceGuide"})
            if cfg.get("upscaler_name"):
                needed.update({"LatentUpscaleModelLoader", "LTXVLatentUpsampler", "LTXVDualCFGGuider"})
            missing = sorted(needed.difference(types))
            if missing:
                raise RuntimeError("ขาด ComfyUI nodes: " + ", ".join(missing))
            return proc
        raise RuntimeError("ComfyUI did not become ready within 5 minutes")
    except BaseException:
        proc.terminate()
        raise


def run_graph(workflow: dict, prefix: str) -> Path:
    prompt_id = _comfy_req("/prompt", {"prompt": workflow})["prompt_id"]
    out_root = (COMFY / "output").resolve()
    while True:
        record = _comfy_req("/history/" + prompt_id).get(prompt_id)
        if not record:
            time.sleep(2)
            continue
        if (record.get("status") or {}).get("status_str") == "error":
            raise RuntimeError(_extract_comfy_error(record))
        outputs = record.get("outputs", {})
        movie_out = outputs.get("movie", {})
        for key in ("gifs", "videos"):
            for clip in reversed(movie_out.get(key, [])):
                dest = (out_root / clip.get("subfolder", "") / clip["filename"]).resolve()
                if dest.is_relative_to(out_root) and dest.is_file() and dest.name.startswith(prefix) and dest.suffix == ".mp4":
                    return dest
        raise RuntimeError("ComfyUI did not return MP4 output")


def render_job(job: dict, box: Path, gpu_tier: str) -> Path:
    cfg = load_model_config()
    raw = job["raw"]
    recipe = job.get("recipe") or LTX25_FAST_RECIPE
    if recipe == LTX25_HQ_RECIPE and not cfg.get("upscaler_name"):
        raise RuntimeError("Upscaler not downloaded — enable ENABLE_2STAGE_UPSCALER in Cell 1 or use ltx25-msr-fast-v1")
    for rel in media_paths(raw):
        shutil.copyfile(box / rel, COMFY / "input" / Path(rel).name)
    workflow = make_ltx25_graph(
        raw,
        int(job.get("seed") or 42),
        job["id"],
        recipe=recipe,
        gpu_tier=gpu_tier,
        unet_name=cfg["unet_name"],
        clip_name=cfg["clip_name"],
        video_vae=cfg["video_vae"],
        audio_vae=cfg["audio_vae"],
        lora_name=cfg.get("lora_name") or "",
        upscaler_name=cfg.get("upscaler_name") or "",
        use_gguf=bool(cfg.get("use_gguf", True)),
    )
    return run_graph(workflow, "kit_" + job["id"])
