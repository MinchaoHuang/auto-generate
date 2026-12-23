"""从评审标签到候选复查。只用合成 R15 和模拟客户端。"""
import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from animgen import steps
from animgen.config import REPO_ROOT, load_config
from animgen.datatypes import CheckResult, Issue, MotionSpec
from animgen.tools import evidence, tempo, timeline
from animgen.tools.autofix import autofix, load_tag_table
from animgen.tools.hard_check import hard_check
from animgen.tools.motion_ops import compute_feet
from test_beats import make, smooth

LIB = REPO_ROOT / "library"
TABLE = load_tag_table(LIB)
SHIFT = {"tag": "timing_off", "frames": [18, 42], "event": 30, "to": 27}
STRIKE = {"tag": "weak_strike", "frames": [18, 42], "event": 30, "joint": "RightHand"}


class TempoTests(unittest.TestCase):
    def setUp(self):
        self.spec = MotionSpec("tempo_test", "combat", "punch", start_pose=None, end_pose=None,
                               contacts={"LeftFoot": [[24, 30]]})
        self.parent = make(60, lambda j, f: [1.55*smooth(f, 23, 30) if j == "RightUpperArm" else 0., 0., 0.],
                           meta={"kimodo_constraints": ["pose@40+yaw"], "src_window": [10, 59],
                                 "src_frames": 100, "kimodo_segments": [
                                     {"start": 10, "end": 40, "label": "strike", "prompt": "strike"},
                                     {"start": 40, "end": 70, "label": "recover", "prompt": "recover"}]})
        self.parent.foot_pos = compute_feet(self.parent)
        self.plan = {"candidate": self.parent.id, "markers": [{"name": "hit", "frame": 30}],
                     "procedural": [{"layer": "hand_reach", "params": {"target": "enemy",
                                     "window": {"start": 24, "peak": "hit", "finish": 38}}}]}

    def check(self, c):
        return hard_check(c, self.spec, {}, LIB)

    def run_tags(self, *tags, check=None, parent=None):
        return autofix(parent or self.parent, self.spec, None, check or self.check, None, TABLE, list(tags))

    def test_alignment_and_parent_preserved(self):
        orig = deepcopy(self.parent)
        child, log = self.run_tags(SHIFT)
        self.assertEqual(log["status"], "needs_review")
        self.assertEqual(self.parent, orig)
        self.assertEqual(self.spec.contacts["LeftFoot"], [[24, 30]])
        self.assertEqual(timeline.contact_spans(child, self.spec, "LeftFoot")[0][1], 27)
        self.assertEqual(evidence.planned(child)[0]["frame"], 27)
        self.assertEqual([(s["start"], s["end"]) for s in timeline.candidate_segments(child)], [(0, 27), (27, 60)])
        times = child.meta["retime"]["source_at"]
        self.assertTrue(all(.4 <= b-a <= 1.8 for a, b in zip(times, times[1:])))
        for j, tr in child.rotations.items():
            self.assertEqual(tr[27], orig.rotations[j][30])
            self.assertEqual(tr[:20], orig.rotations[j][:20])
            self.assertEqual(tr[41:], orig.rotations[j][41:])
        self.assertIn(27, evidence.plan(child, 3, "events")["frames"])
        self.assertIsNone(self.run_tags(STRIKE, parent=child)[0])
        self.assertIsNone(self.run_tags({"tag": "jitter"}, parent=child)[0])

    def test_retry_with_same_target_and_reject_collapsed_anchors(self):
        seen = []

        def check(c):
            if c.id != self.parent.id:
                seen.append(c.meta["retime"]["source_at"][27])
                if len(seen) == 1:
                    return CheckResult(c.id, False, [Issue("joint_flip", [21], "flip")])
            return self.check(c)

        child, log = self.run_tags(SHIFT, check=check)
        self.assertEqual(seen, [30, 30])
        self.assertEqual(log["status"], "needs_review")
        self.assertNotEqual(child.meta["tempo"]["selected"]["bias"], 0)
        self.spec.contacts["LeftFoot"] = [[i, i] for i in range(18, 31)]
        self.assertIsNone(self.run_tags(SHIFT)[0])

    def test_later_event_and_root_interpolation(self):
        self.parent.root = [[.0001*f, 0., 0.] for f in range(60)]
        self.parent.foot_pos = compute_feet(self.parent)
        child, _ = self.run_tags({**SHIFT, "to": 33})
        self.assertEqual(child.root[33], self.parent.root[30])
        self.assertEqual(child.root[:20], self.parent.root[:20])
        for i, t in enumerate(child.meta["retime"]["source_at"]):
            self.assertAlmostEqual(child.root[i][0], .0001*t)

    def test_strike_improves_before_event_only(self):
        child, log = self.run_tags(STRIKE)
        self.assertEqual(log["status"], "needs_review")
        t = child.meta["tempo"]
        self.assertGreaterEqual(t["selected"]["after"]["stud_s"], 1.05*t["before"]["stud_s"])
        for j, tr in child.rotations.items():
            self.assertEqual(tr[30:], self.parent.rotations[j][30:])
        self.assertEqual(child.foot_pos, compute_feet(child))
        self.assertEqual(child, self.run_tags(STRIKE)[0])

    def test_reject_ambiguous_unsafe_static_or_mixed(self):
        for tag in ({"tag": "timing_off"}, {**SHIFT, "frames": [27, 29]}, {**SHIFT, "event": True},
                    {**SHIFT, "to": 21}, {**SHIFT, "to": 30}, {**STRIKE, "joint": "Foot"},
                    {**STRIKE, "joint": "LeftHand"}, {**STRIKE, "frames": "18,42"}):
            with self.subTest(tag=tag):
                self.assertEqual(self.run_tags(tag)[1]["status"], "rejected")
        for other in (STRIKE, {"tag": "wrong_action"}, {"tag": "jitter"}):
            self.assertIsNone(self.run_tags(SHIFT, other)[0])
        self.assertIsNone(self.run_tags(SHIFT, parent=make(60))[0])

    def test_hard_failure_warning_and_path_regression(self):
        for severity in ("error", "warn", "path"):
            def check(c):
                if c.id == self.parent.id:
                    return self.check(c)
                if severity == "path":
                    c.foot_pos["LeftFoot"][25][0] += .1
                    return CheckResult(c.id, True)
                return CheckResult(c.id, severity != "error", [Issue("foot_slide", [20, 27], "LeftFoot", severity)])
            self.assertIsNone(self.run_tags(SHIFT, check=check)[0])

    def test_draft_keeps_references_and_rejects_collisions(self):
        child, _ = self.run_tags(SHIFT)
        draft = tempo.vfx_draft(self.plan, child)
        self.assertEqual(draft["candidate"], child.id)
        win = draft["procedural"][0]["params"]["window"]
        self.assertEqual(win["peak"], "hit")
        self.assertEqual(win["start"], timeline.mapped_frame(child, 24))
        self.assertEqual(draft["markers"][0]["frame"], 27)
        self.assertEqual(self.plan["markers"][0]["frame"], 30)
        with self.assertRaises(ValueError):
            tempo.vfx_draft({**self.plan, "candidate": "other"}, child)
        inv = child.meta["retime"]["old_to_new"]
        i = next(i for i, v in enumerate(inv[1:]) if inv[i] == v)
        self.plan["markers"] = [{"frame": i}, {"frame": i+1}]
        with self.assertRaises(ValueError):
            tempo.vfx_draft(self.plan, child)

    def test_steps_autofix_fresh_review(self):
        cfg = load_config(REPO_ROOT / "config/animgen.fake.toml")
        with tempfile.TemporaryDirectory() as base, patch.object(steps, "contact_sheet", return_value=None):
            cfg.pipeline["out_dir"] = base
            out = Path(base) / self.spec.clip
            cid = self.parent.id
            steps._dump(out / "preview.json", {"spec": self.spec.to_dict(), "generator": "fake",
                        "timing": {}, "candidates": {cid: {}}})
            original = out / "candidates" / f"{cid}.json"
            steps._dump(original, self.parent.to_dict())
            steps._dump(out / "vfx.json", self.plan)
            steps._dump(out / "reviews.json", {"reviews": [{"candidate_id": cid, "score": .7, "tags": [SHIFT]}]})
            result = steps.autofix(cfg, self.spec.clip, verbose=False)
            child, = result["candidates"]
            self.assertNotEqual(child, cid)
            self.assertEqual(json.loads(original.read_text()), self.parent.to_dict())
            self.assertEqual(json.loads((out / "vfx.json").read_text()), self.plan)
            draft = json.loads((out / "vfx_drafts" / f"{child}.json").read_text())
            self.assertEqual(draft["markers"][0]["frame"], 27)
            task = (out / "critic_task.md").read_text()
            self.assertIn("原第 30 帧姿势现在位于第 27 帧", task)
            self.assertIn("[0, 27, 59]", task)
            with self.assertRaisesRegex(SystemExit, "漏了候选"):
                steps.rank(cfg, self.spec.clip)
            steps._dump(out / "picked.json", {"picked": child})
            with self.assertRaisesRegex(SystemExit, "变速前"):
                steps.vfx(cfg, self.spec.clip)
