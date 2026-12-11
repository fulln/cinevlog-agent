"""
Automated smoke tests for CineVlog-Agent open-source package.
Verifies model registry, beat snapping, procedural BGM synthesis, HUD layers,
magazine cover generation, and end-to-end OpenCV + FFmpeg rendering.
"""

import os
import sys
import tempfile
import unittest
import numpy as np
from PIL import Image

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from cinevlog.auto_director import run_zero_annotation_pipeline
from cinevlog.bgm import generate_lofi_vlog_bgm, generate_upbeat_tropical_house_bgm
from cinevlog.covers import build_magazine_cover, build_triptych_cover
from cinevlog.models import MODEL_CATALOG, detect_available_backends
from cinevlog.pipeline import snap_to_beat
from cinevlog.typography import render_cinematic_hud_layers


class CineVlogSmokeTests(unittest.TestCase):
    def test_model_catalog_and_detection(self):
        self.assertGreaterEqual(len(MODEL_CATALOG), 10)
        ids = {m["id"] for m in MODEL_CATALOG}
        self.assertIn("qwen3-tts-1.7b-base@audio-cpp-q8", ids)
        self.assertIn("whisper-large-v3-turbo@ggml", ids)
        self.assertIn("procedural-numpy-synth", ids)
        avail = detect_available_backends()
        self.assertIn("ffmpeg", avail)

    def test_beat_snap_math(self):
        # At 120 BPM, 1 beat = 0.5s
        self.assertAlmostEqual(snap_to_beat(3.1, bpm=120.0, min_sec=2.0), 3.5)
        self.assertAlmostEqual(snap_to_beat(1.2, bpm=120.0, min_sec=2.5), 2.5)
        self.assertAlmostEqual(snap_to_beat(4.0, bpm=120.0, min_sec=2.0), 4.0)

    def test_procedural_bgm_generators(self):
        with tempfile.TemporaryDirectory() as tmp:
            w1 = os.path.join(tmp, "trop.wav")
            w2 = os.path.join(tmp, "lofi.wav")
            generate_upbeat_tropical_house_bgm(w1, duration_sec=3.0)
            generate_lofi_vlog_bgm(w2, duration_sec=3.0)
            self.assertTrue(os.path.isfile(w1) and os.path.getsize(w1) > 100000)
            self.assertTrue(os.path.isfile(w2) and os.path.getsize(w2) > 100000)

    def test_typography_and_covers(self):
        top, sub, chap = render_cinematic_hud_layers(
            1280, 720,
            tag_text="08:30 AM · 海岸漫步",
            sub_text="清晨第一缕阳光洒在海面上",
            en_sub_text="First morning light across the sea.",
            chapter_info=("海岸序章", "Coastal Prologue", "CHAPTER 01"),
        )
        self.assertEqual(top.shape, (720, 1280, 4))
        self.assertEqual(sub.shape, (720, 1280, 4))
        self.assertIsNotNone(chap)

        with tempfile.TemporaryDirectory() as tmp:
            dummy_img = Image.fromarray(np.full((720, 1280, 3), (60, 110, 170), dtype=np.uint8))
            c_a = os.path.join(tmp, "cover_a.jpg")
            c_b = os.path.join(tmp, "cover_b.jpg")
            build_magazine_cover(dummy_img, c_a, main_title="测试封面")
            build_triptych_cover(dummy_img, dummy_img, dummy_img, c_b, main_title="三宫格封面")
            self.assertTrue(os.path.isfile(c_a) and os.path.getsize(c_a) > 20000)
            self.assertTrue(os.path.isfile(c_b) and os.path.getsize(c_b) > 20000)

    def test_zero_annotation_broll_pipeline(self):
        import subprocess
        with tempfile.TemporaryDirectory() as tmp:
            raw_dir = os.path.join(tmp, "raw")
            work_dir = os.path.join(tmp, "work")
            os.makedirs(raw_dir, exist_ok=True)
            clip_path = os.path.join(raw_dir, "DJI_20261101090000_0001_D.mp4")
            subprocess.run(
                [
                    "ffmpeg", "-y", "-v", "error",
                    "-f", "lavfi", "-i", "testsrc=duration=2.5:size=640x360:rate=30",
                    "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-shortest", clip_path,
                ],
                check=True,
            )
            out_mp4 = os.path.join(tmp, "auto_out.mp4")
            res = run_zero_annotation_pipeline(
                footage_dir=raw_dir,
                workspace_dir=work_dir,
                out_mp4=out_mp4,
                mode="broll",
                shot_dur=1.5,
                enable_vo=False,
                title="自动成片测试",
            )
            self.assertTrue(os.path.isfile(res["output_mp4"]) and os.path.getsize(res["output_mp4"]) > 30000)
            self.assertTrue(os.path.isfile(res["cover_jpg"]) and os.path.getsize(res["cover_jpg"]) > 15000)


if __name__ == "__main__":
    unittest.main()
