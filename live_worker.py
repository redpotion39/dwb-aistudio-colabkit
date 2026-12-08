"""Colab-side worker. Drive carries only addresses, shot data, pictures and receipts."""
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
from urllib.request import Request, urlopen
from uuid import uuid4

from live_recipe import RECIPE, T4_RECIPE, T4_WEIGHTS, WEIGHTS, checksum, gpu_profile, make_graph, media_paths
import relay

WORKER_ROOT = Path(os.environ.get("WORKER_ROOT") or ("/content" if Path("/content").is_dir() else "/workspace/vdolab_worker"))
COMFY = WORKER_ROOT / "dwbkit" / "ComfyUI"
API = "http://127.0.0.1:8188"
_MODEL_DOWNLOAD_LOCK = threading.Lock()


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name("." + uuid4().hex)
    try:
        temp.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def request(path, data=None):
    req = Request(API+path, data=json.dumps(data).encode() if data is not None else None,
                  headers={"Content-Type":"application/json"})
    with urlopen(req, timeout=45) as reply:
        return json.load(reply)


def checkout(path, url, commit):
    if not (path/".git").is_dir():
        subprocess.run(["git","clone","--filter=blob:none","--no-checkout",url,str(path)],check=True)
    subprocess.run(["git","-C",str(path),"checkout","--detach",commit],check=True)
    if (path/"requirements.txt").exists():
        subprocess.run([sys.executable,"-m","pip","install","-q","-r",str(path/"requirements.txt")],check=True)


def install_comfy(recipe):
    with _MODEL_DOWNLOAD_LOCK:
        # Keep the tested H3 runtime while Relay uses a revision with native VSR nodes.
        commit = ("b27006af3d753e4a94cd703d9a2432b68a7e6865" if recipe == relay.RECIPE
                  else "6b747c0428c343e1417219641db93a4fb7cb69ae")
        checkout(COMFY, "https://github.com/Comfy-Org/ComfyUI.git", commit)
        checkout(COMFY/"custom_nodes/ComfyUI-VideoHelperSuite",
                 "https://github.com/Kosinkadink/ComfyUI-VideoHelperSuite.git","4ee72c065db22c9d96c2427954dc69e7b908444b")
        if recipe == T4_RECIPE:
            checkout(COMFY/"custom_nodes/ComfyUI-KJNodes",
                     "https://github.com/kijai/ComfyUI-KJNodes.git", "60cd6bc1870db94c6eeb05fbe455147a8e91c4e9")
        if recipe != relay.RECIPE:
            checkout(COMFY/"custom_nodes/ComfyUI-MiniMaxH3-Loop",
                     "https://github.com/pxl-pshr/ComfyUI-MiniMaxH3-Loop.git", "e18b1de3d41f5dd8f4ad5fcdc50a72264d2746e6")
        if not shutil.which("ffprobe") or not shutil.which("ffmpeg"):
            raise RuntimeError("ต้องมี ffmpeg และ ffprobe ใน runtime")


def _hf_token():
    tok = (os.environ.get("HF_TOKEN") or "").strip()
    if tok:
        return tok
    tok_file = WORKER_ROOT / ".hf_token"
    if tok_file.is_file():
        return tok_file.read_text(encoding="utf-8").strip()
    return ""


def _download_with_resume(url, partial, expected_size, report, label):
    """Resumable HTTP downloader with HF_TOKEN auth header and progress reporting."""
    tok = _hf_token()
    existing = partial.stat().st_size if partial.is_file() else 0
    if existing == expected_size and expected_size > 0:
        return
    if existing > expected_size:
        partial.unlink(missing_ok=True)
        existing = 0

    headers = {"User-Agent": "vdolab-worker/2.5"}
    if tok and "huggingface.co" in url:
        headers["Authorization"] = f"Bearer {tok}"
    if existing > 0:
        headers["Range"] = f"bytes={existing}-"

    req = Request(url, headers=headers)
    try:
        resp_ctx = urlopen(req, timeout=180)
    except Exception as exc:
        if getattr(exc, "code", None) == 416:
            partial.unlink(missing_ok=True)
            headers.pop("Range", None)
            existing = 0
            resp_ctx = urlopen(Request(url, headers=headers), timeout=180)
        else:
            raise
    with resp_ctx as response:
        status = getattr(response, "status", 200)
        mode = "ab" if (existing > 0 and status == 206) else "wb"
        downloaded = existing if mode == "ab" else 0
        t0 = time.monotonic()
        last_rep = 0.0
        with partial.open(mode) as stream:
            for block in iter(lambda: response.read(4 * 1024 * 1024), b""):
                stream.write(block)
                downloaded += len(block)
                now = time.monotonic()
                if now - last_rep >= 2.0 or downloaded >= expected_size:
                    elapsed = max(0.1, now - t0)
                    mbps = (downloaded - (existing if mode == "ab" else 0)) / (1024 * 1024) / elapsed
                    pct = min(100.0, downloaded * 100.0 / max(1, expected_size))
                    report(f"ดาวน์โหลด {label}: {pct:.1f}% ({downloaded / (1024**3):.2f}/{expected_size / (1024**3):.2f} GB, {mbps:.1f} MB/s)")
                    last_rep = now


