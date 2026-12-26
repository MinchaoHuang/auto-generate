"""接触诊断、两步撤回，及离线与 Studio 间的交付边界。"""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from animgen.config import load_config
from animgen.contact_review import neutral, plan, run
from animgen.datatypes import Candidate
from animgen.tools.motion_ops import compute_feet


def clip(wrist=True, depth=.1):
    hand = [[0., 0., .6 if wrist and i == 5 else 0.] for i in range(11)]
    c = Candidate("pair", "test", "R15", 30, 11, {"RightHand": hand},
                  [[0, -depth, 0] for _ in hand])
    c.foot_pos = {"LeftFoot": [[0, 0, 0]] * 11}
    return c


class ContactTest(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.source = Path(temp.name)/"clip.json"
        self.source.write_text(json.dumps(clip().to_dict()))
        self.out = Path(temp.name)/"trial"

    def test_two_steps_and_stale_cache(self):
        c = clip()
        original = c.to_dict()
        fixed, report = plan(c, None, self.cfg, True)
        self.assertTrue(report["accepted"], report["reasons"])
        self.assertEqual(c.to_dict(), original)
        self.assertEqual(report["before"]["support"]["penetrating_frames"], 11)
        self.assertEqual(report["after"]["support"]["penetrating_frames"], 0)
        self.assertEqual(fixed.foot_pos, compute_feet(fixed))
        self.assertEqual(fixed.rotations, clip(False).rotations)
        self.assertEqual(report["wrist"]["edits"][0]["frame"], 5)
        self.assertEqual(fixed.root, clip(depth=0).root)

    def test_one_step_only_with_no_other_defects(self):
        for c, wrist in [(clip(), False), (clip(False), True), (clip(False, .38), False),
                         (clip(True, .01), True)]:
            fixed, report = plan(c, None, self.cfg, wrist)
            self.assertIsNone(fixed)
            self.assertTrue(report["reasons"])
        c = clip(False)
        spec = neutral(c)
        self.assertIsNotNone(plan(c, spec, self.cfg)[0])
        spec.contacts = {"RightHand": [[3, 6]]}
        self.assertIsNone(plan(c, spec, self.cfg)[0])
        spec.frames += 1
        with self.assertRaises(ValueError):
            plan(c, spec, self.cfg)

    def test_rollback_keeps_report_only(self):
        original = self.source.read_bytes()
        result = run(self.cfg, self.source, self.out)
        self.assertFalse(result["accepted"])
        self.assertFalse((self.out/"candidate.json").exists())
        self.assertEqual(self.source.read_bytes(), original)
        self.assertIn("已撤回", (self.out/"index.html").read_text())
        self.assertIn("contact", json.loads((self.out/"report.json").read_bytes())["before"]["replay"])
        with self.assertRaises(ValueError):
            run(self.cfg, self.source, self.out, wrist=True)

    def stub(self, passed, bad_hash=False):
        def compare(settings, name, source, fixed, folder, frame, radius):
            folder.mkdir()
            data = dict(frame=frame, frames=list(range(frame, frame+radius+1)),
                        verdict=dict(accepted=passed, reasons=[] if passed else ["双脚离地"]),
                        source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                        fixed_sha256="" if bad_hash else hashlib.sha256(fixed.read_bytes()).hexdigest())
            (folder/"report.json").write_text(json.dumps(data))
        return patch("animgen.ground_studio.compare_studio", side_effect=compare)

    def test_studio_veto_and_accept(self):
        for passed in (False, True):
            out = self.out/str(passed)
            with self.stub(passed):
                result = run(self.cfg, self.source, out, wrist=True, studio_name="lab")
            self.assertIs(result["accepted"], passed)
            self.assertEqual((out/"candidate.json").exists(), passed)
            self.assertTrue((out/"studio/report.json").exists())
            self.assertEqual(result["reasons"], [] if passed else ["双脚离地"])

    def test_mismatched_readback_leaves_no_partial_candidate(self):
        with self.stub(True, bad_hash=True), self.assertRaises(ValueError):
            run(self.cfg, self.source, self.out, wrist=True, studio_name="lab")
        self.assertFalse(self.out.exists())

    def test_retry_needs_fresh_measurement_and_preserves_wrist(self):
        def compare(settings, name, source, fixed, folder, frame, radius):
            folder.mkdir()
            frames = list(range(0, radius+1))
            data = dict(frame=frame, frames=frames,
                        verdict=dict(accepted=radius == 4, reasons=[] if radius == 4 else ["失去支撑"]),
                        source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                        fixed_sha256=hashlib.sha256(fixed.read_bytes()).hexdigest(),
                        lift_estimate=dict(infeasible_frames=[], frames=[
                            dict(frame=f, min_lift=.074, max_lift=.09) for f in frames]))
            (folder/"report.json").write_text(json.dumps(data))
        with self.assertRaises(ValueError):
            run(self.cfg, self.source, self.out, wrist=True, retry=True)
        with patch("animgen.ground_studio.compare_studio", side_effect=compare) as check:
            result = run(self.cfg, self.source, self.out, wrist=True, studio_name="lab", retry=True)
        self.assertTrue(result["accepted"], result["reasons"])
        self.assertEqual(check.call_count, 2)
        self.assertTrue((self.out/"studio-first/report.json").exists())
        fixed = Candidate(**json.loads((self.out/"candidate.json").read_bytes()))
        self.assertEqual(fixed.rotations, clip(False).rotations)
        self.assertAlmostEqual(fixed.root[3][1], -.012)
        self.assertEqual(fixed.root[4:], clip(depth=0).root[4:])

    def test_no_intersection_does_not_retry(self):
        from animgen.tools.ground_repair import refine
        c = clip()
        trial, report = plan(c, None, self.cfg, True)
        result, why = refine(c, trial, report["ground"], {"infeasible_frames": [2]}, {})
        self.assertIsNone(result)
        self.assertIn("没有交集", why["reasons"][0])
