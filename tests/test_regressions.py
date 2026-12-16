import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cinevlog.models.music import generate_music_track
from cinevlog.models.tts import synthesize_speech
from cinevlog.pipeline import _build_vo_timeline, snap_to_beat
from cinevlog.scanner import scan_footage_directory
from cinevlog.auto_director import build_zero_annotation_edl


class RegressionTests(unittest.TestCase):
    def test_grouped_voiceover_is_mixed_once(self):
        timeline = _build_vo_timeline(
            [
                {"vo": "vo_1", "vo_group": "g1", "dur": 2.0},
                {"vo": "vo_1", "vo_group": "g1", "dur": 2.0},
                {"vo": "vo_2", "vo_group": "g2", "dur": 2.0},
            ],
            {"vo_1": 1.5, "vo_2": 1.0},
            {"vo_1": "/tmp/vo1.wav", "vo_2": "/tmp/vo2.wav"},
        )
        self.assertEqual([item["id"] for item in timeline], ["vo_1", "vo_2"])
        self.assertEqual([item["start_sec"] for item in timeline], [0.15, 4.15])

        repeated = _build_vo_timeline(
            [
                {"vo": "vo_1", "vo_group": "g1", "dur": 1.0},
                {"dur": 1.0},
                {"vo": "vo_1", "vo_group": "g1", "dur": 1.0},
            ],
            {"vo_1": 1.5},
            {"vo_1": "/tmp/vo1.wav"},
        )
        self.assertEqual([item["start_sec"] for item in repeated], [0.15, 2.15])

    def test_auto_director_rejects_missing_day(self):
        with self.assertRaisesRegex(ValueError, "Day 2 was not found"):
            build_zero_annotation_edl(
                {"days": [{"day": 1, "clips": []}]},
                day=2,
                mode="broll",
            )

    def test_snap_to_beat_rejects_invalid_bpm(self):
        with self.assertRaises(ValueError):
            snap_to_beat(2.0, bpm=0)
        with self.assertRaises(ValueError):
            snap_to_beat(2.0, bpm=-1)

    def test_music_generation_uses_requested_bpm(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = generate_music_track(
                os.path.join(tmp, "custom.wav"),
                duration_sec=0.25,
                style="tropical_120bpm",
                bpm=100.0,
            )
            self.assertEqual(result["bpm"], 100.0)
            self.assertTrue(os.path.isfile(result["wav"]))

    def test_rescan_preserves_annotations_and_unique_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "raw"
            workspace = Path(tmp) / "workspace"
            raw.mkdir()
            for name in (
                "DJI_20260101000000_0001_D.mp4",
                "DJI_20260102000000_0001_D.mp4",
            ):
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-v", "error",
                        "-f", "lavfi", "-i", "testsrc=duration=0.4:size=160x90:rate=10",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", str(raw / name),
                    ],
                    check=True,
                )
            (raw / "corrupt.mp4").write_bytes(b"not a video")

            first = scan_footage_directory(str(raw), str(workspace), "Test")
            self.assertEqual(sum(len(day["clips"]) for day in first["days"]), 2)
            ids = [clip["id"] for day in first["days"] for clip in day["clips"]]
            self.assertEqual(len(ids), len(set(ids)))
            self.assertEqual(len(ids), 2)

            first["days"][0]["clips"][0]["id"] = "../../legacy-id"
            first["days"][0]["title"] = "用户标题"
            first["days"][0]["summary"] = "用户总结"
            first["days"][0]["clips"][0].update(
                {"userDesc": "保留这段", "inPoint": "00:01", "outPoint": "00:02", "keep": False}
            )
            with open(workspace / "roadmap.json", "w", encoding="utf-8") as f:
                json.dump(first, f, ensure_ascii=False)

            second = scan_footage_directory(str(raw), str(workspace), "Test")
            day = second["days"][0]
            clip = next(c for c in day["clips"] if c["fileName"].startswith("DJI_20260101"))
            self.assertEqual(day["title"], "用户标题")
            self.assertEqual(day["summary"], "用户总结")
            self.assertEqual(clip["userDesc"], "保留这段")
            self.assertEqual(clip["inPoint"], "00:01")
            self.assertEqual(clip["outPoint"], "00:02")
            self.assertEqual(clip["id"], "../../legacy-id")
            self.assertFalse(clip["keep"])
            thumb_path = (workspace / clip["thumb"].lstrip("/")).resolve()
            self.assertTrue(thumb_path.is_relative_to((workspace / "thumbs").resolve()))

    def test_rescan_reserves_existing_id_before_earlier_new_clip(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "raw"
            workspace = Path(tmp) / "workspace"
            raw.mkdir()

            def make_clip(name, color):
                subprocess.run(
                    ["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                     "-i", f"color={color}:s=160x90:d=0.5",
                     "-c:v", "libx264", str(raw / name)],
                    check=True,
                )

            old = "DJI_20260102000000_0001_D.mp4"
            new = "DJI_20260101000000_0001_D.mp4"
            make_clip(old, "blue")
            first = scan_footage_directory(str(raw), str(workspace), "Test")
            clip = first["days"][0]["clips"][0]
            original_id = clip["id"]
            clip["userDesc"] = "原有剪辑备注"
            with open(workspace / "roadmap.json", "w", encoding="utf-8") as f:
                json.dump(first, f)

            make_clip(new, "red")
            second = scan_footage_directory(str(raw), str(workspace), "Test")
            by_id = {c["id"]: c for d in second["days"] for c in d["clips"]}
            self.assertEqual(len(by_id), 2)
            self.assertEqual(by_id[original_id]["sourceFile"], str(raw / old))
            self.assertEqual(by_id[original_id]["userDesc"], "原有剪辑备注")

    def test_tts_cache_is_invalidated_by_text(self):
        calls = []

        def fake_edge_tts(text, out_wav, voice="zh-CN-YunxiNeural"):
            calls.append((text, voice))
            Path(out_wav).write_bytes(b"x" * 2048)
            return {"wav": os.path.abspath(out_wav), "duration": 1.0, "backend": "edge-tts", "voice": voice}

        with tempfile.TemporaryDirectory() as tmp, patch(
            "cinevlog.models.tts._synthesize_edge_tts", side_effect=fake_edge_tts
        ), patch("cinevlog.models.tts.get_audio_duration", return_value=1.0):
            out = os.path.join(tmp, "voice.wav")
            synthesize_speech("第一句", out, backend="edge-tts")
            cached = synthesize_speech("第一句", out, backend="edge-tts")
            changed = synthesize_speech("第二句", out, backend="edge-tts")

        self.assertEqual(cached["backend"], "cached")
        self.assertEqual(changed["backend"], "edge-tts")
        self.assertEqual([text for text, _voice in calls], ["第一句", "第二句"])


if __name__ == "__main__":
    unittest.main()
