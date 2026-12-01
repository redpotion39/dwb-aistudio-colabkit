"""Local pre-production for the DWB Colab Kit. No network or GPU is required."""
import argparse
from contextlib import contextmanager
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED

import graph


ROLES = {"character_reference": "ชีตตัวละคร · Ref2VA", "first_frame": "เฟรมเริ่มต้น"}
REF_ROLES = {**ROLES, "location": "สถานที่", "wardrobe": "ชุดที่ใช้ในฉาก", "prop": "พร็อพ"}
DEFAULT_TARGET = {"model": "MiniMax H3", "gpu": "Google Colab NVIDIA L4",
                  "audio": "native", "fps": 24, "megapixels": 0.9}
ID = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,39}")
ASSET = re.compile(r"assets/[a-f0-9]{64}\.png")


def digest(data):
    return sha256(data).hexdigest()


def encoded(data):
    return (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def save(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
    try:
        temp.write_bytes(data)
        for attempt in range(4):
            try:
                os.replace(temp, path)
                break
            except PermissionError:
                if attempt == 3:
                    raise
                import time
                time.sleep(0.02 * (2 ** attempt))
    finally:
        temp.unlink(missing_ok=True)


def save_json(path, data):
    save(path, encoded(data))


@contextmanager
def locked(root):
    """The OS releases the project lock if an editing process dies."""
    with (root / ".edit.lock").open("a+b") as stream:
        if os.name == "nt":
            import msvcrt
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def import_image(root, source):
    from PIL import Image, ImageOps
    with Image.open(source) as image:
        if image.format not in {"PNG", "JPEG", "WEBP"}:
            raise ValueError("รองรับภาพ PNG, JPEG และ WebP")
        frame = ImageOps.exif_transpose(image)
        rgba = "A" in frame.getbands() or "transparency" in frame.info
        pixels = frame.convert("RGBA" if rgba else "RGB")
        pixels.info.clear()
        data = io.BytesIO()
        pixels.save(data, format="PNG")
    content = data.getvalue()
    relative = f"assets/{digest(content)}.png"
    if not (root / relative).exists():
        save(root / relative, content)
    return relative


def required_text(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("กรอก " + label)


def check(root, plan, script):
    if not isinstance(plan, dict) or plan.get("version") != 1 or plan.get("target") != DEFAULT_TARGET:
        raise ValueError("ข้อมูลโปรเจกต์หรือเป้าหมาย L4 ไม่ตรงกับรุ่นนี้")
    required_text(plan.get("title"), "ชื่อโปรเจกต์")
    if not isinstance(script, str):
        raise ValueError("บทใน SCRIPT.md ต้องเป็นข้อความ")
    if not isinstance(plan.get("shots"), list):
        raise ValueError("shots ต้องเป็นรายการ")
    ids = set()
    checked = set()

    def check_image(asset):
        if not isinstance(asset, str) or not ASSET.fullmatch(asset):
            raise ValueError("ภาพต้องอยู่ใน assets ของโปรเจกต์")
        if asset not in checked:
            path = root / asset
            if path.resolve().parent != root / "assets" or not path.is_file() or digest(path.read_bytes()) != path.stem:
                raise ValueError("ไฟล์ภาพหายหรือแฮชเปลี่ยน")
            checked.add(asset)

    for key, ref in plan.get("library", {}).items():
        check_image(ref["image"])
        if ref.get("role") not in REF_ROLES or key != graph.node_id(ref):
            raise ValueError("ข้อมูลการ์ดภาพไม่ถูกต้อง")
        required_text(ref.get("label"), "ชื่อการ์ดภาพ")
    for shot in plan["shots"]:
        if not isinstance(shot, dict):
            raise ValueError("การ์ดช็อตต้องเป็น object")
        sid = shot.get("id", "")
        if not isinstance(sid, str) or not ID.fullmatch(sid) or sid.casefold() in ids:
            raise ValueError("รหัสช็อตไม่ถูกต้องหรือซ้ำ")
        ids.add(sid.casefold())
        for name in ("title", "action", "camera", "sound"):
            required_text(shot.get(name), f"{sid} {name}")
        if shot.get("role") not in REF_ROLES or shot.get("aspect") not in ("16:9", "9:16", "1:1"):
            raise ValueError(f"{sid} ตรวจบทบาทภาพและสัดส่วนช็อต")
        if type(shot.get("seconds")) is not int or not 4 <= shot["seconds"] <= 15:
            raise ValueError(f"{sid} ความยาวต้องเป็น 4–15 วินาที")
        refs = shot.get("references", [])
        if not isinstance(refs, list):
            raise ValueError(f"{sid} รายการภาพแนบไม่ถูกต้อง")
        first_frames = int(bool(shot["image"]) and shot["role"] == "first_frame")
        for ref in refs:
            if not isinstance(ref, dict) or ref.get("role") not in REF_ROLES:
                raise ValueError(f"{sid} บทบาทภาพแนบไม่ถูกต้อง")
            required_text(ref.get("label"), f"{sid} ชื่อภาพแนบ")
            first_frames += int(ref["role"] == "first_frame")
        if first_frames > 1:
            raise ValueError(f"{sid} เลือก First Frame เพียงหนึ่งภาพ")
        for ref in graph.inputs(shot) + shot.get("context", []):
            check_image(ref["image"])
            if ref["role"] not in REF_ROLES:
                raise ValueError("บทบาทภาพไม่ถูกต้อง")
            required_text(ref["label"], "ชื่อภาพ")



def edit_shot(root, plan, args):
    sid = args.id
    if not ID.fullmatch(sid):
        raise ValueError("ใช้รหัสช็อตเช่น S01")
    shot = next((s for s in plan["shots"] if s["id"] == sid), None)
    if shot is None:
        shot = {"id": sid, "aspect": "16:9", "seconds": 5}
        plan["shots"].append(shot)
    if any(getattr(args, key) is not None for key in ("camera", "action", "sound")):
        shot["caption_format"] = "native_v1"
    for key in ("title", "action", "camera", "sound", "role", "seconds", "aspect"):
        value = getattr(args, key)
        if value is not None:
            shot[key] = value
    if args.clear_refs:
        shot["references"] = []
    for role, label, source in args.ref or []:
        ref = {"role": role, "label": label, "image": import_image(root, source)}
        refs = shot.setdefault("references", [])
        refs[:] = [item for item in refs if (item["role"], item["label"]) != (role, label)]
        refs.append(ref)
    if args.image:
        shot["image"] = import_image(root, args.image)


def revision_of(plan, script):
    return digest(encoded({"plan": plan, "script": script}))[:16]


def pack(root, plan, script, revision):
    """A reviewed local archive, never a queue submission."""
    destination = root / f"reviewed-{revision}.zip"
    with tempfile.NamedTemporaryFile(dir=root, delete=False) as temp:
        path = Path(temp.name)
    try:
        with ZipFile(path, "w", ZIP_DEFLATED) as archive:
            archive.writestr("shots.json", encoded(plan))
            archive.writestr("SCRIPT.md", script.encode("utf-8"))
            archive.writestr("h3_inputs.json", encoded(graph.compiled(plan)))
            for relative in sorted({r["image"] for r in graph.library(plan).values()}):
                archive.write(root / relative, relative)
            for name in ("BOARD.md", "BOARD.html", "review.json"):
                archive.write(root / name, name)
        path.replace(destination)
    finally:
        path.unlink(missing_ok=True)
    return destination.name


def main(args):
    from history import current, commit
    root = args.project.resolve()
    if args.command == "new":
        script = args.script_file.read_text(encoding="utf-8-sig") if args.script_file else args.script
        required_text(script, "บท")
        required_text(args.title, "ชื่อโปรเจกต์")
        root.mkdir(parents=True, exist_ok=False)
    with locked(root):
        if args.command == "new":
            (root / "assets").mkdir()
            plan = {"version": 1, "title": args.title, "target": DEFAULT_TARGET, "shots": []}
            script = script.replace("\r\n", "\n")
        else:
            previous = current(root)
            if args.command == "check-h3":
                issues = {s["id"]: graph.caption_issues(s) for s in previous["plan"]["shots"]}
                valid = bool(issues) and not any(issues.values())
                print(json.dumps({"valid": valid, "shots": issues}, ensure_ascii=True))
                if not valid:
                    raise SystemExit(1)
                return
            if getattr(args, "if_version", None) not in (None, previous["number"]):
                raise ValueError("Board version changed. Reload before editing.")
            plan, script = previous["plan"], previous["script"]
            if args.command == "script":
                script = args.script_file.read_text(encoding="utf-8-sig")
        if args.command == "shot":
            plan["library"] = graph.library(plan)
            edit_shot(root, plan, args)
        if args.command in ("connect", "disconnect"):
            shot = next((s for s in plan["shots"] if s["id"] == args.shot_id), None)
            if shot is None:
                raise ValueError("ไม่พบช็อต")
            graph.wire(plan, shot, args.source, args.kind, args.command == "disconnect")
        check(root, plan, script)
        revision = revision_of(plan, script)
        review_path = root / "review.json"
        review = read_json(review_path) if review_path.exists() else {}
        if review.get("revision") != revision:
            review = {"revision": revision, "status": "pending", "note": ""}
        if args.command in ("approve", "changes"):
            if args.command == "approve":
                required_text(script, "บท")
            if args.revision != revision:
                raise ValueError("กระดานเปลี่ยนแล้ว ใช้ board และตรวจฉบับปัจจุบัน")
            if args.command == "approve" and any(not graph.inputs(row) for row in plan["shots"]):
                raise ValueError("ผูกภาพกับช่อง H3 ของทุกช็อตก่อนรับแผน")
            if not plan["shots"]:
                raise ValueError("ยังไม่มีช็อต")
            if args.command == "changes":
                required_text(args.note, "ข้อแก้ไข")
            review.update(status="approved" if args.command == "approve" else "changes",
                          note=getattr(args, "note", ""))
        event = commit(root, plan, script, review, "agent", args.command)
        result = {"board": "BOARD.html", "version": event["number"], "shots": len(plan["shots"]), **review}
        if args.command == "graph":
            view = graph.view(event)
            result.update(graph=view["graph"], raw=view["raw"])
        if args.command == "pack":
            if review["status"] != "approved" or not plan["shots"]:
                raise ValueError("ต้องผ่านการตรวจจากผู้เรียนก่อนบันทึกชุดที่รับแล้ว")
            result["archive"] = pack(root, plan, script, revision)
        print(json.dumps(result, ensure_ascii=True))


def cli():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("new", "shot", "script", "board", "graph", "check-h3", "connect", "disconnect", "approve", "changes", "pack"):
        cmd = commands.add_parser(name)
        cmd.add_argument("project", type=Path)
        if name not in ("new", "check-h3"):
            cmd.add_argument("--if-version", type=int)
        if name in ("connect","disconnect"):
            cmd.add_argument("source")
            cmd.add_argument("shot_id")
            cmd.add_argument("kind",choices=["input","context"])
        if name == "script":
            cmd.add_argument("--script-file", type=Path, required=True)
        if name == "new":
            cmd.add_argument("--title", required=True)
            script = cmd.add_mutually_exclusive_group(required=True)
            script.add_argument("--script")
            script.add_argument("--script-file", type=Path)
        if name == "shot":
            cmd.add_argument("id")
            cmd.add_argument("--image", type=Path)
            cmd.add_argument("--ref", nargs=3, action="append", metavar=("ROLE","LABEL","FILE"))
            cmd.add_argument("--clear-refs", action="store_true")
            cmd.add_argument("--role", choices=REF_ROLES)
            for field in ("title", "action", "camera", "sound"):
                cmd.add_argument("--" + field)
            cmd.add_argument("--seconds", type=int)
            cmd.add_argument("--aspect", choices=["16:9", "9:16", "1:1"])
        if name in ("approve", "changes"):
            cmd.add_argument("--revision", required=True)
        if name == "changes":
            cmd.add_argument("--note", required=True)
    return parser.parse_args()


if __name__ == "__main__":
    try:
        main(cli())
    except (OSError, ValueError, KeyError, ImportError) as error:
        sys.exit(str(error))

