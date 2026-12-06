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
        install_cell = "".join(nb["cells"][1].get("source") or [])
        self.assertNotIn("colab_lipsync_routes.py", joined)
        self.assertNotIn("audio-separator", install_cell)
        self.assertIn("voxcpm", install_cell)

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


if __name__ == "__main__":
    unittest.main()
