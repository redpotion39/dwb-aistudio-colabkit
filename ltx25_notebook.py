"""Standalone LTX-2.5 + ComfyUI-LTX2.5-MSR Character-Lock Drama Colab Notebook builder."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import unified_notebook

SETUP_CELL_CODE = r'''#@title 1. Setup ComfyUI + LTX-2.5 + MSR Character-Lock + Cloudflare Tunnel
MODEL_PRESET = "auto" #@param ["auto", "gguf_q4", "gguf_q8", "official_int8"]
ENABLE_MSR_CHARACTER_LOCK = True #@param {type:"boolean"}
ENABLE_2STAGE_UPSCALER = True #@param {type:"boolean"}
HF_TOKEN = "" #@param {type:"string"}

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

!nvidia-smi || echo "No GPU detected"
!if ! command -v ffmpeg >/dev/null 2>&1 || ! python3 -Im ensurepip --version >/dev/null 2>&1; then apt-get -qq update >/dev/null 2>&1 && apt-get -qq install -y ffmpeg libsndfile1 python3-venv >/dev/null 2>&1 || true; fi
!python3 -c 'import subprocess,sys,torch; g=subprocess.run(["nvidia-smi","--query-gpu=name","--format=csv,noheader"],capture_output=True,text=True).stdout.upper(); arch=getattr(torch.cuda,"get_arch_list",lambda:[])(); need=("5090" in g or "5080" in g or "B200" in g) and "sm_120" not in arch; print("[Blackwell RTX 5090] Upgrading PyTorch to cu128..." if need else f"[PyTorch] {torch.__version__} OK"); sys.exit(42 if need else 0)' || pip install -q --upgrade torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu128
!pip install -q --prefer-binary fastapi uvicorn pydantic huggingface_hub hf_transfer gguf sentencepiece protobuf av pyngrok
!if [ ! -x /usr/local/bin/cloudflared ]; then curl -fsSL -o /usr/local/bin/cloudflared https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 && chmod +x /usr/local/bin/cloudflared; fi

WORKER_ROOT = Path(os.environ.get("WORKER_ROOT") or ("/content" if Path("/content").is_dir() else "/workspace/vdolab_worker"))
WORKER_ROOT.mkdir(parents=True, exist_ok=True)

def _resolve_hf_token():
    tok = (HF_TOKEN or os.environ.get("HF_TOKEN") or os.environ.get("HUGGING_FACE_HUB_TOKEN") or "").strip()
    if tok:
        return tok
    try:
        from google.colab import userdata
        tok = (userdata.get("HF_TOKEN") or "").strip()
        if tok:
            return tok
    except Exception:
        pass
    if (WORKER_ROOT / ".hf_token").is_file():
        try:
            return (WORKER_ROOT / ".hf_token").read_text(encoding="utf-8").strip()
        except Exception:
            pass
    return ""

hf_tok = _resolve_hf_token()
os.environ["HF_HUB_ENABLE_HF_TRANSFER"] = "1"
os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"
os.environ["TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD"] = "1"
if hf_tok:
    os.environ["HF_TOKEN"] = hf_tok
    os.environ["HUGGING_FACE_HUB_TOKEN"] = hf_tok
    try:
        (WORKER_ROOT / ".hf_token").write_text(hf_tok + "\n", encoding="utf-8")
        os.chmod(WORKER_ROOT / ".hf_token", 0o600)
    except Exception:
        pass

COMFY = WORKER_ROOT / "ltx25_comfy"
if not (COMFY / ".git").is_dir():
    subprocess.run(["git", "clone", "--depth", "1", "https://github.com/Comfy-Org/ComfyUI.git", str(COMFY)], check=True)
else:
    subprocess.run(["git", "-C", str(COMFY), "pull", "--ff-only"], check=False)

# Filter torch/torchvision/torchaudio so Colab's preinstalled CUDA PyTorch is preserved.
req_lines = [
    ln for ln in (COMFY / "requirements.txt").read_text(encoding="utf-8").splitlines()
    if ln.strip() and not ln.strip().startswith("#")
    and not ln.strip().lower().split("==")[0].split(">=")[0].split("<")[0].strip() in ("torch", "torchvision", "torchaudio")
]
filtered_req = Path("/tmp/comfy_colab_reqs.txt")
filtered_req.write_text("\n".join(req_lines) + "\n", encoding="utf-8")
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--prefer-binary", "-r", str(filtered_req)], check=True)

custom_repos = [
    ("ComfyUI-VideoHelperSuite", "https://github.com/Kosinkadink/ComfyUI-VideoHelperSuite.git"),
    ("ComfyUI-GGUF", "https://github.com/city96/ComfyUI-GGUF.git"),
    ("ComfyUI-LTX2.5-MSR", "https://github.com/liconstudio/ComfyUI-LTX2.5-MSR.git"),
]
for name, url in custom_repos:
    dest = COMFY / "custom_nodes" / name
    if not (dest / ".git").is_dir():
        subprocess.run(["git", "clone", "--depth", "1", url, str(dest)], check=True)
    req = dest / "requirements.txt"
    if req.is_file():
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--prefer-binary", "-r", str(req)], check=True)

try:
    gpu_name = subprocess.check_output(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], text=True).splitlines()[0].strip()
except Exception:
    gpu_name = "CPU"
gpu_upper = gpu_name.upper()
is_big_gpu = any(k in gpu_upper for k in ("A100", "H100", "H200", "4090", "5090", "A6000"))

from huggingface_hub import auth_check, hf_hub_download

def _can_access_official(tok: str) -> bool:
    if not tok:
        return False
    try:
        auth_check("Lightricks/LTX-2.5", token=tok)
        return True
    except Exception:
        return False

has_official_access = _can_access_official(hf_tok)
preset = MODEL_PRESET
if preset == "auto":
    if has_official_access:
        preset = "official_int8"
    else:
        preset = "gguf_q8" if is_big_gpu else "gguf_q4"

free_gb = shutil.disk_usage(WORKER_ROOT).free / (1024**3)
print(f"[LTX-2.5] GPU={gpu_name} | FreeDisk={free_gb:.1f}GB | Preset={preset} | OfficialHF={has_official_access} | MSR={ENABLE_MSR_CHARACTER_LOCK} | Upscaler={ENABLE_2STAGE_UPSCALER}")
if free_gb < 45.0:
    print(f"[warn] Low disk space ({free_gb:.1f}GB free). LTX-2.5 needs ~42–55GB with symlinks.", flush=True)

def _dl(repo_id: str, filename: str, target_dir: Path, token: str | None = None) -> str:
    target_dir.mkdir(parents=True, exist_ok=True)
    local_name = Path(filename).name
    out_path = target_dir / local_name
    if out_path.exists() and out_path.stat().st_size > 1_000_000:
        print(f"  [cached] {local_name}")
        return local_name
    print(f"  [download] {repo_id}/{filename} -> {out_path}")
    cached = Path(hf_hub_download(repo_id=repo_id, filename=filename, token=token or None)).resolve()
    if out_path.is_symlink() or out_path.exists():
        out_path.unlink()
    # Symlink avoids duplicating 40-55 GB of weights on Colab's limited disk.
    out_path.symlink_to(cached)
    return local_name

models_root = COMFY / "models"
if preset == "official_int8":
    if not has_official_access:
        raise RuntimeError("official_int8 requires HF_TOKEN with Lightricks/LTX-2.5 license accepted on Hugging Face.")
    unet_name = _dl("Lightricks/LTX-2.5", "diffusion_models/ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors", models_root / "diffusion_models", hf_tok)
    clip_name = _dl("Lightricks/LTX-2.5", "text_encoders/gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors", models_root / "text_encoders", hf_tok)
    use_gguf = False
else:
    gguf_file = "distilled/ltx-2.5-22b-distilled-Q8_0.gguf" if preset == "gguf_q8" else "distilled/ltx-2.5-22b-distilled-UD-Q4_K_XL.gguf"
    unet_name = _dl("unsloth/LTX-2.5-GGUF", gguf_file, models_root / "unet", hf_tok or None)
    if has_official_access:
        clip_name = _dl("Lightricks/LTX-2.5", "text_encoders/gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors", models_root / "text_encoders", hf_tok)
    else:
        clip_name = _dl("unsloth/LTX-2.5-GGUF", "text_encoders/gemma4-12b-with-proj-ltx-2.5-bf16.safetensors", models_root / "text_encoders", None)
    use_gguf = True

video_vae = _dl("unsloth/LTX-2.5-GGUF", "vae/ltx-2.5-video-vae-conv-bf16.safetensors", models_root / "vae", None)
audio_vae = _dl("unsloth/LTX-2.5-GGUF", "vae/ltx-2.5-audio-vae-bf16.safetensors", models_root / "vae", None)

lora_name = ""
if ENABLE_MSR_CHARACTER_LOCK:
    lora_name = _dl("LiconStudio/LTX-2.5-Multiple-Subject-Reference", "LTX-2.5-Licon-MSR-V2.safetensors", models_root / "loras", None)

upscaler_name = ""
if ENABLE_2STAGE_UPSCALER:
    upscaler_name = _dl("unsloth/LTX-2.5-GGUF", "latent_upscale_models/ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors", models_root / "latent_upscale_models", None)

cfg = {
    "preset": preset,
    "use_gguf": use_gguf,
    "unet_name": unet_name,
    "clip_name": clip_name,
    "video_vae": video_vae,
    "audio_vae": audio_vae,
    "lora_name": lora_name,
    "upscaler_name": upscaler_name,
    "gpu_name": gpu_name,
}
(WORKER_ROOT / "ltx25_model_config.json").write_text(json.dumps(cfg, indent=2), encoding="utf-8")
print("LTX-2.5 model setup complete:", json.dumps(cfg, indent=2))
'''


def _build_tunnel_cell() -> str:
    code = unified_notebook.TUNNEL_LAUNCHER_CODE
    code = code.replace("#@title 🚀 Start Unified Worker + Tunnel (Cloudflare / Vast.ai)\n", "#@title 3. Start LTX-2.5 Drama Worker + Tunnel (Cloudflare / Vast.ai)\n")
    code = code.replace('PRELOAD_VOXCPM2 = True #@param {type:"boolean"}\n', "")
    preload_block = (
        'if PRELOAD_VOXCPM2:\n'
        '    try:\n'
        '        from huggingface_hub import snapshot_download\n'
        '        print("Preloading openbmb/VoxCPM2 weights (first run only, avoids first-request timeout)...", flush=True)\n'
        '        snapshot_download(repo_id=os.environ.get("VOXCPM_MODEL_ID", "openbmb/VoxCPM2"))\n'
        '    except Exception as _exc:\n'
        '        print(f"[warn] VoxCPM2 preload skipped: {_exc}", flush=True)\n\n'
    )
    if preload_block in code:
        code = code.replace(preload_block, "")
    code = code.replace(
        'subprocess.run(["pkill", "-f", "bdub_colab_server:app"], stderr=subprocess.DEVNULL)',
        'subprocess.run(["pkill", "-f", "ltx25_colab_server:app"], stderr=subprocess.DEVNULL)\n'
        'subprocess.run(["pkill", "-f", "ltx25_comfy/main.py"], stderr=subprocess.DEVNULL)',
    )
    code = code.replace("bdub_colab_server:app", "ltx25_colab_server:app")
    code = code.replace("PYTHONPATH=f\"{WORKER_ROOT}:{WORKER_ROOT / 'dwbkit'}\"", "PYTHONPATH=str(WORKER_ROOT)")
    code = code.replace(
        'Unified vdoLab + H3 + LTX-2.5 + Qwen Image Worker [v2.5.0] READY!',
        'LTX-2.5 Character-Lock Drama Worker READY! Paste Tunnel URL + API_TOKEN into vdoLab / run_pipeline.py / benchmark_ltx25.py:',
    )
    return code


def build_ltx25_notebook(
    h3_root: str | Path,
    title: str = "ltx25_drama_colab",
    gpu_type: str = "L4",
) -> dict[str, Any]:
    """Build standalone Colab nbformat-4 notebook for LTX-2.5 MSR character-lock drama."""
    root = Path(h3_root)
    write_parts = [
        "import os\n",
        "from pathlib import Path\n",
        "WORKER_ROOT = Path(os.environ.get('WORKER_ROOT') or ('/content' if Path('/content').is_dir() else '/workspace/vdolab_worker'))\n",
        "WORKER_ROOT.mkdir(parents=True, exist_ok=True)\n",
    ]
    for mod_name in ("ltx25_recipe.py", "ltx25_worker.py", "ltx25_colab_server.py"):
        src = (root / mod_name).read_text(encoding="utf-8-sig")
        write_parts.append(f"(WORKER_ROOT / {mod_name!r}).write_text({src!r}, encoding='utf-8')\n")
    write_parts.append("print(f'Wrote LTX-2.5 Character-Lock Drama worker files into {WORKER_ROOT}.')\n")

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
                    "# LTX-2.5 Character-Lock Drama Worker (Cloudflare Tunnel + Speed Benchmark)\n\n",
                    "Notebook แยกสำหรับทดสอบความเร็ว + ล็อกหน้าตัวละคร + ทำละครสั้นด้วย **Lightricks LTX-2.5 Distilled** และ **`ComfyUI-LTX2.5-MSR V2`** (ล็อกหน้าได้สูงสุด 4 ตัวละคร `pic1..pic4` + ฉาก `background` + เสียงพูด/เสียงสิ่งแวดล้อมในตัว):\n",
                    "- **ไม่ต้องใส่ `HF_TOKEN` ก็รันได้ทันที (`auto`):** โหลดโมเดล GGUF ไม่ติด gate (`unsloth/LTX-2.5-GGUF` `UD-Q4_K_XL` บน L4 / `Q8_0` บน A100) + `LTX-2.5-Licon-MSR-V2.safetensors` (ใช้ symlink ไม่ก๊อปปี้ซ้ำ)\n",
                    "- **ถ้ามี `HF_TOKEN` (กดรับสิทธิ์ `Lightricks/LTX-2.5` แล้ว):** เลือก/ใช้ `official_int8` (`21.5GB + 15.37GB`) เพื่อลด RAM และเพิ่มความเร็วบน L4 / A100\n",
                    "- **ใช้ Cloudflare Tunnel (`*.trycloudflare.com`) เป็นค่าเริ่มต้น** และรองรับ endpoint `/v1/h3/jobs` ตรงกับ `run_pipeline.py` และ `benchmark_ltx25.py` เพื่อเทียบเวลาต่อช็อตกับ MiniMax H3 ได้ทันที",
                ],
            },
            cell(SETUP_CELL_CODE),
            cell("".join(write_parts)),
            cell(_build_tunnel_cell()),
        ],
    }
