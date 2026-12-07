"""Stdlib-only LTX-2.5 Distilled + ComfyUI-LTX2.5-MSR recipe and ComfyUI graph builder."""

from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any

LTX25_FAST_RECIPE = "ltx25-msr-fast-v1"
LTX25_HQ_RECIPE = "ltx25-msr-hq-v1"
LTX25_RECIPES = (LTX25_FAST_RECIPE, LTX25_HQ_RECIPE)

FPS = 24
ASPECTS = {"16:9": (16, 9), "9:16": (9, 16), "1:1": (1, 1)}
ASSET_PATH = re.compile(r"^(?:assets/[a-f0-9]{64}\.png|audio/[a-f0-9]{64}\.(?:wav|mp3|flac))$")
DEFAULT_NEGATIVE = "subtitles, watermark, worst quality, blurry, jittery, distorted, inconsistent appearance"

MSR_LORA_FILE = "LTX-2.5-Licon-MSR-V2.safetensors"
VIDEO_VAE_FILE = "ltx-2.5-video-vae-conv-bf16.safetensors"
AUDIO_VAE_FILE = "ltx-2.5-audio-vae-bf16.safetensors"
UPSCALER_FILE = "ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors"

STAGE1_SIGMAS = "1.0, 0.99375, 0.9875, 0.98125, 0.975, 0.909375, 0.725, 0.421875, 0.0"
STAGE2_SIGMAS = "0.85, 0.7250, 0.4219, 0.0"

_SUBJ_REF_RE = re.compile(r"<(?:Subject|Picture)\s+(\d+)>", re.IGNORECASE)
_DIALOGUE_RE = re.compile(r"\(S(\d+)\)\s*<d>(?:\[[^\]]+\]\s*)?(.*?)</d>", re.DOTALL)


def gpu_profile(name: str) -> str:
    """Classify Colab/local NVIDIA GPU into t4, l4, a100, or h100 tier."""
    gpu = (name or "").strip().upper()
    if any(k in gpu for k in ("H100", "H200", "B200", "RTX 5090")):
        return "h100"
    if any(k in gpu for k in ("A100", "A6000", "RTX 4090", "L40")):
        return "a100"
    if "L4" in gpu or "3090" in gpu or "A10" in gpu:
        return "l4"
    if "T4" in gpu or "1650" in gpu or "1660" in gpu or "RTX 3060" in gpu or "RTX 4060" in gpu:
        return "t4"
    raise ValueError(f"ต้องใช้ NVIDIA T4 / L4 / A100 / H100 (พบ {name.strip() or 'ไม่พบ GPU'})")


