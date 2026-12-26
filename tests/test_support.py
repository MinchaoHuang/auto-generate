"""支撑证据与回退判断。合成动作不依赖 Studio 或本机动作库。"""
import json
import math
import unittest

from animgen.datatypes import Candidate, MotionSpec
from animgen.tools.support import compare, measure


def motion(n=9):
    return Candidate("test", "fixture", "R15", 30, n, {}, [[0., 0., 0.] for _ in range(n)])


def report(c, contacts=None, **limits):
    spec = MotionSpec("test", "pose", "", frames=c.frames, contacts=contacts or {})
    return measure(c, spec, limits)


class TestSupport(unittest.TestCase):
    def test_rest_uses_fk_and_no_mutation(self):
        c = motion(1)
        c.root = []
        c.foot_pos = {"LeftFoot": [[0., -10., 0.]]}
        old = c.to_dict()
        data = report(c)
        self.assertEqual(old, c.to_dict())
        self.assertEqual(data["penetration_max"], 0)
        self.assertEqual(data["penetrating_frames"], 0)
        self.assertEqual(data["airborne_frames"], 0)
        self.assertEqual(data["root_accel_peak"], 0)
        self.assertEqual(data["worst_frame"], 0)
        self.assertGreater(data["balance"]["margin_stud"][0], .45)
        self.assertEqual(compare(data, json.loads(json.dumps(data, allow_nan=False))), [])

    def test_penetration_union_and_new_local_error(self):
        c = motion()
        c.root[2][1], c.root[3][1], c.root[4][1] = -.08, -.2, -.05
        old = report(c)
        self.assertEqual(old["penetrating_frames"], 2)
        self.assertAlmostEqual(old["penetration_max"], .2)
        self.assertEqual(old["worst_frame"], 3)
        self.assertEqual(compare(old, report(motion())), [])
        c.root[2][1], c.root[7][1] = 0, -.08
        new = report(c)
        self.assertEqual(new["penetrating_frames"], 2)
        self.assertIn("穿地", " ".join(compare(old, new)))

    def test_declared_and_observed_support(self):
        c = motion()
        c.rotations["LeftUpperLeg"] = [[math.pi / 3 if i == 3 else 0, 0, 0] for i in range(c.frames)]
        self.assertEqual(compare(report(motion()), report(c)), [])
        contacts = {"LeftFoot": [[0, 8]]}
        new = report(c, contacts)
        self.assertEqual(new["contacts"]["LeftFoot"], [[0, 2], [4, 8]])
        self.assertEqual(new["airborne_frames"], 0)
        self.assertIn("悬空", " ".join(compare(report(motion(), contacts), new)))
        self.assertEqual(compare(new, report(c, contacts)), [])

    def test_jump_and_landing(self):
        c = motion(11)
        for i in range(3, 6):
            c.root[i] = [.25 * (i - 2), .5, 0]
        for i in range(6, 11):
            c.root[i][0] = 1.
        data = report(c)
        self.assertEqual(data["airborne_frames"], 3)
        self.assertIsNone(data["balance"]["margin_stud"][4])
        self.assertEqual(data["slip_max"], 0)
        self.assertEqual(compare(data, report(c)), [])
        c.root[8][1] = .1
        new = report(c)
        self.assertEqual(data["root_accel_peak"], new["root_accel_peak"])
        reasons = " ".join(compare(data, new))
        self.assertIn("悬空", reasons)
        self.assertIn("跳变", reasons)

    def test_slip_return_and_small_noise(self):
        c = motion()
        old = report(c)
        c.root[3][0] = .01
        self.assertEqual(compare(old, report(c)), [])
        c.root[3][0] = .2
        new = report(c)
        self.assertAlmostEqual(new["slip_max"], .2)
        self.assertIn("脚滑", " ".join(compare(old, new)))
        self.assertEqual(compare(new, old), [])

    def test_lifting_root_can_leave_other_foot_hovering(self):
        c = motion()
        c.rotations["LeftFoot"] = [[math.radians(7), 0, 0]] * c.frames
        old = report(c)
        self.assertGreater(old["penetration_max"], .05)
        c.root = [[0., old["penetration_max"], 0.] for _ in range(c.frames)]
        new = report(c)
        self.assertEqual(new["penetrating_frames"], 0)
        self.assertEqual(new["airborne_frames"], 0)
        self.assertTrue(any("RightFoot" in r and "悬空" in r for r in compare(old, new)))

    def test_retimed_contact_and_invalid_inputs(self):
        c = motion()
        c.meta["retime"] = {"old_to_new": [0, 1, 1, 2, 3, 4, 6, 7, 8]}
        data = report(c, {"LeftFoot": [[2, 5]]})
        self.assertEqual(data["contacts"]["LeftFoot"], [[1, 4]])
        self.assertTrue(compare(data, report(motion(8))))
        with self.assertRaises(ValueError):
            report(c, contact_height=math.nan)
        c.root[1][0] = math.inf
        with self.assertRaises(ValueError):
            report(c)
