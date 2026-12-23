"""joint_flip：肘膝绕铰链轴的快速伸屈放宽到 joint_flip_hinge_deg，扭转仍按 joint_flip_deg。"""

from __future__ import annotations

import math
import unittest

from animgen.tools.hard_check import _twist_share
from animgen.tools.motion_ops import euler_m


class TestTwistShare(unittest.TestCase):
    def test_hinge_vs_twist(self):
        a = euler_m([0.0, 0.0, 0.0])
        hinge = euler_m([math.radians(50), 0.0, 0.0])   # 绕局部 X：肘的伸屈
        twist = euler_m([0.0, math.radians(50), 0.0])   # 绕局部 Y：沿骨骼扭转
        self.assertLess(_twist_share(a, hinge), 0.1)
        self.assertGreater(_twist_share(a, twist), 0.9)


if __name__ == "__main__":
    unittest.main()