def setup(report, recipe):
    weights = {relay.RECIPE: relay.WEIGHTS, T4_RECIPE: T4_WEIGHTS, RECIPE: WEIGHTS}[recipe]
    with _MODEL_DOWNLOAD_LOCK:
        required = sum(size for name,_,_,size in weights if not (COMFY/"models"/name).is_file())
        if shutil.disk_usage(COMFY).free < required + 2*1024**3:
            raise RuntimeError("พื้นที่ runtime ไม่พอสำหรับโมเดลและไฟล์ผลลัพธ์")
        for name,url,digest,size in weights:
            dest = COMFY/"models"/name
            if dest.is_file() and dest.stat().st_size == size and checksum(dest) == digest:
                continue
            dest.parent.mkdir(parents=True,exist_ok=True)
            partial = dest.with_suffix(".part")
            existing = partial.stat().st_size if partial.is_file() else 0
            if shutil.disk_usage(dest.parent).free < max(0, size - existing) + 2*1024**3:
                raise RuntimeError("พื้นที่ runtime ไม่พอสำหรับ " + dest.name)
            report("ดาวน์โหลด " + dest.name)
            _download_with_resume(url, partial, size, report, dest.name)
            if partial.stat().st_size != size or checksum(partial) != digest:
                partial.unlink(missing_ok=True)
                raise RuntimeError("ดาวน์โหลดไม่ครบหรือ SHA-256 ไม่ตรง " + dest.name)
            partial.replace(dest)
    report("เปิด ComfyUI ใน runtime")
    log = COMFY.parent/"comfy.log"
    listen_host = os.environ.get("COMFY_HOST", os.environ.get("WORKER_HOST", "127.0.0.1"))
    command = [sys.executable, "main.py", "--listen", listen_host, "--port", "8188", "--disable-auto-launch"]
    if recipe == T4_RECIPE:
        command.extend(["--disable-pinned-memory", "--fp16-intermediates", "--disable-api-nodes",
                        "--reserve-vram", "0.9", "--fast-disk"])
    elif _detect_vram_mb() >= 68000:
        command.append("--highvram")
    with log.open("wb") as stream:
        proc = subprocess.Popen(command, cwd=COMFY,stdout=stream,stderr=subprocess.STDOUT)
    try:
        for _ in range(150):
            if proc.poll() is not None:
                raise RuntimeError(f"ComfyUI เปิดไม่ได้ ดู {log}")
            try:
                types = request("/object_info")
            except OSError:
                time.sleep(2)
                continue
            if recipe == relay.RECIPE:
                needed = {n["class_type"] for n in relay.workflow("test.mp4",0,31,30,24,"test").values()}
            else:
                example = {"references":[{"picture":1,"image":"assets/"+"1"*64+".png"}],
                           "first_frame":"assets/"+"0"*64+".png","seconds":5,"aspect_ratio":"16:9","prompt":"test"}
                needed = {v["class_type"] for v in make_graph(example,1,"f"*32,recipe).values()} | {"MiniMaxH3ImageToVideo"}
            if needed.difference(types):
                raise RuntimeError("ขาด Comfy node " + ", ".join(sorted(needed.difference(types))))
            if recipe == RECIPE:
                spec = types["ModelAttentionBackend"]["input"]["required"]["attention"]
                options = spec[0] if isinstance(spec[0], list) else spec[1].get("options", [])
                if "comfy kitchen attention" not in options:
                    raise RuntimeError("runtime นี้ยังเปิด attention backend ตาม RedCraft preset ไม่ได้")
            return proc
        raise RuntimeError("ComfyUI ไม่พร้อมภายในห้านาที")
    except BaseException:
        proc.terminate()
        raise


