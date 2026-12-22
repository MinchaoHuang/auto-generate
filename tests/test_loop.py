"""循环动作（tools/loop.py）：周期查找、无缝切片、原地化、硬指标。合成数据，不需要 Studio 或 Kimodo。"""

import math
import unittest

from animgen import r15
from animgen.datatypes import Candidate, MotionSpec
from animgen.tools import loop as lp
from animgen.tools import motion_ops as mo
from animgen.tools.autofix import to_source_frames
from animgen.tools.hard_check import hard_check

FPS = 30
PERIOD = 33  # 帧


def walkish(frames=180, period=PERIOD, speed=3.6, y_drift=0.15, warmup=20, phase_noise=0.0):
    """腿和手臂按 period 摆动，根以 speed stud/s 向 -Z 走，根高度线性漂移；前 warmup 帧从站立起步（幅度渐大）。"""
    def amp(f):
        return min(1.0, f / warmup) if warmup else 1.0

    rots = {}
    for j in r15.JOINTS:
        side = -1 if j.startswith("Left") else 1
        tr = []
        for f in range(frames):
            ph = 2 * math.pi * f / period + phase_noise * math.sin(f * 0.37)
            a = amp(f)
            if "UpperLeg" in j:
                tr.append([0.45 * a * side * math.sin(ph), 0.0, 0.0])
            elif "LowerLeg" in j:
                tr.append([-0.5 * a * max(0.0, math.sin(ph + side * 1.2)), 0.0, 0.0])
            elif "UpperArm" in j:
                tr.append([-0.35 * a * side * math.sin(ph), 0.0, 0.05])
            elif j == "LowerTorso":
                tr.append([0.0, 0.08 * a * math.sin(ph), 0.0])
            else:
                tr.append([0.0, 0.0, 0.0])
        rots[j] = tr
    root = [[0.0, y_drift * f / FPS + 0.05 * math.sin(4 * math.pi * f / period), -speed * f / FPS] for f in range(frames)]
    return Candidate("w0", "test", "R15", FPS, frames, rots, root)


def loop_spec(**kw):
    return MotionSpec.from_dict({"clip": "loop_t", "category": "locomotion", "text": "walk", "loop": True,
                                 "start_pose": None, "end_pose": None, "frames": 78,
                                 "conform": {"loop": {"min_s": 0.8, "max_s": 1.5, **kw}}})


class TestFindCycle(unittest.TestCase):
    def test_finds_the_period(self):
        cyc = lp.find_cycle(walkish(), {"min_s": 0.8, "max_s": 1.5})
        self.assertEqual(cyc["b"] - cyc["a"], PERIOD)
        self.assertGreaterEqual(cyc["a"], round(0.6 * FPS))  # 跳过起步
        self.assertLess(cyc["pose_rad"], 0.01)

    def test_too_short_raises(self):
        with self.assertRaises(ValueError):
            lp.find_cycle(walkish(frames=40), {"min_s": 0.8, "max_s": 1.5})

    def test_skips_the_stopped_tail(self):
        # 走 4 秒后停下站着：站立那段首尾完全一样（代价 0），不按巡航速度筛会被选成周期
        c = walkish(frames=240)
        stop = 120
        for tr in c.rotations.values():
            for f in range(stop, c.frames):
                tr[f] = [0.0, 0.0, 0.0]
        for f in range(stop, c.frames):
            c.root[f] = list(c.root[stop])
        cyc = lp.find_cycle(c, {"min_s": 0.8, "max_s": 1.5})
        self.assertLess(cyc["b"], stop)
        self.assertGreater(cyc["cruise_speed"], 3.0)


class TestMakeLoop(unittest.TestCase):
    def setUp(self):
        self.out = mo.conform(walkish(), loop_spec(), {})
        self.meta = self.out.meta["loop"]

    def test_seamless_and_in_place(self):
        o = self.out
        self.assertEqual(o.frames, PERIOD + 1)
        for j in o.rotations:
            self.assertEqual(o.rotations[j][0], o.rotations[j][-1])
        self.assertEqual(o.root[0], o.root[-1])
        # 原地：水平位移只剩周期内的小幅摆动
        self.assertLess(max(abs(r[2]) for r in o.root), 0.05)
        self.assertAlmostEqual(self.meta["speed"], 3.6, delta=0.05)
        self.assertAlmostEqual(self.meta["heading_deg"], 0.0, delta=1.0)  # 向 -Z = 正前方

    def test_seam_is_smooth(self):
        self.assertLess(self.meta["seam_extra_deg"], 1.0)
        self.assertEqual(self.out.meta["src_window"][1] - self.out.meta["src_window"][0], PERIOD)

    def test_ground_on_plateau_and_no_deep_penetration(self):
        low = min(p[1] for pos in self.out.foot_pos.values() for p in pos)
        self.assertGreater(low, -0.06)

    def test_hard_check_passes(self):
        chk = hard_check(self.out, loop_spec(), {}, __import__("pathlib").Path("library"))
        self.assertTrue(chk.ok, [i.__dict__ for i in chk.issues])
        self.assertIn("loop_period_s", chk.metrics)
        self.assertFalse(any(i.check == "duration" for i in chk.issues))

    def test_repair_frames_map_to_source(self):
        a, b = self.out.meta["src_window"]
        self.assertEqual(to_source_frames(self.out, [0, 10]), [a, a + 10])


