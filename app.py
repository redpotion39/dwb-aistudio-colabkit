"""Standalone, loopback-only collaborative board."""
import argparse
import base64
import binascii
from copy import deepcopy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
from functools import lru_cache
import json
import math
from pathlib import Path
import re
import threading
import os
import time
from urllib.parse import urlsplit, unquote
from uuid import uuid4

import dwb
import history
import graph
import live_queue
import live_tunnel
import drive_picker
import review_cut
import ffmpeg_setup
import unified_notebook

HERE = Path(__file__).resolve().parent
SLUG = re.compile(r"[\w][\w. -]{0,99}")
MUTATIONS = threading.RLock()


def safe_project(workspace, group, slug):
    if group not in {"examples", "projects"} or not SLUG.fullmatch(slug):
        raise ValueError("รหัสโปรเจกต์ไม่ถูกต้อง")
    path = workspace / group / slug
    if not path.resolve().is_relative_to(workspace) or path.is_symlink():
        raise ValueError("โฟลเดอร์ไม่ถูกต้อง")
    return path


def summary(event):
    return {key: event[key] for key in ("number", "time", "author", "action")}


def catalog_entry(root, key):
    plan = history.read(root / "shots.json")
    shots = plan["shots"]
    covers = []
    for shot in shots:
        refs = graph.inputs(shot)
        cover = next((r for r in refs if r["role"] == "first_frame"), refs[0] if refs else None)
        if cover and cover["image"] not in covers:
            covers.append(cover["image"])
        if len(covers) == 3:
            break
    state = root / "project.json"
    review = root / "review.json"
    return dict(id=key, title=plan["title"], shots=len(shots), seconds=sum(s["seconds"] for s in shots),
                covers=covers, status=history.read(review)["status"] if review.exists() else "pending",
                archived=state.exists() and history.read(state).get("archived") is True,
                updated=int((root / "shots.json").stat().st_mtime))


@lru_cache(maxsize=64)
def cover_jpeg(path):
    from PIL import Image
    with Image.open(path) as im, io.BytesIO() as buf:
        im.thumbnail((850, 480))
        im.convert("RGB").save(buf, "JPEG", quality=84)
        return buf.getvalue()


