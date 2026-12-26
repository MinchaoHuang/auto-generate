"""局部根高度补偿。全部为合成轨迹，不依赖 Studio。"""
import copy
import unittest

from animgen.datatypes import Candidate, MotionSpec
from animgen.tools.ground_repair import solve
from animgen.tools.motion_ops import compute_feet, ground_fix


def motion(depths):
    root = [[i*.01, -d, -i*.02] for i, d in enumerate(depths)]
    return Candidate("sample", "test", "R15", 30, len(root), {}, root)


def goal(c, **kwargs):
    return MotionSpec(c.id, "review", "", frames=c.frames, **kwargs)


class GroundRepairTest(unittest.TestCase):
    def reject(self, c, spec=None, **limits):
        original = c.to_dict()
        trial, info = solve(c, spec or goal(c), limits)
        self.assertIsNone(trial)
        self.assertTrue(info["reasons"])
        self.assertEqual((info["max_lift"], info["changed_frames"]), (0., []))
        self.assertEqual(original, c.to_dict())
        return info

    def test_arc_and_unrelated_errors(self):
        c = motion([0, 0, .01, .035, .08, .12, .08, .035, .01, 0, 0])
        # 手腕自身有翻转，脚底缓存也过期。外层验收可以继续局部修腕。
        c.rotations["RightHand"] = [[0., 0., 2. if i == 5 else 0.] for i in range(c.frames)]
        c.foot_pos = {"RightFoot": [[0., 4., 0.]]*c.frames}
        original = c.to_dict()
        trial, info = solve(c, goal(c), {})
        self.assertFalse(info["reasons"])
        self.assertEqual(c.to_dict(), original)
        self.assertEqual(info["penetration_frames"], [4, 5, 6])
        self.assertEqual(info["changed_frames"], list(range(2, 9)))
        self.assertEqual(info["max_lift"], .12)
        self.assertEqual(info["increments"], info["increments"][::-1])
        self.assertEqual(trial.rotations, c.rotations)
        self.assertEqual(trial.foot_pos, compute_feet(trial))
        for i, (a, b) in enumerate(zip(c.root, trial.root)):
            self.assertEqual(a[::2], b[::2])
            self.assertGreaterEqual(b[1], a[1])
            self.assertLessEqual(b[1], 1e-6)
            if i not in info["changed_frames"]:
                self.assertEqual(a, b)

    def test_single_frame_spike_no_collateral_lift_or_flight_change(self):
        c = motion([0, 0, 0, 0, .2, 0, 0, -.3, 0])
        baseline = copy.deepcopy(c)
        ground_fix(baseline)
        self.assertGreater(baseline.root[3][1], .08)  # 原滑动最大值把相邻支撑帧抬离地面。
        self.assertGreater(baseline.root[7][1], c.root[7][1])
        trial, info = solve(c, goal(c), {})
        self.assertEqual(info["changed_frames"], [4])
        self.assertEqual(info["method"], "full")
        self.assertEqual(trial.root[4][1], 0)
        self.assertEqual(trial.root[7], c.root[7])
        self.assertLess(info["second_diff_y"]["after"], info["second_diff_y"]["before"])

    def test_do_not_raise_other_support_foot(self):
        c = motion([0, 0, .1, 0, 0])
        c.rotations["LeftUpperLeg"] = [[.6 if i == 2 else 0., 0., 0.] for i in range(c.frames)]
        self.assertLess(abs(compute_feet(c)["LeftFoot"][2][1]), .001)
        info = self.reject(c)
        self.assertIn("LeftFoot", info["reasons"][0])
        self.assertGreater(info["infeasible"]["min_lift"], info["infeasible"]["max_lift"])

    def test_constrained_lift_preserves_opposite_support(self):
        c = motion([0, 0, .06, .06, .06, 0, 0])
        c.rotations["LeftUpperLeg"] = [[.53 if 2 <= i <= 4 else 0., 0., 0.] for i in range(c.frames)]
        original = c.to_dict()
        trial, info = solve(c, goal(c), {})
        self.assertEqual(info["method"], "constrained")
        self.assertIn("LeftFoot", info["full_reasons"][0])
        self.assertEqual(c.to_dict(), original)
        self.assertEqual(info["changed_frames"], [2, 3, 4])
        self.assertEqual(info["increments"], info["increments"][::-1])
        self.assertLess(info["max_lift"], .06)
        for i in info["changed_frames"]:
            self.assertLessEqual(trial.foot_pos["LeftFoot"][i][1], .03)
            self.assertGreaterEqual(trial.foot_pos["RightFoot"][i][1], -.03)
        self.assertEqual(info["second_diff_y"]["violations"], [])
        self.reject(c, ground_penetration_tol=.02)

    def test_constrained_lift_respects_contact_tolerance(self):
        c = motion([0, 0, .06, 0, 0])
        c.rotations["LeftUpperLeg"] = [[.6 if i == 2 else 0., 0., 0.] for i in range(c.frames)]
        trial, info = solve(c, goal(c), {})
        self.assertEqual(info["method"], "constrained")
        self.assertLess(trial.foot_pos["LeftFoot"][2][1], .08)
        self.assertGreaterEqual(trial.foot_pos["RightFoot"][2][1], -.03)
        self.reject(c, contact_height=.06)

    def test_no_need_too_deep_and_unreliable_timebase(self):
        self.reject(motion([0, .05, 0]))
        self.reject(motion([0, .31, 0]))
        self.reject(motion([0, .09, 0]), max_lift=.08)
        c = motion([0, .1, 0])
        self.reject(c, goal(c, loop=True))
        self.reject(c, MotionSpec(c.id, "flight", "", frames=3))
        self.reject(c, goal(c, fps=60))

    def test_contact_and_mapped_constraints(self):
        c = motion([0, 0, 0, .1, 0, 0, 0])
        for kw in (dict(keyframes=[{"frame": 3}]), dict(vfx=[{"frame": 3}]),
                   dict(contacts={"RightHand": [[1, 3]]}), dict(kimodo={"keyposes": [{"frame": 3}]})):
            self.reject(c, goal(c, **kw))
        c.meta = {"local_edit": {"op": "reach", "hold": [3, 4]}}
        self.reject(c)
        c.meta = {"kimodo_constraints": ["fullbody:idle@22"], "src_window": [20, 6],
                  "retime": {"old_to_new": [0, 1, 3, 3, 4, 5, 6]}}
        self.reject(c)
        c.meta["src_window"] = [20, 26]
        self.reject(c)

    def test_protected_transition_and_unrelated_tiny_penetration(self):
        c = motion([0, .006, 0, .01, .03, .1, .03, .01, 0])
        trial, info = solve(c, goal(c, contacts={"LeftHand": [[4, 4]]}), {})
        self.assertEqual(info["changed_frames"], [5, 6, 7])
        self.assertEqual(c.root[1], trial.root[1])
        self.assertEqual(c.root[4], trial.root[4])

    def test_new_sharp_root_peak_rejected(self):
        # 两脚同时倾斜使包围盒底部突然下降，原根轨迹静止，不应把它改成弹跳。
        c = motion([0]*7)
        for side in ("LeftFoot", "RightFoot"):
            c.rotations[side] = [[.35 if i == 3 else 0., 0., 0.] for i in range(c.frames)]
        info = self.reject(c)
        self.assertIn(2, info["second_diff_y"]["violations"])