def geometry(raw: dict[str, Any], recipe: str = LTX25_FAST_RECIPE, gpu_tier: str = "l4") -> tuple[int, int, int]:
    """Compute (width, height, frames) matching LTX-2.5 requirements (32px grid, 8*k+1 frames)."""
    w_r, h_r = ASPECTS[raw["aspect_ratio"]]
    seconds = int(raw["seconds"])
    if not 2 <= seconds <= 20:
        raise ValueError("Expected 2–20 seconds for LTX-2.5")
    if recipe == LTX25_HQ_RECIPE:
        target_mp = 0.26 if gpu_tier != "t4" else 0.18  # Stage 1 (x2 spatial -> ~1.04 MP / 768x1344 for 9:16)
    else:
        target_mp = 0.52 if gpu_tier != "t4" else 0.26  # 544x960 for 9:16 on L4/A100/H100
    scale = math.sqrt(target_mp * (1024**2) / (w_r * h_r))
    width = max(256, round(w_r * scale / 32) * 32)
    height = max(256, round(h_r * scale / 32) * 32)
    raw_frames = max(25, seconds * FPS)
    frames = ((raw_frames - 1 + 4) // 8) * 8 + 1
    return width, height, frames


def adapt_prompt_for_ltx25(prompt: str, ref_count: int = 0, has_background: bool = False) -> str:
    """Convert H3-style `<Subject N>`/`<d>` prompts into clean LTX-2.5-MSR `Image N` drama prompts."""
    text = (prompt or "").strip()
    if not text:
        return ""
    # Drop H3-only subject_definitions header and prefix markers cleanly.
    lines = []
    skip_defs = False
    for ln in text.splitlines():
        s = ln.strip()
        if s.lower().startswith("subject_definitions:"):
            skip_defs = True
            continue
        if skip_defs:
            if not s or re.match(r"^<Subject\s+\d+>\s+is\s+", s, re.I):
                if not s:
                    skip_defs = False
                continue
            skip_defs = False
        if s.lower().startswith("integrated_multimodal_description:"):
            s = s[len("integrated_multimodal_description:"):].strip()
        elif s.lower().startswith("overall_soundscape:"):
            s = "Sound design: " + s[len("overall_soundscape:"):].strip()
        elif s.lower().startswith("non_diegetic_music:"):
            val = s[len("non_diegetic_music:"):].strip()
            if val.upper() in ("N/A", "NONE", ""):
                continue
            s = "Music: " + val
        lines.append(ln if s == ln.strip() else s)

    cleaned = "\n".join(lines).strip()
    has_existing_header = bool(re.search(r"(?im)^Image\s+1\s*:", cleaned))
    cleaned = _DIALOGUE_RE.sub(lambda m: f'Image {m.group(1)}: "{m.group(2).strip()}"', cleaned)
    cleaned = _SUBJ_REF_RE.sub(lambda m: f"Image {m.group(1)}", cleaned)
    cleaned = re.sub(r"\[Shot\s+\d+\]\s*", "", cleaned)

    if ref_count > 0 and not has_existing_header:
        header_lines = [
            f"Image {i}: Reference subject {i}, consistent face, hair, and outfit."
            for i in range(1, ref_count + 1)
        ]
        if has_background:
            header_lines.append(
                f"Image {ref_count + 1}: Scene background environment matching the reference location."
            )
        cleaned = "\n".join(header_lines) + "\n\n" + cleaned
    return cleaned


def media_paths(raw: dict[str, Any]) -> list[str]:
    """Validate and return unique asset relative paths required by raw job payload."""
    refs = raw.get("references") or []
    if len(refs) > 4:
        raise ValueError("LTX-2.5 MSR supports at most 4 subject references (pic1..pic4)")
    audio_refs = raw.get("audio_refs") or []
    if len(audio_refs) > 2:
        raise ValueError("LTX-2.5 MSR supports at most 2 audio references (audio_ref1..audio_ref2)")
    paths: list[str] = []
    for idx, ref in enumerate(refs, start=1):
        if int(ref.get("picture", idx)) != idx:
            raise ValueError("Invalid reference order")
        paths.append(ref["image"])
    if raw.get("first_frame"):
        paths.append(raw["first_frame"])
    if raw.get("background"):
        paths.append(raw["background"])
    for ap in audio_refs:
        if ap:
            paths.append(ap)
    if not all(isinstance(p, str) and ASSET_PATH.fullmatch(p) for p in paths):
        raise ValueError("Invalid LTX-2.5 asset path")
    return list(dict.fromkeys(paths))


def make_ltx25_graph(
    raw: dict[str, Any],
    seed: int,
    job_id: str,
    *,
    recipe: str = LTX25_FAST_RECIPE,
    gpu_tier: str = "l4",
    unet_name: str = "ltx-2.5-22b-distilled-UD-Q4_K_XL.gguf",
    clip_name: str = "gemma4-12b-with-proj-ltx-2.5-bf16.safetensors",
    video_vae: str = VIDEO_VAE_FILE,
    audio_vae: str = AUDIO_VAE_FILE,
    lora_name: str = MSR_LORA_FILE,
    upscaler_name: str = UPSCALER_FILE,
    use_gguf: bool = True,
) -> dict[str, Any]:
    """Build a verified ComfyUI API graph for LTX-2.5 Distilled (1-stage or 2-stage MSR)."""
    if not re.fullmatch(r"[0-9a-f]{32}", job_id):
        raise ValueError("Invalid 32-hex job_id")
    if recipe not in LTX25_RECIPES:
        raise ValueError(f"Unknown LTX-2.5 recipe: {recipe}")

    media_paths(raw)
    refs = list(raw.get("references") or [])
    bg_path = raw.get("background") or (raw.get("first_frame") if refs else None)
    first_frame = raw.get("first_frame") if not refs else None
    audio_refs = list(raw.get("audio_refs") or [])

    w, h, frames = geometry(raw, recipe=recipe, gpu_tier=gpu_tier)
    prompt_text = adapt_prompt_for_ltx25(
        raw.get("prompt", ""), ref_count=len(refs), has_background=bool(bg_path)
    )
    neg_text = raw.get("negative_prompt") or DEFAULT_NEGATIVE

    nodes: dict[str, dict[str, Any]] = {}

    def add(name: str, kind: str, **inputs: Any) -> list[Any]:
        nodes[name] = {"class_type": kind, "inputs": inputs}
        return [name, 0]

    # 1. Load diffusion model, optional MSR LoRA, text encoder, and VAEs
    if use_gguf or unet_name.endswith(".gguf"):
        model = add("unet", "UnetLoaderGGUF", unet_name=unet_name)
    else:
        model = add("unet", "UNETLoader", unet_name=unet_name, weight_dtype="default")

    msr_params = None
    if refs and lora_name:
        model = add("msr_lora", "ComfyUILTX25MSRICLoRALoader", model=model, lora_name=lora_name, strength_model=1.0)
        msr_params = ["msr_lora", 1]

    clip = add("clip", "CLIPLoader", clip_name=clip_name, type="ltxv", device="default")
    v_vae = add("video_vae", "VAELoader", vae_name=video_vae)
    a_vae = add("audio_vae", "VAELoader", vae_name=audio_vae)

    pos = add("pos_text", "CLIPTextEncode", clip=clip, text=prompt_text)
    neg = add("neg_text", "CLIPTextEncode", clip=clip, text=neg_text)

    # 2. Latents + Character / Scene / Audio References
    v_lat = add("empty_video", "EmptyLTXVLatentVideo", width=w, height=h, length=frames, batch_size=1)
    a_lat = add("empty_audio", "LTXVEmptyLatentAudio", frames_number=frames, frame_rate=float(FPS), batch_size=1, audio_vae=a_vae)

    pic_nodes: list[list[Any]] = []
    bg_node: list[Any] | None = None
    audio_ref_nodes: list[list[Any] | None] = [None, None]
    use_tiled_ref = gpu_tier == "t4"

    if refs:
        guide_inputs: dict[str, Any] = {
            "positive": pos,
            "negative": neg,
            "vae": v_vae,
            "latent": v_lat,
            "strength": 1.0,
            "reference_frames": "33",
            "use_tiled_encode": use_tiled_ref,
            "tile_size": 256,
            "tile_overlap": 64,
        }
        if msr_params is not None:
            guide_inputs["msr_parameters"] = msr_params
        for i, ref in enumerate(refs, start=1):
            img_node = add(f"pic{i}", "LoadImage", image=Path(ref["image"]).name)
            pic_nodes.append(img_node)
            guide_inputs[f"pic{i}"] = img_node
        if bg_path:
            bg_node = add("bg_image", "LoadImage", image=Path(bg_path).name)
            guide_inputs["background"] = bg_node
        for i, ap in enumerate(audio_refs, start=1):
            if ap and i <= len(refs):
                la = add(f"load_audio_{i}", "LoadAudio", audio=Path(ap).name)
                ae = add(f"encode_audio_{i}", "LTXVAudioVAEEncode", audio=la, audio_vae=a_vae)
                audio_ref_nodes[i - 1] = ae
                guide_inputs[f"audio_ref{i}"] = ae

        add("msr_guide_1", "ComfyUILTX25MSRMultiReferenceGuide", **guide_inputs)
        pos, neg, v_lat = ["msr_guide_1", 0], ["msr_guide_1", 1], ["msr_guide_1", 2]
    elif first_frame:
        ff_img = add("opening", "LoadImage", image=Path(first_frame).name)
        v_lat = add("i2v_guide", "LTXVImgToVideoInplace", vae=v_vae, image=ff_img, latent=v_lat, strength=1.0, bypass=False)

    add("cond_1", "LTXVConditioning", positive=pos, negative=neg, frame_rate=float(FPS))
    pos_c1, neg_c1 = ["cond_1", 0], ["cond_1", 1]

    # 3. Stage 1 Distilled 8-step AV sampling
    av_lat_1 = add("concat_av_1", "LTXVConcatAVLatent", video_latent=v_lat, audio_latent=a_lat)
    guider_1 = add("guider_1", "CFGGuider", model=model, positive=pos_c1, negative=neg_c1, cfg=1.0)
    noise_1 = add("noise_1", "RandomNoise", noise_seed=seed)
    sampler_1 = add("sampler_1", "KSamplerSelect", sampler_name="euler_ancestral")
    sigmas_1 = add("sigmas_1", "ManualSigmas", sigmas=STAGE1_SIGMAS)
    sampled_1 = add("sample_1", "SamplerCustomAdvanced", noise=noise_1, guider=guider_1, sampler=sampler_1, sigmas=sigmas_1, latent_image=av_lat_1)
    add("sep_1", "LTXVSeparateAVLatent", av_latent=sampled_1)
    v_sep_1, a_sep_1 = ["sep_1", 0], ["sep_1", 1]

    if refs:
        add("crop_1", "LTXVCropGuides", positive=pos_c1, negative=neg_c1, latent=v_sep_1)
        pos_out, neg_out, final_v_lat = ["crop_1", 0], ["crop_1", 1], ["crop_1", 2]
    else:
        pos_out, neg_out, final_v_lat = pos_c1, neg_c1, v_sep_1
    final_a_lat = a_sep_1

    # 4. Optional Stage 2 spatial x2 latent upscale + 3-step refine
    if recipe == LTX25_HQ_RECIPE:
        up_model = add("upscale_loader", "LatentUpscaleModelLoader", model_name=upscaler_name)
        v_up = add("latent_up", "LTXVLatentUpsampler", samples=final_v_lat, upscale_model=up_model, vae=v_vae)
        if refs:
            g2_inputs: dict[str, Any] = {
                "positive": ["pos_text", 0],
                "negative": ["neg_text", 0],
                "vae": v_vae,
                "latent": v_up,
                "strength": 1.0,
                "reference_frames": "33",
                "use_tiled_encode": use_tiled_ref,
                "tile_size": 256,
                "tile_overlap": 64,
            }
            if msr_params is not None:
                g2_inputs["msr_parameters"] = msr_params
            for i, img_node in enumerate(pic_nodes, start=1):
                g2_inputs[f"pic{i}"] = img_node
            if bg_node is not None:
                g2_inputs["background"] = bg_node
            for i, ae in enumerate(audio_ref_nodes, start=1):
                if ae is not None:
                    g2_inputs[f"audio_ref{i}"] = ae
            add("msr_guide_2", "ComfyUILTX25MSRMultiReferenceGuide", **g2_inputs)
            pos2, neg2, v_lat2 = ["msr_guide_2", 0], ["msr_guide_2", 1], ["msr_guide_2", 2]
        else:
            pos2, neg2, v_lat2 = pos_out, neg_out, v_up

        add("cond_2", "LTXVConditioning", positive=pos2, negative=neg2, frame_rate=float(FPS))
        pos_c2, neg_c2 = ["cond_2", 0], ["cond_2", 1]
        av_lat_2 = add("concat_av_2", "LTXVConcatAVLatent", video_latent=v_lat2, audio_latent=a_sep_1)
        guider_2 = add("guider_2", "LTXVDualCFGGuider", model=model, positive=pos_c2, negative=neg_c2, video_cfg=1.0, audio_cfg=1.0)
        noise_2 = add("noise_2", "RandomNoise", noise_seed=(seed + 1) & 0x7FFFFFFF)
        sampler_2 = add("sampler_2", "KSamplerSelect", sampler_name="euler_ancestral")
        sigmas_2 = add("sigmas_2", "ManualSigmas", sigmas=STAGE2_SIGMAS)
        sampled_2 = add("sample_2", "SamplerCustomAdvanced", noise=noise_2, guider=guider_2, sampler=sampler_2, sigmas=sigmas_2, latent_image=av_lat_2)
        add("sep_2", "LTXVSeparateAVLatent", av_latent=sampled_2)
        v_sep_2, final_a_lat = ["sep_2", 0], ["sep_2", 1]
        if refs:
            add("crop_2", "LTXVCropGuides", positive=pos_c2, negative=neg_c2, latent=v_sep_2)
            final_v_lat = ["crop_2", 2]
        else:
            final_v_lat = v_sep_2

    # 5. Tiled video VAE decode + Audio VAE decode + H264 MP4 output
    images = add("frames", "VAEDecodeTiled", samples=final_v_lat, vae=v_vae, tile_size=512, overlap=64, temporal_size=64, temporal_overlap=16)
    audio = add("sound", "LTXVAudioVAEDecode", samples=final_a_lat, audio_vae=a_vae)
    add(
        "movie",
        "VHS_VideoCombine",
        images=images,
        audio=audio,
        frame_rate=FPS,
        loop_count=0,
        filename_prefix="kit_" + job_id,
        format="video/h264-mp4",
        pix_fmt="yuv420p",
        crf=9,
        save_metadata=False,
        trim_to_audio=False,
        pingpong=False,
        save_output=True,
    )
    return nodes