def change(root, old, body):
    if old["number"] != body.get("version"):
        raise FileExistsError("กระดานมีฉบับใหม่ โหลดฉบับล่าสุดก่อนบันทึก")
    op = body.get("op")
    plan, script, review = deepcopy(old["plan"]), old["script"], dict(old["review"])
    shots = plan["shots"]
    if op == "script":
        plan["title"], script = body["title"], body["script"]
        action = "แก้ไขบท"
    elif op == "add_asset":
        dwb.required_text(body["label"], "ชื่อการ์ด")
        image = dwb.import_image(root, io.BytesIO(base64.b64decode(body["upload"], validate=True)))
        ref = dict(image=image, label=body["label"], role=body["role"])
        nodes = graph.library(plan)
        nodes[graph.node_id(ref)] = ref
        plan["library"] = nodes
        action = "เพิ่มการ์ดภาพ " + ref["label"]
    elif op in ("connect", "disconnect"):
        shot = next((s for s in shots if s["id"] == body["target"]), None)
        if shot is None:
            raise ValueError("ไม่พบช็อตปลายทาง")
        graph.wire(plan, shot, body["source"], body["kind"], remove=op=="disconnect")
        action = ("ผูกภาพ " if op=="connect" else "ถอดภาพ ") + shot["id"]
    elif op == "shot":
        shot = {k: body["shot"][k] for k in ("id","title","action","camera","sound","aspect","role","seconds","image")}
        if body.get("upload"):
            raw = base64.b64decode(body["upload"], validate=True)
            shot["image"] = dwb.import_image(root, io.BytesIO(raw))
        idx = next((i for i, row in enumerate(shots) if row["id"] == shot["id"]), len(shots))
        if bool(body["new"]) != (idx == len(shots)):
            raise ValueError("รหัสช็อตซ้ำหรือไม่พบช็อตเดิม")
        if "references" in body["shot"]:
            refs = body["shot"]["references"]
            if not isinstance(refs, list):
                raise ValueError("รายการภาพแนบไม่ถูกต้อง")
            shot["references"] = []
            for ref in refs:
                image = ref.get("image", "")
                if ref.get("upload"):
                    raw = base64.b64decode(ref["upload"], validate=True)
                    image = dwb.import_image(root, io.BytesIO(raw))
                shot["references"].append({"role": ref["role"], "label": ref["label"], "image": image})
        elif idx < len(shots) and "references" in shots[idx]:
            shot["references"] = shots[idx]["references"]
        plan["library"] = graph.library(plan)
        if idx == len(shots) or any(shot[k] != shots[idx][k] for k in ("camera","action","sound")):
            shot["caption_format"] = "native_v1"
        elif "caption_format" in shots[idx]:
            shot["caption_format"] = shots[idx]["caption_format"]
        if idx < len(shots):
            shot["context"] = shots[idx].get("context", [])
            if shot["image"] == shots[idx]["image"] and "image_label" in shots[idx]:
                shot["image_label"] = shots[idx]["image_label"]
        sent = {graph.node_id(ref) for ref in graph.inputs(shot)}
        shot["context"] = [ref for ref in shot.get("context", []) if graph.node_id(ref) not in sent]
        shots[idx:idx+1] = [shot]
        action = "แก้ไข " + shot["id"] if not body["new"] else "เพิ่ม " + shot["id"]
    elif op == "move":
        key = body["key"]
        if key not in ["@script", *graph.library(plan), *(s["id"] for s in shots)]:
            raise ValueError("ไม่พบการ์ด")
        x, y = body["xy"]
        if not all(type(n) in (float,int) and math.isfinite(n) for n in (x,y)):
            raise ValueError("ตำแหน่งการ์ดไม่ถูกต้อง")
        plan.setdefault("layout", {})[key] = [round(x),round(y)]
        action = "ย้ายการ์ด " + key
    elif op == "restore":
        number = int(body["number"])
        event = history.read(root / "history" / f"{number:08d}.json")
        plan, script = event["plan"], event["script"]
        action = "นำฉบับ " + str(number) + " กลับมา"
    elif op in ("approve","changes"):
        if op == "approve":
            dwb.required_text(script, "บท")
        if op == "approve" and any(not graph.inputs(s) for s in shots):
            raise ValueError("ผูกภาพกับช่อง H3 ของทุกช็อตก่อนรับแผน")
        if not shots:
            raise ValueError("เพิ่มช็อตก่อนตรวจรับ")
        note = body.get("note","") if op=="changes" else ""
        if op=="changes":
            dwb.required_text(note, "ข้อแก้ไข")
        review.update(status="approved" if op=="approve" else "changes", note=note)
        action = "รับแผน" if op=="approve" else "ขอแก้ไข"
    else:
        raise ValueError("คำสั่งไม่ถูกต้อง")
    rev = dwb.revision_of(plan, script)
    if rev != review["revision"] or op == "restore":
        review = dict(revision=rev, status="pending", note="")
    return history.commit(root, plan, script, review, "user", action)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def send_data(self, code, data, mime, download_name=None):
        self.send_response(code)
        self.send_header("Content-Type", mime)
        if download_name:
            self.send_header("Content-Disposition", f'attachment; filename="{download_name}"')
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Security-Policy","default-src 'self'; img-src 'self' blob:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; object-src 'none'")
        self.end_headers()
        self.wfile.write(data)

    def dispatch(self, post):
        host = self.headers.get("Host","")
        port = self.server.server_port
        if host not in (f"localhost:{port}", f"127.0.0.1:{port}"):
            raise PermissionError("Localhost required")
        if post and (self.headers.get("Origin") not in (None, "http://"+host) or
                     self.headers.get_content_type() != "application/json"):
            raise PermissionError("Local JSON request required")
        path = unquote(urlsplit(self.path).path)
        parts = path.strip("/").split("/")
        workspace = self.server.workspace
        body = {}
        if post:
            size = int(self.headers.get("Content-Length",0))
            if not 0 < size <= 32*1024*1024:
                raise ValueError("ขนาดคำขอเกินกำหนด")
            body = json.loads(self.rfile.read(size))
        if path == "/fonts/Anuphan.ttf" and not post:
            self.send_data(200, (HERE / "web/fonts/Anuphan.ttf").read_bytes(), "font/ttf")
            return
        if path in ("/","/app.js","/graph.js","/live.js","/review-cut.js","/live.css","/style.css","/dashboard.js","/dashboard.css","/dwb-ai-studio.svg","/dwb-icon.svg") and not post:
            f = HERE / "web" / ("index.html" if path == "/" else path[1:])
            self.send_data(200, f.read_bytes(), {".html":"text/html",".js":"text/javascript",".css":"text/css",".svg":"image/svg+xml"}[f.suffix]+"; charset=utf-8")
            return
        if path == "/api/tools/ffmpeg":
            result = ffmpeg_setup.status(start=post)
        elif path == "/api/system-health" and not post:
            result = live_tunnel.get_system_health_matrix()
        elif path == "/live/unified-notebook.ipynb" and not post:
            nb = unified_notebook.build_unified_notebook(HERE)
            self.send_data(200, dwb.encoded(nb), "application/x-ipynb+json",
                           download_name="bdub_h3_unified_colab.ipynb")
            return
        elif path == "/api/boards":
            if post:
                dwb.required_text(body["title"],"ชื่อโปรเจกต์")
                if not isinstance(body.get("script"), str):
                    raise ValueError("บทต้องเป็นข้อความ")
                slug = "board-" + uuid4().hex[:12]
                root = safe_project(workspace,"projects",slug)
                root.mkdir(parents=True)
                with dwb.locked(root):
                    (root/"assets").mkdir()
                    plan = dict(version=1,title=body["title"],target=dwb.DEFAULT_TARGET,shots=[])
                    revision = dwb.revision_of(plan,body["script"])
                    history.commit(root,plan,body["script"],dict(revision=revision,status="pending",note=""),"user","สร้างกระดาน")
                result = {"id":"projects/"+slug}
            else:
                result = []
                for group in ("projects","examples"):
                    for f in sorted((workspace/group).glob("*/shots.json")):
                        root = safe_project(workspace,group,f.parent.name)
                        result.append(catalog_entry(root,group+"/"+root.name))
        elif len(parts) >= 4 and parts[:2] == ["api","boards"]:
            root = safe_project(workspace,*parts[2:4])
            if not (root / "shots.json").is_file():
                raise FileNotFoundError()
            tail = parts[4:]
            if tail in (["cut"], ["cut","2x"]):
                with MUTATIONS, dwb.locked(root):
                    result = review_cut.sequence(root, history.current(root)["plan"]["shots"],len(tail)==2)
                if post:
                    if not result["key"] or result["key"] != body.get("key"):
                        raise FileExistsError("รายการเทคเปลี่ยนแล้ว เปิดรวมคลิปอีกครั้งเพื่อตรวจรายการ")
                    review_cut.export(root, result)
                    result["ready"] = True
                self.send_data(200, dwb.encoded(result), "application/json; charset=utf-8")
                return
            if not post and len(tail) == 2 and tail[0] == "cuts" and re.fullmatch("[a-f0-9]{64}", tail[1]):
                self.send_movie(review_cut.movie_path(root, tail[1]))
                return
            if post and tail==["live","pick-folder"]:
                raise FileExistsError("รีเฟรชหน้าเว็บเพื่อเปิดตัวเลือกโฟลเดอร์ในกระดาน")
            if post and tail==["live","folders"]:
                self.send_data(200,dwb.encoded(drive_picker.listing(body)),"application/json; charset=utf-8")
                return
            if not post and len(tail)==2 and tail[0]=="takes" and live_queue.TOKEN.fullmatch(tail[1]):
                self.send_movie(root/"renders"/(tail[1]+".mp4"))
                return
            if not post and len(tail)==2 and tail[0]=="cover" and dwb.ASSET.fullmatch("assets/"+tail[1]):
                image = root / "assets" / tail[1]
                if image.resolve().parent != root / "assets" or not image.is_file():
                    raise FileNotFoundError()
                self.send_data(200,cover_jpeg(image),"image/jpeg")
                return
            if not post and len(tail)==2 and dwb.ASSET.fullmatch("/".join(tail)):
                f = root.joinpath(*tail)
                if f.resolve().parent != root / "assets":
                    raise ValueError("ภาพไม่ถูกต้อง")
                self.send_data(200,f.read_bytes(),"image/png")
                return
            with MUTATIONS, dwb.locked(root):
                if tail == ["live"]:
                    drive = live_queue.ProjectDrive(root,self.server.drive_config)
                    result = (live_queue.action(root, drive, body) if post else
                              live_queue.public(live_queue.load(root), drive))
                elif not post and tail == ["live","notebook.ipynb"]:
                    session = live_queue.load(root)["session"]
                    if not session:
                        raise ValueError("เตรียมเซสชันก่อน")
                    notebook = live_queue.notebook(root.name,session["id"],session.get("relative","DWBKit"),
                                                   "relative" in session)
                    self.send_data(200,dwb.encoded(notebook),"application/x-ipynb+json",
                                   download_name=notebook["metadata"]["colab"]["name"])
                    return
                elif not post and tail == ["live", "unified-notebook.ipynb"]:
                    nb = unified_notebook.build_unified_notebook(HERE)
                    self.send_data(200, dwb.encoded(nb), "application/x-ipynb+json",
                                   download_name="bdub_h3_unified_colab.ipynb")
                    return
                elif not post and len(tail)==3 and tail[:2]==["live","snapshot"]:
                    job = next((j for j in live_queue.load(root)["jobs"] if j["id"]==tail[2]), None)
                    if job is None:
                        raise FileNotFoundError()
                    result = (dict(source=job["source"],source_sha256=job["source_sha256"],scale=2,
                                   recipe=job["recipe"],version=job["version"]) if job.get("source") else
                              dict(raw=job["raw"],seed=str(job["seed"]),recipe=job["recipe"],version=job["version"]))
                elif post and not tail:
                    result = change(root, history.current(root), body)
                elif post and tail==["archive"]:
                    if not isinstance(body.get("archived"), bool):
                        raise ValueError("สถานะคลังไม่ถูกต้อง")
                    dwb.save(root/"project.json", dwb.encoded({"archived": body["archived"]}))
                    result = {"archived": body["archived"]}
                elif not post and not tail:
                    result = history.current(root)
                elif not post and tail==["head"]:
                    paths = history.entries(root)
                    result = {"number":int(paths[-1].stem) if paths else history.current(root)["number"]}
                elif not post and tail==["history"]:
                    result = [summary(history.read(p)) for p in reversed(history.entries(root))]
                elif not post and len(tail)==2 and tail[0]=="history" and tail[1].isdigit():
                    result = history.read(root/"history"/f"{int(tail[1]):08d}.json")
                else:
                    raise FileNotFoundError()
        else:
            raise FileNotFoundError()
        if isinstance(result, dict) and "plan" in result:
            result = graph.view(result)
        self.send_data(200,dwb.encoded(result),"application/json; charset=utf-8")

    def send_movie(self, path):
        with path.open("rb") as stream:
            size = os.fstat(stream.fileno()).st_size
            start, end = 0, size-1
            header = self.headers.get("Range")
            if header:
                match = re.fullmatch(r"bytes=(\d+)-(\d*)",header)
                if match:
                    start = int(match[1])
                    end = min(int(match[2]),end) if match[2] else end
                if not match or start > end:
                    self.send_response(416)
                    self.send_header("Content-Range",f"bytes */{size}")
                    self.end_headers()
                    return
            self.send_response(206 if header else 200)
            self.send_header("Content-Type","video/mp4")
            self.send_header("Accept-Ranges","bytes")
            self.send_header("Content-Length",str(end-start+1))
            if header:
                self.send_header("Content-Range",f"bytes {start}-{end}/{size}")
            self.end_headers()
            stream.seek(start)
            remaining = end-start+1
            while remaining:
                block = stream.read(min(remaining, 256*1024))
                if not block:
                    break
                self.wfile.write(block)
                remaining -= len(block)

    def handle_route(self, post):
        try:
            self.dispatch(post)
        except ConnectionError:
            return  # The browser closed a request during navigation.
        except (OSError, ValueError, KeyError, TypeError, ImportError, binascii.Error) as exc:
            code = 409 if isinstance(exc,FileExistsError) else 404 if isinstance(exc,FileNotFoundError) else 403 if isinstance(exc,PermissionError) else 400
            try:
                self.send_data(code,dwb.encoded({"error":str(exc) or "ไม่พบข้อมูล"}),"application/json")
            except ConnectionError:
                return
    def do_GET(self):
        self.handle_route(False)

    def do_POST(self):
        self.handle_route(True)


def poll_live(server):
    while True:
        time.sleep(3)
        for group in ("projects","examples"):
            for record in (server.workspace/group).glob("*/renders/live.json"):
                try:
                    root = safe_project(server.workspace,group,record.parents[1].name)
                    with MUTATIONS, dwb.locked(root):
                        live_queue.reconcile(root,live_queue.ProjectDrive(root,server.drive_config))
                except (OSError, ValueError, KeyError, TypeError):
                    continue  # Drive may be between writes; retry the same job on the next poll.
                try:
                    live_tunnel.reconcile_tunnel_root(root, live_queue, MUTATIONS)
                except (OSError, ValueError, KeyError, TypeError, RuntimeError):
                    continue


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--workspace", type=Path, default=HERE)
    p.add_argument("--port", type=int, default=4197)
    p.add_argument("--live-drive", default=os.environ.get("DWBKIT_DRIVE"), help="Synced My Drive directory")
    p.add_argument("--open", action="store_true")
    args = p.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    server.workspace = args.workspace.resolve()
    server.drive_config = args.live_drive
    threading.Thread(target=poll_live,args=(server,),daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/"
    print(url,flush=True)
    if args.open:
        import webbrowser
        webbrowser.open(url)
    server.serve_forever()
