"""Tests for Silent Fast (ai_audio=False) graph optimization in live_recipe.py."""

import unittest

import colab_h3_image
import live_recipe


class TestSilentFastAnd9AStudioRecipes(unittest.TestCase):
    def _sample_raw(self, ai_audio=True):
        return {
            "prompt": "Slow dolly shot of a calm café window",
            "aspect_ratio": "9:16",
            "seconds": 5,
            "first_frame": "assets/" + ("a" * 64) + ".png",
            "references": [],
            "ai_audio": ai_audio,
        }

    def test_default_audio_enabled_loads_audio_vae_and_decodes(self):
        graph = live_recipe.make_graph(self._sample_raw(ai_audio=True), 42, "b" * 32)
        self.assertIn("audio_vae", graph)
        self.assertIn("sound", graph)
        self.assertIn("audio", graph["movie"]["inputs"])

    def test_silent_fast_omits_audio_vae_and_audio_decode(self):
        graph = live_recipe.make_graph(self._sample_raw(ai_audio=False), 42, "c" * 32)
        self.assertNotIn("audio_vae", graph)
        self.assertNotIn("sound", graph)
        self.assertNotIn("audio", graph["movie"]["inputs"])

    def test_pi_h3_dwd_recipe_uses_2step_and_dwd_decode(self):
        graph = live_recipe.make_graph(self._sample_raw(ai_audio=False), 42, "d" * 32, recipe=live_recipe.PI_H3_DWD_RECIPE)
        self.assertEqual(graph["pi_adapter"]["class_type"], "Load LakonLab Adapter")
        self.assertEqual(graph["schedule"]["class_type"], "pi-Flow Scheduler")
        self.assertEqual(graph["schedule"]["inputs"]["min_raw_t"], 0.0)
        self.assertEqual(graph["frames"]["class_type"], "DWD Decode")
        self.assertNotIn("audio_vae", graph)

    def test_unified_notebook_whitelists_new_recipes(self):
        import unified_notebook

        self.assertIn("PI_H3_DWD_RECIPE", unified_notebook.H3_ROUTES_CODE)
        self.assertIn("H3_X2_STREAM_RECIPE", unified_notebook.H3_ROUTES_CODE)
        self.assertIn("pi-h3-dwd-v1", unified_notebook.H3_ROUTES_CODE)
        self.assertIn("h3-x2-stream-v1", unified_notebook.H3_ROUTES_CODE)

    def test_h3_x2_stream_recipe_uses_x2_vae_and_stream_save(self):
        graph = live_recipe.make_graph(self._sample_raw(ai_audio=False), 42, "e" * 32, recipe=live_recipe.H3_X2_STREAM_RECIPE)
        self.assertEqual(graph["ffn_chunk"]["class_type"], "H3X2ChunkFeedForward")
        self.assertEqual(graph["prepare_x2_vae"]["class_type"], "H3X2PrepareINT8VAE")
        self.assertEqual(graph["movie"]["class_type"], "H3X2StreamSave")
        self.assertNotIn("audio", graph["movie"]["inputs"])

    def test_h3_image_shared_encoder_graph(self):
        wf = colab_h3_image.build_h3_image_graph("Editorial portrait", ref_image_names=["ref1.png"], width=1024, height=1536)
        self.assertEqual(wf["1"]["inputs"]["unet_name"], "minimax_h3_image_pruned_w4a8.safetensors")
        self.assertEqual(wf["2"]["inputs"]["clip_name"], "qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors")
        self.assertEqual(wf["4"]["class_type"], "MiniMaxH3ImageConditioning")
        self.assertEqual(wf["4"]["inputs"]["images.image_1"], ["ref_1", 0])


if __name__ == "__main__":
    unittest.main()
