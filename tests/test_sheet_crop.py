import unittest

from animgen import r15
from animgen.datatypes import Candidate
from animgen.tools.studio import sheet_crop


def still(y=0.0, x=0.0):
    return Candidate("c", "t", "R15", 30, 2, {j: [[0, 0, 0]] * 2 for j in r15.JOINTS}, [[0, 0, 0], [x, y, 0]])


class SheetCrop(unittest.TestCase):
    def test_character_fills_the_crop(self):
        for loop in (False, True):
            x0, y0, x1, y1 = sheet_crop(still(), loop)
            self.assertTrue(-0.5 < y0 < 0 < y1 < 0.5)   # 站立角色整个在画面里
            self.assertTrue(-0.5 < x0 < 0 < x1 < 0.5)
            self.assertGreater(y1 - y0, 0.3)

    def test_jump_and_travel_extend_the_crop(self):
        base, jump, side = sheet_crop(still()), sheet_crop(still(y=2.0)), sheet_crop(still(x=-2.0))
        self.assertLess(jump[1], base[1] - 0.1)          # 腾空：上边界上移
        self.assertAlmostEqual(jump[3], base[3], places=3)
        self.assertGreater(side[2], base[2] + 0.1)       # 角色右侧（-X）在画面右边


if __name__ == "__main__":
    unittest.main()
