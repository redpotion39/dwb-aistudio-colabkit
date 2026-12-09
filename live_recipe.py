"""DWB Kit's RedCraft graph and pinned public dependencies. Uses only the standard library."""
import hashlib
import math
from pathlib import Path
import re

RECIPE = "redcraft_redmix_8-native-v1"
SEVEN_PLUS_ONE_RECIPE = "redcraft_redmix_8-7plus1-v1"
DRAFT_544_RECIPE = "redcraft_redmix_8-draft544-v1"
FINISH_1088_RECIPE = "redcraft_redmix_8-finish1088-v1"
T4_RECIPE = "redcraft_redmix_8-t4-preview-v1"
PI_H3_DWD_RECIPE = "pi-h3-dwd-v1"
H3_X2_STREAM_RECIPE = "h3-x2-stream-v1"
T4_MAX_SECONDS = 5
FPS = 24
ASPECTS = {"16:9": (16, 9), "9:16": (9, 16), "1:1": (1, 1)}
ASSET_PATH = re.compile(r"assets/[a-f0-9]{64}\.png")
AUDIO_PATH = re.compile(r"audio/[a-f0-9]{64}\.(?:wav|mp3|flac)")
VIDEO_PATH = re.compile(r"video/[a-f0-9]{64}\.mp4")
CORE = "https://huggingface.co/Comfy-Org/MiniMax-H3/resolve/e5eb578a89295337b8ff433a035929ce0279e0b6/"
CHECKPOINT = "redcraftMinimaxH3REDMIX_h3A2AREDMinimax.safetensors"
ENCODER = "qwen3vl_32b_heretic_minimax_h3_nvfp4.safetensors"
T4_ENCODER = "qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors"
VIDEO_VAE = "minimax_h3_video_vae_fp16.safetensors"
VIDEO_VAE_INT8 = "minimax_h3_video_vae_int8_convrot.safetensors"
AUDIO_VAE = "minimax_h3_audio_vae_fp32.safetensors"
X2_DETAIL_VAE = "MiniMax-H3-X2-Detail-v1.safetensors"
X2_DETAIL_VAE_INT8_OUT = "MiniMax-H3-X2-Detail-v1-decoder-int8-convrot.safetensors"
FUSED_TURBO_UNET = "minimax_h3_fused_refdelta_r1024_turbo8_mystic07_int8_convrot.safetensors"
PI_H3_BASE_W6A8 = "minimax_h3_fl2va_pruned_w6a8.safetensors"
PI_H3_2STEP_DWD_ADAPTER = "pi_h3_2step_dwd_adapter_int8_convrot.safetensors"
LATENT_UPSCALER = "minimax_h3_latent_upscaler_2d_conv_v1_bf16.safetensors"
REFINER_2K_LORA = "minimax_h3_open_regenerate_2k_refiner_rank_16_bf16.safetensors"
# (relative Comfy model path, upstream URL, SHA-256, bytes)
WEIGHTS = [
    ("diffusion_models/"+CHECKPOINT, "https://huggingface.co/jasperz111/redcraft-minimax-h3-a2a-redmix/resolve/2683d51a7ab645bbc2098d551dd52069c0b73c32/"+CHECKPOINT,
     "fc99ff051283ee05f29b1ebcb14e0d7b36c03e93512ac5479411cdfa2e284122", 20970384488),
    ("text_encoders/"+ENCODER, "https://huggingface.co/sakamakismile/Qwen3-VL-32B-Heretic-MiniMax-H3-NVFP4/resolve/2814607c9e6034e2cf2c76da82f996d179567551/"+ENCODER,
     "a166c7bbbe66a22065159e478335fee4a633c4a3e3bb34c8e8ac4cc91bf4996f", 15683129587),
    ("vae/"+VIDEO_VAE, CORE+"vae/"+VIDEO_VAE, "7c1f131492e7eddacaac9069a61b81bdd39de5cc96561e677c5eab1cdce5e522", 5207808496),
    ("vae/"+AUDIO_VAE, CORE+"vae/"+AUDIO_VAE, "8e505d95dd1561d47abd43d4238fd40d9bb1ae9e147ed0a4cba778d76ae4db48", 605254808),
]


