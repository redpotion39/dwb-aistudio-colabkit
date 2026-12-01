"""Durable manual take queue. Call these functions under the project's edit lock."""
import os
import hashlib
import re
import secrets
import shutil
import string
import tempfile
import time
from pathlib import Path
from uuid import uuid4

import dwb
import graph
import history
import live_tunnel
import relay
from live_recipe import RECIPE, T4_RECIPE, checksum, make_graph, media_paths

TOKEN = re.compile("[a-f0-9]{32}")
IN_FLIGHT = {"sending", "running"}
HERE = Path(__file__).resolve().parent


def drive_root(config):
    if config:
        return Path(config) if Path(config).is_dir() else None
    if os.name == "nt":
        for letter in string.ascii_uppercase:
            candidate = Path(f"{letter}:/My Drive")
            if candidate.is_dir():
                return candidate
    return None


def relative_folder(value):
    if not isinstance(value,str):
        raise ValueError("ระบุโฟลเดอร์งานภายใน My Drive")
    parts = value.strip().replace("\\","/").split("/")
    for part in parts:
        if (not part or part in (".","..") or part.endswith((" ","."))
                or re.search(r'[<>:"|?*\x00-\x1f]',part)
                or re.fullmatch(r"(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(\..*)?",part,re.I)):
            raise ValueError("ระบุชื่อโฟลเดอร์ภายใน My Drive เช่น DWBKit/Teaser")
    return "/".join(parts)


class ProjectDrive:
    """Machine-local preferences and session routes, keyed by the project directory."""
    def __init__(self, root, default_root):
        home = Path(os.environ.get("DWBKIT_SETTINGS_DIR") or
                    Path(os.environ.get("LOCALAPPDATA") or Path.home()/".config")/"DWBColabKit")
        key = hashlib.sha256(os.fsencode(os.path.normcase(str(root.resolve())))).hexdigest()
        self.path = home/"drives"/(key+".json")
        self.data = dwb.read_json(self.path) if self.path.exists() else {"sessions":{}}
        self.default = default_root
        self.suggested = f"DWBKit/{root.parent.name}/{root.name}"

    def write(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        dwb.save(self.path,dwb.encoded(self.data))

    def settings(self):
        if "project" in self.data:
            return self.data["project"]
        return {"local":str(self.default or ""), "relative":self.suggested}

    def save_settings(self, body):
        local = Path(body["local"].strip())
        relative = relative_folder(body["relative"])
        if not local.is_absolute() or not local.is_dir():
            raise ValueError("ไม่พบ My Drive ที่ระบุบนเครื่องนี้ กรุณาตรวจพาธและเปิด Drive for desktop")
        dest = local/relative
        if not dest.resolve().is_relative_to(local.resolve()) or (dest.exists() and not dest.is_dir()):
            raise ValueError("ปลายทางต้องเป็นโฟลเดอร์ภายใน My Drive")
        self.data["project"] = {"local":str(local.resolve()),"relative":relative}
        self.write()

    def route(self, session, relative=None):
        if session in self.data["sessions"]:
            return self.data["sessions"][session]
        if relative is not None:
            return {"local":self.data.get("project",{}).get("local",""),"relative":relative_folder(relative)}
        # Sessions created by earlier releases used the global My Drive setting.
        return {"local":str(drive_root(self.default) or ""), "relative":"DWBKit"}

    def folder(self, session, relative=None):
        if not TOKEN.fullmatch(session):
            raise ValueError("รหัส Live ไม่ถูกต้อง")
        route = self.route(session,relative)
        local = Path(route["local"])
        if not local.is_absolute() or not local.is_dir():
            raise FileNotFoundError("ยังเชื่อมต่อ My Drive ของเซสชันนี้ไม่ได้")
        target = local/relative_folder(route["relative"])/"live"/session
        if not target.resolve().is_relative_to(local.resolve()):
            raise ValueError("ปลายทางอยู่นอก My Drive")
        return target

    def create(self, session):
        if "project" not in self.data:
            raise ValueError("บันทึกการตั้งค่า Drive ของโปรเจกต์ก่อนเตรียม Notebook")
        self.data["sessions"][session] = self.data["project"].copy()
        base = self.folder(session)
        base.mkdir(parents=True)
        dwb.save(base/"session.json",dwb.encoded({"session":session}))
        self.write()


def load(root):
    path = root / "renders/live.json"
    return dwb.read_json(path) if path.exists() else dict(session=None, jobs=[], selected={})


def save(root, state):
    folder = root / "renders"
    folder.mkdir(exist_ok=True)
    dwb.save(folder / "live.json", dwb.encoded(state))


def worker_status(drive, session):
    if not session:
        return None
    try:
        workers = drive.folder(session["id"],session.get("relative")) / "workers"
    except OSError:
        return None
    names = ([workers / (session["worker"] + ".json")] if session.get("worker")
             else sorted(workers.glob("*.json")))
    for name in names:
        if not TOKEN.fullmatch(name.stem) or not name.is_file():
            continue
        try:
            pulse = dwb.read_json(name)
            if pulse["worker"] != name.stem or pulse["session"] != session["id"]:
                continue
            if abs(time.time() - pulse["time"]) <= 180:
                return pulse
        except (OSError, KeyError, ValueError, TypeError):
            continue
    return None


def public(state, drive):
    session = state["session"]
    cfg = live_tunnel.load_tunnel_config()
    if cfg["mode"] == "tunnel":
        tpulse, terr = live_tunnel.tunnel_pulse(cfg, session["id"] if session else "")
        pulse = tpulse
    else:
        tpulse, terr = None, ""
        pulse = worker_status(drive, session)
    settings = drive.settings()
    configured = "project" in drive.data
    tunnel_info = {
        "mode": cfg["mode"], "server_url": cfg["server_url"], "api_token": cfg["api_token"],
        "connected": bool(tpulse and tpulse.get("phase") in ("ready", "rendering")), "error": terr,
    }
    return dict(session=session, drive=configured and Path(settings["local"]).is_dir(), pulse=pulse,
                settings=settings, configured=configured, sessionRoute=drive.route(session["id"],session.get("relative")) if session else None,
                jobs=[{k:v for k,v in j.items() if k not in ("raw","seed")} for j in state["jobs"]],
                selected=state["selected"], mode=cfg["mode"], tunnel=tunnel_info)


def binary_copy(source, target, digest):
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as temp:
        partial = Path(temp.name)
    try:
        shutil.copyfile(source, partial)
        if checksum(partial) != digest:
            raise ValueError("ไฟล์กำลังซิงก์หรือแฮชไม่ตรง")
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)


