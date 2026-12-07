"""Colab Pro (L4 24GB) extensions for Lip-Sync: LatentSync v1.6 (512px) and CodeFormer face restoration."""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from typing import Callable

_WORKER_ROOT = Path(os.environ.get("WORKER_ROOT") or ("/content" if Path("/content").is_dir() else "/workspace/vdolab_worker"))
LATENTSYNC_DIR = Path(os.environ.get("LATENTSYNC_DIR", str(_WORKER_ROOT / "LatentSync")))
CODEFORMER_DIR = Path(os.environ.get("CODEFORMER_DIR", str(_WORKER_ROOT / "CodeFormer")))


def _ensure_packages(specs: list[tuple[str, str]], report: Callable[[str], None], label: str) -> None:
    """Install only missing Python packages, raising on failure instead of silently swallowing errors."""
    missing = [pip_spec for mod_name, pip_spec in specs if importlib.util.find_spec(mod_name) is None]
    if not missing:
        return
    report(f"กำลังติดตั้งแพ็กเกจเสริมสำหรับ {label}: {', '.join(missing[:5])}{'...' if len(missing) > 5 else ''}")
    proc = subprocess.run(
        [sys.executable, "-m", "pip", "install", "-q", "--prefer-binary", *missing],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"pip install failed for {label} ({missing}): {(proc.stderr or proc.stdout)[-400:]}")


def ensure_diffusers_compat(report: Callable[[str], None]) -> None:
    """Ensure installed diffusers is importable with huggingface_hub (<1.0 required by transformers<4.58)."""
    chk = subprocess.run(
        [sys.executable, "-c", "import diffusers; from diffusers.utils import hub_utils"],
        capture_output=True,
        text=True,
        check=False,
    )
    if chk.returncode == 0:
        return
    report("กำลังปรับเวอร์ชัน diffusers ให้เข้ากับ huggingface_hub/transformers...")
    proc = subprocess.run(
        [
            sys.executable, "-m", "pip", "install", "-q", "--prefer-binary",
            "diffusers>=0.30.2,<0.37.0", "huggingface-hub>=0.34.0,<1.0", "transformers>=4.51.0,<4.58.0",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"diffusers compat pin failed: {(proc.stderr or proc.stdout)[-400:]}")


def _patch_codeformer_torchvision(codeformer_dir: Path) -> None:
    """Ensure CodeFormer bundled basicsr/version.py exists and patch torchvision >= 0.17 import."""
    ver_py = codeformer_dir / "basicsr" / "version.py"
    if ver_py.parent.is_dir() and not ver_py.is_file():
        ver_py.write_text(
            "__version__ = '1.3.4.9'\n__gitsha__ = 'unknown'\nversion_info = (1, 3, 4, 9)\n",
            encoding="utf-8",
        )
    deg_py = codeformer_dir / "basicsr" / "data" / "degradations.py"
    if not deg_py.is_file():
        return
    src = deg_py.read_text(encoding="utf-8", errors="ignore")
    old = "from torchvision.transforms.functional_tensor import rgb_to_grayscale"
    if old in src:
        deg_py.write_text(
            src.replace(old, "from torchvision.transforms.functional import rgb_to_grayscale"),
            encoding="utf-8",
        )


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

    _ensure_packages(
        [
            ("diffusers", "diffusers>=0.30.2,<0.37.0"),
            ("accelerate", "accelerate"),
            ("transformers", "transformers>=4.51.0,<4.58.0"),
            ("einops", "einops"),
            ("omegaconf", "omegaconf"),
            ("mediapipe", "mediapipe"),
            ("insightface", "insightface"),
            ("onnxruntime", "onnxruntime-gpu"),
            ("decord", "decord"),
            ("av", "av"),
            ("kornia", "kornia"),
            ("DeepCache", "DeepCache"),
            ("python_speech_features", "python_speech_features"),
            ("librosa", "librosa"),
            ("ffmpeg", "ffmpeg-python"),
            ("imageio", "imageio"),
            ("imageio_ffmpeg", "imageio-ffmpeg"),
            ("scenedetect", "scenedetect"),
            ("lpips", "lpips"),
            ("face_alignment", "face-alignment"),
            ("huggingface_hub", "huggingface-hub>=0.34.0,<1.0"),
        ],
        report,
        "LatentSync",
    )
    ensure_diffusers_compat(report)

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

    _patch_codeformer_torchvision(CODEFORMER_DIR)
    # CodeFormer bundles its own ./basicsr package; avoid installing PyPI basicsr which breaks on Python 3.12+.
    _ensure_packages(
        [
            ("lpips", "lpips"),
            ("facexlib", "facexlib"),
            ("ffmpeg", "ffmpeg-python"),
            ("addict", "addict"),
            ("yapf", "yapf"),
            ("lmdb", "lmdb"),
            ("scipy", "scipy"),
            ("skimage", "scikit-image"),
            ("yaml", "pyyaml"),
            ("future", "future"),
            ("gdown", "gdown"),
        ],
        report,
        "CodeFormer",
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