# 7+1 latent upscale 2x (7 steps at 0.5MP -> LBH 2D 2x latent upscale -> 1 step at ~1080p + FP16 VAE).
SEVEN_PLUS_ONE_WEIGHTS = [
    *WEIGHTS,
    (
        "latent_upscale_models/" + LATENT_UPSCALER,
        "https://huggingface.co/LBH-123-AI/Minimax_h3_latent_Upscaler/resolve/main/minimax_h3_latent_upscaler_2d_conv_v1/" + LATENT_UPSCALER,
        "f35307b93a19415acf1ec544148592f2a9c76c67421db5ee41fdfbe6360ecf44",
        364309288,
    ),
]


# Finish 1088p from saved 544p latent (LBH 2D 2x + Kijai 2K Refiner LoRA + final 2 steps + FP16 VAE).
FINISH_1088_WEIGHTS = [
    *SEVEN_PLUS_ONE_WEIGHTS,
    (
        "loras/" + REFINER_2K_LORA,
        "https://huggingface.co/Kijai/MiniMax-H3-experimental/resolve/main/loras/" + REFINER_2K_LORA,
        "add559cd92e2b17b42ac080516b476df120903e485fc98add4538e0217820fbd",
        155133472,
    ),
]


# T4 uses the upstream AWQ encoder and the same RedCraft INT8 model and VAEs.
T4_WEIGHTS = [
    WEIGHTS[0],
    ("text_encoders/"+T4_ENCODER, CORE+"text_encoders/"+T4_ENCODER,
     "35a88d51044231fe332301d7a62aa81e3f2cba62febeb446e2c1e3e0ef76f2c6", 15687142551),
    *WEIGHTS[2:],
]

# pi-H3 2-Step DWD (9AStudio / Lakonik/pi-H3): W6A8 base + DWD adapter skips Video VAE decode.
PI_H3_DWD_WEIGHTS = [
    ("diffusion_models/"+PI_H3_BASE_W6A8,
     "https://huggingface.co/Comfy-Org/MiniMax-H3/resolve/main/diffusion_models/"+PI_H3_BASE_W6A8,
     "ac746a2e41628ab25afd44d2b22a7fab8d7e66cd07a01bf89ed9d74b0d3f0c35", 15983746636),
    ("loras/"+PI_H3_2STEP_DWD_ADAPTER,
     "https://huggingface.co/Lakonik/pi-H3/resolve/main/"+PI_H3_2STEP_DWD_ADAPTER,
     "ef98527409eee4eaec8183265f4ee22d265680524237fae7149dbc203e11e739", 2192176240),
    ("text_encoders/"+T4_ENCODER, CORE+"text_encoders/"+T4_ENCODER,
     "35a88d51044231fe332301d7a62aa81e3f2cba62febeb446e2c1e3e0ef76f2c6", 15687142551),
    ("vae/"+VIDEO_VAE_INT8,
     "https://huggingface.co/Comfy-Org/MiniMax-H3/resolve/main/vae/"+VIDEO_VAE_INT8,
     "52a2c8c73583c86e4f41cdcce3a6ad0ea562987bc0bf3d60a0cef5f5c8e60c0e", 2811065184),
    WEIGHTS[3],
]