def upscale_job(source, key, session, worker):
    return dict(id=key,session=session["id"],relative=session.get("relative"),worker=worker,
                shot=source["shot"],take=source["take"],version=source["version"],source=source["id"],
                source_sha256=source["sha256"],recipe=relay.RECIPE,status="queued",created=time.time())


def action(root, drive, body):
    state = load(root)
    op, session = body["op"], state["session"]
    if op == "configure":
        drive.save_settings(body)
        return public(state,drive)
    if op == "configure_tunnel":
        cfg = live_tunnel.save_tunnel_config(body)
        if cfg["mode"] == "tunnel" and not session:
            state["session"] = {"id": uuid4().hex, "worker": "tunnel"}
            save(root, state)
        return public(state, drive)
    if op == "connect":
        if session and body.get("replace"):
            if body.get("session") != session["id"]:
                raise FileExistsError("เซสชันเปลี่ยนแล้ว")
            for job in state["jobs"]:
                if job["status"] == "queued":
                    job.update(status="cancelled",ended_at=time.time())
            session = None
        if not session:
            cfg = live_tunnel.load_tunnel_config()
            if cfg["mode"] == "tunnel":
                session = state["session"] = {"id": uuid4().hex, "worker": "tunnel"}
            else:
                session = state["session"] = {"id":uuid4().hex, "worker":None}
                drive.create(session["id"])
                session["relative"] = drive.settings()["relative"]
    elif op in ("enqueue","upscale"):
        key = body["request"]
        if not TOKEN.fullmatch(key):
            raise ValueError("รหัสคำขอไม่ถูกต้อง")
        if any(j["id"] == key for j in state["jobs"]):
            return public(state, drive)
        if not session or body.get("session") != session["id"]:
            raise FileExistsError("เปิด Live session ปัจจุบันก่อน")
        cfg = live_tunnel.load_tunnel_config()
        if cfg["mode"] == "tunnel":
            pulse, terr = live_tunnel.tunnel_pulse(cfg, session["id"], fresh=True)
            if not pulse or pulse.get("phase") not in ("ready", "rendering"):
                raise ValueError(terr or "รอให้ Notebook Tunnel พร้อมรับเทค")
        else:
            pulse = worker_status(drive, session)
            if not pulse or pulse.get("phase") not in ("ready", "rendering"):
                raise ValueError("รอให้ Notebook พร้อมรับเทค")
        gpu = pulse.get("gpu", "l4")
        if (op == "upscale" or body.get("then_upscale")) and (gpu == "t4" or not pulse.get("upscale")):
            if gpu == "t4":
                raise ValueError("RelayVSR 2× ใช้เซสชัน Colab L4")
            raise ValueError("เริ่มเซสชันใหม่และดาวน์โหลด Notebook รุ่นที่รองรับ 2×")
        session["worker"] = pulse["worker"]
        if op == "upscale":
            source = next((j for j in state["jobs"] if j["id"] == body.get("id") and
                           not j.get("source") and j["status"] == "done"), None)
            if not source or not (root/"renders"/(source["id"]+".mp4")).is_file():
                raise ValueError("ต้องมี MP4 ของเทคต้นฉบับบนเครื่องก่อนอัปสเกล")
            existing = [j for j in state["jobs"] if j.get("source")==source["id"]]
            if any((j["status"]=="done" and (root/"renders"/(j["id"]+".mp4")).is_file()) or
                   (j["session"]==session["id"] and j["status"] in IN_FLIGHT|{"queued"}) for j in existing):
                return public(state,drive)
            if not source.get("sha256"):
                source["sha256"] = checksum(root/"renders"/(source["id"]+".mp4"))
            state["jobs"].append(upscale_job(source,key,session,pulse["worker"]))
            save(root,state)
            return public(state,drive)
        current = history.current(root)
        if current["number"] != body["version"] or current["review"]["status"] != "approved":
            raise FileExistsError("ตรวจและรับกระดานฉบับปัจจุบันก่อนรัน")
        shot = next((s for s in current["plan"]["shots"] if s["id"] == body["shot"]), None)
        if not shot:
            raise ValueError("ไม่พบช็อต")
        takes = [j for j in state["jobs"] if j["shot"] == shot["id"] and not j.get("source")]
        if any(j["session"] == session["id"] and j["version"] == current["number"] and
               j["status"] in IN_FLIGHT | {"queued"} for j in takes):
            return public(state, drive)
        raw = graph.compile_shot(shot)
        seed = secrets.randbits(63)
        recipe = T4_RECIPE if gpu == "t4" else RECIPE
        make_graph(raw, seed, key, recipe)
        state["jobs"].append(dict(id=key, session=session["id"], relative=session.get("relative"), worker=session["worker"],
            shot=shot["id"], take=len(takes)+1, version=current["number"], seed=seed,
            recipe=recipe, gpu=gpu, raw=raw, status="queued", created=int(time.time()),
            then_upscale=body.get("then_upscale") is True))
    elif op in ("cancel", "select"):
        job = next((j for j in state["jobs"] if j["id"] == body["id"]), None)
        if not job:
            raise ValueError("ไม่พบเทค")
        if op == "cancel" and job["status"] == "queued":
            job.update(status="cancelled",ended_at=time.time())
        elif op == "select" and job["status"] == "done" and not job.get("source"):
            state["selected"][job["shot"]] = job["id"]
        else:
            raise FileExistsError("สถานะเทคเปลี่ยนแล้ว")
    else:
        raise ValueError("คำสั่ง Live ไม่ถูกต้อง")
    save(root, state)
    return public(state, drive)


