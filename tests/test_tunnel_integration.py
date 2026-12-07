"""End-to-end integration tests for h3Colab Tunnel + API_TOKEN mode and unified notebook."""

import ast
import base64
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from uuid import uuid4

from PIL import Image

H3_ROOT = Path(__file__).resolve().parents[1]
if str(H3_ROOT) not in sys.path:
    sys.path.insert(0, str(H3_ROOT))

import app as h3_app
import dwb
import history
import live_queue
import live_tunnel


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _http(url: str, method: str = "GET", body: dict | None = None, headers: dict | None = None):
    raw = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    hdrs = dict(headers or {})
    if body is not None:
        hdrs.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=raw, headers=hdrs, method=method)
    with urllib.request.urlopen(req, timeout=10) as resp:
        return resp.status, resp.read()


class _FakeColabState:
    def __init__(self, token: str, movie_bytes: bytes) -> None:
        self.token = token
        self.movie_bytes = movie_bytes
        self.movie_sha = hashlib.sha256(movie_bytes).hexdigest()
        self.jobs: dict[str, dict] = {}


def _make_fake_colab(state: _FakeColabState):
    class FakeColabHandler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            return

        def _auth_ok(self) -> bool:
            return self.headers.get("X-BDUB-Token") == state.token

        def _send_json(self, code: int, data: dict) -> None:
            raw = json.dumps(data).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            if self.path == "/health":
                self._send_json(200, {
                    "status": "ok", "tts_provider": "f5_tts_th", "asr_provider": "faster_whisper",
                    "gpu": "Tesla T4", "h3_supported": True, "h3_gpu": "t4", "h3_upscale": False, "auth_required": True,
                })
                return
            if not self._auth_ok():
                self._send_json(401, {"detail": "Unauthorized"})
                return
            if self.path.startswith("/v1/h3/jobs/") and self.path.endswith("/movie"):
                jid = self.path.split("/")[-2]
                if jid not in state.jobs:
                    self._send_json(404, {"detail": "not found"})
                    return
                self.send_response(200)
                self.send_header("Content-Type", "video/mp4")
                self.send_header("Content-Length", str(len(state.movie_bytes)))
                self.end_headers()
                self.wfile.write(state.movie_bytes)
                return
            if self.path.startswith("/v1/h3/jobs/"):
                jid = self.path.split("/")[-1]
                st = state.jobs.get(jid)
                if not st:
                    self._send_json(404, {"detail": "not found"})
                    return
                self._send_json(200, st)
                return
            self._send_json(404, {"detail": "unknown"})

        def do_POST(self):
            if not self._auth_ok():
                self._send_json(401, {"detail": "Unauthorized"})
                return
            if self.path == "/v1/h3/jobs":
                n = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(n).decode("utf-8"))
                jid = body["id"]
                assert body.get("files"), "expected base64 PNG asset upload"
                state.jobs[jid] = {
                    "id": jid, "status": "done", "phase": "done", "gpu": "t4",
                    "started_at": 100.0, "prepare_seconds": 1.0, "process_seconds": 2.0,
                    "render_seconds": 2.0, "render_finished_at": 103.0,
                    "bytes": len(state.movie_bytes), "sha256": state.movie_sha,
                    "streams": ["video", "audio"],
                }
                self._send_json(200, {"id": jid, "status": "queued"})
                return
            self._send_json(404, {"detail": "unknown"})

    return FakeColabHandler


