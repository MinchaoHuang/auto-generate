"""力度层的单测：合成一个只有手在动的出拳，不需要 Studio。"""

import math
import unittest
from pathlib import Path

from animgen import r15
from animgen.datatypes import Candidate, MotionSpec
from animgen.tools import force_layer as fl
from animgen.tools import motion_ops as mo
from animgen.tools.hard_check import hard_check

KEYS = {"launch": 20, "impact": 28, "start": 6}


def punch(n=60) -> Candidate:
    """右臂从收拳到前伸，胯和脚完全不动。"""
    rot = {j: [[0.0, 0.0, 0.0] for _ in range(n)] for j in r15.JOINTS}
    for f in range(n):
        up = min(1.0, f / 14)
        s = 0.0 if f < 20 else min(1.0, (f - 20) / 8) if f <= 34 else max(0.0, 1 - (f - 34) / 14)
        rot["RightUpperArm"][f] = [up * (-0.5 + 2.0 * s), 0.0, 0.1]
        rot["RightLowerArm"][f] = [up * 2.0 * (1 - s), 0.0, 0.0]
    return Candidate("p", "test", "R15", 30, n, rot, [[0.0, 0.0, 0.0] for _ in range(n)])


class TestWarp(unittest.TestCase):
    def test_keeps_impact_and_length(self):
        k = fl.Keys(6, 17, 20, 28, 32, 46)
        w = fl.make_warp(k, 60, 4, 4)
        self.assertAlmostEqual(w.to_old(28), 28)
        self.assertAlmostEqual(w.to_old(59), 59)
        self.assertAlmostEqual(w.to_old(24), 20)  # 出手从 8 帧压到 4 帧
        for x in (3, 19, 25.5, 40):
            self.assertAlmostEqual(w.to_new(w.to_old(x)), x)

    def test_remap_plan(self):
        w = fl.make_warp(fl.Keys(6, 17, 20, 28, 32, 46), 60, 4, 4)
        plan = {"markers": [{"name": "swing", "frame": 20}, {"name": "release", "frame": 28}],
                "procedural": [{"params": {"window": {"start": 20, "peak": 28}, "weight": 0.5}}]}
        out = fl.remap(plan, w)
        self.assertEqual([m["frame"] for m in out["markers"]], [24, 28])
        self.assertEqual(out["procedural"][0]["params"], {"window": {"start": 24, "peak": 28}, "weight": 0.5})


class TestKeys(unittest.TestCase):
    def test_faster_retraction_is_not_the_strike(self):
        c = punch()
        for j in ("RightUpperArm", "RightLowerArm"):  # 收拳改成 4 帧，比 8 帧的出拳快
            c.rotations[j][34:] = [c.rotations[j][min(59, 34 + round((f - 34) * 14 / 4))] for f in range(34, 60)]
        k = fl.find_keys(c)
        self.assertLessEqual(abs(k.impact - 28), 2)
        self.assertLess(k.launch, 26)


class TestLayer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = punch()
        cls.out, cls.warp = fl.apply(cls.src, {"preset": "straight_right"}, **KEYS)

    def test_noop_is_identity(self):
        k = fl.find_keys(self.src, **KEYS)
        out = fl.layer(self.src, k, {"plant": False})
        for f in (0, 24, 59):
            a, b = mo.fk_frame(self.src, f), mo.fk_frame(out, f)
            for p in r15.JOINTS:
                self.assertLess(math.dist(a[p][1], b[p][1]), 2e-3, (p, f))

    def test_body_joins_in(self):
        k = fl.find_keys(self.src, **KEYS)
        before = fl.measure(self.src, k)
        after = fl.measure(self.out, fl.Keys(6, 17, 24, 28, 32, 46))
        self.assertLess(before["pelvis_forward"], 0.01)
        self.assertGreater(after["pelvis_forward"], 0.5)
        self.assertGreater(after["hip_vs_feet_deg"], 30)
        self.assertGreater(after["support_margin"], 0)  # 重心没有冲出前脚

    def test_front_foot_planted_during_strike(self):
        feet = [mo.fk_frame(self.out, f)["LeftFoot"][1] for f in range(20, 33)]
        self.assertLess(max(math.dist(a, feet[0]) for a in feet), 0.02)

    def test_elbow_straight_at_impact(self):
        fr = mo.fk_frame(self.out, 28)
        self.assertLess(math.degrees(mo.angle_between(fr["RightUpperArm"][0], fr["RightLowerArm"][0])), 5)

    def test_fist_ahead_and_checks_pass(self):
        fist = mo.fk_frame(self.out, 28)["RightHand"][1]
        self.assertLess(abs(fist[0]), 0.35)
        self.assertLess(fist[2], -2.5)
        th = {"joint_flip_deg": 45, "foot_slide_tol": 0.05, "contact_height": 0.08, "ground_penetration_tol": 0.05}
        spec = MotionSpec(clip="p", category="combat", text="", frames=60, start_pose=None, end_pose=None)
        _, _, res, used = fl.apply_checked(self.src, {"preset": "straight_right"},
                                           lambda c: hard_check(c, spec, th, Path("library")), **KEYS)
        self.assertTrue(res.ok, res.issues)
        self.assertLess(used, 8)  # 比原来快，翻转时自动放宽

    def test_elbow_straight_at_impact(self):
        """目标够不到时手臂完全打直：上臂和前臂对齐。"""
        p = mo.fk_frame(self.out, 28)
        self.assertLess(math.degrees(mo.angle_between(p["RightUpperArm"][0], p["RightLowerArm"][0])), 12)

    def test_own_feet_replaces_messy_footwork(self):
        """原动作出手时整个人飘起来：开了 own_feet 后前脚仍踩在地上，腿也够得到。"""
        c = punch()
        for f in range(18, 32):
            c.root[f][1] = 0.3
        out, _ = fl.apply(c, {"preset": "straight_right"}, **KEYS)
        for f in range(18, 32):
            self.assertAlmostEqual(out.foot_pos["LeftFoot"][f][1], 0.0, places=2)
        self.assertLess(out.meta["force_layer"]["leg_short"], 0.02)

    def test_source_untouched(self):
        self.assertEqual(self.src.rotations, punch().rotations)


if __name__ == "__main__":
    unittest.main()
