"""Colab worker extension helpers: BS-RoFormer stems, IndexTTS-2, and WhisperX diarization."""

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

import numpy as np

_ROFORMER_SEP: Any = None
_INDEXTTS_MODEL: Any = None
_VOXCPM_MODEL: Any = None
_VOXCPM_LOADED_KEY: tuple[str, str] | None = None
_WHISPERX_MODEL: Any = None


def clear_ext_models(keep: str = "") -> None:
    """Release heavy optional Colab GPU models before loading another heavy model on T4."""
    global _ROFORMER_SEP, _INDEXTTS_MODEL, _VOXCPM_MODEL, _VOXCPM_LOADED_KEY, _WHISPERX_MODEL
    if keep != "roformer" and _ROFORMER_SEP is not None:
        _ROFORMER_SEP = None
    if keep != "indextts2" and _INDEXTTS_MODEL is not None:
        _INDEXTTS_MODEL = None
    if keep != "voxcpm2" and _VOXCPM_MODEL is not None:
        _VOXCPM_MODEL = None
        _VOXCPM_LOADED_KEY = None
    if keep != "whisperx" and _WHISPERX_MODEL is not None:
        _WHISPERX_MODEL = None
    gc.collect()
    try:
        import torch

        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass


def _to_48k_mono(src: Path, dst: Path) -> Path:
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-i", str(src), "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(dst)],
        check=True,
    )
    return dst


def _wav_duration(wav_bytes: bytes) -> float:
    import io

    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        return round(wf.getnframes() / float(wf.getframerate()), 4) if wf.getframerate() else 0.0


