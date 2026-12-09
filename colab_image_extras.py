"""Sakura Qwen-Image 2.1 Turbo (GGUF 4-8 step) and VOSR 2.0 (1-step Vision-Only Image SR) graphs.

Kept separate from colab_image_routes.py to maintain clean modular boundaries.
"""

from __future__ import annotations

from typing import Any

SAKURA_UNET_GGUF = (
    "webmp3/Sakura-Qwen-Image-2.1-Turbo-Uncensored-GGUF",
    "Sakura-Image-2.1-Turbo-Q8_0-7.07GiB.gguf",
    "diffusion_models",
)
SAKURA_CLIP_GGUF = (
    "webmp3/Sakura-Qwen-Image-2.1-Turbo-Uncensored-GGUF",
    "Sakura-TextEncoder-Qwen3VL-8B-Uncensored-4bit-4.68GiB.gguf",
    "text_encoders",
)
SAKURA_MMPROJ_GGUF = (
    "AtomicChat/Qwen-Image-2.1-Turbo-Uncensored-GGUF",
    "mmproj-Qwen-Image-2.1-Turbo-Uncensored-BF16.gguf",
    "text_encoders",
)
SAKURA_VAE = (
    "abenzerps/Qwen-Image-2.1-Uncensored-GGUF",
    "vae/qwen_image_2.1_vae_bf16.safetensors",
    "vae",
)


def build_sakura_gguf_graph(
    prompt: str,
    *,
    negative_prompt: str = "",
    ref_image_names: list[str] | None = None,
    width: int = 768,
    height: int = 1344,
    steps: int = 8,
    cfg: float = 1.0,
    seed: int = 42,
    filename_prefix: str = "sakura_qwen21",
) -> dict[str, Any]:
    """Build a 4-8 step Sakura Qwen-Image 2.1 Turbo GGUF graph (T2I or Multi-Ref Edit)."""
    w = max(512, min(2048, round(int(width) / 32) * 32))
    h = max(512, min(2048, round(int(height) / 32) * 32))
    eff_steps = max(4, min(20, int(steps)))
    refs = list(ref_image_names or [])

    nodes: dict[str, Any] = {
        "1": {
            "class_type": "UnetLoaderGGUFAdvanced",
            "inputs": {
                "unet_name": "Sakura-Image-2.1-Turbo-Q8_0-7.07GiB.gguf",
                "dequant_dtype": "default",
                "patch_dtype": "default",
                "patch_on_device": False,
            },
        },
        "2": {
            "class_type": "CLIPLoaderGGUF",
            "inputs": {
                "clip_name": "Sakura-TextEncoder-Qwen3VL-8B-Uncensored-4bit-4.68GiB.gguf",
                "type": "qwen_image",
            },
        },
        "3": {
            "class_type": "VAELoader",
            "inputs": {"vae_name": "qwen_image_2.1_vae_bf16.safetensors"},
        },
        "4": {
            "class_type": "ModelSamplingAuraFlow",
            "inputs": {"model": ["1", 0], "shift": 3.0},
        },
    }

    if refs:
        pos_inputs: dict[str, Any] = {"clip": ["2", 0], "vae": ["3", 0], "prompt": prompt}
        neg_inputs: dict[str, Any] = {"clip": ["2", 0], "vae": ["3", 0], "prompt": negative_prompt}
        for i, fname in enumerate(refs[:3], start=1):
            nid = f"ref_{i}"
            nodes[nid] = {"class_type": "LoadImage", "inputs": {"image": fname}}
            pos_inputs[f"image{i}"] = [nid, 0]
            neg_inputs[f"image{i}"] = [nid, 0]
        nodes["5"] = {"class_type": "TextEncodeQwenImageEditPlus", "inputs": pos_inputs}
        nodes["6"] = {"class_type": "TextEncodeQwenImageEditPlus", "inputs": neg_inputs}
    else:
        nodes["5"] = {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": prompt}}
        nodes["6"] = {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": negative_prompt}}

    nodes["7"] = {"class_type": "EmptySD3LatentImage", "inputs": {"width": w, "height": h, "batch_size": 1}}
    nodes["8"] = {
        "class_type": "KSampler",
        "inputs": {
            "model": ["4", 0],
            "positive": ["5", 0],
            "negative": ["6", 0],
            "latent_image": ["7", 0],
            "seed": int(seed),
            "steps": eff_steps,
            "cfg": float(cfg),
            "sampler_name": "euler",
            "scheduler": "simple",
            "denoise": 1.0,
        },
    }
    nodes["9"] = {"class_type": "VAEDecode", "inputs": {"samples": ["8", 0], "vae": ["3", 0]}}
    nodes["10"] = {"class_type": "SaveImage", "inputs": {"images": ["9", 0], "filename_prefix": filename_prefix}}
    return nodes


def build_vosr2_upscale_graph(
    image_name: str,
    *,
    upscale: int = 2,
    color_alignment: str = "wavelet",
    seed: int = 42,
    tile_size: int = 512,
    tile_overlap: int = 32,
    vae_tile_size: int = 1024,
    vae_tile_overlap: int = 32,
    dtype: str = "default",
    filename_prefix: str = "vosr2_up",
) -> dict[str, Any]:
    """Build a 1-step prompt-free VOSR 2.0 generative super-resolution graph with OOM-safe tiling."""
    align = color_alignment if color_alignment in ("wavelet", "adain", "none") else "wavelet"
    factor = max(1, min(4, int(upscale)))
    return {
        "1": {"class_type": "LoadImage", "inputs": {"image": image_name}},
        "2": {"class_type": "VOSR2ModelLoader", "inputs": {"model": "VOSR", "dtype": dtype}},
        "3": {
            "class_type": "VOSR2Upscale",
            "inputs": {
                "model": ["2", 0],
                "image": ["1", 0],
                "upscale": factor,
                "seed": int(seed),
                "color_alignment": align,
                "tile_size": int(tile_size),
                "tile_overlap": int(tile_overlap),
                "vae_tile_size": int(vae_tile_size),
                "vae_tile_overlap": int(vae_tile_overlap),
            },
        },
        "4": {"class_type": "SaveImage", "inputs": {"images": ["3", 0], "filename_prefix": filename_prefix}},
    }


def build_fast_sr_upscale_graph(
    image_name: str,
    *,
    model_name: str = "4x-ClearRealityV1.pth",
    filename_prefix: str = "fast_sr_up",
) -> dict[str, Any]:
    """Build a zero-flicker Fast SR (spandrel/ESRGAN) ComfyUI upscale graph."""
    return {
        "1": {"class_type": "LoadImage", "inputs": {"image": image_name}},
        "2": {"class_type": "UpscaleModelLoader", "inputs": {"model_name": model_name}},
        "3": {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["2", 0], "image": ["1", 0]}},
        "4": {"class_type": "SaveImage", "inputs": {"images": ["3", 0], "filename_prefix": filename_prefix}},
    }