class TestLoopFailure(unittest.TestCase):
    def test_non_periodic_reports_loop_seam(self):
        c = walkish(frames=60, warmup=0)
        # 让每一帧都不一样：关节角单调增长
        for j in c.rotations:
            c.rotations[j] = [[0.02 * f, 0.0, 0.0] for f in range(c.frames)]
        out = mo.conform(c, loop_spec(skip_s=0.1, tail_s=0.0), {})
        chk = hard_check(out, loop_spec(), {}, __import__("pathlib").Path("library"))
        self.assertFalse(chk.ok)
        self.assertTrue(any(i.check == "loop_seam" for i in chk.issues))


class TestContacts(unittest.TestCase):
    def test_contact_steps_wrap(self):
        steps = lp.contact_steps({"LeftFoot": "1100000011", "RightFoot": "0001111000"})
        self.assertEqual([(s["foot"], s["frame"]) for s in steps], [("RightFoot", 3), ("LeftFoot", 8)])
        self.assertEqual(lp.contact_spans("1100000011"), [[0, 1], [8, 9]])


class TestFootRoll(unittest.TestCase):
    def test_clamp_lifts_tilted_foot_corner(self):
        c = Candidate("f", "t", "R15", 30, 3, {j: [[0.0, 0.0, 0.0]] * 3 for j in r15.JOINTS}, [[0, 0, 0]] * 3)
        c.rotations["LeftFoot"] = [[0.0, 0.0, 0.0], [0.6, 0.0, 0.0], [-0.6, 0.0, 0.0]]  # 脚尖翘起 / 脚尖朝下
        before = mo.compute_feet(c)["LeftFoot"]
        self.assertLess(min(p[1] for p in before[1:]), -0.05)
        mo.foot_roll_clamp(c)
        after = mo.compute_feet(c)["LeftFoot"]
        self.assertGreater(min(p[1] for p in after), -0.005)


if __name__ == "__main__":
    unittest.main()


class TestLevel(unittest.TestCase):
    def test_heading_stable_when_toe_points_down(self):
        # 脚尖几乎朝下（绕 x 轴转 88°），朝向 -Z：脚尖投影很短，放平目标仍应朝 -Z
        a = math.radians(88)
        rot = [[1.0, 0.0, 0.0], [0.0, math.cos(a), -math.sin(a)], [0.0, math.sin(a), math.cos(a)]]
        lv = mo._level(rot)
        self.assertAlmostEqual(lv[0][2], 0.0, places=6)   # 前方 = -第 3 列
        self.assertAlmostEqual(-lv[2][2], -1.0, places=6)


class TestPinFeet(unittest.TestCase):
    def test_pinning_reduces_world_slide(self):
        def slide(out):
            lpm = out.meta["loop"]
            wf = lp.world_feet(out)
            tot = 0.0
            for foot, c in lpm["contacts"].items():
                for s, e in lp.contact_spans(c):
                    tot += math.hypot(wf[foot][e][0] - wf[foot][s][0], wf[foot][e][2] - wf[foot][s][2])
            return tot

        src = walkish()
        # 合成数据没有触地标记：脚在本地往后移（支撑相）的帧当触地
        feet = mo.compute_feet(src)
        src.meta["foot_contacts"] = {
            f: "".join("1" if 0 < i < src.frames - 1 and feet[f][i + 1][2] - feet[f][i - 1][2] > 0.05 else "0"
                       for i in range(src.frames)) for f in r15.FEET}
        plain = mo.conform(src, loop_spec(), {})
        pinned = mo.conform(src, loop_spec(pin_feet=True), {})
        self.assertGreater(sum(v["frames"] for v in pinned.meta["loop"]["pin_feet"].values()), 10)
        self.assertGreater(slide(plain), 0.05)
        self.assertLess(slide(pinned), 0.5 * slide(plain) + 1e-3)


class TestLocoSummary(unittest.TestCase):
    def _samples(self, slide):
        # 60 fps、3 秒：左脚前 20% 时间每秒滑 slide，其余时间以 5 stud/s 摆动；右脚一直 5 stud/s
        rows, lx, rx = [], 0.0, 0.0
        for i in range(180):
            t = i / 60
            lx += (slide if (i % 60) < 12 else 5.0) / 60
            rx += 5.0 / 60
            rows.append(f"{t:.3f},{lx:.3f},0.000,0.000,{rx:.3f},0.000,0.000")
        return ";".join(rows)

    def test_spread_over_rounds(self):
        import tempfile
        from pathlib import Path
        from animgen.tools.studio import summarize_locomotion

        rounds = [{"_diag": {"ks_keyframes": 36}, "matched": {"ws": 3.7, "rate": 1.0,
                   "without": {"samples": self._samples(s), "steps": 0, "speed": 3.3, "n": 180},
                   "with": {"samples": self._samples(s / 10), "steps": 8, "speed": 3.3, "n": 180}}}
                  for s in (1.0, 2.0)]
        with tempfile.TemporaryDirectory() as d:
            res = summarize_locomotion(rounds, 3.7, "Masculine", 0.15, d)
            self.assertEqual(len(list(Path(d).glob("*.txt"))), 4)
        sp = res["cases"]["matched"]["spread"]["without"]["Left_stance_speed"]
        self.assertEqual(len(sp["values"]), 2)
        self.assertAlmostEqual(sp["min"], 1.0, delta=0.15)
        self.assertAlmostEqual(sp["max"], 2.0, delta=0.15)
        # 取 30% 会把摆动的帧算进去，站立脚速度被放大
        loose = summarize_locomotion(rounds[:1], 3.7, "Masculine", 0.3)
        self.assertGreater(loose["cases"]["matched"]["without"]["Left_stance_speed"], 1.5)
