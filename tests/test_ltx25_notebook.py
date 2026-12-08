"""Tests for standalone LTX-2.5 Character-Lock Drama notebook, recipe graphs, and FastAPI server."""

from __future__ import annotations

import ast
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import ltx25_notebook
import ltx25_recipe


class TestLTX25DramaNotebook(unittest.TestCase):
    def test_gpu_profiles_and_geometry_alignment(self) -> None:
        self.assertEqual(ltx25_recipe.gpu_profile("Tesla T4"), "t4")
        self.assertEqual(ltx25_recipe.gpu_profile("NVIDIA L4"), "l4")
        self.assertEqual(ltx25_recipe.gpu_profile("NVIDIA A100-SXM4-40GB"), "a100")
        self.assertEqual(ltx25_recipe.gpu_profile("NVIDIA H100 80GB HBM3"), "h100")
        self.assertEqual(ltx25_recipe.gpu_profile("NVIDIA GeForce RTX 5090"), "h100")
        import live_recipe
        self.assertEqual(live_recipe.gpu_profile("NVIDIA GeForce RTX 5090"), "l4")
        for recipe in ltx25_recipe.LTX25_RECIPES:
            w, h, frames = ltx25_recipe.geometry({"aspect_ratio": "9:16", "seconds": 10}, recipe=recipe, gpu_tier="l4")
            self.assertEqual(w % 32, 0)
            self.assertEqual(h % 32, 0)
            self.assertEqual((frames - 1) % 8, 0)

    def test_h3_prompt_adaptation_and_graph_modes(self) -> None:
        h3_prompt = (
            "subject_definitions:\n"
            "<Subject 1> is the character in <Picture 1>.\n"
            "<Subject 2> is the character in <Picture 2>.\n\n"
            "integrated_multimodal_description: Candlelit bistro.\n"
            "[Shot 1] Claire (<Subject 1>) smiles at Julian (<Subject 2>).\n"
            "(S2) <d>[English]Welcome back, Professor.</d>\n"
            "overall_soundscape: Soft piano.\n"
            "non_diegetic_music: N/A"
        )
        adapted = ltx25_recipe.adapt_prompt_for_ltx25(h3_prompt, ref_count=2, has_background=True)
        self.assertIn("Image 1: Reference subject 1", adapted)
        self.assertIn("Image 3: Scene background environment", adapted)
        self.assertIn('Image 2: "Welcome back, Professor."', adapted)
        self.assertNotIn("<Subject", adapted)
        self.assertNotIn("<d>", adapted)

        # Dialogue starting a line with (S1) must NOT suppress Image 1..N header
        s1_start = '(S1) <d>[English]Hello there.</d>\n<Subject 1> waves.'
        adapted_s1 = ltx25_recipe.adapt_prompt_for_ltx25(s1_start, ref_count=1)
        self.assertIn("Image 1: Reference subject 1", adapted_s1)
        self.assertIn('Image 1: "Hello there."', adapted_s1)

        # >4 references must fail fast rather than silently truncating
        too_many = {
            "prompt": "test", "aspect_ratio": "9:16", "seconds": 5, "first_frame": None,
            "references": [{"picture": i, "image": f"assets/{str(i)*64}.png"} for i in range(1, 6)],
        }
        with self.assertRaises(ValueError):
            ltx25_recipe.media_paths(too_many)

        raw = {
            "prompt": h3_prompt,
            "aspect_ratio": "9:16",
            "seconds": 8,
            "first_frame": None,
            "background": "assets/" + "b" * 64 + ".png",
            "references": [
                {"picture": 1, "image": "assets/" + "1" * 64 + ".png"},
                {"picture": 2, "image": "assets/" + "2" * 64 + ".png"},
                {"picture": 3, "image": "assets/" + "3" * 64 + ".png"},
            ],
            "audio_refs": ["audio/" + "a" * 64 + ".wav"],
        }
        g_fast = ltx25_recipe.make_ltx25_graph(raw, 42, "a" * 32, recipe=ltx25_recipe.LTX25_FAST_RECIPE, use_gguf=True)
        classes_fast = {n["class_type"] for n in g_fast.values()}
        self.assertIn("UnetLoaderGGUF", classes_fast)
        self.assertIn("ComfyUILTX25MSRICLoRALoader", classes_fast)
        self.assertIn("ComfyUILTX25MSRMultiReferenceGuide", classes_fast)
        self.assertIn("LTXVAudioVAEEncode", classes_fast)
        self.assertIn("LTXVCropGuides", classes_fast)
        self.assertNotIn("LTXVLatentUpsampler", classes_fast)

        g_hq = ltx25_recipe.make_ltx25_graph(
            raw, 42, "b" * 32, recipe=ltx25_recipe.LTX25_HQ_RECIPE,
            unet_name="ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors", use_gguf=False,
        )
        classes_hq = {n["class_type"] for n in g_hq.values()}
        self.assertIn("UNETLoader", classes_hq)
        self.assertIn("LTXVLatentUpsampler", classes_hq)
        self.assertIn("LTXVDualCFGGuider", classes_hq)

    def test_exported_notebook_ast_cloudflare_default_and_fastapi_boot(self) -> None:
        nb_dir = Path(__file__).resolve().parents[2] / "bdub" / "notebooks"
        nb_path = nb_dir / "ltx25_drama_colab.ipynb"
        if not nb_path.is_file():
            nb_path = nb_dir / "archive" / "ltx25_drama_colab.ipynb"
        self.assertTrue(nb_path.is_file(), f"Missing exported notebook: {nb_path}")
        nb = json.loads(nb_path.read_text(encoding="utf-8"))
        self.assertEqual(nb.get("nbformat"), 4)
        for idx, cell in enumerate(nb["cells"]):
            if cell.get("cell_type") != "code":
                continue
            src = "".join(cell["source"])
            py_lines = [ln for ln in src.splitlines() if not ln.lstrip().startswith("!")]
            ast.parse("\n".join(py_lines), filename=f"ltx25_cell_{idx}.py")

        setup_cell = "".join(nb["cells"][1]["source"])
        self.assertIn("symlink_to", setup_cell)
        self.assertNotIn("shutil.copyfile(cached", setup_cell)
        self.assertIn("auth_check", setup_cell)

        launcher = "".join(nb["cells"][-1]["source"])
        self.assertIn('TUNNEL_PROVIDER = "cloudflare"', launcher)
        self.assertIn("ltx25_colab_server:app", launcher)
        self.assertIn("ltx25_comfy/main.py", launcher)

        # Boot embedded FastAPI server in temp directory
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            setup_src = "".join(nb["cells"][2]["source"])
            exec(setup_src.replace("/content", td_p.as_posix()), {})
            for pyf in td_p.glob("*.py"):
                ast.parse(pyf.read_text(encoding="utf-8"), filename=str(pyf))
            prev_tok = os.environ.get("BDUB_API_TOKEN")
            os.environ["BDUB_API_TOKEN"] = "ltx25-test-tok"
            sys.path.insert(0, str(td_p))
            try:
                spec = importlib.util.spec_from_file_location("ltx25_srv_test", td_p / "ltx25_colab_server.py")
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                tc = TestClient(mod.app)
                h = tc.get("/health")
                self.assertEqual(h.status_code, 200)
                hj = h.json()
                self.assertEqual(hj["status"], "ok")
                self.assertEqual(hj["engine"], "ltx2.5")
                self.assertEqual(hj["default_recipe"], ltx25_recipe.LTX25_FAST_RECIPE)
                self.assertEqual(tc.post("/v1/h3/jobs", json={"id": "0" * 32, "raw": {}}).status_code, 401)
                bad_raw = tc.post(
                    "/v1/h3/jobs",
                    headers={"X-BDUB-Token": "ltx25-test-tok"},
                    json={"id": "0" * 32, "recipe": ltx25_recipe.LTX25_FAST_RECIPE, "raw": {}},
                )
                self.assertEqual(bad_raw.status_code, 400)
                missing_asset = tc.post(
                    "/v1/h3/jobs",
                    headers={"X-BDUB-Token": "ltx25-test-tok"},
                    json={
                        "id": "1" * 32,
                        "recipe": ltx25_recipe.LTX25_FAST_RECIPE,
                        "raw": {
                            "aspect_ratio": "9:16",
                            "seconds": 5,
                            "prompt": "test",
                            "references": [{"picture": 1, "image": "assets/" + "a" * 64 + ".png"}],
                        },
                        "files": {},
                    },
                )
                self.assertEqual(missing_asset.status_code, 400)
            finally:
                if str(td_p) in sys.path:
                    sys.path.remove(str(td_p))
                for m in ("ltx25_recipe", "ltx25_worker", "ltx25_srv_test"):
                    sys.modules.pop(m, None)
                if prev_tok is None:
                    os.environ.pop("BDUB_API_TOKEN", None)
                else:
                    os.environ["BDUB_API_TOKEN"] = prev_tok


if __name__ == "__main__":
    unittest.main()
