"""目标点写法：脚要落在给的位置，骨盆按重量分配移动，生成回来后踩地脚不滑、人真的往前。"""

import math
import unittest

from animgen import r15
from animgen.datatypes import Candidate
from animgen.tools import arm_clear
from animgen.tools import mixamo as mx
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

    def test_back_leg_drives_straight_in_a_lunge(self):
        """出拳命中：后脚抬跟时不能多压骨盆、把后膝跪下去。"""
        r = pg.solve_goal({"feet": {"Left": [0.5, 0.85], "Right": [-0.55, -0.45]}, "heel": {"Right": 35}, "weight": 0.75, "drop": 0.15, "yaw": {"Hips": 35}})
        self.assertLess(r["drop"], 0.2)
        self.assertGreater(mx.dot(mx.norm(r["pose"]["RightLeg"]), mx.norm(r["pose"]["RightShin"])), math.cos(math.radians(25)))

    def _clip(self, poses, n):
        fr = [pc.keypose_candidate(poses(f)) for f in range(n)]
        return Candidate("t", "t", "R15", 30, n, {j: [x.rotations[j][0] for x in fr] for j in r15.JOINTS}, [[0.0, 0.0, 0.0] for _ in range(n)])

    def test_a_hold_keeps_moving_and_ends_where_it_was(self):
        """定格要有冲过头和回落，不能逐帧一样；定格结束 8 帧后回到原来的姿势。"""
        up = {**pc.IDLE, "RightArm": [-0.3, 0.2, 1.0], "RightForeArm": [0.0, 0.2, 1.0]}
        c = self._clip(lambda f: pc.IDLE if f < 8 else up, 40)
        before = [list(x) for x in c.rotations["UpperTorso"]]
        g = {"drop": 0.2}
        self.assertEqual(pg.settle_holds(c, [{"frame": 0, "pose": "idle"}, {"frame": 9, "goal": g}, {"frame": 14, "goal": g}, {"frame": 19, "goal": g}]), [[9, 19]])
        self.assertNotEqual(c.rotations["RightUpperArm"][12], c.rotations["RightUpperArm"][18])
        self.assertAlmostEqual(c.root[35][1], 0.0, places=3)
        self.assertEqual(before[35], c.rotations["UpperTorso"][35])

    def test_arm_is_turned_out_of_the_head(self):
        face = {**pc.IDLE, "RightArm": [0.0, 0.2, 1.0], "RightForeArm": [0.5, 0.4, 0.8]}
        c = self._clip(lambda f: face if 8 <= f < 16 else pc.IDLE, 24)
        self.assertGreater(arm_clear.arm_depth(mo.fk_frame(c, 10), "Right")["Head"], 0.1)
        self.assertIn("Right", arm_clear.clear_arms(c))
        self.assertLess(arm_clear.arm_depth(mo.fk_frame(c, 10), "Right")["Head"], 0.07)

    def test_marked_hit_frame_finds_a_downward_strike(self):
        """往下劈的出手原来找不到（只认往前往上）；标了命中帧就按它找。"""
        from animgen.tools.strike_sheet import find_strike
        hi, lo = {**pc.IDLE, "RightArm": [-0.2, 0.9, 0.4], "RightForeArm": [0.0, 1.0, 0.2]}, dict(pc.IDLE)
        c = self._clip(lambda f: hi if f < 15 else lo, 30)
        c.meta["strike_at"] = 16
        st = find_strike(c)
        self.assertEqual(st["hand"], "RightHand")
        self.assertLess(abs(st["peak"] - 15), 3)


class TuckAndSweepTest(unittest.TestCase):
    def test_soften_slows_a_sudden_arm_move_and_keeps_the_ends(self):
        c = pc.keypose_candidate(dict(pc.IDLE), {})
        n = 31
        c.rotations = {k: [list(v[0]) for _ in range(n)] for k, v in c.rotations.items()}
        c.root, c.frames = [list(c.root[0]) for _ in range(n)], n
        base = c.rotations["RightUpperArm"][0][0]
        for f in range(15, n):  # 第 15 帧突然抬 0.6 弧度
            c.rotations["RightUpperArm"][f][0] = base + 0.6
        ends = [list(c.rotations["RightUpperArm"][f]) for f in (2, 28)]
        mo.soften(c, ["RightUpperArm"], 5, 26)
        x = c.rotations["RightUpperArm"]
        self.assertLess(max(mo.angle_between(mo.euler_m(x[f - 1]), mo.euler_m(x[f])) for f in range(1, n)), 0.15)
        self.assertEqual([x[2], x[28]], ends)

    def test_free_foot_in_ground_bends_leg_instead_of_floating(self):
        from animgen.tools import motion_ops as mo
        from animgen.tools import pose_check as pc

        p = {**pc.IDLE, "LeftLeg": [0.0, -0.95, 0.4], "LeftShin": [0.0, -0.95, -0.4], "LeftFoot": [0.0, -0.31, 0.95]}  # 左膝弯着，右腿伸直就戳到更低
        p.update({"RightLeg": [0.0, -1.0, 0.0], "RightShin": [0.0, -1.0, 0.0], "RightFoot": [0.0, -0.31, 0.95]})
        c = pc.keypose_candidate(p, {})
        for j, tr in c.rotations.items():
            c.rotations[j] = [list(tr[0]) for _ in range(12)]
        low = mo.part_lowest_y(*mo.fk_frame(c, 0)["LeftFoot"], mo.r15.PART_SIZES["LeftFoot"]) - mo.ground_y()
        c.root = [[c.root[0][0], c.root[0][1] - low, c.root[0][2]] for _ in range(12)]
        c.frames = 12
        self.assertIn("Right", pg.tuck_feet(c))
        for s in ("Left", "Right"):
            y = mo.part_lowest_y(*mo.fk_frame(c, 6)[f"{s}Foot"], mo.r15.PART_SIZES[f"{s}Foot"]) - mo.ground_y()
            self.assertAlmostEqual(y, 0.0, delta=0.03)


if __name__ == "__main__":
    unittest.main()
