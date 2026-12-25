"""锁脚用的踩地帧段：不需要 Studio。"""

import unittest

from animgen.tools import force_layer as fl
from animgen.tools import motion_ops as mo
from tests.test_force_layer import KEYS, punch


class TestPlantedSpans(unittest.TestCase):
    def test_still_feet_are_planted_throughout(self):
        self.assertEqual(mo.planted_spans(punch()), {"Left": [[0, 59]], "Right": [[0, 59]]})

    def test_steps_are_left_out_and_impact_is_kept(self):
        out, _ = fl.apply(punch(), fl.PRESETS["straight_right"], **KEYS)
        feet = mo.compute_feet(out)
        for side, spans in mo.planted_spans(out).items():
            held = {f for a, b in spans for f in range(a, b + 1)}
            self.assertIn(28, held)
            self.assertLess(len(held), out.frames)  # 迈步的几帧不算踩着
            self.assertTrue(all(feet[side + "Foot"][f][1] <= 0.02 for f in held))


if __name__ == "__main__":
    unittest.main()
