"""Colab Pro (L4 24GB) extensions for Lip-Sync: LatentSync v1.6 (512px) and CodeFormer face restoration."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Callable

LATENTSYNC_DIR = Path(os.environ.get("LATENTSYNC_DIR", "/content/LatentSync"))
CODEFORMER_DIR = Path(os.environ.get("CODEFORMER_DIR", "/content/CodeFormer"))


def _detect_gpu_vram_gb() -> float:
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        if out:
            return round(float(out.splitlines()[0].strip()) / 1024.0, 1)
    except Exception:
        pass
    return 0.0


def run_latentsync_job(
    norm_vid: Path,
    aud_16k: Path,
    out_mp4: Path,
    report: Callable[[str], None],
) -> Path:
    """Run ByteDance LatentSync (auto-selects v1.6 512px on L4/A100 >=20GB, or v1.5 on T4 15GB)."""
    vram_gb = _detect_gpu_vram_gb()
    use_v16 = vram_gb >= 20.0
    repo_id = "ByteDance/LatentSync-1.6" if use_v16 else "ByteDance/LatentSync-1.5"
    cfg_rel = "configs/unet/stage2_512.yaml" if use_v16 else "configs/unet/stage2.yaml"

    if not (LATENTSYNC_DIR / "scripts" / "inference.py").is_file():
        report("กำลังติดตั้ง ByteDance LatentSync (ครั้งแรกครั้งเดียว)...")
        if not LATENTSYNC_DIR.exists():
            subprocess.run(
                ["git", "clone", "--depth", "1", "https://github.com/bytedance/LatentSync.git", str(LATENTSYNC_DIR)],
                check=True,
            )
        subprocess.run(
            [
                sys.executable, "-m", "pip", "install", "-q",
                "diffusers>=0.30.2", "accelerate", "transformers", "einops", "omegaconf",
                "mediapipe", "insightface", "onnxruntime-gpu", "decord", "av", "huggingface_hub",
            ],
            check=False,
        )

    ckpt_dir = LATENTSYNC_DIR / "checkpoints"
    ckpt_path = ckpt_dir / "latentsync_unet.pt"
    if not ckpt_path.is_file():
        report(f"กำลังดาวน์โหลด {repo_id} (VRAM={vram_gb}GB)...")
        from huggingface_hub import snapshot_download

        snapshot_download(repo_id=repo_id, local_dir=str(ckpt_dir))

    cfg_path = LATENTSYNC_DIR / cfg_rel
    if not cfg_path.is_file():
        cfg_path = LATENTSYNC_DIR / "configs" / "unet" / "stage2.yaml"

    report(f"กำลังรัน {repo_id} ({'512px L4' if use_v16 else '256px T4'})...")
    env = dict(
        os.environ,
        PYTORCH_CUDA_ALLOC_CONF="expandable_segments:True",
        TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD="1",
    )
    cmd = [
        sys.executable, "-m", "scripts.inference",
        "--unet_config_path", str(cfg_path),
        "--inference_ckpt_path", str(ckpt_path),
        "--inference_steps", "20",
        "--guidance_scale", "1.5",
        "--video_path", str(norm_vid),
        "--audio_path", str(aud_16k),
        "--video_out_path", str(out_mp4),
    ]
    proc = subprocess.run(cmd, cwd=str(LATENTSYNC_DIR), env=env, capture_output=True, text=True)
    if proc.returncode != 0 or not out_mp4.is_file():
        raise RuntimeError(f"LatentSync failed (rc={proc.returncode}): {(proc.stderr or proc.stdout)[-400:]}")
    return out_mp4


def restore_faces_codeformer(
    in_mp4: Path,
    out_mp4: Path,
    report: Callable[[str], None],
    *,
    fidelity: float = 0.7,
) -> Path:
    """Sharpen face/mouth region after MuseTalk using sczhou/CodeFormer."""
    if not (CODEFORMER_DIR / "inference_codeformer.py").is_file():
        report("กำลังติดตั้ง CodeFormer สำหรับคืนความคมชัดใบหน้า/ปาก...")
        if not CODEFORMER_DIR.exists():
            subprocess.run(
                ["git", "clone", "--depth", "1", "https://github.com/sczhou/CodeFormer.git", str(CODEFORMER_DIR)],
                check=True,
            )
        subprocess.run(
            [sys.executable, "-m", "pip", "install", "-q", "basicsr", "facexlib", "lpips", "ffmpeg-python"],
            check=False,
        )

    res_dir = out_mp4.parent / "codeformer_out"
    res_dir.mkdir(parents=True, exist_ok=True)
    report(f"กำลังรัน CodeFormer (fidelity={fidelity}) คืนความคมชัดใบหน้าและปาก...")
    env = dict(os.environ, TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD="1", PYTORCH_CUDA_ALLOC_CONF="expandable_segments:True")
    cmd = [
        sys.executable, "inference_codeformer.py",
        "-w", f"{float(fidelity):.2f}",
        "--input_path", str(in_mp4),
        "--output_path", str(res_dir),
    ]
    proc = subprocess.run(cmd, cwd=str(CODEFORMER_DIR), env=env, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"CodeFormer failed (rc={proc.returncode}): {(proc.stderr or proc.stdout)[-400:]}")
    mp4s = sorted(res_dir.rglob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not mp4s:
        raise RuntimeError("CodeFormer did not produce an output .mp4")
    mp4s[0].replace(out_mp4)
    return out_mp4
