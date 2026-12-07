"""Unit tests for v2.4 features: Qwen Image routes, H3 Omni/I2V last_frame+audio, and Web Dashboard."""

from __future__ import annotations

import base64
import io
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import colab_dashboard_routes
import colab_image_routes
import live_recipe


def _make_verify_token(expected: str = "test-tok"):
    def _verify(x_bdub_token: str | None = Header(default=None, alias="X-BDUB-Token")):
        if x_bdub_token != expected:
            raise HTTPException(status_code=401, detail="Unauthorized")
    return _verify


class TestV24Features(unittest.TestCase):
    def test_qwen_dimensions_and_graphs(self) -> None:
        w1, h1 = colab_image_routes.resolve_dimensions("9:16", "1K")
        w2, h2 = colab_image_routes.resolve_dimensions("9:16", "2K")
        self.assertEqual(w1 % 16, 0)
        self.assertEqual(h1 % 16, 0)
        self.assertGreater(h2, h1)
        self.assertLessEqual(h2, 2048)

        g_t2i = colab_image_routes.build_qwen_t2i_graph("editorial portrait", width=w1, height=h1, seed=7)
        self.assertEqual(g_t2i["unet"]["class_type"], "UNETLoader")
        self.assertEqual(g_t2i["clip"]["inputs"]["type"], "qwen_image")
        self.assertEqual(g_t2i["save"]["class_type"], "SaveImage")

        g_edit = colab_image_routes.build_qwen_edit_graph("change dress to emerald", ["a.png", "b.png"], seed=9)
        self.assertEqual(g_edit["pos"]["class_type"], "TextEncodeQwenImageEditPlus")
        self.assertIn("image1", g_edit["pos"]["inputs"])
        self.assertIn("image2", g_edit["pos"]["inputs"])
        self.assertEqual(g_edit["latent"]["class_type"], "VAEEncode")

    def test_qwen_image_routes_auth_and_validation(self) -> None:
        app = FastAPI()
        app.include_router(colab_image_routes.build_image_router(_make_verify_token("secret")))
        tc = TestClient(app)

        self.assertEqual(tc.post("/v1/image/generate", json={"prompt": "cat"}).status_code, 401)
        self.assertEqual(tc.post("/v1/image/edit", json={"prompt": "edit", "images_b64": ["abc"]}).status_code, 401)
        self.assertEqual(tc.post("/v1/jobs/image", json={"mode": "generate", "prompt": "cat"}).status_code, 401)

        hdr = {"X-BDUB-Token": "secret"}
        self.assertEqual(tc.post("/v1/jobs/image", headers=hdr, json={"mode": "edit", "prompt": "swap outfit"}).status_code, 400)
        self.assertEqual(tc.post("/v1/image/edit", headers=hdr, json={"prompt": "bad", "images_b64": ["!!!not_b64!!!"]}).status_code, 400)

    def test_h3_omni_audio_ref_and_last_frame_graph(self) -> None:
        img1 = "assets/" + "a" * 64 + ".png"
        img2 = "assets/" + "b" * 64 + ".png"
        img3 = "assets/" + "c" * 64 + ".png"
        aud1 = "audio/" + "d" * 64 + ".wav"
        raw = {
            "prompt": "<Picture 1> speaks with <Audio 1>",
            "aspect_ratio": "9:16",
            "seconds": 6,
            "first_frame": img2,
            "last_frame": img3,
            "references": [{"picture": 1, "image": img1}],
            "audio_refs": [aud1],
        }
        paths = live_recipe.media_paths(raw)
        self.assertEqual(paths, [img1, img2, img3, aud1])
        graph = live_recipe.make_graph(raw, 42, "1" * 32)
        self.assertIn("audio1", graph)
        self.assertEqual(graph["audio1"]["class_type"], "LoadAudio")
        self.assertIn("ref_audios.ref_audio_0", graph["condition"]["inputs"])
        self.assertIn("keyframe", graph)
        self.assertIn("endframe", graph)
        self.assertEqual(graph["endframe"]["class_type"], "MiniMaxH3AddGuide")

        # Pure I2V (first + last frame, no references)
        raw_i2v = {
            "prompt": "camera pushes in slowly",
            "aspect_ratio": "9:16",
            "seconds": 5,
            "first_frame": img2,
            "last_frame": img3,
            "references": [],
        }
        g_i2v = live_recipe.make_graph(raw_i2v, 42, "2" * 32)
        self.assertEqual(g_i2v["condition"]["class_type"], "MiniMaxH3ImageToVideo")
        self.assertIn("endframe", g_i2v)

        # Reject last_frame-only without first_frame or references (regression for UnboundLocalError)
        with self.assertRaises(ValueError):
            live_recipe.media_paths({
                "prompt": "bad",
                "aspect_ratio": "9:16",
                "seconds": 5,
                "first_frame": None,
                "last_frame": img3,
                "references": [],
            })

    def test_qwen_comfy_isolated_and_dashboard_security_and_pack_dispatch(self) -> None:
        self.assertEqual(colab_image_routes._comfy_dir().name, "qwen_comfy")
        self.assertIn("function esc(", colab_dashboard_routes.DASHBOARD_HTML)
        self.assertIn("history.replaceState", colab_dashboard_routes.DASHBOARD_HTML)

        with mock.patch("colab_lipsync_routes._ensure_musetalk_installed") as m_muse:
            colab_dashboard_routes._run_pack_download("lipsync_suite")
            m_muse.assert_called_once()

    def test_dashboard_routes_status_disk_guard_and_zip(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            prev = os.environ.get("WORKER_ROOT")
            os.environ["WORKER_ROOT"] = td
            try:
                out_dir = Path(td) / "outputs" / "images"
                out_dir.mkdir(parents=True, exist_ok=True)
                (out_dir / "sample.png").write_bytes(b"\x89PNG\r\n\x1a\nfake")

                app = FastAPI()
                app.include_router(colab_dashboard_routes.build_dashboard_router(_make_verify_token("dash-tok")))
                tc = TestClient(app)

                page = tc.get("/dashboard")
                self.assertEqual(page.status_code, 200)
                self.assertIn("vdoLab GPU Worker Dashboard", page.text)

                self.assertEqual(tc.get("/v1/dashboard/status").status_code, 401)
                hdr = {"X-BDUB-Token": "dash-tok"}
                st = tc.get("/v1/dashboard/status", headers=hdr)
                self.assertEqual(st.status_code, 200)
                sj = st.json()
                self.assertEqual(sj["output_files"], 1)
                self.assertGreaterEqual(len(sj["packs"]), 6)

                # Reject invalid HF token format
                self.assertEqual(tc.post("/v1/dashboard/hf-token", headers=hdr, json={"token": "bad_token"}).status_code, 400)

                # Disk space guard triggers 400 when disk is too small
                tiny_du = shutil._ntuple_diskusage(10 * 1024**3, 8 * 1024**3, 2 * 1024**3)
                with mock.patch("shutil.disk_usage", return_value=tiny_du):
                    r_low = tc.post("/v1/dashboard/packs/qwen_t2i/download", headers=hdr)
                    self.assertEqual(r_low.status_code, 400)

                # ZIP download contains sample.png
                zr = tc.get("/v1/dashboard/outputs/zip", headers=hdr)
                self.assertEqual(zr.status_code, 200)
                with zipfile.ZipFile(io.BytesIO(zr.content), "r") as zf:
                    self.assertIn("outputs/images/sample.png", zf.namelist())
            finally:
                if prev is None:
                    os.environ.pop("WORKER_ROOT", None)
                else:
                    os.environ["WORKER_ROOT"] = prev


if __name__ == "__main__":
    unittest.main()
