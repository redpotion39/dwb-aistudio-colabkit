"""Colab FastAPI routes for ACE-Step 1.5 (BGM), MMAudio (Video-to-Audio SFX), and Resemble Enhance."""

from __future__ import annotations

import base64
import gc
import os
import subprocess
import sys
import tempfile
import wave
from pathlib import Path
from typing import Any, Callable

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

_RELEASE_GPU_CB: Callable[[str], None] | None = None
_ACE_STEP_DIR = Path(os.environ.get("ACESTEP_DIR", "/content/ACE-Step-1.5"))
_MMAUDIO_DIR = Path(os.environ.get("MMAUDIO_DIR", "/content/MMAudio"))


def _to_wav(src: Path, dst: Path, *, sample_rate: int = 48000, channels: int = 2) -> Path:
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-i", str(src), "-ar", str(sample_rate), "-ac", str(channels), "-c:a", "pcm_s16le", str(dst)],
        check=True,
    )
    return dst


def _wav_duration(path: Path) -> float:
    with wave.open(str(path), "rb") as wf:
        return round(wf.getnframes() / float(wf.getframerate()), 4) if wf.getframerate() else 0.0


def media_health_fields() -> dict[str, Any]:
    """Return AI BGM/Foley/Enhance capability flags merged into /health."""
    return {
        "bgm_gen_supported": True,
        "bgm_engine": "ace_step_1.5",
        "foley_supported": True,
        "foley_engine": "mmaudio",
        "enhance_supported": True,
        "enhance_engine": "resemble_enhance",
    }


class BGMGenPayload(BaseModel):
    prompt: str = Field(min_length=1)
    duration_sec: float = Field(default=30.0, ge=5.0, le=300.0)
    lyrics: str = ""
    bpm: int | None = None
    seed: int | None = None


class FoleyPayload(BaseModel):
    video_b64: str = Field(min_length=1)
    video_filename: str = "shot.mp4"
    prompt: str = ""
    negative_prompt: str = "speech, voice, talking, music"
    duration_sec: float | None = None


class EnhancePayload(BaseModel):
    audio_b64: str = Field(min_length=1)
    filename: str = "speech.wav"
    denoise_only: bool = False


