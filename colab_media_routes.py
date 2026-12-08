"""Colab FastAPI routes for ACE-Step 1.5 (BGM), MMAudio (Video-to-Audio SFX), and Resemble Enhance."""

from __future__ import annotations

import base64
import binascii
import gc
import os
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import wave
from contextlib import nullcontext
from pathlib import Path
from typing import Any, Callable

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

_RELEASE_GPU_CB: Callable[[str], None] | None = None
_GPU_LOCK: Any = None
_WORKER_ROOT = Path(os.environ.get("WORKER_ROOT") or ("/content" if Path("/content").is_dir() else "/workspace/vdolab_worker"))
_ACE_STEP_DIR = Path(os.environ.get("ACESTEP_DIR", str(_WORKER_ROOT / "ACE-Step-1.5")))
_MMAUDIO_DIR = Path(os.environ.get("MMAUDIO_DIR", str(_WORKER_ROOT / "MMAudio")))
_ASYNC_JOB_TTL_SEC = 600.0
_MAX_RETAINED_ASYNC_JOBS = 12


def _gpu_guard():
    return _GPU_LOCK if _GPU_LOCK is not None else nullcontext()


def _decode_b64_or_400(raw_b64: str, field_name: str) -> bytes:
    try:
        return base64.b64decode(raw_b64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(status_code=400, detail=f"Invalid base64 in {field_name}: {exc}") from exc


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
    """Return AI BGM/SFX/Foley/Enhance capability flags merged into /health."""
    return {
        "bgm_gen_supported": True,
        "bgm_engine": "ace_step_1.5",
        "bgm_languages": ["th", "en", "zh", "ja", "ko", "auto"],
        "bgm_ref_audio_supported": True,
        "async_media_jobs": True,
        "sfx_supported": True,
        "sfx_engines": ["mmaudio", "tangoflux"],
        "foley_supported": True,
        "foley_engine": "mmaudio",
        "enhance_supported": True,
        "enhance_engine": "resemble_enhance",
    }


class BGMGenPayload(BaseModel):
    prompt: str = Field(min_length=1)
    duration_sec: float = Field(default=30.0, ge=5.0, le=300.0)
    lyrics: str = ""
    language: str = "th"
    instrumental: bool = False
    negative_prompt: str = ""
    bpm: int | None = None
    seed: int | None = None
    ref_audio_b64: str = ""
    ref_audio_filename: str = "ref.wav"
    ref_audio_strength: float = Field(default=0.65, ge=0.0, le=1.0)


class SFXGenPayload(BaseModel):
    prompt: str = Field(min_length=1)
    negative_prompt: str = "speech, voice, talking, music"
    duration_sec: float = Field(default=6.0, ge=1.0, le=30.0)
    seed: int | None = None
    engine: str = "auto"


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


_MMAUDIO_HELP_CACHE: str | None = None


def _mmaudio_help_text() -> str:
    global _MMAUDIO_HELP_CACHE
    if _MMAUDIO_HELP_CACHE is None:
        proc = subprocess.run(
            [sys.executable, "demo.py", "--help"],
            cwd=str(_MMAUDIO_DIR),
            capture_output=True,
            text=True,
            check=False,
        )
        txt = (proc.stdout or "") + "\n" + (proc.stderr or "")
        if proc.returncode == 0 and txt.strip():
            _MMAUDIO_HELP_CACHE = txt
        return txt
    return _MMAUDIO_HELP_CACHE


def _write_acestep_runner_script(path: Path) -> None:
    """Write a resilient ACE-Step 1.5 inference helper supporting Python API and cli.py TOML."""
    code = '''import inspect, json, os, subprocess, sys
from pathlib import Path

cfg = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
out_dir = Path(cfg["out_dir"])
out_dir.mkdir(parents=True, exist_ok=True)
repo_dir = Path(cfg["repo_dir"])
if str(repo_dir) not in sys.path:
    sys.path.insert(0, str(repo_dir))

def _filter_kwargs(cls_or_fn, raw):
    sig = inspect.signature(cls_or_fn)
    if any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()):
        return raw
    return {k: v for k, v in raw.items() if k in sig.parameters and v is not None}

try:
    third_part = repo_dir / "acestep" / "third_parts" / "nano-vllm"
    if third_part.is_dir() and str(third_part) not in sys.path:
        sys.path.insert(0, str(third_part))
    from acestep.inference import GenerationConfig, GenerationParams, generate_music
    from acestep.handler import AceStepHandler
    import torch as _t
    low_vram = _t.cuda.is_available() and (_t.cuda.get_device_properties(0).total_memory < 18 * 1024**3)
    dit = AceStepHandler()
    init_fn = getattr(dit, "initialize_service", None)
    if callable(init_fn):
        init_kw = _filter_kwargs(init_fn, {
            "project_root": str(repo_dir),
            "config_path": os.environ.get("ACESTEP_DIT_MODEL", "acestep-v15-turbo"),
            "device": "cuda",
            "use_flash_attention": False,
            "compile_model": False,
            "offload_to_cpu": False,
        })
        init_ret = init_fn(**init_kw)
        if isinstance(init_ret, tuple) and len(init_ret) >= 2 and init_ret[1] is False:
            raise RuntimeError(f"ACE-Step DiT init failed: {init_ret[0]}")
    llm = None
    if not low_vram:
        try:
            from acestep.llm_inference import LLMHandler
            llm = LLMHandler()
            if callable(getattr(llm, "initialize", None)):
                llm_ret = llm.initialize(**_filter_kwargs(llm.initialize, {
                    "checkpoint_dir": str(repo_dir / "checkpoints"),
                    "lm_model_path": os.environ.get("ACESTEP_LM_MODEL", "acestep-5Hz-lm-0.6B"),
                    "backend": "pt",
                    "device": "cuda",
                    "offload_to_cpu": False,
                }))
                if isinstance(llm_ret, tuple) and len(llm_ret) >= 2 and llm_ret[1] is False:
                    llm = None
        except Exception:
            llm = None
    raw_params = {
        "task_type": "cover" if cfg.get("ref_audio") else "text2music",
        "caption": cfg["prompt"],
        "prompt": cfg["prompt"],
        "negative_prompt": cfg.get("negative_prompt") or None,
        "lyrics": cfg["lyrics"],
        "vocal_language": cfg["language"],
        "instrumental": bool(cfg["instrumental"]),
        "duration": float(cfg["duration_sec"]),
        "bpm": cfg.get("bpm"),
        "seed": cfg.get("seed"),
        "ref_audio": cfg.get("ref_audio") or None,
        "src_audio": cfg.get("ref_audio") or None,
        "audio_cover_strength": cfg.get("ref_audio_strength"),
    }
    params = GenerationParams(**_filter_kwargs(GenerationParams, raw_params))
    gcfg = GenerationConfig(**_filter_kwargs(GenerationConfig, {"batch_size": 1, "audio_format": "wav", "seeds": [cfg["seed"]] if cfg.get("seed") is not None else None}))
    gm_kw = _filter_kwargs(generate_music, {
        "dit_handler": dit, "params": params, "config": gcfg, "save_dir": str(out_dir),
    })
    if "llm_handler" in inspect.signature(generate_music).parameters:
        gm_kw["llm_handler"] = llm
    res = generate_music(**gm_kw)
    if res is not None and hasattr(res, "success") and not res.success:
        raise RuntimeError(f"ACE-Step generate_music failed: {getattr(res, 'error', None) or getattr(res, 'status_message', None) or res}")
    if res is not None and getattr(res, "audios", None):
        import shutil
        for idx, item in enumerate(res.audios):
            ap = item.get("path") if isinstance(item, dict) else getattr(item, "path", None)
            if ap and Path(ap).is_file() and Path(ap).resolve().parent != out_dir.resolve():
                shutil.copy2(str(ap), str(out_dir / f"acestep_{idx}{Path(ap).suffix}"))
except Exception as api_exc:
    print(f"[ACE-STEP API FALLBACK] {api_exc}", file=sys.stderr)
    cli_py = repo_dir / "cli.py"
    if not cli_py.is_file():
        raise RuntimeError(f"ACE-Step 1.5 Python API failed and cli.py not found: {api_exc}") from api_exc
    task_t = "cover" if cfg.get("ref_audio") else "text2music"
    toml_lines = [
        f'task = "{task_t}"',
        f'task_type = "{task_t}"',
        'dit_model_path = "acestep-v15-turbo"',
        'lm_model_path = "acestep-5Hz-lm-0.6B"',
        'device = "cuda"',
        f'save_dir = {json.dumps(str(out_dir))}',
        f'caption = {json.dumps(cfg["prompt"], ensure_ascii=False)}',
        f'lyrics = {json.dumps(cfg["lyrics"], ensure_ascii=False)}',
        f'vocal_language = {json.dumps(cfg["language"], ensure_ascii=False)}',
        f'instrumental = {"true" if cfg["instrumental"] else "false"}',
        f'duration = {float(cfg["duration_sec"]):.1f}',
        "",
        "[generation_params]",
        f'task_type = "{task_t}"',
        f'caption = {json.dumps(cfg["prompt"], ensure_ascii=False)}',
        f'lyrics = {json.dumps(cfg["lyrics"], ensure_ascii=False)}',
        f'vocal_language = {json.dumps(cfg["language"], ensure_ascii=False)}',
        f'instrumental = {"true" if cfg["instrumental"] else "false"}',
        f'duration = {float(cfg["duration_sec"]):.1f}',
    ]
    if cfg.get("bpm"):
        toml_lines.append(f'bpm = {int(cfg["bpm"])}')
    if cfg.get("negative_prompt"):
        toml_lines.append(f'negative_prompt = {json.dumps(cfg["negative_prompt"], ensure_ascii=False)}')
    if cfg.get("ref_audio"):
        toml_lines.append(f'ref_audio = {json.dumps(cfg["ref_audio"])}')
        toml_lines.append(f'src_audio = {json.dumps(cfg["ref_audio"])}')
    toml_lines.extend([
        "",
        "[generation_config]",
        "batch_size = 1",
        'audio_format = "wav"',
    ])
    if cfg.get("seed") is not None:
        toml_lines.append(f'seed = {int(cfg["seed"])}')
    toml_path = out_dir.parent / "acestep_job.toml"
    toml_path.write_text("\\n".join(toml_lines) + "\\n", encoding="utf-8")
    proc = subprocess.run([sys.executable, str(cli_py), "--backend", "pt", "--config", str(toml_path)], cwd=str(repo_dir), input="\\n\\n\\n", capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ACE-Step API err: {api_exc} | cli.py err: {(proc.stderr or proc.stdout)[-400:]}")
'''
    path.write_text(code, encoding="utf-8")


def _ensure_acestep_installed() -> None:
    if not _ACE_STEP_DIR.is_dir():
        subprocess.run(
            ["git", "clone", "--depth", "1", "https://github.com/ACE-Step/ACE-Step-1.5.git", str(_ACE_STEP_DIR)],
            check=True,
        )
    try:
        import loguru  # noqa: F401
        import einops  # noqa: F401
        import vector_quantize_pytorch  # noqa: F401
        import diskcache  # noqa: F401
        import transformers.modeling_attn_mask_utils  # noqa: F401
    except ImportError:
        subprocess.run(
            [
                sys.executable, "-m", "pip", "install", "-q",
                "transformers>=4.51.0,<4.58.0",
                "diffusers>=0.30.2,<0.37.0",
                "loguru", "einops", "vector-quantize-pytorch", "diskcache",
                "toml", "accelerate", "scipy", "matplotlib",
                "py3langid", "num2words",
            ],
            check=True,
        )


def _run_ace_step(payload: BGMGenPayload) -> dict[str, Any]:
    ref_raw_bytes = _decode_b64_or_400(payload.ref_audio_b64, "ref_audio_b64") if payload.ref_audio_b64.strip() else b""
    with _gpu_guard():
        if _RELEASE_GPU_CB is not None:
            _RELEASE_GPU_CB("acestep")
        _ensure_acestep_installed()

        with tempfile.TemporaryDirectory(prefix="colab_acestep_") as td:
            tmp = Path(td)
            out_dir = tmp / "out"
            out_dir.mkdir(parents=True, exist_ok=True)
            prompt = payload.prompt.strip()
            if payload.instrumental and "instrumental" not in prompt.lower():
                prompt = f"{prompt}, instrumental, no vocals"
            if payload.bpm:
                prompt = f"{prompt}, {int(payload.bpm)} bpm"

            ref_wav_path = ""
            if ref_raw_bytes:
                raw_ref = tmp / (Path(payload.ref_audio_filename).name or "ref.wav")
                raw_ref.write_bytes(ref_raw_bytes)
                ref_wav = _to_wav(raw_ref, tmp / "ref_48k.wav", sample_rate=48000, channels=2)
                ref_wav_path = str(ref_wav)

            lang = (payload.language or "th").strip().lower()
            if lang == "auto":
                lang = "unknown"
            job_cfg = {
                "repo_dir": str(_ACE_STEP_DIR),
                "out_dir": str(out_dir),
                "prompt": prompt,
                "lyrics": "" if payload.instrumental else payload.lyrics.strip(),
                "language": lang,
                "instrumental": bool(payload.instrumental),
                "negative_prompt": payload.negative_prompt.strip(),
                "duration_sec": float(payload.duration_sec),
                "bpm": int(payload.bpm) if payload.bpm else None,
                "seed": int(payload.seed) if payload.seed is not None else None,
                "ref_audio": ref_wav_path,
                "ref_audio_strength": float(payload.ref_audio_strength),
            }
            cfg_file = tmp / "job.json"
            import json as _json
            cfg_file.write_text(_json.dumps(job_cfg, ensure_ascii=False), encoding="utf-8")
            runner = tmp / "run_acestep.py"
            _write_acestep_runner_script(runner)
            env = dict(os.environ, PYTORCH_CUDA_ALLOC_CONF="expandable_segments:True", TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD="1")
            try:
                import torch as _torch
                if _torch.cuda.is_available() and _torch.cuda.get_device_capability(0)[0] < 8:
                    env.setdefault("ACESTEP_DTYPE", "float32")
            except Exception:
                pass
            proc = subprocess.run([sys.executable, str(runner), str(cfg_file)], cwd=str(_ACE_STEP_DIR), env=env, capture_output=True, text=True)
            if proc.returncode != 0:
                raise RuntimeError(f"ACE-Step 1.5 failed (rc={proc.returncode}): {(proc.stderr or proc.stdout)[-700:]}")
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
    vid_bytes = _decode_b64_or_400(payload.video_b64, "video_b64")
    with _gpu_guard():
        if _RELEASE_GPU_CB is not None:
            _RELEASE_GPU_CB("mmaudio")
        if not _MMAUDIO_DIR.is_dir():
            subprocess.run(["git", "clone", "--depth", "1", "https://github.com/hkchengrex/MMAudio.git", str(_MMAUDIO_DIR)], check=True)
            subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-e", str(_MMAUDIO_DIR)], check=False)

        with tempfile.TemporaryDirectory(prefix="colab_mmaudio_") as td:
            tmp = Path(td)
            vid = tmp / (Path(payload.video_filename).name or "shot.mp4")
            vid.write_bytes(vid_bytes)
            out_dir = tmp / "out"
            out_dir.mkdir(parents=True, exist_ok=True)
            help_txt = _mmaudio_help_text()
            out_flag = "--output_dir" if "--output_dir" in help_txt else "--output"
            cmd = [
                sys.executable, "demo.py",
                "--video", str(vid),
                "--prompt", payload.prompt.strip(),
                "--negative_prompt", payload.negative_prompt.strip(),
                out_flag, str(out_dir),
            ]
            if "--skip_video_composite" in help_txt:
                cmd.append("--skip_video_composite")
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
    raw_bytes = _decode_b64_or_400(payload.audio_b64, "audio_b64")
    with _gpu_guard():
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
            raw.write_bytes(raw_bytes)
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


def _run_text_sfx(payload: SFXGenPayload) -> dict[str, Any]:
    engine = (payload.engine or "auto").strip().lower()
    if engine == "tangoflux":
        try:
            return _run_tangoflux_sfx(payload)
        except Exception as exc:
            print(f"[sfx] TangoFlux unavailable ({exc}); falling back to MMAudio text-SFX", flush=True)
    with _gpu_guard():
        if _RELEASE_GPU_CB is not None:
            _RELEASE_GPU_CB("mmaudio")
        if not _MMAUDIO_DIR.is_dir():
            subprocess.run(["git", "clone", "--depth", "1", "https://github.com/hkchengrex/MMAudio.git", str(_MMAUDIO_DIR)], check=True)
            subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-e", str(_MMAUDIO_DIR)], check=False)

        with tempfile.TemporaryDirectory(prefix="colab_sfx_") as td:
            tmp = Path(td)
            out_dir = tmp / "out"
            out_dir.mkdir(parents=True, exist_ok=True)
            help_txt = _mmaudio_help_text()
            out_flag = "--output_dir" if "--output_dir" in help_txt else "--output"
            cmd = [
                sys.executable, "demo.py",
                "--prompt", payload.prompt.strip(),
                "--negative_prompt", payload.negative_prompt.strip(),
                "--duration", f"{float(payload.duration_sec):.2f}",
                out_flag, str(out_dir),
            ]
            if "--skip_video_composite" in help_txt:
                cmd.append("--skip_video_composite")
            if payload.seed is not None:
                cmd.extend(["--seed", str(int(payload.seed))])
            env = dict(os.environ, PYTORCH_CUDA_ALLOC_CONF="expandable_segments:True", TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD="1")
            proc = subprocess.run(cmd, cwd=str(_MMAUDIO_DIR), env=env, capture_output=True, text=True)
            if proc.returncode != 0:
                raise RuntimeError(f"MMAudio text-SFX failed (rc={proc.returncode}): {(proc.stderr or proc.stdout)[-400:]}")
            audio_files = sorted(
                [p for p in out_dir.rglob("*") if p.suffix.lower() in (".wav", ".flac", ".mp3")],
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
            if not audio_files:
                raise RuntimeError("MMAudio text-SFX completed without producing an audio file")
            out_48 = _to_wav(audio_files[0], tmp / "sfx_48k.wav", sample_rate=48000, channels=2)
            wav_bytes = out_48.read_bytes()
            dur = _wav_duration(out_48)
        gc.collect()
    return {
        "audio_wav_b64": base64.b64encode(wav_bytes).decode("ascii"),
        "duration_sec": dur,
        "provider": "mmaudio_sfx",
    }


def _run_tangoflux_sfx(payload: SFXGenPayload) -> dict[str, Any]:
    with _gpu_guard():
        if _RELEASE_GPU_CB is not None:
            _RELEASE_GPU_CB("tangoflux")
        try:
            from tangoflux import TangoFluxInference  # type: ignore
        except ImportError:
            proc = subprocess.run(
                [sys.executable, "-m", "pip", "install", "-q", "--no-deps", "git+https://github.com/declare-lab/TangoFlux.git"],
                capture_output=True,
                text=True,
                check=False,
            )
            if proc.returncode != 0:
                raise RuntimeError(f"TangoFlux install failed (rc={proc.returncode}): {(proc.stderr or proc.stdout)[-300:]}")
            from tangoflux import TangoFluxInference  # type: ignore
        import soundfile as sf  # type: ignore
        import torch  # type: ignore

        if payload.seed is not None:
            torch.manual_seed(int(payload.seed))
            if torch.cuda.is_available():
                torch.cuda.manual_seed_all(int(payload.seed))

        model = None
        with tempfile.TemporaryDirectory(prefix="colab_tangoflux_") as td:
            tmp = Path(td)
            try:
                model = TangoFluxInference(name="declare-lab/TangoFlux")
                audio = model.generate(payload.prompt.strip(), steps=50, duration=float(payload.duration_sec))
                raw_wav = tmp / "raw.wav"
                arr = audio.detach().cpu().numpy().T if hasattr(audio, "detach") else audio
                sf.write(str(raw_wav), arr, 44100)
                out_48 = _to_wav(raw_wav, tmp / "sfx_48k.wav", sample_rate=48000, channels=2)
                wav_bytes = out_48.read_bytes()
                dur = _wav_duration(out_48)
            finally:
                if model is not None:
                    del model
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
        gc.collect()
    return {
        "audio_wav_b64": base64.b64encode(wav_bytes).decode("ascii"),
        "duration_sec": dur,
        "provider": "tangoflux",
    }


_ASYNC_JOBS: dict[str, dict[str, Any]] = {}
_ASYNC_LOCK = threading.Lock()


def _prune_async_jobs_locked() -> None:
    """Evict expired or excess finished async jobs while retaining recent ones for safe retries."""
    now = time.time()
    finished = [
        (jid, float(entry.get("_finished_at") or 0.0))
        for jid, entry in _ASYNC_JOBS.items()
        if entry.get("status") in ("done", "error")
    ]
    for jid, fin_at in finished:
        if fin_at and (now - fin_at) > _ASYNC_JOB_TTL_SEC:
            _ASYNC_JOBS.pop(jid, None)
    remaining_finished = sorted(
        [
            (jid, float(entry.get("_finished_at") or 0.0))
            for jid, entry in _ASYNC_JOBS.items()
            if entry.get("status") in ("done", "error")
        ],
        key=lambda item: item[1],
        reverse=True,
    )
    for jid, _ in remaining_finished[_MAX_RETAINED_ASYNC_JOBS:]:
        _ASYNC_JOBS.pop(jid, None)


def _submit_async_job(fn: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    jid = uuid.uuid4().hex[:16]
    with _ASYNC_LOCK:
        _prune_async_jobs_locked()
        _ASYNC_JOBS[jid] = {"job_id": jid, "status": "queued", "result": None, "error": None, "_finished_at": 0.0}

    def _worker() -> None:
        with _ASYNC_LOCK:
            _ASYNC_JOBS[jid]["status"] = "running"
        try:
            res = fn()
            with _ASYNC_LOCK:
                _ASYNC_JOBS[jid].update(status="done", result=res, error=None, _finished_at=time.time())
        except Exception as exc:
            err_msg = exc.detail if isinstance(exc, HTTPException) else str(exc)
            with _ASYNC_LOCK:
                _ASYNC_JOBS[jid].update(status="error", error=str(err_msg)[:800], _finished_at=time.time())

    threading.Thread(target=_worker, daemon=True).start()
    return {"job_id": jid, "status": "queued"}


def build_media_router(
    verify_token: Callable[..., Any],
    release_gpu_cb: Callable[[str], None] | None = None,
    gpu_lock: Any = None,
) -> APIRouter:
    """Create FastAPI router exposing /v1/bgm, /v1/sfx, /v1/foley, /v1/enhance, and async /v1/jobs/*."""
    global _RELEASE_GPU_CB, _GPU_LOCK
    _RELEASE_GPU_CB = release_gpu_cb
    _GPU_LOCK = gpu_lock
    router = APIRouter(tags=["media"])

    @router.post("/v1/jobs/bgm", dependencies=[Depends(verify_token)])
    def bgm_async_endpoint(payload: BGMGenPayload) -> dict[str, Any]:
        if payload.ref_audio_b64.strip():
            _decode_b64_or_400(payload.ref_audio_b64, "ref_audio_b64")
        return _submit_async_job(lambda: _run_ace_step(payload))

    @router.post("/v1/jobs/sfx", dependencies=[Depends(verify_token)])
    def sfx_async_endpoint(payload: SFXGenPayload) -> dict[str, Any]:
        return _submit_async_job(lambda: _run_text_sfx(payload))

    @router.get("/v1/jobs/{job_id}", dependencies=[Depends(verify_token)])
    def job_status_endpoint(job_id: str) -> dict[str, Any]:
        with _ASYNC_LOCK:
            _prune_async_jobs_locked()
            entry = _ASYNC_JOBS.get(job_id)
            if entry is None:
                raise HTTPException(status_code=404, detail=f"Job {job_id!r} not found")
            return {k: v for k, v in entry.items() if not k.startswith("_")}

    @router.post("/v1/bgm", dependencies=[Depends(verify_token)])
    def bgm_endpoint(payload: BGMGenPayload) -> dict[str, Any]:
        try:
            return _run_ace_step(payload)
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)[:800]) from exc

    @router.post("/v1/sfx", dependencies=[Depends(verify_token)])
    def sfx_endpoint(payload: SFXGenPayload) -> dict[str, Any]:
        try:
            return _run_text_sfx(payload)
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)[:800]) from exc

    @router.post("/v1/foley", dependencies=[Depends(verify_token)])
    def foley_endpoint(payload: FoleyPayload) -> dict[str, Any]:
        try:
            return _run_mmaudio(payload)
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)[:800]) from exc

    @router.post("/v1/enhance", dependencies=[Depends(verify_token)])
    def enhance_endpoint(payload: EnhancePayload) -> dict[str, Any]:
        try:
            return _run_resemble_enhance(payload)
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)[:800]) from exc

    return router