def reconcile(root, drive):
    state = load(root)
    restored = False
    for job in state["jobs"]:
        if job["status"]=="done" and "ended_at" not in job:
            movie = root/"renders"/(job["id"]+".mp4")
            if movie.is_file():
                job.update(ended_at=movie.stat().st_mtime,time_source="file")
                restored = True
    if restored:
        save(root,state)
    session = state["session"]
    if not session:
        return
    pulse = worker_status(drive, session)
    current = session["id"]
    available = pulse and pulse.get("phase") == "ready"
    if available and not session.get("worker"):
        session["worker"] = pulse["worker"]
        save(root, state)
    active = [j for j in state["jobs"] if j["status"] in IN_FLIGHT and j.get("worker") != "tunnel"]
    if available and not any(j["session"] == current for j in active):
        waiting = next((j for j in state["jobs"] if j["session"] == current and j["status"] == "queued" and j.get("worker") != "tunnel"), None)
        if waiting:
            waiting.update(status="sending",dispatch_at=time.time())
            save(root, state)  # Pin destination before publishing the request.
            active.append(waiting)
    for j in active:
        try:
            sync_job(root, drive, state, j, current, available)
        except (OSError, KeyError, ValueError, TypeError):
            warning = "กำลังรอไฟล์บน Drive ให้ครบและแฮชตรงกัน"
            if j.get("error") != warning:
                j["error"] = warning
                save(root, state)


