"""离线 keypose 检查和手臂求解：落点要和 FK 一致，手插进头要报出来。"""

import math
import unittest
from pathlib import Path

from animgen.tools import pose_check as pc

# 第一版闪电斜劈的蓄力姿势：凭感觉写的朝向，手穿进头里
BAD_WINDUP = {"Chest": [0, 1, 0], "RightArm": [0.6, 0.45, 0.66], "RightForeArm": [0.75, 0.65, 0.05]}


class PoseCheckTest(unittest.TestCase):
    def test_idle_hands_hang_beside_the_hips(self):
        m = pc.measure(pc.keypose_candidate(pc.IDLE))
        self.assertGreater(m["LeftHand"]["torso"][0], 1.0)
        self.assertLess(m["RightHand"]["torso"][0], -1.0)
        self.assertLess(m["LeftHand"]["torso"][1], -0.5)
        self.assertAlmostEqual(m["LeftFoot"]["ground"], 0.0, delta=0.02)
        self.assertEqual(pc.pose_problems(pc.IDLE), [])

    def test_hand_through_head_is_reported(self):
        self.assertTrue(any("插进头" in p for p in pc.pose_problems(BAD_WINDUP)))

    def test_solved_arm_lands_on_target(self):
        """求解用的快速 FK 要和整副骨架的 FK 一致。"""
        for space, target, get in (("torso", [-0.1, 0.25, 1.05], pc.hand_torso), ("ground", [-1.2, 2.6, 1.0], pc.hand_ground)):
            for yaw in ({}, {"Chest": 25.0}):
                arm, err = pc.solve_arm("Right", target, pc.IDLE, yaw, space)
                got = get(pc.keypose_candidate({**pc.IDLE, **arm}, yaw), "Right")
                self.assertLess(err, 0.1)
                self.assertAlmostEqual(math.dist(got, target), err, delta=0.05)

    def test_unreachable_target_is_reported(self):
        res = pc.solve({}, right=[3.0, 0.0, 1.0])
        self.assertTrue(any("够不到" in p for p in res["problems"]))

    def test_reached_is_zero_for_the_same_pose(self):
        c = pc.keypose_candidate(BAD_WINDUP)
        self.assertTrue(all(v < 0.5 for v in pc.reached(c, 0, BAD_WINDUP).values()))

    def test_check_spec_skips_named_poses_and_duplicates(self):
        kp = {"frame": 9, "pose": BAD_WINDUP}
        spec = {"kimodo": {"variants": [{"label": "a", "keyposes": [{"frame": 0, "pose": "idle"}, kp]},
                                        {"label": "b", "keyposes": [dict(kp, mode="hands")]}]}}
        rows = pc.check_spec(spec)
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]["problems"])

    def test_hand_below_ground_is_a_warning(self):
        from animgen.datatypes import MotionSpec
        from animgen.tools.hard_check import hard_check

        bent = {**pc.IDLE, "Hips": [0, 0.1, 1], "Chest": [0, -0.6, 0.8], "LeftLeg": [0, -1, 0], "RightLeg": [0, -1, 0],
                "RightArm": [0, -1, 0], "RightForeArm": [0, -1, 0]}
        spec = MotionSpec(clip="t", category="emote", text="t", router_hint="kimodo", fps=30, frames=1)
        got = {i.check: i.severity for i in hard_check(pc.keypose_candidate(bent), spec, {}, Path("library")).issues}
        self.assertEqual(got.get("limb_penetration"), "warn")
        idle = {i.check for i in hard_check(pc.keypose_candidate(pc.IDLE), spec, {}, Path("library")).issues}
        self.assertNotIn("limb_penetration", idle)


if __name__ == "__main__":
    unittest.main()