def run_roformer_stems(
    audio_bytes: bytes,
    filename: str = "mix.wav",
    *,
    model_filename: str = "model_bs_roformer_ep_317_sdr_12.9755.ckpt",
    release_gpu_cb: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Run BS-RoFormer stem separation via audio-separator on Colab GPU."""
    global _ROFORMER_SEP
    if release_gpu_cb is not None:
        release_gpu_cb("roformer")
    from audio_separator.separator import Separator

    _wroot = Path(os.environ.get("WORKER_ROOT") or ("/content" if Path("/content").is_dir() else "/workspace/vdolab_worker"))
    model_dir = _wroot / "models" / "roformer"
    model_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="colab_roformer_") as td:
        tmp = Path(td)
        inp = tmp / (Path(filename).name or "mix.wav")
        inp.write_bytes(audio_bytes)
        out_dir = tmp / "out"
        out_dir.mkdir(parents=True, exist_ok=True)
        if _ROFORMER_SEP is None:
            _ROFORMER_SEP = Separator(output_dir=str(out_dir), model_file_dir=str(model_dir), output_format="WAV")
            _ROFORMER_SEP.load_model(model_filename=model_filename)
        else:
            _ROFORMER_SEP.output_dir = str(out_dir)
        outputs = [Path(p) if Path(p).is_absolute() else (out_dir / p) for p in _ROFORMER_SEP.separate(str(inp))]
        if not outputs:
            raise RuntimeError("BS-RoFormer returned no separated stem files")
        inst_p = next((p for p in outputs if "instrumental" in p.name.lower() or "no_vocals" in p.name.lower()), outputs[0])
        voc_p = next((p for p in outputs if "vocal" in p.name.lower() and p != inst_p), outputs[-1])

        me_48 = tmp / "me48.wav"
        voc_16 = tmp / "voc16.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(inst_p), "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(me_48)], check=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(voc_p), "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(voc_16)], check=True)

        def _stats(p: Path) -> tuple[float, float]:
            pr = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(p), "-ar", "44100", "-ac", "1", "-f", "f32le", "pipe:1"], capture_output=True, check=True)
            arr = np.frombuffer(pr.stdout, dtype=np.float32)
            dur = round(arr.size / 44100.0, 4)
            rms = round(float(20.0 * np.log10(max(float(np.sqrt(np.mean(arr * arr))), 1e-7))), 2) if arr.size else -96.0
            return dur, rms

        dur, me_rms = _stats(me_48)
        _, voc_rms = _stats(voc_16)
        return {
            "me_48k_wav_b64": base64.b64encode(me_48.read_bytes()).decode("ascii"),
            "vocals_16k_wav_b64": base64.b64encode(voc_16.read_bytes()).decode("ascii"),
            "shot_dur_sec": dur,
            "me_rms_db": me_rms,
            "vocals_rms_db": voc_rms,
            "provider": "colab_roformer",
        }


def run_indextts2_tts(
    *,
    text: str,
    ref_audio_b64: str | None,
    emo_audio_b64: str | None = None,
    emo_vector: list[float] | None = None,
    emo_text: str = "",
    target_duration_sec: float | None = None,
    release_gpu_cb: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Lazy-load IndexTTS-2 on Colab GPU and return standard /v1/tts JSON payload."""
    global _INDEXTTS_MODEL
    if not ref_audio_b64:
        raise ValueError("IndexTTS-2 requires ref_audio_b64")
    if release_gpu_cb is not None:
        release_gpu_cb("indextts2")

    _wroot = Path(os.environ.get("WORKER_ROOT") or ("/content" if Path("/content").is_dir() else "/workspace/vdolab_worker"))
    idx_dir = Path(os.environ.get("INDEXTTS_DIR", str(_wroot / "index-tts")))
    if _INDEXTTS_MODEL is None:
        if not idx_dir.is_dir():
            subprocess.run(["git", "clone", "--depth", "1", "https://github.com/index-tts/index-tts.git", str(idx_dir)], check=True)
            subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-e", str(idx_dir)], check=False)
        if str(idx_dir) not in sys.path:
            sys.path.insert(0, str(idx_dir))
        from indextts.infer_v2 import IndexTTS2  # type: ignore[import-not-found]

        ckpt_dir = idx_dir / "checkpoints"
        _INDEXTTS_MODEL = IndexTTS2(cfg_path=str(ckpt_dir / "config.yaml"), model_dir=str(ckpt_dir), use_fp16=True)

    with tempfile.TemporaryDirectory(prefix="colab_indextts2_") as td:
        tmp = Path(td)
        ref_raw, ref_wav = tmp / "ref.bin", tmp / "ref48.wav"
        ref_raw.write_bytes(base64.b64decode(ref_audio_b64))
        _to_48k_mono(ref_raw, ref_wav)

        kwargs: dict[str, Any] = {"spk_audio_prompt": str(ref_wav), "text": text, "output_path": str(tmp / "raw.wav")}
        if emo_audio_b64:
            emo_raw, emo_wav = tmp / "emo.bin", tmp / "emo48.wav"
            emo_raw.write_bytes(base64.b64decode(emo_audio_b64))
            _to_48k_mono(emo_raw, emo_wav)
            kwargs["emo_audio_prompt"] = str(emo_wav)
        if emo_vector and len(emo_vector) == 8:
            kwargs["emo_vector"] = [float(x) for x in emo_vector]
        if (emo_text or "").strip():
            kwargs["emo_text"] = emo_text.strip()
            kwargs["use_emo_text"] = True
        if target_duration_sec is not None and target_duration_sec > 0:
            kwargs["target_duration"] = float(target_duration_sec)

        _INDEXTTS_MODEL.infer(**kwargs)
        out_48 = _to_48k_mono(tmp / "raw.wav", tmp / "out48.wav")
        wav_bytes = out_48.read_bytes()
    return {
        "audio_wav_b64": base64.b64encode(wav_bytes).decode("ascii"),
        "word_timings": [],
        "duration_sec": _wav_duration(wav_bytes),
        "provider": "indextts2",
    }


def run_voxcpm2_tts(
    *,
    text: str,
    ref_audio_b64: str | None = None,
    ref_text: str = "",
    voxcpm_cfg: float = 2.0,
    voxcpm_steps: int = 10,
    voxcpm_instruct: str = "",
    voxcpm_lora_path: str | None = None,
    release_gpu_cb: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Lazy-install/load OpenBMB VoxCPM2 (48kHz, Thai+30 langs, Voice Design & Cloning) on Colab GPU."""
    global _VOXCPM_MODEL, _VOXCPM_LOADED_KEY
    import soundfile as sf

    if release_gpu_cb is not None:
        release_gpu_cb("voxcpm2")
    model_id = os.environ.get("VOXCPM_MODEL_ID", "openbmb/VoxCPM2").strip() or "openbmb/VoxCPM2"
    eff_lora = (voxcpm_lora_path or os.environ.get("VOXCPM_LORA_PATH") or "").strip()
    target_key = (model_id, eff_lora)
    if _VOXCPM_MODEL is None or _VOXCPM_LOADED_KEY != target_key:
        if _VOXCPM_MODEL is not None:
            _VOXCPM_MODEL = None
            _VOXCPM_LOADED_KEY = None
            gc.collect()
            try:
                import torch
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
            except Exception:
                pass
        try:
            from voxcpm import VoxCPM  # type: ignore[import-not-found]
        except ImportError:
            subprocess.run([sys.executable, "-m", "pip", "install", "-q", "voxcpm"], check=True)
            from voxcpm import VoxCPM  # type: ignore[import-not-found]
        load_kw: dict[str, Any] = {"load_denoiser": False, "device": "auto"}
        if eff_lora:
            load_kw["lora_weights_path"] = eff_lora
        _VOXCPM_MODEL = VoxCPM.from_pretrained(model_id, **load_kw)
        _VOXCPM_LOADED_KEY = target_key

    with tempfile.TemporaryDirectory(prefix="colab_voxcpm2_") as td:
        tmp = Path(td)
        gen_kw: dict[str, Any] = {
            "text": text,
            "cfg_value": float(voxcpm_cfg or 2.0),
            "inference_timesteps": max(4, int(voxcpm_steps or 10)),
        }
        if ref_audio_b64:
            ref_raw, ref_wav = tmp / "ref.bin", tmp / "ref48.wav"
            ref_raw.write_bytes(base64.b64decode(ref_audio_b64))
            _to_48k_mono(ref_raw, ref_wav)
            gen_kw["reference_wav_path"] = str(ref_wav)
            if (ref_text or "").strip():
                gen_kw["prompt_wav_path"] = str(ref_wav)
                gen_kw["prompt_text"] = ref_text.strip()
            elif (voxcpm_instruct or "").strip():
                gen_kw["text"] = f"({voxcpm_instruct.strip()}) {text}"
        elif (voxcpm_instruct or "").strip():
            gen_kw["text"] = f"({voxcpm_instruct.strip()}) {text}"

        wav_arr = _VOXCPM_MODEL.generate(**gen_kw)
        sr = int(getattr(getattr(_VOXCPM_MODEL, "tts_model", None), "sample_rate", 48000) or 48000)
        raw_p, out_48 = tmp / "raw.wav", tmp / "out48.wav"
        sf.write(str(raw_p), wav_arr, sr)
        _to_48k_mono(raw_p, out_48)
        wav_bytes = out_48.read_bytes()
    return {
        "audio_wav_b64": base64.b64encode(wav_bytes).decode("ascii"),
        "word_timings": [],
        "duration_sec": _wav_duration(wav_bytes),
        "provider": "voxcpm2",
    }


def run_whisperx_asr(
    audio_bytes: bytes,
    *,
    filename: str = "audio.wav",
    language: str = "th",
    diarize: bool = False,
    min_speakers: int | None = None,
    max_speakers: int | None = None,
    release_gpu_cb: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Run WhisperX forced alignment + optional pyannote speaker diarization on Colab GPU."""
    global _WHISPERX_MODEL
    if release_gpu_cb is not None:
        release_gpu_cb("whisperx")
    import torch
    import whisperx  # type: ignore[import-not-found]

    dev = "cuda" if torch.cuda.is_available() else "cpu"
    ctype = "float16" if dev == "cuda" else "int8"
    if _WHISPERX_MODEL is None:
        _WHISPERX_MODEL = whisperx.load_model("large-v3-turbo", dev, compute_type=ctype)

    suffix = Path(filename).suffix or ".wav"
    with tempfile.TemporaryDirectory(prefix="colab_wx_") as td:
        inp = Path(td) / f"in{suffix}"
        inp.write_bytes(audio_bytes)
        audio = whisperx.load_audio(str(inp))
        res = _WHISPERX_MODEL.transcribe(audio, batch_size=8, language=language or None)
        det_lang = res.get("language") or language or "th"
        try:
            align_model, meta = whisperx.load_align_model(language_code=det_lang, device=dev)
            res = whisperx.align(res["segments"], align_model, meta, audio, dev, return_char_alignments=False)
        except Exception:
            pass

        hf_tok = (os.environ.get("HF_TOKEN") or os.environ.get("HUGGINGFACE_TOKEN") or "").strip()
        if diarize and hf_tok:
            diarize_pipe = whisperx.DiarizationPipeline(use_auth_token=hf_tok, device=dev)
            diarize_df = diarize_pipe(audio, min_speakers=min_speakers, max_speakers=max_speakers)
            res = whisperx.assign_word_speakers(diarize_df, res)

    segments, word_timings, texts, speakers = [], [], [], []
    for seg in res.get("segments") or []:
        t = str(seg.get("text") or "").strip()
        spk = seg.get("speaker")
        if spk and spk not in speakers:
            speakers.append(str(spk))
        if t:
            texts.append(t)
            item: dict[str, Any] = {"text": t, "start": round(float(seg.get("start", 0.0)), 3), "end": round(float(seg.get("end", 0.0)), 3)}
            if spk:
                item["speaker"] = str(spk)
            segments.append(item)
        for w in seg.get("words") or []:
            wt = str(w.get("word") or "").strip()
            if wt and "start" in w and "end" in w:
                w_item: dict[str, Any] = {
                    "text": wt,
                    "start": round(float(w["start"]), 3),
                    "end": round(max(float(w["start"]) + 0.02, float(w["end"])), 3),
                }
                if w.get("speaker") or spk:
                    w_item["speaker"] = str(w.get("speaker") or spk)
                word_timings.append(w_item)

    return {
        "text": " ".join(texts).strip(),
        "language": det_lang,
        "segments": segments,
        "word_timings": word_timings,
        "speakers": speakers,
    }
