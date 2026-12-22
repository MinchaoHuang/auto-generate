"""单帧跳变就地抹平：只改出问题的关节，其他关节不动；匀不开的留给硬指标。"""

import math
import unittest

from animgen import r15
from animgen.datatypes import Candidate
from animgen.tools import motion_ops as mo


def clip(track, n=30):
    rot = {j: [[0.0, 0.0, 0.0] for _ in range(n)] for j in r15.JOINTS}
    rot["RightHand"] = [[math.radians(a), 0.0, 0.0] for a in track]
    return Candidate("t", "t", "R15", 30, n, rot, [[0.0, 0.0, 0.0]] * n)


def max_step(c, j):
    ms = [mo.euler_m(e) for e in c.rotations[j]]
    return max(math.degrees(mo.angle_between(a, b)) for a, b in zip(ms, ms[1:]))


class SmoothFlipsTest(unittest.TestCase):
    def test_pop_is_spread_over_neighbours(self):
        c = clip([0] * 15 + [120] * 15)
        self.assertEqual(list(mo.smooth_flips(c)), ["RightHand"])
        self.assertLessEqual(max_step(c, "RightHand"), 32.5)
        self.assertAlmostEqual(c.rotations["RightHand"][0][0], 0.0)
        self.assertAlmostEqual(c.rotations["RightHand"][29][0], math.radians(120), places=4)

    def test_one_frame_spike_is_removed(self):
        c = clip([0] * 15 + [150] + [0] * 14)
        mo.smooth_flips(c)
        self.assertLess(max_step(c, "RightHand"), 1.0)

    def test_normal_motion_is_untouched(self):
        c = clip([a * 10 for a in range(30)][:18] + [170] * 12)
        before = [list(e) for e in c.rotations["RightHand"]]
        self.assertEqual(mo.smooth_flips(c), {})
        self.assertEqual(c.rotations["RightHand"], before)


if __name__ == "__main__":
    unittest.main()