# H3 X2 Stream (9AStudio / sepiablue-ai/ComfyUI-H3-X2-Stream): 1-pass 2x INT8 VAE + async NVENC.
H3_X2_STREAM_WEIGHTS = [
    ("diffusion_models/"+FUSED_TURBO_UNET,
     "https://huggingface.co/MATLOWAI/minimax-h3-fused-turbo-int8-convrot/resolve/main/diffusion_models/"+FUSED_TURBO_UNET,
     "4262e4e9963c553fa00016bbe83961407a4fc0a888be95fd836c8d4f2304e48b", 20980178976),
    ("text_encoders/"+T4_ENCODER, CORE+"text_encoders/"+T4_ENCODER,
     "35a88d51044231fe332301d7a62aa81e3f2cba62febeb446e2c1e3e0ef76f2c6", 15687142551),
    ("vae/"+VIDEO_VAE_INT8,
     "https://huggingface.co/Comfy-Org/MiniMax-H3/resolve/main/vae/"+VIDEO_VAE_INT8,
     "52a2c8c73583c86e4f41cdcce3a6ad0ea562987bc0bf3d60a0cef5f5c8e60c0e", 2811065184),
    ("vae/"+X2_DETAIL_VAE,
     "https://huggingface.co/speach1sdef178/MiniMax-H3-X2-Detail-VAE/resolve/main/"+X2_DETAIL_VAE,
     "2296840f4acedcaa976688e7d7b97f7bf570b136e400385d3f46224011897aac", 5246877148),
    WEIGHTS[3],
]


def detect_spark_sm(major: int, minor: int) -> str | None:
    """Map CUDA compute capability to supported Spark-H3 SM target (RTX 30/40/L4/5090)."""
    return {
        (8, 6): "sm86",
        (8, 9): "sm89",
        (12, 0): "sm120",
    }.get((int(major), int(minor)))


def gpu_profile(name):
    gpu = name.strip().upper()
    if gpu in ("T4", "TESLA T4", "NVIDIA T4", "NVIDIA TESLA T4"):
        return "t4"
    if any(k in gpu for k in ("H100", "H200", "B200")):
        return "h100"
    if "A100" in gpu:
        return "a100"
    if gpu in ("L4", "NVIDIA L4") or any(
        k in gpu for k in ("5090", "5080", "4090", "4080", "L40", "A6000", "A5000", "A40", "V100", "RTX 6000")
    ):
        return "l4"
    raise ValueError(f"เลือก NVIDIA L4, T4 หรือ GPU >= 24GB เช่น RTX 5090/4090/A100/H100 (พบ {name.strip() or 'ไม่พบ GPU'})")


def checksum(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(4*1024*1024), b""):
            digest.update(block)
    return digest.hexdigest()


def media_paths(raw):
    refs = raw.get("references") or []
    video_refs = raw.get("video_refs") or []
    if not isinstance(refs, list) or [r["picture"] for r in refs] != list(range(1, len(refs)+1)):
        raise ValueError("Invalid reference order")
    if not isinstance(video_refs, list) or len(video_refs) > 2:
        raise ValueError("Invalid video_refs (max 2)")
    if not refs and not video_refs and not raw.get("first_frame"):
        raise ValueError("I2V mode requires first_frame when references and video_refs are empty")
    img_paths = [r["image"] for r in refs]
    if raw.get("first_frame"):
        img_paths.append(raw["first_frame"])
    if raw.get("last_frame"):
        img_paths.append(raw["last_frame"])
    if img_paths and not all(isinstance(p, str) and ASSET_PATH.fullmatch(p) for p in img_paths):
        raise ValueError("Invalid shot image")
    paths = list(img_paths)
    for vp in video_refs:
        if not isinstance(vp, str) or not VIDEO_PATH.fullmatch(vp):
            raise ValueError(f"Invalid video reference: {vp}")
        paths.append(vp)
    audio_refs = raw.get("audio_refs") or []
    if not isinstance(audio_refs, list) or len(audio_refs) > 2:
        raise ValueError("Invalid audio_refs (max 2)")
    for ap in audio_refs:
        if not isinstance(ap, str) or not AUDIO_PATH.fullmatch(ap):
            raise ValueError(f"Invalid audio reference: {ap}")
        paths.append(ap)
    if not paths:
        raise ValueError("No media inputs supplied")
    return list(dict.fromkeys(paths))


def geometry(raw, recipe=RECIPE):
    w, h = ASPECTS[raw["aspect_ratio"]]
    seconds = raw["seconds"]
    if type(seconds) is not int or not 4 <= seconds <= 15:
        raise ValueError("Expected 4–15 seconds")
    if recipe == T4_RECIPE and seconds > T4_MAX_SECONDS:
        raise ValueError(f"โหมดพรีวิว T4 รองรับช็อต 4–{T4_MAX_SECONDS} วินาที")
    req_mp = raw.get("megapixels")
    if recipe == T4_RECIPE:
        megapixels = .08
    elif req_mp is not None and float(req_mp) > 0:
        megapixels = max(0.08, min(1.5, float(req_mp)))
    else:
        megapixels = .5
    scale = math.sqrt(megapixels * 1024**2 / (w*h))
    frames = seconds*FPS
    return round(w*scale/32)*32, round(h*scale/32)*32, frames+(5-frames)%17


