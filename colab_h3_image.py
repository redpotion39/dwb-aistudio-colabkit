"""MiniMax-H3-Image (W4A8) T2I & Multi-Ref Edit graph builder sharing Qwen3-VL 32B with H3 Video.

Adapted from 9AStudio's shared-encoder architecture:
- Reuses `qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors` (15.69 GB) already downloaded by MiniMax-H3 Video.
- Adds only `minimax_h3_image_pruned_w4a8.safetensors` (12.55 GB) + `minimax_h3_image_vae_fp16.safetensors` (1.17 GB).
- Runs 6-step CFG 1.0 euler/simple via ComfyUI's native `MiniMaxH3ImageConditioning`.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any

H3_IMAGE_UNET = (
    "Comfy-Org/MiniMax-H3-Image",
    "diffusion_models/minimax_h3_image_pruned_w4a8.safetensors",
    "diffusion_models",
)
H3_IMAGE_VAE = (
    "Comfy-Org/MiniMax-H3-Image",
    "vae/minimax_h3_image_vae_fp16.safetensors",
    "vae",
)
H3_IMAGE_SHARED_CLIP = (
    "Comfy-Org/MiniMax-H3",
    "text_encoders/qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors",
    "text_encoders",
)


def link_or_copy_shared_clip(target_models_dir: Path, shared_h3_models_dir: Path) -> Path | None:
    """Reuse qwen3vl_32b from H3 Video models dir via symlink/hardlink (saves 15.69 GB download)."""
    clip_name = Path(H3_IMAGE_SHARED_CLIP[1]).name
    dest = target_models_dir / "text_encoders" / clip_name
    if dest.is_file() and dest.stat().st_size > 1_000_000:
        return dest
    src = shared_h3_models_dir / "text_encoders" / clip_name
    if not (src.is_file() and src.stat().st_size > 1_000_000):
        return None
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.symlink(src, dest)
    except OSError:
        try:
            os.link(src, dest)
        except OSError:
            shutil.copy2(src, dest)
    return dest


def build_h3_image_graph(
    prompt: str,
    *,
    ref_image_names: list[str] | None = None,
    width: int = 1024,
    height: int = 1024,
    steps: int = 6,
    seed: int = 42,
    filename_prefix: str = "h3_image",
) -> dict[str, Any]:
    """Build a ComfyUI API graph for MiniMax-H3-Image W4A8 (T2I or Multi-Ref Edit)."""
    w = max(512, min(4096, round(int(width) / 32) * 32))
    h = max(512, min(4096, round(int(height) / 32) * 32))
    eff_steps = max(4, min(20, int(steps)))

    nodes: dict[str, Any] = {
        "1": {
            "class_type": "UNETLoader",
            "inputs": {
                "unet_name": "minimax_h3_image_pruned_w4a8.safetensors",
                "weight_dtype": "default",
            },
        },
        "2": {
            "class_type": "CLIPLoader",
            "inputs": {
                "clip_name": "qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors",
                "type": "minimax",
                "device": "default",
            },
        },
        "3": {
            "class_type": "VAELoader",
            "inputs": {"vae_name": "minimax_h3_image_vae_fp16.safetensors"},
        },
    }

    cond_inputs: dict[str, Any] = {
        "clip": ["2", 0],
        "vae": ["3", 0],
        "prompt": prompt,
        "width": w,
        "height": h,
    }
    for idx, fname in enumerate((ref_image_names or [])[:9], start=1):
        nid = f"ref_{idx}"
        nodes[nid] = {"class_type": "LoadImage", "inputs": {"image": fname}}
        cond_inputs[f"images.image_{idx}"] = [nid, 0]

    nodes["4"] = {"class_type": "MiniMaxH3ImageConditioning", "inputs": cond_inputs}
    nodes["5"] = {"class_type": "RandomNoise", "inputs": {"noise_seed": int(seed)}}
    nodes["6"] = {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler"}}
    nodes["7"] = {
        "class_type": "BasicScheduler",
        "inputs": {"model": ["1", 0], "scheduler": "simple", "steps": eff_steps, "denoise": 1.0},
    }
    nodes["8"] = {
        "class_type": "BasicGuider",
        "inputs": {"model": ["1", 0], "conditioning": ["4", 0]},
    }
    nodes["9"] = {
        "class_type": "SamplerCustomAdvanced",
        "inputs": {
            "noise": ["5", 0],
            "guider": ["8", 0],
            "sampler": ["6", 0],
            "sigmas": ["7", 0],
            "latent_image": ["4", 1],
        },
    }
    nodes["10"] = {"class_type": "VAEDecode", "inputs": {"samples": ["9", 0], "vae": ["3", 0]}}
    nodes["11"] = {
        "class_type": "SaveImage",
        "inputs": {"images": ["10", 0], "filename_prefix": filename_prefix},
    }
    return nodes
