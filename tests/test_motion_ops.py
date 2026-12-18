"""motion_ops（FK、裁剪、过渡、抬根）和新硬指标的单测，用合成数据，不需要 Studio 或 Mixamo 文件。"""

import math
import unittest

from animgen import r15
from animgen.datatypes import Candidate, MotionSpec
from animgen.tools import motion_ops as mo
from animgen.tools.hard_check import auto_contacts, hard_check


def make(frames, fn=lambda j, f: [0.0, 0.0, 0.0], root=lambda f: [0.0, 0.0, 0.0]):
    return Candidate("c0", "test", "R15", 30, frames, {j: [fn(j, f) for f in range(frames)] for j in r15.JOINTS},
                     [root(f) for f in range(frames)])


class TestFK(unittest.TestCase):
    def test_rest_feet_on_ground(self):
        feet = mo.compute_feet(make(1))
        for f in r15.FEET:
            self.assertAlmostEqual(feet[f][0][1], 0.0, places=3)

    def test_root_drop_sinks_feet(self):
        feet = mo.compute_feet(make(1, root=lambda f: [0, -0.3, 0]))
        self.assertAlmostEqual(feet["LeftFoot"][0][1], -0.3, places=3)

    def test_quat_roundtrip(self):
        e = [0.3, -0.7, 1.1]
        from animgen.tools.mixamo import euler_xyz
        back = euler_xyz(mo.q_to_m(mo.m_to_q(mo.euler_m(e))))
        for a, b in zip(e, back):
            self.assertAlmostEqual(a, b, places=5)


class TestConform(unittest.TestCase):
    def test_auto_window_picks_motion(self):
        # 0–49 静止，50–109 右臂摆动，110–149 静止 → 应该裁到摆动那段附近
        def fn(j, f):
            return [math.sin(f / 3.0), 0, 0] if j == "RightUpperArm" and 50 <= f < 110 else [0, 0, 0]
        c = mo.conform(make(150, fn), MotionSpec(clip="t", category="c", text="", frames=60), {})
        self.assertEqual(c.frames, 60)
        self.assertIn("自动裁剪", c.meta["conform"])
        start = int(c.meta["conform"].split()[1].split("–")[0])
        self.assertTrue(40 <= start <= 60, start)

    def test_short_clip_is_stretched(self):
        c = mo.conform(make(55), MotionSpec(clip="t", category="c", text="", frames=60), {})
        self.assertEqual(c.frames, 60)
        self.assertIn("变速", c.meta["conform"])

    def test_blend_hits_pose_at_ends(self):
        pose = {j: [0.2, 0.0, 0.0] for j in r15.JOINTS}
        spec = MotionSpec(clip="t", category="c", text="", frames=60, conform={"bake_transitions": True})
        c = mo.conform(make(60, lambda j, f: [0.0, 0.5, 0.0]), spec,
                       {"start": pose, "end": pose, "start_root": [0, -0.1, 0], "end_root": [0, -0.1, 0]})
        for f in (0, 59):
            self.assertLess(mo.angle_between(mo.euler_m(c.rotations["Head"][f]), mo.euler_m([0.2, 0, 0])), 1e-3)
        self.assertGreater(mo.angle_between(mo.euler_m(c.rotations["Head"][30]), mo.euler_m([0.2, 0, 0])), 0.3)

    def test_default_no_bake_gives_fade(self):
        pose = {j: [0.0, 0.0, 0.0] for j in r15.JOINTS}
        c = mo.conform(make(60, lambda j, f: [0.0, 1.0, 0.0]), MotionSpec(clip="t", category="c", text="", frames=60),
                       {"start": pose, "end": pose})
        self.assertAlmostEqual(c.rotations["Head"][0][1], 1.0, places=4)  # 首帧没被改
        self.assertGreater(c.meta["fade"]["in"], 0.2)

    def test_ground_fix_lifts_only_penetration(self):
        c = make(30, root=lambda f: [0, -0.2 if 10 <= f < 20 else 0.5, 0])
        lift = mo.ground_fix(c)
        self.assertAlmostEqual(lift, 0.2, places=3)
        self.assertAlmostEqual(c.root[5][1], 0.5)  # 腾空帧不动
        self.assertGreaterEqual(min(c.foot_pos["LeftFoot"][f][1] for f in range(30)), -1e-6)


class TestHardCheck(unittest.TestCase):
    th = {"ground_penetration_tol": 0.05, "contact_height": 0.08, "joint_flip_deg": 45, "foot_slide_tol": 0.05}

    def spec(self):
        return MotionSpec(clip="t", category="c", text="", frames=30, start_pose=None, end_pose=None)

    def test_clean_passes(self):
        from pathlib import Path
        r = hard_check(make(30), self.spec(), self.th, Path("library"))
        self.assertTrue(r.ok, r.issues)

    def test_penetration_and_flip(self):
        from pathlib import Path
        c = make(30, lambda j, f: [0, 0, 2.0] if j == "LeftLowerArm" and f >= 15 else [0, 0, 0],
                 root=lambda f: [0, -0.2, 0])
        r = hard_check(c, self.spec(), self.th, Path("library"))
        kinds = {i.check for i in r.issues}
        self.assertIn("ground_penetration", kinds)
        self.assertIn("joint_flip", kinds)
        self.assertFalse(r.ok)

    def test_auto_contact_slide_warns(self):
        from pathlib import Path
        c = make(30, root=lambda f: [f * 0.05, 0, 0])  # 整个人平移，脚贴地滑
        r = hard_check(c, self.spec(), self.th, Path("library"))
        slides = [i for i in r.issues if i.check == "foot_slide"]
        self.assertTrue(slides)
        self.assertEqual(slides[0].severity, "warn")

    def test_auto_contacts(self):
        pos = [[0, 0.0, 0]] * 5 + [[0, 0.5, 0]] * 3 + [[0, 0.01, 0]] * 2
        self.assertEqual(auto_contacts(pos, 0.08), [[0, 4]])


if __name__ == "__main__":
    unittest.main()