def _run_ace_step(payload: BGMGenPayload) -> dict[str, Any]:
    if _RELEASE_GPU_CB is not None:
        _RELEASE_GPU_CB("acestep")
    if not _ACE_STEP_DIR.is_dir():
        subprocess.run(
            ["git", "clone", "--depth", "1", "https://github.com/ACE-Step/ACE-Step-1.5.git", str(_ACE_STEP_DIR)],
            check=True,
        )
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-e", str(_ACE_STEP_DIR)], check=False)

    with tempfile.TemporaryDirectory(prefix="colab_acestep_") as td:
        tmp = Path(td)
        out_dir = tmp / "out"
        out_dir.mkdir(parents=True, exist_ok=True)
        prompt = payload.prompt.strip()
        if payload.bpm:
            prompt = f"{prompt}, {int(payload.bpm)} bpm"
        cmd = [
            sys.executable, "-m", "acestep.infer",
            "--prompt", prompt,
            "--duration", f"{float(payload.duration_sec):.1f}",
            "--output_dir", str(out_dir),
        ]
        if payload.lyrics.strip():
            cmd.extend(["--lyrics", payload.lyrics.strip()])
        if payload.seed is not None:
            cmd.extend(["--seed", str(int(payload.seed))])
        env = dict(os.environ, PYTORCH_CUDA_ALLOC_CONF="expandable_segments:True", TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD="1")
        proc = subprocess.run(cmd, cwd=str(_ACE_STEP_DIR), env=env, capture_output=True, text=True)
        if proc.returncode != 0:
            raise RuntimeError(f"ACE-Step 1.5 failed (rc={proc.returncode}): {(proc.stderr or proc.stdout)[-400:]}")
        audio_files = sorted(
            [p for p in out_dir.rglob("*") if p.suffix.lower() in (".wav", ".mp3", ".flac")],
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        if not audio_files:
            raise RuntimeError("ACE-Step 1.5 completed without producing an audio file")
        out_48 = _to_wav(audio_files[0], tmp / "bgm_48k.wav", sample_rate=48000, channels=2)
        wav_bytes = out_48.read_bytes()
        dur = _wav_duration(out_48)
    gc.collect()
    return {
        "audio_wav_b64": base64.b64encode(wav_bytes).decode("ascii"),
        "duration_sec": dur,
        "provider": "ace_step_1.5",
    }


def _run_mmaudio(payload: FoleyPayload) -> dict[str, Any]:
    if _RELEASE_GPU_CB is not None:
        _RELEASE_GPU_CB("mmaudio")
    if not _MMAUDIO_DIR.is_dir():
        subprocess.run(["git", "clone", "--depth", "1", "https://github.com/hkchengrex/MMAudio.git", str(_MMAUDIO_DIR)], check=True)
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-e", str(_MMAUDIO_DIR)], check=False)

    with tempfile.TemporaryDirectory(prefix="colab_mmaudio_") as td:
        tmp = Path(td)
        vid = tmp / (Path(payload.video_filename).name or "shot.mp4")
        vid.write_bytes(base64.b64decode(payload.video_b64))
        out_dir = tmp / "out"
        out_dir.mkdir(parents=True, exist_ok=True)
        cmd = [
            sys.executable, "demo.py",
            "--video", str(vid),
            "--prompt", payload.prompt.strip(),
            "--negative_prompt", payload.negative_prompt.strip(),
            "--output", str(out_dir),
            "--skip_video_composite",
        ]
        if payload.duration_sec and payload.duration_sec > 0:
            cmd.extend(["--duration", f"{float(payload.duration_sec):.2f}"])
        env = dict(os.environ, PYTORCH_CUDA_ALLOC_CONF="expandable_segments:True", TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD="1")
        proc = subprocess.run(cmd, cwd=str(_MMAUDIO_DIR), env=env, capture_output=True, text=True)
        if proc.returncode != 0:
            raise RuntimeError(f"MMAudio failed (rc={proc.returncode}): {(proc.stderr or proc.stdout)[-400:]}")
        audio_files = sorted(
            [p for p in out_dir.rglob("*") if p.suffix.lower() in (".wav", ".flac", ".mp3")],
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        if not audio_files:
            raise RuntimeError("MMAudio completed without producing an audio file")
        out_48 = _to_wav(audio_files[0], tmp / "foley_48k.wav", sample_rate=48000, channels=2)
        wav_bytes = out_48.read_bytes()
        dur = _wav_duration(out_48)
    gc.collect()
    return {
        "audio_wav_b64": base64.b64encode(wav_bytes).decode("ascii"),
        "duration_sec": dur,
        "provider": "mmaudio",
    }


def _run_resemble_enhance(payload: EnhancePayload) -> dict[str, Any]:
    if _RELEASE_GPU_CB is not None:
        _RELEASE_GPU_CB("enhance")
    try:
        import resemble_enhance  # noqa: F401
    except ImportError:
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "resemble-enhance"], check=True)

    with tempfile.TemporaryDirectory(prefix="colab_enhance_") as td:
        tmp = Path(td)
        in_dir, out_dir = tmp / "in", tmp / "out"
        in_dir.mkdir()
        out_dir.mkdir()
        raw = tmp / (Path(payload.filename).name or "speech.wav")
        raw.write_bytes(base64.b64decode(payload.audio_b64))
        _to_wav(raw, in_dir / "speech.wav", sample_rate=44100, channels=1)

        cmd = ["resemble-enhance", str(in_dir), str(out_dir)]
        if payload.denoise_only:
            cmd.append("--denoise_only")
        env = dict(os.environ, TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD="1")
        proc = subprocess.run(cmd, env=env, capture_output=True, text=True)
        if proc.returncode != 0:
            raise RuntimeError(f"resemble-enhance failed (rc={proc.returncode}): {(proc.stderr or proc.stdout)[-400:]}")
        enhanced = out_dir / "speech.wav"
        if not enhanced.is_file():
            raise RuntimeError("resemble-enhance did not produce speech.wav")
        out_48 = _to_wav(enhanced, tmp / "enhanced_48k.wav", sample_rate=48000, channels=1)
        wav_bytes = out_48.read_bytes()
        dur = _wav_duration(out_48)
    return {
        "audio_wav_b64": base64.b64encode(wav_bytes).decode("ascii"),
        "duration_sec": dur,
        "provider": "resemble_enhance",
    }


def build_media_router(verify_token: Callable[..., Any], release_gpu_cb: Callable[[str], None] | None = None) -> APIRouter:
    """Create FastAPI router exposing /v1/bgm, /v1/foley, and /v1/enhance."""
    global _RELEASE_GPU_CB
    _RELEASE_GPU_CB = release_gpu_cb
    router = APIRouter(tags=["media"])

    @router.post("/v1/bgm", dependencies=[Depends(verify_token)])
    def bgm_endpoint(payload: BGMGenPayload) -> dict[str, Any]:
        try:
            return _run_ace_step(payload)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)[:400]) from exc

    @router.post("/v1/foley", dependencies=[Depends(verify_token)])
    def foley_endpoint(payload: FoleyPayload) -> dict[str, Any]:
        try:
            return _run_mmaudio(payload)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)[:400]) from exc

    @router.post("/v1/enhance", dependencies=[Depends(verify_token)])
    def enhance_endpoint(payload: EnhancePayload) -> dict[str, Any]:
        try:
            return _run_resemble_enhance(payload)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)[:400]) from exc

    return router
