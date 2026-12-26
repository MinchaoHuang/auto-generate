"""只使用合成 R15 数据，逐项检查手腕返工能做和不能做的改动。"""
import hashlib
import json
import math
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from animgen.datatypes import Candidate, MotionSpec
from animgen.dynamic_fix import propose, repair_motion
from animgen.dynamic_review import inspect_motion


def wrist(degrees=40, joint="RightHand"):
    values = [[0, 0, math.radians(degrees if i == 3 else 0)] for i in range(7)]
    return Candidate("sample", "test", "R15", 30, 7, {joint: values}, [])


def spec(**kw):
    return MotionSpec("sample", "test", "", start_pose=None, end_pose=None, frames=7, **kw)


class WristTest(unittest.TestCase):
    def rejected(self, c, holds=None, goal=None):
        before = c.to_dict()
        trial, r = propose(c, holds or [], goal)
        self.assertFalse(r["accepted"])
        self.assertIsNone(trial)
        self.assertTrue(r["reasons"])
        self.assertEqual(c.to_dict(), before)
        return r

    def test_slerp_across_pi_matches_short_arc(self):
        c = wrist(joint="LeftHand")
        for i, row in enumerate(c.rotations["LeftHand"]):
            row[2] = math.radians(110 if i == 3 else 179 if i < 3 else -179)
        original = c.to_dict()
        trial, report = propose(c, [])
        self.assertTrue(report["accepted"])
        self.assertEqual(c.to_dict(), original)
        self.assertTrue(report["checks"]["only_target_changed"])
        self.assertAlmostEqual(abs(trial.rotations["LeftHand"][3][2]), math.pi)
        self.assertNotEqual(c.id, trial.id)
        self.assertFalse(report["checks"]["hard_before"]["ok"])
        self.assertTrue(report["checks"]["hard_after"]["ok"])
        self.assertEqual(report["checks"]["review_count_after"], 0)
        self.assertEqual(trial.foot_pos, {})

    def test_no_signal_unsupported_ambiguous_and_fast(self):
        for c in [wrist(0), wrist(19), wrist(150), wrist(joint="RightUpperArm")]:
            self.rejected(c)
        c = wrist()
        c.rotations["RightHand"][5][2] = math.radians(-40)
        self.rejected(c)
        c = wrist()
        c.rotations["RightHand"][4][2] = math.radians(10)
        self.rejected(c)
        c = wrist()
        c.rotations["RightUpperArm"] = [[.3*i, 0, 0] for i in range(7)]
        self.rejected(c)
        c = wrist()
        c.rotations["RightHand"] = c.rotations["RightHand"][2:]+[[0,0,0]]*2
        self.rejected(c)

    def test_protect_holds_contacts_cues_and_mapped_constraints(self):
        hold = dict(joint="RightHand", start=3, end=3, min_y=-1)
        self.rejected(wrist(), [hold])
        for goal in [spec(palm_holds=[hold]), spec(contacts={"RightHand": [[2, 4]]}),
                     spec(keyframes=[{"frame": 3}]), spec(vfx=[{"frame": 4}]),
                     spec(kimodo={"variants": [{"keyposes": [{"frame": 2}]}]})]:
            self.rejected(wrist(), goal=goal)
        c = wrist()
        c.meta = {"kimodo_constraints": ["fullbody:idle@24"], "src_window": [20, 12],
                  "retime": {"old_to_new": [0, 1, 3, 3, 4, 5, 6]}}
        self.rejected(c)
        c.meta["src_window"] = [20, 32]
        self.rejected(c)
        c.meta["kimodo_constraints"] = ["unknown"]
        self.rejected(c)

    def test_rollback_on_new_dynamic_event(self):
        c = wrist()
        fresh = inspect_motion(wrist(0), [])
        fresh["events"].append({"level": "review"})
        with patch("animgen.dynamic_fix.inspect_motion", side_effect=[inspect_motion(c, []), fresh]):
            r = self.rejected(c)
        self.assertEqual(r["checks"]["review_count_after"], 1)
        self.assertIsNotNone(r["after"])

    def test_unrecognized_detector_is_not_an_edit_instruction(self):
        c = wrist()
        report = inspect_motion(c, [])
        for event in report["events"]:
            event["detector"] = "unvalidated"
        with patch("animgen.dynamic_fix.inspect_motion", return_value=report):
            result = self.rejected(c)
        self.assertIsNone(result["after"])
        self.assertEqual(result["edits"], [])

    def test_files_hashes_replay_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as td:
            source, goal, out = (Path(td)/name for name in ("source.json", "goal.json", "out"))
            source.write_text(json.dumps(wrist(25).to_dict()))
            goal.write_text(json.dumps(spec().to_dict()))
            fingerprint = hashlib.sha256(source.read_bytes()).hexdigest()
            result = repair_motion(source, out, [], goal)
            record = json.loads(Path(result["report"]).read_text())
            self.assertEqual(record["source_sha256"], fingerprint)
            self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), fingerprint)
            trial = Path(result["candidate"]).read_bytes()
            self.assertEqual(result["candidate_sha256"], hashlib.sha256(trial).hexdigest())
            self.assertTrue(result["checks"]["has_spec"])
            self.assertIn("sample_wrist", Path(result["index"]).read_text())
            with self.assertRaises(ValueError):
                repair_motion(source, out, [])

    def test_recheck_ignores_stale_foot_cache_and_withholds_bad_candidate(self):
        with tempfile.TemporaryDirectory() as td:
            source, out = Path(td)/"source.json", Path(td)/"bad"
            c = wrist()
            c.root = [[0, -.5, 0] for _ in range(7)]
            c.foot_pos = {"LeftFoot": [[0, 0, 0]]*7}
            source.write_text(json.dumps(c.to_dict()))
            result = repair_motion(source, out, [])
            self.assertFalse(result["accepted"])
            self.assertIsNone(result["candidate"])
            self.assertFalse((out/"candidate.json").exists())
            self.assertFalse(result["checks"]["hard_after"]["ok"])
            self.assertTrue(result["checks"]["same_hard_errors"])
            self.assertIn("已撤回", Path(result["index"]).read_text())