class H3TunnelIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.prev_cfg_env = os.environ.get("DWBKIT_TUNNEL_CONFIG")
        os.environ["DWBKIT_TUNNEL_CONFIG"] = str(self.root / "tunnel.json")
        live_tunnel.invalidate_health_cache()

        # Build an approved demo project inside a temporary workspace.
        self.ws = self.root / "ws"
        self.proj = self.ws / "projects" / "demo"
        (self.proj / "assets").mkdir(parents=True)
        img_tmp = self.root / "frame.png"
        Image.new("RGB", (64, 64), (30, 80, 120)).save(img_tmp, format="PNG")
        png_bytes = img_tmp.read_bytes()
        png_sha = hashlib.sha256(png_bytes).hexdigest()
        rel_img = f"assets/{png_sha}.png"
        (self.proj / rel_img).write_bytes(png_bytes)

        plan = {
            "version": 1, "title": "H3 Tunnel Test", "target": dwb.DEFAULT_TARGET,
            "shots": [{
                "id": "S01", "title": "Opening", "image": rel_img, "role": "first_frame",
                "action": "Woman turns toward window.", "camera": "Locked medium shot.",
                "sound": "Quiet room tone.", "seconds": 5, "aspect": "16:9", "references": [],
            }],
        }
        rev = dwb.revision_of(plan, "บททดสอบ")
        history.commit(self.proj, plan, "บททดสอบ", {"revision": rev, "status": "approved", "note": ""}, "user", "init")

        # Start mock Colab server (requiring API_TOKEN) and real h3Colab server.
        self.token = "h3-secret-token-xyz"
        self.movie_bytes = b"\x00\x00\x00\x18ftypmp42fake-video-audio-payload"
        self.colab_state = _FakeColabState(self.token, self.movie_bytes)
        self.colab_srv = ThreadingHTTPServer(("127.0.0.1", _free_port()), _make_fake_colab(self.colab_state))
        threading.Thread(target=self.colab_srv.serve_forever, daemon=True).start()

        self.h3_srv = ThreadingHTTPServer(("127.0.0.1", _free_port()), h3_app.Handler)
        self.h3_srv.workspace = self.ws.resolve()
        self.h3_srv.drive_config = None
        threading.Thread(target=self.h3_srv.serve_forever, daemon=True).start()

    def tearDown(self) -> None:
        self.h3_srv.shutdown()
        self.h3_srv.server_close()
        self.colab_srv.shutdown()
        self.colab_srv.server_close()
        if self.prev_cfg_env is None:
            os.environ.pop("DWBKIT_TUNNEL_CONFIG", None)
        else:
            os.environ["DWBKIT_TUNNEL_CONFIG"] = self.prev_cfg_env
        live_tunnel.invalidate_health_cache()
        self.tmp.cleanup()

    def h3_url(self, path: str) -> str:
        return f"http://127.0.0.1:{self.h3_srv.server_port}{path}"

    def test_tunnel_api_token_auth_enqueue_reconcile_and_unified_notebook(self) -> None:
        # 1. Wrong API_TOKEN rejected by Colab endpoint directly.
        bad_client = live_tunnel.TunnelClient(f"http://127.0.0.1:{self.colab_srv.server_port}", "wrong-token")
        with self.assertRaises(RuntimeError) as ctx:
            bad_client.job_status("0" * 32)
        self.assertIn("401", str(ctx.exception))

        # 2. Configure Tunnel URL + API_TOKEN via h3Colab /live API.
        base = self.h3_url("/api/boards/projects/demo/live")
        code, raw = _http(base, "POST", {
            "op": "configure_tunnel",
            "mode": "tunnel",
            "server_url": f"http://127.0.0.1:{self.colab_srv.server_port}",
            "api_token": self.token,
        })
        self.assertEqual(code, 200)
        pub = json.loads(raw.decode("utf-8"))
        self.assertEqual(pub["mode"], "tunnel")
        self.assertTrue(pub["tunnel"]["connected"])
        self.assertEqual(pub["pulse"]["gpu"], "t4")
        sess_id = pub["session"]["id"]

        # 3. Enqueue a 5s shot over Tunnel mode, reconcile, and fetch rendered take MP4.
        req_id = uuid4().hex
        code, raw = _http(base, "POST", {
            "op": "enqueue", "session": sess_id, "shot": "S01", "version": 1, "request": req_id,
        })
        self.assertEqual(code, 200)
        live_tunnel.reconcile_tunnel_root(self.proj, live_queue, h3_app.MUTATIONS)  # submit -> done/download
        live_tunnel.reconcile_tunnel_root(self.proj, live_queue, h3_app.MUTATIONS)  # poll -> download MP4

        _, pub2_raw = _http(base)
        pub2 = json.loads(pub2_raw.decode("utf-8"))
        job = next(j for j in pub2["jobs"] if j["id"] == req_id)
        self.assertEqual(job["status"], "done")
        self.assertEqual(job["sha256"], self.colab_state.movie_sha)

        code_mp4, got_mp4 = _http(self.h3_url(f"/api/boards/projects/demo/takes/{req_id}"))
        self.assertEqual(code_mp4, 200)
        self.assertEqual(got_mp4, self.movie_bytes)

        # 4. Validate unified notebook JSON + AST of all cells and embedded scripts.
        code_nb, nb_raw = _http(self.h3_url("/api/boards/projects/demo/live/unified-notebook.ipynb"))
        self.assertEqual(code_nb, 200)
        nb = json.loads(nb_raw.decode("utf-8"))
        self.assertEqual(nb["nbformat"], 4)
        for idx, cell in enumerate(nb["cells"]):
            if cell["cell_type"] != "code":
                continue
            src = "".join(cell["source"])
            py_lines = [ln for ln in src.splitlines() if not ln.lstrip().startswith("!")]
            ast.parse("\n".join(py_lines), filename=f"unified_cell_{idx}.py")
            if "SERVER_CODE = r'''" in src:
                ns: dict = {}
                exec("\n".join(py_lines).split("(WORKER_ROOT / 'bdub_colab_server.py')")[0], ns)
                ast.parse(ns["H3_ROUTES"], filename="h3_tunnel_routes.py")
                ast.parse(ns["SERVER_CODE"], filename="bdub_colab_server.py")

        # Verify hardened tunnel fallback cascade & bypass headers.
        launcher_src = "".join(nb["cells"][-1]["source"])
        for marker in ("keep_stdin_open", "_ANSI_RE", "serveo.net", "NGROK_AUTHTOKEN", "localtunnel"):
            self.assertIn(marker, launcher_src)
        cli_hdrs = live_tunnel.TunnelClient("http://127.0.0.1:8765", api_token="tok")._headers()
        self.assertEqual(cli_hdrs.get("X-Pinggy-No-Screen"), "1")
        self.assertEqual(cli_hdrs.get("ngrok-skip-browser-warning"), "1")
        self.assertEqual(cli_hdrs.get("bypass-tunnel-reminder"), "true")

        # 5. Validate standardized JSON I/O (BOM read tolerance + Thai + trailing LF) & /api/system-health.
        import dwb
        jp = self.root / "std_h3.json"
        dwb.save_json(jp, {"title": "กระดานทดสอบ"})
        rb = jp.read_bytes()
        self.assertFalse(rb.startswith(b"\xef\xbb\xbf"))
        self.assertTrue(rb.endswith(b"\n"))
        self.assertIn("กระดานทดสอบ", rb.decode("utf-8"))
        bp = self.root / "bom_h3.json"
        bp.write_bytes(b"\xef\xbb\xbf" + rb)
        self.assertEqual(dwb.read_json(bp)["title"], "กระดานทดสอบ")
        code_hl, hl_raw = _http(self.h3_url("/api/system-health"))
        self.assertEqual(code_hl, 200)
        self.assertIn("items", json.loads(hl_raw.decode("utf-8")))

        # 6. Verify portable _resolve_bstudio_root discovery across bstudio/bstuido + env override.
        ws_alt = self.root / "alt_ws"
        (ws_alt / "bstuido").mkdir(parents=True, exist_ok=True)
        self.assertEqual(live_tunnel._resolve_bstudio_root(workspace_root=ws_alt), ws_alt / "bstuido")
        prev_bs = os.environ.get("BSTUDIO_ROOT")
        os.environ["BSTUDIO_ROOT"] = str(self.root)
        try:
            self.assertEqual(live_tunnel._resolve_bstudio_root(workspace_root=ws_alt), self.root)
        finally:
            if prev_bs is None:
                os.environ.pop("BSTUDIO_ROOT", None)
            else:
                os.environ["BSTUDIO_ROOT"] = prev_bs

        # 7. Verify GPU profile detection for T4, L4, A100, H100, and unsupported GPUs.
        import live_recipe
        self.assertEqual(live_recipe.gpu_profile("Tesla T4"), "t4")
        self.assertEqual(live_recipe.gpu_profile("NVIDIA L4"), "l4")
        self.assertEqual(live_recipe.gpu_profile("NVIDIA A100-SXM4-40GB"), "a100")
        self.assertEqual(live_recipe.gpu_profile("NVIDIA A100-SXM4-80GB"), "a100")
        self.assertEqual(live_recipe.gpu_profile("NVIDIA H100 80GB HBM3"), "h100")
        with self.assertRaises(ValueError):
            live_recipe.gpu_profile("CPU")


if __name__ == "__main__":
    unittest.main()
