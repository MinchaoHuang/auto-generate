"""动态试玩证据。使用合成时钟、临时目录和可选的本地 FFmpeg。"""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from animgen.play_review import _events, _frame_clock, _render, review_play


class TestPlayReview(unittest.TestCase):
    def setUp(self):
        self.pts = [0, .03, .07, .1, .3, .33, .36]
        self.meta = {"status": "completed", "creation_timestamp_ms": 1000000,
                     "timing": {"origin": "first_encoded_frame", "time_base": "1/90000"},
                     "video": {"encoded_frame_count": len(self.pts)}}
        self.rows = [{"frame_index": i, "pts": round(t * 90000)} for i, t in enumerate(self.pts)]
        self.decoded = [{"pts_time": str(t)} for t in self.pts]
        self.log = {"pass": True, "recording": {"status": "completed"},
                    "inputs": [{"key": "F", "t": 2.31}, {"key": "R", "t": 5}],
                    "steps": [{"t": 1, "name": "<before>", "state": {"now": 999}},
                              {"t": 2.4, "name": "after", "state": {"now": 1000.4}}]}

    def test_vfr_gap_and_coverage(self):
        pts = _frame_clock(self.meta, self.rows, self.decoded)
        report = _events(self.log, self.meta, pts)
        events = {e["label"]: e for e in report["events"]}
        self.assertEqual(events["F"]["frame"], 4)
        self.assertTrue(events["F"]["estimated"])
        self.assertEqual(events["F"]["window"], [1, 2, 3, 4, 5, 6])
        for label in ("<before>", "after", "R"):
            self.assertIsNone(events[label]["frame"])
        gap, = [e for e in events.values() if e["kind"] == "gap"]
        self.assertFalse(gap["estimated"])
        self.assertEqual(gap["frame"], 4)
        self.assertIn("&lt;before&gt;", _render(report))

    def test_missing_or_unstable_alignment(self):
        for now in (None, 1001):
            self.log["steps"][1]["state"]["now"] = now
            report = _events(self.log, self.meta, self.pts)
            self.assertIsNone(report["estimated_video_minus_log_s"])
            self.assertTrue(all(e["frame"] is None for e in report["events"] if e["estimated"]))

    def test_duplicate_client_samples_and_late_hit_notification(self):
        self.log["steps"][1]["state"]["client"] = {"MarkerAtF": 1000.1}
        state = {"now": 1001, "CastF": 1, "HitF": 1,
                 "client": {"CastAtF": 1000.03, "MarkerAtF": 1000.1, "HitAtF": 1000.33}}
        self.log["steps"] += [{"t": 3, "name": "again", "state": state}] * 2
        report = _events(self.log, self.meta, self.pts)
        self.assertEqual(sum(e["kind"] == "client" for e in report["events"]), 3)
        delta, = report["client_sync"]
        self.assertEqual(delta["marker_minus_hit_ms"], -230)
        self.assertTrue(any("150 ms" in w for w in report["warnings"]))
        state["CastF"] = 2
        self.assertFalse(_events(self.log, self.meta, self.pts)["client_sync"])

    def test_reject_mismatches(self):
        for rows, decoded in ((self.rows[:-1], self.decoded),
                              (self.rows, self.decoded[::-1]),
                              (self.rows, self.decoded[:1]+[{"pts_time": ".04"}]+self.decoded[2:]),
                              ([self.rows[0]]+self.rows[:-1], self.decoded)):
            with self.assertRaises(ValueError):
                _frame_clock(self.meta, rows, decoded)
        self.log["inputs"].reverse()
        with self.assertRaises(ValueError):
            _events(self.log, self.meta, self.pts)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "需要 FFmpeg")
    def test_real_frame_extraction(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, out = Path(tmp), Path(tmp) / "review"
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                            "testsrc2=size=80x48:rate=10:duration=0.7", "-c:v", "mpeg4",
                            str(source / "play.mp4")], check=True)
            for i, row in enumerate(self.rows):
                row["pts"] = i * 9000
            for name, obj in (("manifest", self.meta), ("play", self.log), ("frame_times", self.rows)):
                (source / f"{name}.json").write_text(json.dumps(obj))
            summary = review_play(source, out)
            self.assertEqual(summary["located"], 2)
            self.assertEqual(len(list(out.glob("frame-*.jpg"))), 7)
            self.assertEqual((source / "play.mp4").read_bytes(), (out / "play.mp4").read_bytes())
            self.assertTrue(Path(summary["index"]).is_file())
            with self.assertRaises(ValueError):
                review_play(source, out)
            self.rows[3]["pts"] += 1000
            (source / "frame_times.json").write_text(json.dumps(self.rows))
            with self.assertRaises(ValueError):
                review_play(source, source / "other")
            self.assertFalse((source / "other").exists())
