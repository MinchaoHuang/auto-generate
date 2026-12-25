"""考试（2026-12-23）里暴露的三个通用问题：往前走会越走越高、手心朝向写不了、迈步被当成脚滑。"""

import math
import unittest

from animgen import r15
from animgen.datatypes import Candidate, MotionSpec
from animgen.tools import mixamo as mx
from animgen.tools import motion_ops as mo
from animgen.tools import pose_check as pc
from animgen.tools import pose_goal as pg
from animgen.tools.hard_check import hard_check

# Kimodo 静止姿势：头比胯靠前 2.7°
REST = {"Hips": [0.0, 1.005, 0.0], "Head": [-0.002, 1.603, 0.028], "LeftArm": [0.165, 1.434, -0.013], "RightArm": [-0.164, 1.434, -0.012]}
OUT = {"Chest": [0, 1, 0], "LeftArm": [0.42, -0.9, 0.05], "LeftForeArm": [0.9, 0.18, 0.42],
       "RightArm": [-0.42, -0.9, 0.05], "RightForeArm": [-0.9, 0.18, 0.42]}


def still(goal, n=31):
    """全程摆同一个目标姿势的候选。"""
    r = pg.solve_goal(goal)
    c = pc.keypose_candidate(r["pose"], r["yaw"])
    return Candidate("t", "kimodo", "R15", 30, n, {j: [list(c.rotations[j][0]) for _ in range(n)] for j in r15.JOINTS},
                     [[0.0, -r["drop"], 0.0] for _ in range(n)])


class WorldUpTest(unittest.TestCase):
    def test_walking_forward_does_not_climb(self):
        C = mx._world_basis({b: {"head": p} for b, p in REST.items()})
        self.assertAlmostEqual(mx.mv(C, [0.0, 0.0, 5.0])[1], 0.0, places=6)
        self.assertLess(mx.mv(C, [0.0, 0.0, 5.0])[2], -4.9)  # 仍然朝 -Z 走

    def test_z_up_skeleton_still_works(self):
        rest = {b: {"head": [p[0], -p[2], p[1]]} for b, p in REST.items()}
        self.assertEqual([round(x, 6) for x in mx._world_basis(rest)[1]], [0.0, 0.0, 1.0])


class PalmTest(unittest.TestCase):
    def palms(self, c, f):
        parts = mo.fk_frame(c, f)
        return {s: mx.mv(pc.C, pg.palm_now(parts, s)) for s in pg.SIDES}

    def test_palms_up_reaches_the_target_without_moving_the_hands(self):
        c = still({"pose": OUT})
        self.assertLess(self.palms(c, 15)["Left"][1], -0.9)  # 不写 palms 时手心朝下
        before = {s: pg._joint(mo.fk_frame(c, 15), f"{s}Hand") for s in pg.SIDES}
        pg.aim_palms(c, [{"frame": 0, "pose": "idle"}, {"frame": 12, "goal": {"pose": OUT, "palms": {"Left": "up", "Right": "up"}}},
                         {"frame": 18, "goal": {"pose": OUT, "palms": {"Left": "up", "Right": "up"}}}, {"frame": 30, "pose": "idle"}])
        for s, p in self.palms(c, 15).items():
            self.assertGreater(p[1], 0.9)
            self.assertLess(math.dist(before[s], pg._joint(mo.fk_frame(c, 15), f"{s}Hand")), 1e-3)
        self.assertLess(self.palms(c, 0)["Left"][1], -0.9)  # 没写的地方不动
        for j in ("LeftLowerArm", "LeftHand", "RightLowerArm", "RightHand"):
            m = [mo.euler_m(e) for e in c.rotations[j]]
            self.assertLess(max(math.degrees(mo.angle_between(a, b)) for a, b in zip(m, m[1:])), 45)

    def test_bad_direction_is_rejected_and_missing_palms_are_hinted(self):
        with self.assertRaises(ValueError):
            pg.palm_dir("Left", "sideways")
        spec = {"text": "两手一摊", "kimodo": {"keyposes": [{"frame": 0, "goal": {"pose": OUT}}]}}
        self.assertIn("palms", pg.palm_hint(spec))
        spec["kimodo"]["keyposes"][0]["goal"]["palms"] = {"Left": "up"}
        self.assertIsNone(pg.palm_hint(spec))


class StepIsNotSlideTest(unittest.TestCase):
    A = {"feet": {"Left": [0.5, 0.0], "Right": [-0.5, 0.0]}, "weight": 0.9}
    B = {"feet": {"Left": [0.5, 0.0], "Right": [-0.75, -0.5]}, "weight": 0.9, "drop": 0.2}

    def stepped(self):
        kps = pg.compile_keyposes([{"frame": 0, "goal": self.A}, {"frame": 10, "goal": self.A}, {"frame": 24, "goal": self.B}, {"frame": 30, "goal": self.B}])
        poses = [pc.keypose_candidate(k["pose"], k["yaw"]) for k in kps]
        pick = lambda f: poses[0] if f < 17 else poses[2]  # noqa: E731
        c = Candidate("t", "kimodo", "R15", 30, 31, {j: [list(pick(f).rotations[j][0]) for f in range(31)] for j in r15.JOINTS},
                      [[0.0, 0.0, 0.0] for _ in range(31)])
        return pg.anchor(c, kps, smooth=0)

    def slides(self, c, contacts):
        spec = MotionSpec(clip="t", category="attack", text="t", frames=31, start_pose=None, end_pose=None, contacts=contacts)
        from animgen.config import REPO_ROOT

        return [i for i in hard_check(c, spec, {}, REPO_ROOT / "library").issues if i.check == "foot_slide" and i.severity == "error"]

    def test_a_planned_step_inside_a_contact_span_passes(self):
        c = self.stepped()
        self.assertTrue(c.meta["planted"]["RightFoot"])
        self.assertEqual(self.slides(c, {"LeftFoot": [[0, 30]], "RightFoot": [[0, 30]]}), [])

    def test_a_planted_foot_that_really_slides_still_fails(self):
        c = self.stepped()
        for f in range(31):
            c.root[f][0] += 0.05 * f
        c.foot_pos = mo.compute_feet(c)
        self.assertTrue(self.slides(c, {"LeftFoot": [[0, 30]]}))

    def test_planted_spans_follow_a_speed_change(self):
        meta = {"planted": {"LeftFoot": [[0, 10], [20, 30]]}}
        mo.remap_planted(meta, lambda f: f / 2, 16)
        self.assertEqual(meta["planted"]["LeftFoot"], [[0, 5], [10, 15]])


if __name__ == "__main__":
    unittest.main()
