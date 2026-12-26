"""命中帧和 keep 的保护、循环接缝实测、写法检查、逐阶段反馈。全部离线。"""

import copy
import json
import math
import unittest

from animgen import steps
from animgen.config import REPO_ROOT, load_config
from animgen.datatypes import Candidate, MotionSpec
from animgen.r15 import JOINTS
from animgen.tools import arm_clear, bodies, fixes, hard_check as hc, motion_ops as mo, program, protect, stages
from animgen.tools.generators import ProgramGenerator

CFG = load_config(REPO_ROOT / "config" / "animgen.toml")
LIB = REPO_ROOT / "library"


def spec_of(clip):
    return MotionSpec.from_dict(json.loads((LIB / f"specs/{clip}.json").read_text(encoding="utf-8")))


def prog_of(clip, i=0, **more):
    return {**ProgramGenerator.programs(spec_of(clip))[i], **more}


def check(c, loop=False):
    return hc.hard_check(c, MotionSpec("x", "x", "", frames=c.frames, loop=loop, start_pose=None, end_pose=None), CFG.hard_check, LIB)


def still(n=31):
    return Candidate("s", "kimodo", "R15", 30, n, {j: [[0.0, 0.0, 0.0] for _ in range(n)] for j in JOINTS}, [[0.0, 0.0, 0.0] for _ in range(n)])


class ProtectTest(unittest.TestCase):
    def test_all_ways_to_write_a_hit_mean_the_same(self):
        a, b, d = still(), still(), still()
        a.meta["strike_at"] = 15
        b.meta["force_layer"] = {"keys": {"impact": 15}}
        marked = MotionSpec("s", "combat", "", keyframes=[{"frame": 15, "name": "impact"}])
        want = protect.locked(a)
        self.assertEqual(want["RightHand"], {15})
        self.assertEqual(want, protect.locked(b))
        self.assertEqual(want, protect.locked(d, marked))
        self.assertFalse(protect.allowed(d, marked, "Head", 15))
        self.assertTrue(protect.allowed(d, marked, "Head", 14))
        self.assertEqual(len(protect.spans(a, marked)), 1)  # 同一个命中写了两遍不重复

    def test_retiming_moves_the_marks(self):
        c = still()
        c.meta.update(strike_at=10, keep=[{"part": "foot_r", "frames": [10, 12], "tol": .1, "ref": "w", "goal": [[0, 0, 0], [0, 1, 0], [0, 2, 0]]}])
        mo.remap_planted(c.meta, lambda f: 2 * f, 61)
        self.assertEqual(c.meta["strike_at"], 20)
        self.assertEqual(c.meta["keep"][0]["frames"], [20, 24])
        self.assertEqual([g[1] for g in c.meta["keep"][0]["goal"]], [0, .5, 1, 1.5, 2])
        mo.remap_planted(c.meta, lambda f: f - 40, 20)
        self.assertNotIn("strike_at", c.meta)
        self.assertEqual(c.meta["keep"], [])

    def test_smoothing_moves_the_turn_before_the_hit(self):
        c = still()
        for f in range(15, 31):
            c.rotations["RightUpperArm"][f] = [math.radians(80), 0, 0]
        free = copy.deepcopy(c)
        mo.smooth_flips(free)
        c.meta["strike_at"] = 15
        done = mo.smooth_flips(c, locked=protect.locked(c))
        self.assertAlmostEqual(math.degrees(c.rotations["RightUpperArm"][15][0]), 80, places=3)
        self.assertLess(math.degrees(free.rotations["RightUpperArm"][15][0]), 79)
        self.assertEqual(done["RightUpperArm"][0][1], 15)
        self.assertLess(max(math.degrees(c.rotations["RightUpperArm"][f][0] - c.rotations["RightUpperArm"][f - 1][0]) for f in range(1, 31)), 33)

    def test_rework_smoothing_leaves_the_hit_alone(self):
        c = still()
        for f in range(31):
            c.rotations["RightUpperLeg"][f] = [0.3 * (f % 2), 0, 0]
        c.meta["strike_at"] = 15
        before = copy.deepcopy(c.rotations["RightUpperLeg"])
        fixes._smooth(c, ["RightUpperLeg"], 0, 30, 6, None)
        self.assertEqual(c.rotations["RightUpperLeg"][15], before[15])
        self.assertNotEqual(c.rotations["RightUpperLeg"][10], before[10])

    def test_any_tool_that_breaks_a_mark_fails_the_hard_check(self):
        c = program.build(prog_of("pt1_push_kick", keep=[{"part": "foot_r", "frames": 33, "why": "蹬到"}]), "x")
        self.assertFalse([i for i in check(c).issues if i.check == "keep"])
        c.rotations["RightUpperLeg"][33][0] += 0.3
        bad = [i for i in check(c).issues if i.check == "keep"]
        self.assertEqual((bad[0].severity, bad[0].frames), ("error", [33, 33]))
        self.assertIn("蹬到", bad[0].detail)


