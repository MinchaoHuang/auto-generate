import math
import unittest

from animgen import r15
from animgen.datatypes import Candidate
from animgen.tools.strike_sheet import elbow_bend, find_strike, sheets, strike_frames


def arm_clip(angles, joint="RightUpperArm", fps=30):
    """只动一只上臂：angles 是每帧绕 X 的角度（度），90 是水平朝前。"""
    n = len(angles)
    rot = {j: [[0.0, 0.0, 0.0] for _ in range(n)] for j in r15.JOINTS}
    rot[joint] = [[math.radians(a), 0.0, 0.0] for a in angles]
    return Candidate("c", "t", "R15", fps, n, rot, [[0.0, 0.0, 0.0]] * n)


# 站 10 帧，5 帧抬到水平，停 10 帧，2 帧收回（收得比出得快）
PUNCH = [0] * 10 + [15, 35, 60, 80, 90] + [90] * 10 + [45, 0] + [0] * 10


class StrikeSheet(unittest.TestCase):
    def test_picks_the_strike_not_the_faster_retraction(self):
        s = find_strike(arm_clip(PUNCH))
        self.assertEqual(s["hand"], "RightHand")
        self.assertTrue(10 <= s["peak"] <= 14, s)
        self.assertTrue(13 <= s["contact"] <= 15, s)

    def test_left_hand(self):
        self.assertEqual(find_strike(arm_clip(PUNCH, "LeftUpperArm"))["hand"], "LeftHand")

    def test_still_clip_has_overview_only(self):
        c = arm_clip([0] * 30)
        self.assertIsNone(find_strike(c))
        self.assertEqual([s["kind"] for s in sheets(c)], ["overview"])

    def test_window_is_consecutive_and_stays_inside_the_clip(self):
        c = arm_clip(PUNCH)
        for peak in (0, 12, c.frames - 1):
            fr = strike_frames(c, peak)
            self.assertEqual(fr, list(range(fr[0], fr[0] + 8)))
            self.assertTrue(0 <= fr[0] and fr[-1] < c.frames)
            self.assertIn(peak, fr)
        self.assertEqual(strike_frames(arm_clip([0] * 5), 2), [0, 1, 2, 3, 4])
        self.assertEqual(strike_frames(arm_clip([0] * 60, fps=60), 30), list(range(24, 40, 2)))

    def test_strike_cells_show_front_and_side_from_the_striking_side(self):
        for joint, sign in (("RightUpperArm", 1), ("LeftUpperArm", -1)):
            strike = sheets(arm_clip(PUNCH, joint))[1]
            self.assertEqual(len(strike["cells"]), 16)
            self.assertEqual({c["yaw"] for c in strike["cells"]}, {35.0 * sign, 90.0 * sign})
        self.assertTrue(strike["cells"][0]["label"].startswith("f"))

    def test_elbow_bend(self):
        c = arm_clip(PUNCH)
        c.rotations["RightLowerArm"][12] = [0.0, 0.0, math.radians(80)]
        self.assertEqual((elbow_bend(c, "RightHand", 11), elbow_bend(c, "RightHand", 12)), (0, 80))

    def test_manual_centre(self):
        labels = [c["label"].split()[0] for c in sheets(arm_clip(PUNCH), at=26)[1]["cells"]]
        self.assertIn("f26", labels)


if __name__ == "__main__":
    unittest.main()