def make_graph(raw, seed, job_id, recipe=RECIPE):
    media_paths(raw)
    if not re.fullmatch("[0-9a-f]{32}", job_id) or type(seed) is not int or not 0 <= seed < 2**63:
        raise ValueError("Invalid job identity")
    w,h,frames = geometry(raw, recipe)
    nodes = {}

    def add(name, kind, **inputs):
        nodes[name] = {"class_type": kind, "inputs": inputs}
        return [name, 0]

    if recipe == PI_H3_DWD_RECIPE:
        unet_name = PI_H3_BASE_W6A8
    elif recipe == H3_X2_STREAM_RECIPE:
        unet_name = FUSED_TURBO_UNET
    else:
        unet_name = CHECKPOINT
    model = add("checkpoint", "UNETLoader", unet_name=unet_name, weight_dtype="default")
    if recipe == FINISH_1088_RECIPE:
        model = add("refiner_lora", "LoraLoaderModelOnly", model=model, lora_name=REFINER_2K_LORA, strength_model=0.85)
    elif recipe == PI_H3_DWD_RECIPE:
        model = add("pi_adapter", "Load LakonLab Adapter", model=model, adapter_name=PI_H3_2STEP_DWD_ADAPTER)
    if recipe == T4_RECIPE:
        model = add("chunk_feed_forward", "MiniMaxChunkFeedForward", model=model, chunks=16, seq_threshold=4096)
    elif recipe == H3_X2_STREAM_RECIPE:
        model = add("ffn_chunk", "H3X2ChunkFeedForward", model=model, chunks=0, seq_threshold=2048)
        model = add(
            "sparse_attn",
            "BlockSparseAttention",
            model=model,
            selection="sla",
            **{
                "selection.keep_percent": 5.0,
                "start_percent": 0.0,
                "end_percent": 1.0,
                "dense_blocks": "",
                "min_tokens": 8192,
                "extra_tokens": 256,
                "sink_conditioning": "exact_kv_and_rows",
                "verbose": False,
            },
        )
    elif recipe == PI_H3_DWD_RECIPE:
        model = add(
            "sparse_attn",
            "BlockSparseAttention",
            model=model,
            selection="sol-attn",
            **{
                "selection.tau": 1.0,
                "start_percent": 0.0,
                "end_percent": 1.0,
                "dense_blocks": "0, 1",
                "min_tokens": 12288,
                "extra_tokens": 0,
                "sink_conditioning": "exact_kv_and_rows",
                "verbose": False,
            },
        )
    else:
        model = add("attention", "ModelAttentionBackend", model=model, attention="comfy kitchen attention")
    shifted = add("shift", "MiniMaxH3SigmaShift", model=model, shift_video=12.0, shift_audio=3.0)
    if recipe == T4_RECIPE:
        shifted = add("low_vram_attention", "MiniMaxLowVRAMAttention", model=shifted, head_chunks=4)
    loop_cfg = raw.get("loop")
    loop_pad = 1
    if loop_cfg and recipe != T4_RECIPE:
        lc = loop_cfg if isinstance(loop_cfg, dict) else {}
        loop_pad = max(1, min(8, int(lc.get("pad_clips", 1))))
        loop_views = max(1, min(2, int(lc.get("views", 1))))
        loop_rotate = bool(lc.get("rotate", loop_views == 1))
        shifted = add("loop_patch", "MiniMaxH3Loop", model=shifted,
                      pad_clips=loop_pad, views=loop_views, rotate=loop_rotate)
    use_awq_clip = recipe in (T4_RECIPE, PI_H3_DWD_RECIPE, H3_X2_STREAM_RECIPE)
    clip = add("encoder", "CLIPLoader", clip_name=T4_ENCODER if use_awq_clip else ENCODER,
               type="minimax", device="default")
    vae_name = VIDEO_VAE_INT8 if recipe in (PI_H3_DWD_RECIPE, H3_X2_STREAM_RECIPE) else VIDEO_VAE
    vae = add("video_vae", "VAELoader", vae_name=vae_name)
    ai_audio = bool(raw.get("ai_audio", True))
    needs_audio_vae = (
        ai_audio
        or bool(raw.get("audio_refs"))
        or bool(raw.get("video_refs"))
        or bool(loop_cfg and recipe != T4_RECIPE)
        or bool(recipe == DRAFT_544_RECIPE and raw.get("prev_clip_index"))
    )
    av = add("audio_vae", "VAELoader", vae_name=AUDIO_VAE) if needs_audio_vae else None
    inputs = dict(clip=clip, prompt=raw["prompt"], width=w, height=h, length=frames, vae=vae)
    first = raw.get("first_frame")
    last = raw.get("last_frame")
    if first:
        opening = add("opening", "LoadImage", image=Path(first).name)
    if last:
        closing = add("closing", "LoadImage", image=Path(last).name)
    if raw.get("references") or raw.get("video_refs"):
        inputs.update(ref_image_size="match")
        if av is not None:
            inputs["audio_vae"] = av
        for i,r in enumerate(raw.get("references") or []):
            inputs[f"ref_images.ref_image_{i}"] = add(f"picture{i+1}", "LoadImage", image=Path(r["image"]).name)
        for i, vp in enumerate((raw.get("video_refs") or [])[:2]):
            vid_node = add(f"load_video{i+1}", "LoadVideo", file=Path(vp).name)
            nodes[f"vid_parts{i+1}"] = {"class_type": "GetVideoComponents", "inputs": {"video": vid_node}}
            inputs[f"ref_videos.ref_video_{i}"] = [f"vid_parts{i+1}", 0]
            inputs[f"ref_video_audios.ref_video_audio_{i}"] = [f"vid_parts{i+1}", 1]
        for i, ap in enumerate((raw.get("audio_refs") or [])[:2]):
            inputs[f"ref_audios.ref_audio_{i}"] = add(f"audio{i+1}", "LoadAudio", audio=Path(ap).name)
        positive = add("condition", "MiniMaxH3ReferenceToVideo", **inputs)
        if first:
            positive = add("keyframe", "MiniMaxH3AddGuide", positive=positive, latent=["condition",1],
                           frame_idx=0, vae=vae, image=opening)
        if last:
            positive = add("endframe", "MiniMaxH3AddGuide", positive=positive, latent=["condition",1],
                           frame_idx=max(1, frames - 1), vae=vae, image=closing)
    else:
        positive = add("condition", "MiniMaxH3ImageToVideo", first_frame=opening, **inputs)
        if last:
            positive = add("endframe", "MiniMaxH3AddGuide", positive=positive, latent=["condition",1],
                           frame_idx=max(1, frames - 1), vae=vae, image=closing)
    if recipe == DRAFT_544_RECIPE and raw.get("prev_clip_index"):
        prev_key = re.sub(r"[^a-zA-Z0-9_-]", "_", str(raw.get("latent_key") or job_id))[:48]
        prev_lat = add(
            "load_prev_latent",
            "MiniMaxH3MotionContextLoadLatent",
            latent_path=f"kit_latents/{prev_key}",
            clip_index=int(raw["prev_clip_index"]),
            stock_format=False,
            folder="output",
        )
        add(
            "motion_ctx",
            "MiniMaxH3MotionContext",
            conditioning=positive,
            vae=vae,
            latent=["condition", 1],
            context_latent=prev_lat,
            audio_vae=av,
            context_length="22",
            audio_context_length=18,
        )
        positive = ["motion_ctx", 0]

    guide = add("guider", "BasicGuider", model=shifted, conditioning=positive)
    noise = add("noise", "RandomNoise", noise_seed=seed)
    sampler = add("sampler", "KSamplerSelect", sampler_name="euler")
    if recipe == PI_H3_DWD_RECIPE:
        sigmas = add("schedule", "pi-Flow Scheduler", model=shifted, steps=2, min_raw_t=0.0, max_raw_t=0.93, final_step_size_scale=0.6)
    elif recipe == H3_X2_STREAM_RECIPE:
        steps = max(3, min(8, int(raw.get("steps") or 4)))
        sigmas = add("schedule", "BasicScheduler", model=shifted, scheduler="simple", steps=steps, denoise=1.0)
    else:
        sigmas = add("schedule", "BasicScheduler", model=shifted, scheduler="simple", steps=8, denoise=1.0)
    if recipe == FINISH_1088_RECIPE:
        lat_key = re.sub(r"[^a-zA-Z0-9_-]", "_", str(raw.get("latent_key") or job_id))[:48]
        clip_idx = int(raw.get("clip_index") or 1)
        saved_lat = add(
            "load_saved_latent",
            "MiniMaxH3MotionContextLoadLatent",
            latent_path=f"kit_latents/{lat_key}",
            clip_index=clip_idx,
            stock_format=True,
            folder="output",
        )
        add("split_sigmas", "SplitSigmas", sigmas=sigmas, step=6)
        add("sep_av", "LTXVSeparateAVLatent", av_latent=saved_lat)
        up_video = add(
            "latent_up2x",
            "MinimaxH3LatentUpscalerNode2D",
            latent=["sep_av", 0],
            model_name=LATENT_UPSCALER,
            mode="scale by multiplier",
            **{
                "mode.scale": 2.0,
                "sharpness": 1,
                "align": 32,
                "temporal_chunking": "chunked",
                "temporal_chunking.chunk_frames": 32,
                "force_unload": True,
                "device": "cuda",
                "precision": "bf16",
            },
        )
        zero_mask = add("audio_lock_mask", "SolidMask", value=0.0, width=64, height=64)
        locked_audio = add("audio_lock", "SetLatentNoiseMask", samples=["sep_av", 1], mask=zero_mask)
        concat_av = add("concat_av", "LTXVConcatAVLatent", video_latent=up_video, audio_latent=locked_audio)
        sol_model = add(
            "sol_attn",
            "BlockSparseAttention",
            model=shifted,
            selection="sol-attn",
            **{
                "selection.tau": 1.3,
                "start_percent": 0.2,
                "end_percent": 1.0,
                "dense_blocks": "",
                "min_tokens": 12288,
                "extra_tokens": 256,
                "sink_conditioning": "exact_kv_and_rows",
                "verbose": False,
            },
        )
        guide_2x = add("guider_2x", "BasicGuider", model=sol_model, conditioning=positive)
        add("sample_2x", "SamplerCustomAdvanced", noise=noise, guider=guide_2x, sampler=sampler,
            sigmas=["split_sigmas", 1], latent_image=concat_av)
        images = add("frames", "VAEDecode", vae=vae, samples=["sample_2x", 1])
        audio = add("sound", "VAEDecodeAudio", vae=av, samples=["sep_av", 1]) if ai_audio else None
    elif recipe == SEVEN_PLUS_ONE_RECIPE:
        split = add("split_sigmas", "SplitSigmas", sigmas=sigmas, step=7)
        add("sample", "SamplerCustomAdvanced", noise=noise, guider=guide, sampler=sampler,
            sigmas=["split_sigmas", 0], latent_image=["condition", 1])
        add("sep_av", "LTXVSeparateAVLatent", av_latent=["sample", 1])
        up_video = add(
            "latent_up2x",
            "MinimaxH3LatentUpscalerNode2D",
            latent=["sep_av", 0],
            model_name=LATENT_UPSCALER,
            mode="scale by multiplier",
            **{
                "mode.scale": 2.0,
                "sharpness": 1,
                "align": 32,
                "temporal_chunking": "chunked",
                "temporal_chunking.chunk_frames": 32,
                "force_unload": True,
                "device": "cuda",
                "precision": "bf16",
            },
        )
        zero_mask = add("audio_lock_mask", "SolidMask", value=0.0, width=64, height=64)
        locked_audio = add("audio_lock", "SetLatentNoiseMask", samples=["sep_av", 1], mask=zero_mask)
        concat_av = add("concat_av", "LTXVConcatAVLatent", video_latent=up_video, audio_latent=locked_audio)
        sol_model = add(
            "sol_attn",
            "BlockSparseAttention",
            model=shifted,
            selection="sol-attn",
            **{
                "selection.tau": 1.3,
                "start_percent": 0.2,
                "end_percent": 1.0,
                "dense_blocks": "",
                "min_tokens": 12288,
                "extra_tokens": 256,
                "sink_conditioning": "exact_kv_and_rows",
                "verbose": False,
            },
        )
        guide_2x = add("guider_2x", "BasicGuider", model=sol_model, conditioning=positive)
        add("sample_2x", "SamplerCustomAdvanced", noise=noise, guider=guide_2x, sampler=sampler,
            sigmas=["split_sigmas", 1], latent_image=concat_av)
        images = add("frames", "VAEDecode", vae=vae, samples=["sample_2x", 1])
        audio = add("sound", "VAEDecodeAudio", vae=av, samples=["sep_av", 1]) if ai_audio else None
    else:
        latent = add("sample", "SamplerCustomAdvanced", noise=noise, guider=guide, sampler=sampler, sigmas=sigmas,
                     latent_image=["condition",1])
        if recipe == DRAFT_544_RECIPE:
            lat_key = re.sub(r"[^a-zA-Z0-9_-]", "_", str(raw.get("latent_key") or job_id))[:48]
            clip_idx = int(raw.get("clip_index") or 1)
            add("save_latent", "MiniMaxH3MotionContextSaveLatent",
                latent=["sample", 1], filename_prefix=f"kit_latents/{lat_key}/clip", clip_index=clip_idx)
        if recipe == PI_H3_DWD_RECIPE:
            images = add("frames", "DWD Decode", samples=latent)
            audio = add("sound", "VAEDecodeAudio", vae=av, samples=latent) if ai_audio else None
        elif recipe == H3_X2_STREAM_RECIPE:
            x2_vae = add("prepare_x2_vae", "H3X2PrepareINT8VAE",
                         source_vae=X2_DETAIL_VAE, output_name=X2_DETAIL_VAE_INT8_OUT)
            audio = add("sound", "VAEDecodeAudio", vae=av, samples=latent) if ai_audio else None
            stream_inputs = dict(
                samples=latent, vae=x2_vae, filename_prefix="kit_"+job_id,
                fps=float(FPS), nvenc_gpu=0, cq=18, fp16_accumulation=True,
            )
            if audio is not None:
                stream_inputs["audio"] = audio
            add("movie", "H3X2StreamSave", **stream_inputs)
            return nodes
        elif loop_cfg and recipe != T4_RECIPE:
            add("loop_decode", "MiniMaxH3LoopDecode", samples=latent, vae=vae, audio_vae=av, pad_clips=loop_pad)
            images = ["loop_decode", 0]
            audio = ["loop_decode", 1]
        else:
            images = add("frames", "VAEDecode", vae=vae, samples=latent)
            audio = add("sound", "VAEDecodeAudio", vae=av, samples=latent) if ai_audio else None
        if recipe == DRAFT_544_RECIPE and raw.get("prev_clip_index"):
            add("trim_seam", "MiniMaxH3MotionContextTrim",
                images=images, audio=audio, trim_frames=["motion_ctx", 1], fps=FPS, match_tail=True)
            images = ["trim_seam", 0]
            audio = ["trim_seam", 1]
    combine_inputs = dict(
        images=images, frame_rate=FPS, loop_count=0,
        filename_prefix="kit_"+job_id, format="video/h264-mp4", pix_fmt="yuv420p", crf=9,
        save_metadata=False, trim_to_audio=False, pingpong=False, save_output=True,
    )
    if audio is not None:
        combine_inputs["audio"] = audio
    add("movie", "VHS_VideoCombine", **combine_inputs)
    return nodes