class KeepTest(unittest.TestCase):
    def off(self, c, prog, track, f):
        return math.dist(protect.where(mo.fk_frame(c, f), track, program.ref_at(prog, track, f)), program.authored(prog, track)[f])

    def test_kick_reaches_the_target(self):
        for i, f in ((0, 33), (1, 35)):
            p = prog_of("pt1_push_kick", i)
            self.assertGreater(self.off(program.build(p, "x"), p, "foot_r", f), 0.4)  # 不标就会被平滑改掉
            for mark in ({"hit": f}, {"keep": [{"part": "foot_r", "frames": f}]}):
                c = program.build({**p, **mark}, "x")
                self.assertLess(self.off(c, p, "foot_r", f), 0.1)
                self.assertTrue(check(c).ok)

    def test_crossed_arms_survive_without_going_into_the_body(self):
        p = prog_of("pt2_wind_blades", 0)
        span = range(12, 22)
        plain, kept = program.build(p, "x"), program.build({**p, "keep": [{"part": "hands_cross", "frames": [12, 21]}]}, "x")
        self.assertEqual(sum(protect.crossed(mo.fk_frame(plain, f)) for f in span), 0)
        self.assertTrue(all(protect.crossed(mo.fk_frame(kept, f)) for f in span))
        for b in bodies.NAMES:
            self.assertTrue(all(map(protect.crossed, bodies.fit(kept, b, list(span)))), b)
        deep = max(arm_clear.excess(mo.fk_frame(kept, f), s, None, program.arm_allow(p)) for f in span for s in arm_clear.SIDES)
        self.assertLess(deep, 0.06)
        self.assertTrue(check(kept).ok)

    def test_conflict_is_reported_not_hidden(self):
        """手写在胸里面：保不住又躲不开，要说出来。"""
        base = {"frames": 30, "life": 0, "drag": 0, "tracks": {"hand_r": [[0, [-1.5, -1.02, .15]], [12, [-.2, 0, .3]], [18, [-.2, 0, .3]], [29, [-1.5, -1.02, .15]]]}}
        c = program.build({**base, "keep": [{"part": "hand_r", "frames": [12, 18], "tol": .05}]}, "x")
        said = [i for i in check(c).issues if i.check == "keep"]
        self.assertTrue(said)
        self.assertIn("Right", c.meta["keep_depth"])
        far = {**base, "tracks": {"hand_r": [[0, [-1.5, -1.02, .15]], [15, [-1, 0, 4]], [29, [-1.5, -1.02, .15]]]}}
        c = program.build({**far, "keep": [{"part": "hand_r", "frames": 15}]}, "x")
        self.assertIn("error", [i.severity for i in check(c).issues if i.check == "keep"])

    def test_moving_an_arm_puts_the_hand_where_asked(self):
        c = program.build(prog_of("pt2_wind_blades", 0), "x")
        parts = mo.fk_frame(c, 15)
        for swivel, shift in ((35, [0, 0, 0]), (0, [.1, .1, -.1]), (-20, [0, .15, -.1])):
            got = arm_clear.move_arm(parts, "Left", swivel, shift)["LeftHand"][1]
            self.assertLess(math.dist(got, [a + b for a, b in zip(parts["LeftHand"][1], shift)]), 0.01)

    def test_loop_with_keep_still_closes(self):
        p = json.loads((LIB / "programs/exam_x05.json").read_text())
        c = program.build({**p, "keep": [{"part": "hand_l", "frames": [0, 1]}]}, "x")
        for t in c.rotations.values():
            self.assertEqual(t[0], t[-1])


