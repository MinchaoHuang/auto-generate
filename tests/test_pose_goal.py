"""目标点写法：脚要落在给的位置，骨盆按重量分配移动，生成回来后踩地脚不滑、人真的往前。"""

import math
import unittest

from animgen import r15
from animgen.datatypes import Candidate
from animgen.tools import motion_ops as mo
from animgen.tools import pose_check as pc
from animgen.tools import pose_goal as pg

LUNGE = {"feet": {"Left": [0.6, 1.1], "Right": [-0.6, -0.4]}, "weight": 0.75, "foot_yaw": {"Right": -30}, "drop": 0.35}


def feet(cand, f, shift=(0.0, 0.0)):
    p = mo.fk_frame(cand, f)
    hip = p["LowerTorso"][1]
    return {s: [-(p[f"{s}Foot"][1][0] - hip[0]) + shift[0], -(p[f"{s}Foot"][1][2] - hip[2]) + shift[1]] for s in pg.SIDES}


class PoseGoalTest(unittest.TestCase):
    def test_feet_land_on_targets_and_pelvis_follows_weight(self):
        r = pg.solve_goal(LUNGE)
        self.assertAlmostEqual(r["shift"][1], 0.75 * 1.1 - 0.25 * 0.4, places=2)
        c = pc.keypose_candidate(r["pose"], r["yaw"])
        got = feet(c, 0, r["shift"])
        for s, t in LUNGE["feet"].items():
            self.assertLess(math.dist(got[s], t), 0.05)
        m = pc.measure(c)
        self.assertLess(max(m["LeftFoot"]["ground"], m["RightFoot"]["ground"]), 0.1)  # 小腿块的角会比脚底低一点
        self.assertEqual(r["problems"], [])

    def test_world_hand_target_counts_the_pelvis_shift(self):
        r = pg.solve_goal({**LUNGE, "hands": {"Right": [-0.1, 3.0, 2.9]}})
        got = pc.hand_ground(pc.keypose_candidate(r["pose"], r["yaw"]), "Right")
        self.assertLess(math.dist([got[0] + r["shift"][0], got[1], got[2] + r["shift"][1]], [-0.1, 3.0, 2.9]), 0.2)

    def test_unreachable_step_is_reported(self):
        self.assertTrue(pg.solve_goal({"feet": {"Left": [0.5, 6.0]}, "weight": 0.5})["problems"])

    def test_specs_without_goals_are_untouched(self):
        k = {"prompt": "x", "keyposes": [{"frame": 0, "pose": "idle"}]}
        self.assertIs(pg.compile_kimodo(k), k)

    def test_anchor_moves_the_body_over_a_planted_foot(self):
        """模拟 PC 的输出：骨盆一直在原点、脚往后滑；平移后右脚不动，骨盆往前。"""
        goals = [{"feet": LUNGE["feet"], "weight": w, "drop": 0.35} for w in (0.2, 0.5, 0.8)]
        kps = pg.compile_keyposes([{"frame": 10 * i, "goal": g} for i, g in enumerate(goals)])
        frames = [pc.keypose_candidate(kps[min(2, round(f / 10))]["pose"], kps[min(2, round(f / 10))]["yaw"]) for f in range(21)]
        c = Candidate("t", "t", "R15", 30, 21, {j: [x.rotations[j][0] for x in frames] for j in r15.JOINTS}, [[0.0, -kps[1]["solved"]["drop"], 0.0] for _ in range(21)])
        pg.anchor(c, kps, smooth=0)
        for foot in ("LeftFoot", "RightFoot"):  # 两只脚都踩在原处
            f = [mo.fk_frame(c, i)[foot][1] for i in range(21)]
            self.assertLess(max(math.dist(f[0], x) for x in f), 0.12)
        self.assertAlmostEqual(-c.root[20][2] + c.root[0][2], 0.6 * 1.5, delta=0.06)

    def test_feet_are_free_around_a_jump_keypose(self):
        """中间有一个直接写 pose 的腾空帧时，两边的踩地脚不能一直钉到空中。"""
        kps = pg.compile_keyposes([{"frame": 0, "goal": {"drop": 0.3}}, {"frame": 10, "pose": dict(pc.IDLE), "root_dy": 0.5},
                                   {"frame": 20, "goal": {"drop": 0.3}}])
        one = pc.keypose_candidate(pc.IDLE)
        root = [[0.0, 1.5 * math.sin(math.pi * f / 20), 0.0] for f in range(21)]
        c = Candidate("t", "t", "R15", 30, 21, {j: [list(one.rotations[j][0]) for _ in range(21)] for j in r15.JOINTS}, root)
        pg.anchor(c, kps)
        self.assertGreater(min(c.foot_pos[f][10][1] for f in r15.FEET), 1.3)
        self.assertEqual(c.meta.get("feet_locked"), None)

    def test_kneeling_foot_steps_up_instead_of_dragging(self):
        """跪姿起身：跪着的那只脚要抬起来迈回站位。"""
        kneel = {"kneel": "Right", "pose": {"RightLeg": [0.0, -1.0, 0.0], "RightShin": [0.0, -0.1, -1.0]},
                 "feet": {"Left": [0.5, 0.7]}}
        kps = pg.compile_keyposes([{"frame": 0, "goal": kneel}, {"frame": 20, "goal": {}}])
        frames = [pc.keypose_candidate(kps[0 if f < 10 else 1]["pose"]) for f in range(21)]
        c = Candidate("t", "t", "R15", 30, 21, {j: [x.rotations[j][0] for x in frames] for j in r15.JOINTS}, [[0.0, 0.0, 0.0] for _ in range(21)])
        self.assertGreater(pg.lock_feet(c, kps).get("Right", 0), 15)


if __name__ == "__main__":
    unittest.main()
