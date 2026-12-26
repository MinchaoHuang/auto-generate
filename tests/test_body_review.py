"""三体型动态窗口的离线测试。FakeStudio 和伪造的轨道读数均不构成实拍证据。"""
import json
import tempfile
import unittest
from pathlib import Path

from animgen.body_review import BODIES, review_bodies
from animgen.datatypes import Candidate
from animgen.tools.studio import FakeStudio


class MockCapture:
    def __init__(self, mutate=None):
        self.mutate = mutate
        self.candidate = None

    def build_keyframe_sequence(self, candidate):
        self.candidate = candidate
        return "mock"

    def capture(self, key, bodies, out_dir, *, n_frames, times, trace):
        paths = FakeStudio().capture(key, bodies, out_dir, n_frames, times=times)
        for body in bodies:
            trace[body] = dict(mode="edit", length_s=.3, requested_s=times,
                               track_s=[min(t, .299) for t in times])
        if self.mutate:
            self.mutate(trace["Block"], paths["Block"])
        return paths


class TestBodyReview(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.out, self.source = self.root / "review", self.root / "a.json"
        self.data = Candidate("A <clip> ]==]", "test", "R15", 30, 10, {}, []).to_dict()
        self.source.write_text(json.dumps(self.data))

    def test_fake_labeled_and_portable(self):
        summary = review_bodies(FakeStudio(), self.source, self.out, 0)
        self.assertEqual(summary["frames"], [0, 1, 2, 3])
        self.assertFalse(summary["clock_verified"])
        self.assertIsNone(summary["max_error_ms"])
        page = Path(summary["index"]).read_text()
        self.assertIn("不可验收", page)
        self.assertIn("&lt;clip&gt;", page)
        data = json.loads(Path(summary["report"]).read_text())
        self.assertEqual(tuple(data["images"]), BODIES)
        moved = self.out.rename(self.root / "moved")
        for images in data["images"].values():
            self.assertEqual(len(images), 4)
            for p in images:
                self.assertFalse(Path(p).is_absolute())
                self.assertTrue((moved / p).is_file())

    def test_mock_end_clamp_and_existing_output(self):
        mock = MockCapture()
        summary = review_bodies(mock, self.source, self.out, 9)
        self.assertEqual(summary["max_error_ms"], 1)
        self.assertNotIn("]==]", mock.candidate.id)
        self.assertEqual(len(mock.candidate.root), 10)
        report = json.loads(Path(summary["report"]).read_text())
        self.assertEqual(report["frames"], [6, 7, 8, 9])
        for body in BODIES:
            self.assertEqual(report["errors_ms"][body], [0, 0, 0, -1])
        with self.assertRaises(ValueError):
            review_bodies(mock, self.source, self.out, 9)
        self.assertEqual(json.loads(self.source.read_text()), self.data)

    def test_bad_trace_or_missing_output_rejected(self):
        for mutate in (lambda r, p: r["track_s"].pop(),
                       lambda r, p: r["track_s"].__setitem__(1, float("nan")),
                       lambda r, p: r["track_s"].__setitem__(2, .2),
                       lambda r, p: r.update(mode="fake"),
                       lambda r, p: r.update(length_s=.1),
                       lambda r, p: p.pop(),
                       lambda r, p: p.__setitem__(0, str(self.source))):
            with self.assertRaises(ValueError):
                review_bodies(MockCapture(mutate), self.source, self.out, 4)
            self.assertEqual(list(self.root.iterdir()), [self.source])

    def test_invalid_window_before_studio(self):
        mock = MockCapture()
        for center, radius in ((-1, 2), (10, 3), (True, 2), (1, 0), (1, 1.5)):
            with self.assertRaises(ValueError):
                review_bodies(mock, self.source, self.out, center, radius)
        self.assertIsNone(mock.candidate)