def render(job, box):
    workflow = make_graph(job["raw"],job["seed"],job["id"],job["recipe"])
    for name in media_paths(job["raw"]):
        shutil.copyfile(box/name, COMFY/"input"/Path(name).name)
    return run_graph(workflow,"kit_"+job["id"])


def run_graph(workflow, prefix):
    prompt_id = request("/prompt",{"prompt":workflow})["prompt_id"]
    while True:
        record = request("/history/"+prompt_id).get(prompt_id)
        if not record:
            time.sleep(3)
            continue
        if record.get("status",{}).get("status_str") == "error":
            raise RuntimeError(f"ComfyUI render failed · ดูรายละเอียดใน {COMFY.parent / 'comfy.log'}")
        clips = record.get("outputs",{}).get("movie",{}).get("gifs",[])
        for clip in reversed(clips):
            dest = (COMFY/"output"/clip["subfolder"]/clip["filename"]).resolve()
            if (dest.is_relative_to((COMFY/"output").resolve()) and clip["type"] == "output"
                    and dest.name.startswith(prefix) and dest.suffix == ".mp4"):
                return dest
        raise RuntimeError("ComfyUI ไม่ส่ง MP4 กลับ")


def consume(box, session, worker, render_fn=render, *, gpu='l4'):
    if (box/"claim.json").exists() or (box/"result.json").exists():
        return False
    job = json.loads((box/"request.json").read_text(encoding="utf-8"))
    if (not re.fullmatch(r"[a-f0-9]{32}",box.name) or job["recipe"] not in (RECIPE, T4_RECIPE, relay.RECIPE)
            or (job["id"],job["session"],job["worker"]) != (box.name,session,worker)):
        raise ValueError("คำขอไม่ตรงกับเซสชัน")
    supported = (T4_RECIPE,) if gpu == "t4" else (RECIPE, relay.RECIPE)
    if job["recipe"] not in supported:
        write_json(box/"result.json", dict(status="failed", id=box.name, error="เทคนี้ใช้ workflow คนละ GPU กับ Notebook"))
        return True
    if job["recipe"] == relay.RECIPE:
        inputs = [("source.mp4",job["source_sha256"])]
    else:
        inputs = [(name,Path(name).stem) for name in media_paths(job["raw"])]
    for name,digest in inputs:
        path = box/name
        if not path.is_file() or checksum(path) != digest:
            return False  # Drive may sync the marker before the PNG.
    started_at = time.time()
    write_json(box/"claim.json", {"id":box.name,"started_at":started_at})
    clock_start = time.monotonic()
    timing = {"started_at":started_at}
    job["_timing"] = timing
    try:
        movie = render_fn(job, box)
        timing.update(render_finished_at=time.time(),render_seconds=round(time.monotonic()-clock_start,2))
        probe = subprocess.check_output(["ffprobe","-v","error","-show_entries","stream=codec_type",
                                         "-of","json",str(movie)])
        streams = [s["codec_type"] for s in json.loads(probe)["streams"]]
        if not {"audio","video"}.issubset(streams):
            raise ValueError("MP4 ขาดภาพหรือเสียงจาก H3")
        temp = box/"movie.part"
        shutil.copyfile(movie,temp)
        temp.replace(box/"movie.mp4")
        write_json(box/"result.json",dict(status="done",id=box.name,bytes=movie.stat().st_size,
                                         sha256=checksum(movie),streams=streams,**timing))
    except Exception as exc:
        write_json(box/"result.json",dict(status="failed",id=box.name,error=str(exc)[:300],**timing))
        raise  # Retire this worker if the GPU outcome is uncertain.
    return True


def session_folder(mount, session, relative, check_session):
    base = mount / relative / "live" / session
    if not base.resolve().is_relative_to(mount.resolve()):
        raise ValueError("ปลายทางอยู่นอก My Drive")
    if check_session:
        print("กำลังตรวจโฟลเดอร์เซสชัน",base,flush=True)
        for _ in range(30):
            try:
                if json.loads((base/"session.json").read_text(encoding="utf-8")).get("session")==session:
                    return base
            except (OSError, ValueError):
                pass
            time.sleep(3)
        raise RuntimeError("ไม่พบเซสชันบน My Drive ตรวจว่าทั้งสองฝั่งใช้บัญชีเดียวกันและ Drive ซิงก์เสร็จแล้ว")
    base.mkdir(parents=True,exist_ok=True)
    return base