def sync_job(root, drive, state, j, current, available):
    box = drive.folder(j["session"],j.get("relative")) / "to" / j["worker"] / j["id"]
    claim = box/"claim.json"
    receipt = box / "result.json"
    if receipt.is_file():
        result = dwb.read_json(receipt)
        if result.get("id") != j["id"]:
            return
        if result.get("status") == "failed":
            j.update(status="failed", error=str(result.get("error", "Render failed"))[:300])
        elif result.get("status") == "done":
            video = box / "movie.mp4"
            if not video.exists() or video.stat().st_size != result["bytes"]:
                return
            if not {"audio","video"}.issubset(result["streams"]):
                j.update(status="failed", error="ผลลัพธ์ไม่มีทั้งภาพและเสียง")
            else:
                binary_copy(video, root / "renders" / (j["id"]+".mp4"), result["sha256"])
                j.pop("error", None)
                j.update(status="done", sha256=result["sha256"])
                if j.get("then_upscale") and j["session"] == current:
                    child = upscale_job(j,uuid4().hex,state["session"],j["worker"])
                    state["jobs"].insert(state["jobs"].index(j)+1,child)
        else:
            return
        for key in ("started_at","render_finished_at","render_seconds","prepare_seconds","process_seconds"):
            value = result.get(key)
            if type(value) in (int,float) and 0 <= value < 1.e11:
                j[key] = value
        j["ended_at"] = time.time()
        save(root,state)
    elif claim.exists():
        if j["status"] != "running" or not ("started_at" in j or "claim_file_at" in j):
            marker = dwb.read_json(claim)
            if marker.get("id")!=j["id"]:
                return
            value = marker.get("started_at")
            if type(value) in (int,float) and 0 < value < 1.e11:
                j["started_at"] = value
            else:
                j["claim_file_at"] = claim.stat().st_mtime
            j["status"] = "running"
            save(root,state)
    elif (box/"request.json").is_file() and "published_at" not in j:
        j["published_at"] = (box/"request.json").stat().st_mtime
        save(root,state)
    elif j["session"] == current and available and not (box / "request.json").exists():
        payload = {k:j[k] for k in ("id","session","worker","shot","take","recipe","version")}
        if j.get("source"):
            target = box/"source.mp4"
            if not target.exists() or checksum(target) != j["source_sha256"]:
                binary_copy(root/"renders"/(j["source"]+".mp4"),target,j["source_sha256"])
            payload.update(source=j["source"],source_sha256=j["source_sha256"])
        else:
            for path in media_paths(j["raw"]):
                target = box / path
                if not target.exists() or checksum(target) != target.stem:
                    binary_copy(root/path, target, target.stem)
            payload.update(raw=j["raw"],seed=j["seed"])
        dwb.save(box/"request.json", dwb.encoded(payload))
        j["published_at"] = time.time()
        save(root,state)


def notebook(project, session_id, relative="DWBKit", check_session=False):
    if not TOKEN.fullmatch(session_id):
        raise ValueError("Invalid session")
    def cell(code):
        return dict(cell_type="code", execution_count=None, metadata={}, outputs=[], source=code.splitlines(True))
    install = "from pathlib import Path\nimport sys\nbase = Path('/content/dwbkit')\nbase.mkdir(exist_ok=True)\n"
    for name in ("live_recipe.py", "relay.py", "live_worker.py"):
        install += f"(base / {name!r}).write_text({(HERE/name).read_text(encoding='utf-8-sig')!r}, encoding='utf-8')\n"
    install += "sys.path.insert(0, str(base))\nfrom live_worker import detect_gpu, run_colab"
    slug = re.sub(r"[^a-z0-9-]+","-",project.lower()).strip("-") or "project"
    title = f"dwb-colabkit-{slug}-h3-{session_id[:8]}"
    cells = [dict(cell_type="markdown",metadata={},source=[f"# {title}\n",
        "เลือก L4 หรือ T4 แล้วกด Run all และอนุญาต Google Drive Notebook จะตรวจ GPU ที่ Colab ให้จริง L4 ใช้ RedCraft และ RelayVSR 2× ส่วน T4 ใช้โหมดพรีวิวทดลอง เมื่อขึ้น พร้อมรับเทค ให้กลับไปกดรันบนกระดาน เปิดเซลล์สุดท้ายค้างไว้ ระบบคืน runtime เมื่อว่าง 20 นาที"]),
        cell(install),
        cell("detect_gpu()\nfrom google.colab import drive\ndrive.mount('/content/drive')"),
        cell(f"run_colab({session_id!r}, {relative_folder(relative)!r}, check_session={check_session!r})")]
    return dict(nbformat=4,nbformat_minor=4,metadata={"colab":{"name":title+".ipynb"},
                "kernelspec":{"display_name":"Python 3","name":"python3"}}, cells=cells)

