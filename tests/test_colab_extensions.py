"""Unit tests for MuseTalk v1.5 Colab routes and Unified Notebook extensions."""

from __future__ import annotations

import ast
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import colab_ext_helpers
import colab_lipsync_routes
import colab_media_routes
import unified_notebook


class TestColabExtensions(unittest.TestCase):
    def test_unified_notebook_embeds_lipsync_and_ext_helpers(self) -> None:
        nb = unified_notebook.build_unified_notebook(ROOT)
        self.assertEqual(nb["nbformat"], 4)
        joined = "".join("".join(c.get("source") or []) for c in nb["cells"])
        self.assertIn("colab_lipsync_routes.py", joined)
        self.assertIn("colab_lipsync_pro.py", joined)
        self.assertIn("colab_media_routes.py", joined)
        self.assertIn("colab_ext_helpers.py", joined)
        self.assertIn("build_lipsync_router", joined)
        self.assertIn("build_media_router", joined)
        self.assertIn("bgm_gen_supported", joined)
        self.assertIn("sfx_supported", joined)
        self.assertIn("foley_supported", joined)
        self.assertIn("enhance_supported", joined)
        self.assertIn("_release_gpu_models", joined)
        self.assertIn("run_roformer_stems", joined)
        self.assertIn("run_indextts2_tts", joined)
        self.assertIn("run_voxcpm2_tts", joined)
        self.assertIn("voxcpm2_supported", joined)
        self.assertIn("run_whisperx_asr", joined)

    def test_unified_server_code_is_valid_python(self) -> None:
        ast.parse(unified_notebook.UNIFIED_SERVER_CODE)
        ast.parse(unified_notebook.H3_ROUTES_CODE)
        ast.parse(unified_notebook.TUNNEL_LAUNCHER_CODE)

    def test_lipsync_health_fields_contract(self) -> None:
        info = colab_lipsync_routes.lipsync_health_fields()
        self.assertTrue(info["lipsync_supported"])
        self.assertEqual(info["lipsync_engine"], "musetalk_1.5")
        self.assertIn("lipsync_phase", info)

    def test_clear_ext_models_is_safe_on_cpu(self) -> None:
        colab_ext_helpers.clear_ext_models(keep="musetalk")

    def test_dub_only_notebook_is_lightweight_and_supports_colab_ngrok_secrets(self) -> None:
        nb = unified_notebook.build_dub_only_notebook(ROOT)
        self.assertEqual(nb["nbformat"], 4)
        joined = "".join("".join(c.get("source") or []) for c in nb["cells"])
        self.assertIn("colab_ext_helpers.py", joined)
        self.assertIn("run_voxcpm2_tts", joined)
        self.assertIn("_resolve_ngrok_token", joined)
        self.assertIn('TUNNEL_PROVIDER = "cloudflare"', joined)
        self.assertIn("/usr/local/bin/cloudflared", joined)
        install_cell = "".join(nb["cells"][1].get("source") or [])
        self.assertNotIn("colab_lipsync_routes.py", joined)
        self.assertNotIn("audio-separator", install_cell)
        self.assertIn("voxcpm", install_cell)
        self.assertIn("cloudflared", install_cell)

    def test_cloudflare_tunnel_launcher_handles_calibration_delay_and_priority(self) -> None:
        import os
        import tempfile
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        src = unified_notebook.TUNNEL_LAUNCHER_CODE
        start = src.index("_ANSI_RE = re.compile")
        end = src.index("\ntunnel_proc, public_url,")
        helpers_src = (
            "import json, os, queue, re, shutil, subprocess, sys, threading, time, urllib.request\n"
            "from pathlib import Path\n"
            'TUNNEL_PROVIDER = "cloudflare"\n'
            'CF_TUNNEL_TOKEN = ""\n'
            'CF_TUNNEL_URL = ""\n'
            'NGROK_AUTHTOKEN = "fake-ngrok-secret"\n'
            'NGROK_DOMAIN = ""\n'
            "cf_download_err = None\n"
            "cf_bin = Path(sys.executable)\n"
            + src[start:end]
        )
        ns: dict = {}
        exec(helpers_src, ns)

        # Normalize helper check
        self.assertEqual(ns["_normalize_tunnel_url"]("my.cf.example.com/"), "https://my.cf.example.com")
        self.assertEqual(ns["_normalize_tunnel_url"]("https://a.trycloudflare.com/"), "https://a.trycloudflare.com")

        # Mock /health server: first probe returns 503 (edge calibrating), subsequent return 200 OK
        state = {"hits": 0}

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                return

            def do_GET(self):
                if self.path == "/health":
                    state["hits"] += 1
                    if state["hits"] < 2:
                        self.send_response(503)
                        self.end_headers()
                        return
                    body = b'{"status":"ok"}'
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)

        srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            mock_url = f"http://127.0.0.1:{srv.server_port}"
            with tempfile.TemporaryDirectory() as td:
                fake_cf = Path(td) / "fake_cf.py"
                fake_cf.write_text(
                    "import sys, time\n"
                    f"print('INF |  {mock_url}', flush=True)\n"
                    "time.sleep(0.4)\n"
                    "print('INF Registered tunnel connection connIndex=0', flush=True)\n"
                    "time.sleep(5)\n",
                    encoding="utf-8",
                )
                proc, got_url, logs, hit_429 = ns["_launch_and_match"](
                    [sys.executable, str(fake_cf)],
                    r"http://127\.0\.0\.1:\d+",
                    6,
                    "cloudflare",
                    stop_on_429=True,
                )
                try:
                    self.assertFalse(hit_429)
                    self.assertEqual(got_url, mock_url)
                    self.assertIsNotNone(proc)
                    self.assertGreaterEqual(state["hits"], 2)
                finally:
                    ns["_stop_proc"](proc)

            # Verify _start_tunnel prefers Cloudflare Named when CF_TUNNEL_TOKEN+CF_TUNNEL_URL set,
            # and Cloudflare Quick Tunnel over ngrok even when NGROK_AUTHTOKEN is present.
            called: list[tuple[str, list[str]]] = []

            def fake_launch(cmd, pattern, timeout_sec, label, stop_on_429=False, fixed_url=None, keep_stdin_open=False):
                called.append((label, list(cmd)))
                return object(), (fixed_url or "https://ok-cf.trycloudflare.com"), ["ok"], False

            ns["_launch_and_match"] = fake_launch
            ns["CF_TUNNEL_TOKEN"] = ""
            ns["CF_TUNNEL_URL"] = ""
            _, url_q, prov_q, _ = ns["_start_tunnel"]()
            self.assertEqual(prov_q, "cloudflare")
            self.assertEqual(url_q, "https://ok-cf.trycloudflare.com")
            self.assertEqual(called[-1][0], "cloudflare")

            ns["CF_TUNNEL_TOKEN"] = "tok-123"
            ns["CF_TUNNEL_URL"] = "colab.example.com/"
            _, url_n, prov_n, _ = ns["_start_tunnel"]()
            self.assertEqual(prov_n, "cloudflare-named")
            self.assertEqual(url_n, "https://colab.example.com")
            self.assertEqual(called[-1][0], "cloudflare-named")
            self.assertIn("--protocol", called[-1][1])
        finally:
            srv.shutdown()
            srv.server_close()

    def test_media_routes_sfx_and_thai_bgm_contract(self) -> None:
        info = colab_media_routes.media_health_fields()
        self.assertTrue(info["bgm_gen_supported"])
        self.assertTrue(info["sfx_supported"])
        self.assertIn("th", info["bgm_languages"])
        self.assertIn("mmaudio", info["sfx_engines"])
        bgm = colab_media_routes.BGMGenPayload(prompt="Thai pop", lyrics="[verse]\nสวัสดี", language="th")
        self.assertEqual(bgm.language, "th")
        self.assertFalse(bgm.instrumental)
        sfx = colab_media_routes.SFXGenPayload(prompt="temple bell", duration_sec=4.0)
        self.assertEqual(sfx.engine, "auto")

    def test_lipsync_pro_deps_and_codeformer_torchvision_patch(self) -> None:
        import tempfile
        import colab_lipsync_pro

        src = Path(colab_lipsync_pro.__file__).read_text(encoding="utf-8")
        self.assertIn('("kornia", "kornia")', src)
        self.assertIn('("DeepCache", "DeepCache")', src)
        self.assertIn('("python_speech_features", "python_speech_features")', src)
        self.assertIn('("lpips", "lpips")', src)
        self.assertIn("transformers>=4.51.0,<4.58.0", src)
        self.assertIn("diffusers>=0.30.2,<0.37.0", src)
        self.assertNotIn('("basicsr"', src)

        with tempfile.TemporaryDirectory() as td:
            deg = Path(td) / "basicsr" / "data" / "degradations.py"
            deg.parent.mkdir(parents=True, exist_ok=True)
            deg.write_text(
                "from torchvision.transforms.functional_tensor import rgb_to_grayscale\n",
                encoding="utf-8",
            )
            colab_lipsync_pro._patch_codeformer_torchvision(Path(td))
            self.assertEqual(
                deg.read_text(encoding="utf-8"),
                "from torchvision.transforms.functional import rgb_to_grayscale\n",
            )
            ver_py = Path(td) / "basicsr" / "version.py"
            self.assertTrue(ver_py.is_file())
            self.assertIn("__version__", ver_py.read_text(encoding="utf-8"))

    def test_media_async_job_ttl_and_negative_prompt_and_b64_validation(self) -> None:
        import tempfile
        import time
        from fastapi import FastAPI
        from fastapi.testclient import TestClient

        with tempfile.TemporaryDirectory() as td:
            runner = Path(td) / "runner.py"
            colab_media_routes._write_acestep_runner_script(runner)
            runner_src = runner.read_text(encoding="utf-8")
            self.assertIn('"negative_prompt": cfg.get("negative_prompt")', runner_src)

        app = FastAPI()
        app.include_router(colab_media_routes.build_media_router(lambda: None))
        client = TestClient(app)

        # Invalid base64 returns 400 instead of 500
        bad = client.post("/v1/jobs/bgm", json={"prompt": "test", "ref_audio_b64": "!!!not-base64!!!"})
        self.assertEqual(bad.status_code, 400)

        # Finished async job stays readable on retry (not popped on first GET)
        submitted = colab_media_routes._submit_async_job(lambda: {"ok": True})
        jid = submitted["job_id"]
        for _ in range(40):
            r1 = client.get(f"/v1/jobs/{jid}")
            if r1.status_code == 200 and r1.json().get("status") == "done":
                break
            time.sleep(0.02)
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r1.json()["result"], {"ok": True})
        r2 = client.get(f"/v1/jobs/{jid}")
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.json()["result"], {"ok": True})


if __name__ == "__main__":
    unittest.main()
