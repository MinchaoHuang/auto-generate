"""程序化局部编辑的保留范围、诊断与证据。"""
import copy
import json
import math
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from animgen import edits, r15
from animgen.config import REPO_ROOT, load_config
from animgen.datatypes import MotionSpec
from animgen.tools.local_edit import Edit, apply, preserved
from animgen.tools.motion_ops import fk_frame
from test_motion_ops import make


def pose(j, f):
    if j.endswith("LowerArm"):
        return [.7, 0., .03*f]
    if j.endswith("UpperLeg"):
        return [.18, 0., 0.]
    if j.endswith("LowerLeg"):
        return [-.36, 0., 0.]
    if j.endswith("Foot"):
        return [.18, 0., 0.]
    return [0., 0., 0.]


class LocalEditTest(unittest.TestCase):
    def setUp(self):
        self.spec = MotionSpec("demo", "combat", "test", frames=18, start_pose=None, end_pose=None)
        self.c = make(18, pose, lambda f: [.004*f, 0., 0.])
        self.edit = Edit("plant", "LeftFoot", (2, 15), (6, 11))
        self.cfg = load_config(REPO_ROOT/"config/animgen.fake.toml")

    def solve(self, edit):
        return apply(self.c, edit, "child", self.spec, self.cfg.hard_check, self.cfg.resolve("library_dir"))

    def test_plant_preserves_body_and_root(self):
        self.c.foot_pos = {"LeftFoot": [[1, 99, 1]]*18}
        backup = copy.deepcopy(self.c)
        child, r = self.solve(self.edit)
        self.assertTrue(r["accepted"], r.get("reason"))
        self.assertAlmostEqual(r["before"]["travel"], .02)
        self.assertLess(r["after"]["travel"], 1e-6)
        self.assertLess(r["orientation_deg"], 1e-4)
        self.assertTrue(preserved(self.c, child, self.edit))
        self.assertEqual(backup, self.c)
        for j in r15.JOINTS:
            for f in range(self.c.frames):
                if j not in self.edit.chain or f <= 2 or f >= 15:
                    self.assertEqual(child.rotations[j][f], self.c.rotations[j][f])
        child.rotations["LeftFoot"][2][0] += 1
        self.assertFalse(preserved(self.c, child, self.edit))

    def test_reach_and_offset_equivalent(self):
        for joint in ["RightHand", "LeftHand"]:
            pos = fk_frame(self.c, 8)[joint][1]
            delta = (.035, .04, 0.)
            goal = tuple(x+y for x,y in zip(pos, delta))
            absolute, r = self.solve(Edit("reach", joint, (2,15), (8,9), target=goal))
            self.assertTrue(r["accepted"], r.get("reason"))
            relative, r = self.solve(Edit("reach", joint, (2,15), (8,9), offset=delta))
            self.assertEqual(absolute.rotations, relative.rotations)
            for i in (8,9):
                self.assertLess(math.dist(fk_frame(relative, i)[joint][1], goal), .00001)

    def test_refuse_impossible_and_airborne(self):
        child, r = self.solve(Edit("reach", "RightHand", (2,15), (8,9), (100,10,4)))
        self.assertIsNone(child)
        self.assertGreater(max(f["shortfall"] for f in r["unreachable"]), 90)
        self.spec.contacts = {"LeftFoot": [[1,4]]}
        self.assertIn("接触区间", self.solve(self.edit)[1]["reason"])
        self.c.root[7][1] = .5
        self.assertIn(7, self.solve(self.edit)[1]["airborne"])

    def test_invalid_edits(self):
        for e in [Edit("reach","LeftFoot",(1,14),(4,5),(0,0,0)),
                  Edit("reach","LeftHand",(1,14),(4,5),(0,0,0),(.1,0,0)),
                  Edit("reach","LeftHand",(1,14),(4,5),(0,float("nan"),0)),
                  Edit("plant","LeftFoot",(1,14),(1,3)),
                  Edit("plant","LeftFoot",(1,18),(5,6)),
                  Edit("plant","LeftFoot",(1,16),(5,5)),
                  Edit("plant","LeftFoot",(1,16),(5,6),offset=(0,0,0))]:
            with self.assertRaises(ValueError):
                self.solve(e)

    def test_separate_versions_and_refusal(self):
        with tempfile.TemporaryDirectory() as d:
            self.cfg.pipeline["out_dir"] = d
            out = Path(d)/"demo"
            (out/"candidates").mkdir(parents=True)
            raw = json.dumps(self.c.to_dict())
            (out/"candidates/c0.json").write_text(raw)
            preview = json.dumps({"spec": self.spec.to_dict()})
            (out/"preview.json").write_text(preview)
            first = edits.run(self.cfg, "demo", "c0", self.edit)
            self.assertEqual(first, edits.run(self.cfg, "demo", "c0", self.edit))
            self.assertIn("默认骨架", Path(first["review"]).read_text())
            self.assertEqual((out/"candidates/c0.json").read_text(), raw)
            self.assertEqual((out/"preview.json").read_text(), preview)
            with self.assertRaises(ValueError):
                edits.run(self.cfg, "demo", "c0", self.edit, True)
            rejected = edits.run(self.cfg, "demo", "c0", Edit("reach","LeftHand",(2,15),(7,8),(10,0,0)))
            self.assertFalse(rejected["accepted"])
            self.assertIsNone(rejected["candidate"])
            self.assertEqual(len(list((out/"candidates").glob("*.json"))), 2)
            failed = {"Block":{"verified":False, "reason":"不可达", "before":{"travel":.5},
                               "shared":{"travel":.6}, "points":{}, "goal":[0,0,0]}}
            with patch.object(edits, "compare", return_value=failed):
                result = edits.run(self.cfg, "demo", "c0", self.edit, True)
            self.assertTrue(result["fk_accepted"])
            self.assertFalse(result["accepted"])
            self.assertIsNone(result["candidate"])
            self.assertEqual(result["variants"], {})
            self.assertNotEqual(first["report"], result["report"])
