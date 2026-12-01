"""Unified Colab Notebook builder serving both MiniMax H3 video and bdub Thai TTS/ASR over one Tunnel + API_TOKEN."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

H3_ROUTES_CODE = r'''import base64
import hashlib
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

sys.path.insert(0, "/content/dwbkit")

JOBS_DIR = Path("/tmp/h3_tunnel_jobs")
JOBS_DIR.mkdir(parents=True, exist_ok=True)
SAFE_REL = re.compile(r"^(?:assets/[a-f0-9]{64}\.png|source\.mp4)$")
HEX32 = re.compile(r"^[a-f0-9]{32}$")

_Q: queue.Queue[str] = queue.Queue()
_STATE_LOCK = threading.Lock()
_WORKER_STARTED = False
_CURRENT = {"job": None, "detail": "", "phase": "ready"}


def _sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for blk in iter(lambda: fh.read(4 * 1024 * 1024), b""):
            h.update(blk)
    return h.hexdigest()


def _write_json(path: Path, data: dict) -> None:
    tmp = path.with_suffix(".part")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def detect_h3_profile() -> tuple[bool, str | None, bool, str]:
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        if out:
            gpu_name = out.splitlines()[0].strip()
            import live_recipe
            try:
                prof = live_recipe.gpu_profile(gpu_name)
                return True, prof, (prof == "l4"), gpu_name
            except ValueError as exc:
                return False, None, False, f"{gpu_name} ({exc})"
    except Exception:
        pass
    return False, None, False, "CPU"


def h3_health_fields() -> dict:
    ok, prof, upscale, _ = detect_h3_profile()
    with _STATE_LOCK:
        cur = dict(_CURRENT)
    return {
        "h3_supported": ok,
        "h3_gpu": prof,
        "h3_upscale": upscale,
        "h3_phase": cur["phase"],
        "h3_job": cur["job"],
        "h3_detail": cur["detail"],
    }


def _worker_loop() -> None:
    import live_recipe
    import live_worker
    import relay

    proc = None
    loaded = None
    while True:
        job_id = _Q.get()
        box = JOBS_DIR / job_id
        st_path = box / "status.json"
        try:
            job = json.loads((box / "request.json").read_text(encoding="utf-8"))
            ok, gpu, _, hw_desc = detect_h3_profile()
            if not ok or not gpu:
                raise RuntimeError(f"H3 ต้องการ NVIDIA T4 หรือ L4 (พบ {hw_desc})")
            recipe = job["recipe"]
            supported = (live_recipe.T4_RECIPE,) if gpu == "t4" else (live_recipe.RECIPE, relay.RECIPE)
            if recipe not in supported:
                raise RuntimeError("เทคนี้ใช้ workflow คนละ GPU กับ Colab runtime ปัจจุบัน")
            label = {relay.RECIPE: "RelayVSR 2×", live_recipe.T4_RECIPE: "RedCraft H3 · T4", live_recipe.RECIPE: "RedCraft H3"}[recipe]
            started_at = time.time()
            st = {"id": job_id, "status": "running", "phase": "rendering", "gpu": gpu, "started_at": started_at, "detail": f"เตรียม {label}"}
            _write_json(st_path, st)
            with _STATE_LOCK:
                _CURRENT.update(job=job_id, phase="rendering", detail=st["detail"])

            def report(msg: str) -> None:
                st["detail"] = msg
                _write_json(st_path, st)
                with _STATE_LOCK:
                    _CURRENT.update(job=job_id, phase="rendering", detail=msg)
                print(f"[h3] {msg}", flush=True)

            before = time.monotonic()
            if loaded != recipe:
                report(f"เตรียม {label} · {job.get('shot', '')}")
                if proc is not None:
                    proc.terminate()
                    proc.wait(timeout=60)
                    proc = None
                live_worker.install_comfy(recipe)
                proc = live_worker.setup(lambda d: report(f"{label} · {d}"), recipe)
                loaded = recipe
            run_start = time.monotonic()
            prep_sec = round(run_start - before, 2)
            if recipe == relay.RECIPE:
                movie = relay.upscale(job, box, live_worker.COMFY, live_worker.run_graph, report)
            else:
                report(f"กำลังสร้างวิดีโอ H3 · {job.get('shot', '')}")
                movie = live_worker.render(job, box)
            proc_sec = round(time.monotonic() - run_start, 2)
            probe = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "json", str(movie)])
            streams = [s["codec_type"] for s in json.loads(probe)["streams"]]
            if not {"audio", "video"}.issubset(streams):
                raise ValueError("MP4 ขาดภาพหรือเสียงจาก H3")
            part = box / "movie.mp4.part"
            shutil.copyfile(movie, part)
            out_mp4 = box / "movie.mp4"
            part.replace(out_mp4)
            _write_json(st_path, {
                "id": job_id, "status": "done", "phase": "done", "gpu": gpu, "started_at": started_at,
                "prepare_seconds": prep_sec, "process_seconds": proc_sec, "render_seconds": proc_sec,
                "render_finished_at": time.time(), "bytes": out_mp4.stat().st_size,
                "sha256": _sha256_file(out_mp4), "streams": streams, "detail": "เสร็จแล้ว",
            })
        except Exception as exc:
            _write_json(st_path, {"id": job_id, "status": "failed", "phase": "failed", "error": str(exc)[:300], "detail": str(exc)[:180]})
        finally:
            with _STATE_LOCK:
                _CURRENT.update(job=None, phase="ready", detail="")
            _Q.task_done()


def _ensure_worker() -> None:
    global _WORKER_STARTED
    with _STATE_LOCK:
        if not _WORKER_STARTED:
            threading.Thread(target=_worker_loop, daemon=True).start()
            _WORKER_STARTED = True


class H3JobBody(BaseModel):
    id: str
    session: str = ""
    shot: str = ""
    take: int = 1
    version: int = 1
    recipe: str
    seed: int | None = None
    raw: dict | None = None
    source: str | None = None
    source_sha256: str | None = None
    files: dict[str, str] = Field(default_factory=dict)


def build_h3_router(verify_token) -> APIRouter:
    router = APIRouter(prefix="/v1/h3", dependencies=[Depends(verify_token)])

    @router.post("/jobs")
    def submit_h3_job(body: H3JobBody):
        if not HEX32.fullmatch(body.id):
            raise HTTPException(status_code=400, detail="Invalid 32-hex job id")
        box = JOBS_DIR / body.id
        st_path = box / "status.json"
        if st_path.is_file():
            return json.loads(st_path.read_text(encoding="utf-8"))
        box.mkdir(parents=True, exist_ok=True)
        for rel, b64 in body.files.items():
            if not SAFE_REL.fullmatch(rel):
                raise HTTPException(status_code=400, detail=f"Invalid asset path: {rel}")
            raw = base64.b64decode(b64, validate=True)
            dest = box / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            if rel.startswith("assets/") and _sha256_bytes(raw) != dest.stem:
                raise HTTPException(status_code=400, detail=f"Checksum mismatch for {rel}")
            if rel == "source.mp4" and body.source_sha256 and _sha256_bytes(raw) != body.source_sha256:
                raise HTTPException(status_code=400, detail="Source MP4 checksum mismatch")
            dest.write_bytes(raw)
        req_data = body.model_dump(exclude={"files"})
        _write_json(box / "request.json", req_data)
        st = {"id": body.id, "status": "queued", "phase": "queued", "detail": "เข้าคิวใน Colab"}
        _write_json(st_path, st)
        _ensure_worker()
        _Q.put(body.id)
        return st

    @router.get("/jobs/{job_id}")
    def get_h3_job(job_id: str):
        if not HEX32.fullmatch(job_id):
            raise HTTPException(status_code=400, detail="Invalid job id")
        st_path = JOBS_DIR / job_id / "status.json"
        if not st_path.is_file():
            raise HTTPException(status_code=404, detail="H3 job not found")
        return json.loads(st_path.read_text(encoding="utf-8"))

    @router.get("/jobs/{job_id}/movie")
    def download_h3_movie(job_id: str):
        if not HEX32.fullmatch(job_id):
            raise HTTPException(status_code=400, detail="Invalid job id")
        mp4 = JOBS_DIR / job_id / "movie.mp4"
        if not mp4.is_file():
            raise HTTPException(status_code=404, detail="Movie not ready")
        return FileResponse(path=str(mp4), media_type="video/mp4", filename=f"{job_id}.mp4")

    return router
'''

UNIFIED_SERVER_CODE = r'''import base64
import hashlib
import io
import os
import re
import secrets
import subprocess
import tempfile
import wave
from pathlib import Path

import soundfile as sf
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from h3_tunnel_routes import build_h3_router, h3_health_fields

API_TOKEN = os.environ.get("BDUB_API_TOKEN", "").strip()
REF_DIR = Path("/tmp/bdub_refs")
REF_DIR.mkdir(parents=True, exist_ok=True)
_TTS_MODELS, _ASR_MODEL, _QWEN3_MODELS = {}, None, {}
_QWEN3_LANGS = {"Auto": "", "English": "en", "Chinese": "zh", "Japanese": "ja", "Korean": "ko", "German": "de", "French": "fr", "Russian": "ru", "Portuguese": "pt", "Spanish": "es", "Italian": "it"}


def get_qwen3(mode: str = "custom"):
    key = "clone" if mode == "clone" else "custom"
    if key not in _QWEN3_MODELS:
        import torch
        from qwen_tts import Qwen3TTSModel
        has_cuda = torch.cuda.is_available()
        dev = "cuda:0" if has_cuda else "cpu"
        dtype = torch.float16 if has_cuda else torch.float32
        if has_cuda and torch.cuda.is_bf16_supported() and torch.cuda.get_device_capability(0)[0] >= 8:
            dtype = torch.bfloat16
        repo = "Qwen/Qwen3-TTS-12Hz-1.7B-Base" if key == "clone" else "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice"
        _QWEN3_MODELS[key] = Qwen3TTSModel.from_pretrained(repo, device_map=dev, dtype=dtype)
    return _QWEN3_MODELS[key]


def detect_hardware():
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        if out:
            return "cuda", out.splitlines()[0].strip()
    except Exception:
        pass
    return "cpu", "CPU (test mode)"


def get_tts(version: str = "v1"):
    ver = version if version in ("v1", "v2") else "v1"
    if ver not in _TTS_MODELS:
        from f5_tts_th.tts import TTS
        _TTS_MODELS[ver] = TTS(model=ver)
    return _TTS_MODELS[ver]


def get_asr():
    global _ASR_MODEL
    if _ASR_MODEL is None:
        from faster_whisper import WhisperModel
        dev, _ = detect_hardware()
        if dev == "cuda":
            try:
                _ASR_MODEL = WhisperModel("Vinxscribe/biodatlab-whisper-th-large-v3-faster", device="cuda", compute_type="float16")
            except Exception:
                _ASR_MODEL = WhisperModel("large-v3-turbo", device="cuda", compute_type="float16")
        else:
            _ASR_MODEL = WhisperModel("small", device="cpu", compute_type="int8")
    return _ASR_MODEL


def to_48k_mono_wav(src: Path, dst: Path) -> Path:
    proc = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(dst)], capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr)
    return dst


def wav_duration(wav_bytes: bytes) -> float:
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        return round(wf.getnframes() / float(wf.getframerate()), 4)


def compute_cer(expected: str, actual: str) -> float:
    norm = lambda s: re.sub(r"[\s/.,!?\"'()\-:;…]+", "", s).lower()
    exp, act = norm(expected), norm(actual)
    if not exp:
        return 0.0 if not act else 1.0
    prev = list(range(len(act) + 1))
    for i, ca in enumerate(exp, start=1):
        curr = [i]
        for j, cb in enumerate(act, start=1):
            curr.append(min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + (0 if ca == cb else 1)))
        prev = curr
    return round(prev[-1] / len(exp), 4)


def verify_token(
    x_bdub_token: str | None = Header(default=None, alias="X-BDUB-Token"),
    authorization: str | None = Header(default=None, alias="Authorization"),
):
    supplied = x_bdub_token or ""
    if not supplied and authorization and authorization.lower().startswith("bearer "):
        supplied = authorization[7:].strip()
    if API_TOKEN and (not supplied or not secrets.compare_digest(supplied, API_TOKEN)):
        raise HTTPException(status_code=401, detail="Invalid or missing API token")


class TTSBody(BaseModel):
    text: str = Field(min_length=1)
    voice_id: str = "narrator"
    ref_audio_b64: str | None = None
    ref_text: str = ""
    model_version: str = "v1"
    speed: float = 1.0
    step: int = 32
    cfg: float = 2.0
    align_words: bool = True
    edge_voice: str | None = None
    engine: str = "f5"
    qwen_speaker: str = "Vivian"
    qwen_language: str = "Auto"
    qwen_instruct: str = ""


class ASRBody(BaseModel):
    audio_b64: str = Field(min_length=1)
    filename: str = "audio.wav"
    language: str = "th"
    expected_text: str | None = None


app = FastAPI(title="bdub + H3 Unified Colab Worker")
app.include_router(build_h3_router(verify_token))


@app.get("/health")
def health():
    dev, hw = detect_hardware()
    return {
        "status": "ok", "tts_provider": "f5_tts_th", "asr_provider": "faster_whisper",
        "qwen3_supported": True, "device": dev, "gpu": hw, "auth_required": bool(API_TOKEN), **h3_health_fields(),
    }


@app.post("/v1/tts", dependencies=[Depends(verify_token)])
def tts_endpoint(body: TTSBody):
    if (body.engine or "f5").strip().lower() == "qwen3":
        q_lang = body.qwen_language or "Auto"
        with tempfile.TemporaryDirectory() as td:
            if body.ref_audio_b64:
                raw_r, ref_48 = Path(td) / "qref.bin", Path(td) / "qref48.wav"
                raw_r.write_bytes(base64.b64decode(body.ref_audio_b64))
                to_48k_mono_wav(raw_r, ref_48)
                rt = (body.ref_text or "").strip()
                wavs, qsr = get_qwen3("clone").generate_voice_clone(text=body.text, language=q_lang, ref_audio=str(ref_48), ref_text=rt or None, x_vector_only_mode=not bool(rt))
            else:
                wavs, qsr = get_qwen3("custom").generate_custom_voice(
                    text=body.text, language=q_lang, speaker=body.qwen_speaker or "Vivian",
                    instruct=(body.qwen_instruct or "").strip() or None,
                )
            raw_q, out_48k = Path(td) / "qwen3.wav", Path(td) / "out48.wav"
            sf.write(str(raw_q), wavs[0], int(qsr))
            to_48k_mono_wav(raw_q, out_48k)
            wav_bytes = out_48k.read_bytes()
        word_timings = []
        if body.align_words:
            with tempfile.TemporaryDirectory() as td:
                p = Path(td) / "align.wav"
                p.write_bytes(wav_bytes)
                segs, _ = get_asr().transcribe(str(p), language=_QWEN3_LANGS.get(q_lang) or None, beam_size=5, word_timestamps=True, vad_filter=True)
                for seg in segs:
                    for w in getattr(seg, "words", None) or []:
                        txt = (w.word or "").strip()
                        if txt:
                            word_timings.append({"text": txt, "start": round(float(w.start), 3), "end": round(max(float(w.start) + 0.02, float(w.end)), 3)})
        return {"audio_wav_b64": base64.b64encode(wav_bytes).decode("ascii"), "word_timings": word_timings, "duration_sec": wav_duration(wav_bytes), "provider": "qwen3_tts"}

    if not body.ref_audio_b64:
        raise HTTPException(status_code=400, detail="F5-TTS-TH requires ref_audio_b64")
    ref_bytes = base64.b64decode(body.ref_audio_b64)
    ref_wav = REF_DIR / f"{hashlib.sha256(ref_bytes).hexdigest()}.wav"
    if not ref_wav.exists():
        with tempfile.TemporaryDirectory() as td:
            raw_ref = Path(td) / "ref.bin"
            raw_ref.write_bytes(ref_bytes)
            to_48k_mono_wav(raw_ref, ref_wav)
    wav_arr = get_tts(body.model_version).infer(ref_audio=str(ref_wav), ref_text=body.ref_text, gen_text=body.text, step=body.step, cfg=body.cfg, speed=body.speed)
    with tempfile.TemporaryDirectory() as td:
        raw_24k, out_48k = Path(td) / "out24.wav", Path(td) / "out48.wav"
        sf.write(str(raw_24k), wav_arr, 24000)
        to_48k_mono_wav(raw_24k, out_48k)
        wav_bytes = out_48k.read_bytes()
    word_timings = []
    if body.align_words:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "align.wav"
            p.write_bytes(wav_bytes)
            segs, _ = get_asr().transcribe(str(p), language="th", beam_size=5, word_timestamps=True, vad_filter=True)
            for seg in segs:
                for w in getattr(seg, "words", None) or []:
                    txt = (w.word or "").strip()
                    if txt:
                        word_timings.append({"text": txt, "start": round(float(w.start), 3), "end": round(max(float(w.start) + 0.02, float(w.end)), 3)})
    return {"audio_wav_b64": base64.b64encode(wav_bytes).decode("ascii"), "word_timings": word_timings, "duration_sec": wav_duration(wav_bytes), "provider": "f5_tts_th"}


@app.post("/v1/asr", dependencies=[Depends(verify_token)])
def asr_endpoint(body: ASRBody):
    audio_bytes = base64.b64decode(body.audio_b64)
    suffix = Path(body.filename).suffix or ".wav"
    with tempfile.TemporaryDirectory() as td:
        inp = Path(td) / f"in{suffix}"
        inp.write_bytes(audio_bytes)
        seg_iter, info = get_asr().transcribe(str(inp), language=body.language or None, beam_size=5, word_timestamps=True, vad_filter=True)
        segments, word_timings, texts = [], [], []
        for seg in seg_iter:
            t = (seg.text or "").strip()
            if t:
                texts.append(t)
                segments.append({"text": t, "start": round(float(seg.start), 3), "end": round(float(seg.end), 3)})
            for w in getattr(seg, "words", None) or []:
                wt = (w.word or "").strip()
                if wt:
                    word_timings.append({"text": wt, "start": round(float(w.start), 3), "end": round(max(float(w.start) + 0.02, float(w.end)), 3)})
    full_text = " ".join(texts).strip()
    cer = compute_cer(body.expected_text, full_text) if body.expected_text is not None else None
    decision = None if cer is None else ("keep_native" if full_text and cer <= 0.18 else "dub_recommended")
    return {"text": full_text, "language": getattr(info, "language", body.language), "segments": segments, "word_timings": word_timings, "cer": cer, "decision": decision}
'''

TUNNEL_LAUNCHER_CODE = r'''import os
import re
import secrets
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

subprocess.run(["pkill", "-f", "bdub_colab_server:app"], stderr=subprocess.DEVNULL)
subprocess.run(["pkill", "-f", "cloudflared tunnel"], stderr=subprocess.DEVNULL)

cf_bin = Path("/usr/local/bin/cloudflared")
if not cf_bin.is_file() or cf_bin.stat().st_size < 1_000_000:
    subprocess.run(
        ["curl", "-fsSL", "-o", str(cf_bin), "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64"],
        check=True,
    )
    cf_bin.chmod(0o755)

token = secrets.token_urlsafe(24)
env = dict(os.environ, BDUB_API_TOKEN=token, PYTHONPATH="/content:/content/dwbkit")
uvicorn_proc = subprocess.Popen(
    [sys.executable, "-m", "uvicorn", "bdub_colab_server:app", "--app-dir", "/content", "--host", "127.0.0.1", "--port", "8765"],
    env=env,
    stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT,
    text=True,
)

uvicorn_logs = []
ready_to_stream = threading.Event()
def _collect_uvicorn():
    if not uvicorn_proc.stdout:
        return
    for ln in uvicorn_proc.stdout:
        if ready_to_stream.is_set():
            print(ln, end="", flush=True)
        else:
            uvicorn_logs.append(ln)


uvicorn_reader = threading.Thread(target=_collect_uvicorn, daemon=True)
uvicorn_reader.start()

for _ in range(90):
    if uvicorn_proc.poll() is not None:
        uvicorn_reader.join(timeout=1)
        raise RuntimeError(f"uvicorn exited early ({uvicorn_proc.returncode}):\n{''.join(uvicorn_logs[-25:])}")
    try:
        with urllib.request.urlopen("http://127.0.0.1:8765/health", timeout=1) as r:
            if r.status == 200:
                break
    except Exception:
        time.sleep(0.5)
else:
    uvicorn_proc.terminate()
    uvicorn_reader.join(timeout=2)
    raise RuntimeError(f"uvicorn did not become healthy:\n{''.join(uvicorn_logs[-25:])}")

public_url = None
tunnel_proc = None
last_logs = []
for _attempt in range(1, 4):
    tunnel_proc = subprocess.Popen(
        [str(cf_bin), "tunnel", "--no-autoupdate", "--protocol", "http2", "--url", "http://127.0.0.1:8765"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    last_logs = []
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        line = tunnel_proc.stdout.readline()
        if not line:
            if tunnel_proc.poll() is not None:
                break
            time.sleep(0.1)
            continue
        last_logs.append(line.rstrip())
        m = re.search(r"https://[a-zA-Z0-9\-]+\.trycloudflare\.com", line)
        if m:
            public_url = m.group(0)
            break
    if public_url:
        break
    tunnel_proc.terminate()
    tunnel_proc.wait(timeout=5)
    time.sleep(2)

if not public_url:
    uvicorn_proc.terminate()
    raise RuntimeError("Failed to obtain Cloudflare Quick Tunnel URL.\n" + "\n".join(last_logs[-20:]))


def _drain_tunnel(proc):
    for _ in proc.stdout:
        pass


threading.Thread(target=_drain_tunnel, args=(tunnel_proc,), daemon=True).start()

print("=" * 64)
print("Unified bdub + H3 Colab Worker READY! Paste into BOTH bdub (4198) & h3 (4197):")
print(f"Tunnel URL : {public_url}")
print(f"API_TOKEN  : {token}")
print("=" * 64)

for ln in uvicorn_logs:
    print(ln, end="", flush=True)
ready_to_stream.set()

try:
    uvicorn_proc.wait()
finally:
    tunnel_proc.terminate()
    uvicorn_proc.terminate()
'''


def build_unified_notebook(h3_root: str | Path, title: str = "bdub-h3-unified-colab") -> dict[str, Any]:
    """Build a single Colab nbformat-4 notebook serving H3 video + bdub TTS/ASR behind API_TOKEN."""
    root = Path(h3_root)
    setup_parts = [
        "from pathlib import Path\n",
        "dwb_dir = Path('/content/dwbkit')\n",
        "dwb_dir.mkdir(parents=True, exist_ok=True)\n",
    ]
    for name in ("live_recipe.py", "relay.py", "live_worker.py"):
        src = (root / name).read_text(encoding="utf-8-sig")
        setup_parts.append(f"(dwb_dir / {name!r}).write_text({src!r}, encoding='utf-8')\n")
    setup_parts.append(f"H3_ROUTES = r'''{H3_ROUTES_CODE}'''\n")
    setup_parts.append("Path('/content/h3_tunnel_routes.py').write_text(H3_ROUTES, encoding='utf-8')\n")
    setup_parts.append(f"SERVER_CODE = r'''{UNIFIED_SERVER_CODE}'''\n")
    setup_parts.append("Path('/content/bdub_colab_server.py').write_text(SERVER_CODE, encoding='utf-8')\n")
    setup_parts.append("print('Wrote Unified H3 + bdub worker files.')\n")

    def cell(code: str) -> dict[str, Any]:
        return {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [], "source": code.splitlines(True)}

    return {
        "nbformat": 4,
        "nbformat_minor": 4,
        "metadata": {
            "accelerator": "GPU",
            "colab": {"name": f"{title}.ipynb", "gpuType": "T4", "provenance": []},
            "kernelspec": {"display_name": "Python 3", "name": "python3"},
            "language_info": {"name": "python"},
        },
        "cells": [
            {
                "cell_type": "markdown",
                "metadata": {},
                "source": [
                    "# Unified Colab Worker: H3 Video + bdub Thai TTS/ASR (1 URL + 1 API_TOKEN)\n\n",
                    "รันเซสชันเดียวเชื่อมได้ทั้ง **bdub Studio (4198)** และ **H3 Video Board (4197)** ผ่าน Cloudflare Tunnel + `API_TOKEN`\n",
                    "- **T4 GPU:** รัน `F5-TTS-TH` + `faster-whisper` และ H3 พรีวิว 4–5 วินาที\n",
                    "- **L4 GPU:** รันครบทุกอย่างรวม H3 เต็มความละเอียด + RelayVSR 2×\n",
                    "- (ComfyUI + โมเดล H3 จะติดตั้งอัตโนมัติเฉพาะเมื่อมีการส่งเทควิดีโอ H3 ครั้งแรก)",
                ],
            },
            cell(
                '!nvidia-smi || echo "No GPU detected - running in CPU test mode (bdub only)"\n'
                "!apt-get -qq install -y sox libsox-fmt-all >/dev/null 2>&1 || true\n"
                "!pip install --no-deps f5-tts-th\n"
                '!pip install --prefer-binary cached_path jieba pydub pypinyin torchdiffeq vocos "x_transformers>=1.31.14" pythainlp python-crfsuite ssg faster-whisper soundfile fastapi uvicorn\n'
                "!pip install -q --prefer-binary qwen-tts\n"
                "!curl -fsSL -o /usr/local/bin/cloudflared https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64\n"
                "!chmod +x /usr/local/bin/cloudflared\n"
                "!ffmpeg -version | head -n 2\n"
            ),
            cell("".join(setup_parts)),
            cell(TUNNEL_LAUNCHER_CODE),
        ],
    }