class SeamTest(unittest.TestCase):
    def seam(self, yaw):
        return program.build({"frames": 31, "loop": True, "life": 0, "tracks": {
            "head": [[0, [0, 0, 0]], [15, [10, 0, 0]], [28, [yaw, 0, 0]], [29, [yaw, 0, 0]]]}}, "x")

    def test_sharp_turn_is_caught(self):
        got = {y: [i.severity for i in check(self.seam(y), True).issues if i.check == "loop_seam"] for y in (0, 10, 20, 30)}
        self.assertEqual(got, {0: [], 10: ["warn"], 20: ["error"], 30: ["error"]})
        self.assertAlmostEqual(self.seam(30).meta["loop"]["seam_extra_deg"], 30, delta=.5)

    def test_real_loops_are_not_flagged(self):
        progs = [json.loads((LIB / "programs/exam_x05.json").read_text()), prog_of("pt5_limp_walk", 0), prog_of("pt5_limp_walk", 1)]
        for p in progs:
            self.assertFalse([i for i in check(program.build(p, "x"), True).issues if i.check == "loop_seam"])


class ValidateTest(unittest.TestCase):
    base = {"frames": 31, "tracks": {"head": [[0, [0, 0, 0]]]}}

    def test_bad_input_is_named(self):
        for change, word in (({"tracks": {"head_r": [[0, [25, 0, 0]]]}}, "'head'"), ({"fps": 0}, "fps"), ({"fps": 30.0}, "fps"), ({"fps": True}, "fps"),
                             ({"hit": True}, "hit"), ({"frames": True}, "frames"), ({"loop": 1}, "loop"), ({"chesst": 1}, "chesst"),
                             ({"follow": [2, 1]}, "follow"), ({"line": [[5, 99]]}, "line"),
                             ({"shake": [{"track": "head", "axis": 0, "at": "3", "amp": 1, "hz": 5, "decay": .1}]}, "shake"),
                             ({"keep": [{"part": "elbow_r", "frames": 3}]}, "keep"), ({"keep": [{"part": "hand_r", "frames": [9, 3]}]}, "frames"),
                             ({"keep": [{"part": "hand_r", "frames": 3, "tol": 5}]}, "tol")):
            text = "；".join(program.validate({**self.base, **change}))
            self.assertIn(word, text, change)
        self.assertEqual(program.validate({**self.base, "fps": 60, "keep": [{"part": "hands_cross", "frames": [3, 9], "why": "护胸"}]}), [])

    def test_every_program_in_the_library_still_validates(self):
        for p in sorted((LIB / "specs").glob("*.json")):
            raw = json.loads(p.read_text(encoding="utf-8"))
            for v in (raw.get("program") or {}).get("variants", []) if isinstance(raw, dict) else []:
                self.assertEqual(program.validate({"frames": raw.get("frames"), **v}), [], p.name)


class StagesTest(unittest.TestCase):
    def report(self, p):
        trace = []
        return stages.report(p, program.build(p, "x", trace), trace)

    def test_names_the_stage_that_moved_it(self):
        r = self.report(prog_of("pt1_push_kick"))
        kick = next(x for x in r["changes"] if x.startswith("foot_r 第 33 帧"))
        self.assertIn("【平滑】", kick)
        self.assertIn("RightUpperLeg 31–34", kick)
        self.assertNotIn("keep", r)
        guard = next(x for x in self.report(prog_of("pt2_wind_blades", 1))["changes"] if x.startswith("hand_r"))
        self.assertIn("【避穿】", guard)
        self.assertIn("压进头", guard)

    def test_kept_marks_are_confirmed_and_length_is_bounded(self):
        r = self.report(prog_of("pt1_push_kick", keep=[{"part": "foot_r", "frames": 33}]))
        self.assertFalse([x for x in r["changes"] if x.startswith("foot_r")])
        self.assertIn("foot_r 第 33 帧", r["keep"][0])
        for clip in ("pt3_frozen", "n5_shadow_backflip"):
            r = self.report(prog_of(clip))
            self.assertLessEqual(len(r["changes"]), stages.MAX_LINES + 1)
            self.assertLess(sum(map(len, r["changes"])), 2000)

    def test_program_check_shows_it(self):
        row = steps.program_check(CFG, LIB / "specs/pt1_push_kick.json", only=[0], render=False)[0]
        self.assertIn("平滑 1", row["compile"]["summary"])


if __name__ == "__main__":
    unittest.main()
