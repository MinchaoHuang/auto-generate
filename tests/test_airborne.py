"""腾空段：重心走不走抛物线，air 能不能把它改对。"""

import copy
import json
import unittest

from animgen.config import REPO_ROOT, load_config
from animgen.datatypes import MotionSpec
from animgen.tools import airborne, hard_check as hc, motion_ops as mo, program, stages

FLIP = json.loads((REPO_ROOT / "library/specs/n5_shadow_backflip.json").read_text(encoding="utf-8"))["program"]["variants"][0]


def arcs(c):
    return airborne.check([mo.fk_frame(c, f) for f in range(c.frames)], c.fps)


class ArcMathTest(unittest.TestCase):
    def test_lift_makes_a_parabola(self):
        ys = [3 + 0.3 * f for f in range(6)] + [4.5] * 9 + [4.5 - 0.5 * f for f in range(6)]
        dy = airborne.lift(ys, 2, 18, 30)
        new = [y + d for y, d in zip(ys, dy)]
        self.assertEqual((dy[2], dy[18]), (0, 0))
        g, res = airborne._fit(new[2:19], 1 / 30)
        self.assertAlmostEqual(g, airborne.GRAVITY, places=6)
        self.assertLess(max(map(abs, res)), 1e-9)

    def test_short_hops_are_ignored(self):
        self.assertEqual(airborne.spans([0] * 3 + [1] * 7 + [0] * 3), [])
        self.assertEqual(airborne.spans([0] * 3 + [1] * 8 + [0] * 3), [[3, 10]])


class ProgramTest(unittest.TestCase):
    cfg = load_config(REPO_ROOT / "config/animgen.toml")

    def check(self, c):
        spec = MotionSpec("x", "x", "", frames=c.frames, start_pose=None, end_pose=None)
        return hc.hard_check(c, spec, self.cfg.hard_check, REPO_ROOT / "library")

    def test_flip_is_flagged_then_fixed(self):
        c = program.build(FLIP, "x")
        chk = self.check(c)
        hit = [i for i in chk.issues if i.check == "air_arc"]
        self.assertEqual([i.severity for i in hit], ["warn"])
        self.assertIn('"air": [[17, 38]]', hit[0].detail)

        prog = {**copy.deepcopy(FLIP), "air": [[17, 38]]}
        trace: list = []
        d = program.build(prog, "x", trace)
        fixed = self.check(d)
        self.assertTrue(fixed.ok, fixed.issues)
        self.assertFalse([i for i in fixed.issues if i.check in ("air_arc", "ground_penetration")])
        row = arcs(d)[0]
        self.assertLess(row["off_arc"], 0.1)
        self.assertAlmostEqual(row["gravity"], airborne.GRAVITY, delta=3)
        self.assertEqual(c.rotations, d.rotations)  # 姿势一帧不改，只动高度
        self.assertEqual([r for f, r in enumerate(c.root) if not 17 < f < 38], [r for f, r in enumerate(d.root) if not 17 < f < 38])
        # 整个人被抬高不算“脚没到写的位置”
        feet = [r for r in stages.key_errors(prog, trace) if r["track"].startswith("foot")]
        self.assertLess(max(r["err"][0] for r in feet), 0.1)

    def test_long_legged_bodies_are_not_lifted_mid_air(self):
        """空翻时最低点从头换成脚，按最低点贴地会把腿长的体型抬一下；腾空中段只按腿长缩放就没有。"""
        from unittest.mock import patch

        from animgen.tools import bodies

        d = program.build({**copy.deepcopy(FLIP), "air": [[17, 38]]}, "x")
        low = [airborne.lowest(mo.fk_frame(d, f)) for f in range(d.frames)]
        stall = lambda b: airborne.check(bodies.fit(d, b), d.fps, low, bodies.load(b)["sizes"])[0]["stall"]
        for b in bodies.NAMES:
            self.assertLess(stall(b), airborne.STALL)
        self.assertFalse([i for i in self.check(d).issues if i.check == "air_arc"])
        with patch.object(airborne, "on_ground", lambda air, x: 1.0):  # 旧做法
            self.assertGreater(stall("Masculine"), 10)
            self.assertTrue([i for i in self.check(d).issues if i.check == "air_arc" and "Masculine" in i.detail])
        self.assertEqual([airborne.on_ground([[18, 37]], x) for x in (10, 17, 38, 27)], [1, 1, 1, 0])
        src = (REPO_ROOT / "studio/src/ProceduralLayers.luau").read_text(encoding="utf-8")
        self.assertIn(f"local AIR_BLEND = {airborne.AIR_BLEND}\n", src)

    def test_bad_air_is_explained(self):
        for air in ([[5, 7]], [[10, 200]], [[1.5, 20]], [[5, 20, 3]], [[5, 20], [15, 30]], [5, 20]):
            self.assertTrue(any("air" in e for e in program.validate({**FLIP, "air": air})), air)
        self.assertTrue(any("air" in e for e in program.validate({**FLIP, "loop": True, "air": [[5, 20]]})))
        self.assertEqual(program.validate({**FLIP, "air": [[17, 38], [60, 70, 25]]}), [])


if __name__ == "__main__":
    unittest.main()