def _detect_vram_mb():
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        return int(float(out.splitlines()[0].strip())) if out else 0
    except Exception:
        return 0


def detect_gpu():
    try:
        name = subprocess.check_output(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], text=True)
    except (OSError, subprocess.CalledProcessError) as exc:
        raise ValueError("ไม่พบ GPU ใน Colab เลือก NVIDIA A100, H100, L4 หรือ T4 แล้วกด Run all") from exc
    return gpu_profile(name)


def run_colab(session, relative="DWBKit", check_session=False):
    from google.colab import runtime
    gpu = detect_gpu()
    worker = uuid4().hex
    base = session_folder(Path("/content/drive/MyDrive"),session,relative,check_session)
    pulse = base/"workers"/(worker+".json")
    status = dict(worker=worker, session=session, phase="setup", detail="เชื่อม Drive", gpu=gpu, upscale=gpu != "t4")
    stopped = threading.Event()

    def heartbeat():
        while not stopped.is_set():
            try:
                write_json(pulse, dict(status,time=time.time()))
            except OSError:
                pass
            stopped.wait(15)

    def report(detail):
        status.update(detail=detail)
        try:
            write_json(pulse,dict(status,time=time.time()))
        except OSError:
            pass  # The heartbeat retries a transient Drive write.
        print(detail,flush=True)

    proc = None
    loaded = None

    def process(job, box):
        nonlocal loaded, proc
        recipe = job["recipe"]
        label = {relay.RECIPE: "RelayVSR 2×", T4_RECIPE: "RedCraft H3 · พรีวิว T4", RECIPE: "RedCraft H3"}[recipe]
        status.update(job=job["id"],phase="rendering")
        before = time.monotonic()
        if loaded != recipe:
            report("เตรียม " + label + " · " + job["shot"])
            if proc is not None:
                proc.terminate()
                proc.wait(timeout=60)
                proc = None
            install_comfy(recipe)
            proc = setup(lambda detail: report(label+" · "+job["shot"]+" · "+detail), recipe)
            loaded = recipe
        start = time.monotonic()
        metrics = job["_timing"]
        metrics["prepare_seconds"] = round(start-before,2)
        try:
            if recipe == relay.RECIPE:
                return relay.upscale(job, box, COMFY, run_graph, report)
            report("กำลังสร้างวิดีโอ H3 · "+job["shot"])
            return render(job, box)
        finally:
            metrics["process_seconds"] = round(time.monotonic()-start,2)
    thread = threading.Thread(target=heartbeat,daemon=True)
    thread.start()
    try:
        status.update(phase="ready")
        report("พร้อมรับเทค · " + gpu.upper() + " · กลับไปกดรันบนกระดาน")
        idle = time.monotonic()
        while time.monotonic()-idle < 1200:
            if proc is not None and proc.poll() is not None:
                raise RuntimeError("ComfyUI หยุดทำงาน")
            for marker in sorted((base/"to"/worker).glob("*/request.json")):
                box = marker.parent
                if (box/"result.json").exists() or (box/"claim.json").exists():
                    continue
                status.update(phase="rendering",detail="กำลังรับหรือเรนเดอร์เทค")
                if consume(box,session,worker,process,gpu=gpu):
                    idle = time.monotonic()
                    print("ส่งเทคกลับกระดานแล้ว",flush=True)
                    status.update(phase="ready",job=None)
                    report("พร้อมรับเทค")
                else:
                    status.update(phase="ready",detail="กำลังซิงก์อินพุต",job=None)
            time.sleep(3)
        status.update(phase="stopped",detail="คืน GPU หลังว่าง 20 นาที")
    except BaseException as exc:
        status.update(phase="stopped",detail=str(exc)[:300] or "Notebook หยุดแล้ว")
        raise
    finally:
        stopped.set()
        thread.join(18)
        if proc is not None:
            proc.terminate()
        try:
            write_json(pulse,dict(status,time=time.time()))
        finally:
            from google.colab import drive
            try:
                drive.flush_and_unmount()
            finally:
                runtime.unassign()

