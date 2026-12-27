"""局部改稿：范围外一帧不动、没点名的部位不动、时间对照、写法检查。全部离线。"""

import copy
import json
import math
import tempfile
import unittest
from pathlib import Path

from animgen import revise
from animgen.config import REPO_ROOT, load_config
from animgen.tools import motion_ops as mo, program, protect, revise as rv

CFG = load_config(REPO_ROOT / "config" / "animgen.toml")


def punch():
    """短一点的直拳：蓄力 8–12，第 16 帧命中。"""
    stand = {"hand_l": [1.5, -1.02, 0.15], "hand_r": [-1.5, -1.02, 0.15]}
    return {"name": "拳", "fps": 30, "frames": 40, "loop": False, "hit": 16, "hit_part": "hand_r", "life": 0.6, "follow": {"head": [2.5, 0.6]},
            "tracks": {"pelvis": [[0, [0, -0.08, 0]], [10, [-0.1, -0.3, -0.15]], [16, [0, -0.35, 0.4], "in"], [38, [0, -0.08, 0]]],
                       "hips": [[0, [0, 0, 0]], [10, [-15, 4, 0]], [15, [20, 6, 0], "in"], [38, [0, 0, 0]]],
                       "chest": [[0, [0, 2, 0]], [11, [-25, 4, 0]], [16, [35, 10, 0], "in"], [38, [0, 2, 0]]],
                       "foot_l": [[0, [0.7, 0.1, 0, 12, 0]], [8, [0.7, 0.1, 0, 12, 0]], [11, [0.7, 0.5, 0.2, 10, 0]], [14, [0.7, 0.9, 0, 10, 0]]],
                       "foot_r": [[0, [-0.7, -0.1, 0, -12, 0]]],
                       "hand_l": [[0, stand["hand_l"]], [10, [0.7, 0.1, 1.2]], [38, stand["hand_l"]]],
                       "hand_r": [[0, stand["hand_r"]], [10, [-1.2, 0.0, -0.3]], [12, [-1.2, 0.0, -0.3]], [16, [-0.5, 0.45, 1.75], "in"], [22, [-0.5, 0.45, 1.75]],
                                  [38, stand["hand_r"]]]}}


OLD = punch()
OLD_C = program.build(OLD, "old")


def deeper(p):
    p["tracks"]["pelvis"][1] = [10, [-0.15, -0.6, -0.3]]
    p["tracks"]["chest"][1] = [11, [-50, 0, 0]]
    return p


DEEP = {"change": [{"parts": ["pelvis", "chest"], "frames": [3, 15]}], "lock": ["hit", "feet"]}


class CompileTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.new = deeper(punch())
        cls.merged, cls.back = rv.merge(OLD, cls.new, DEEP)
        cls.c = program.build(cls.merged, "new")

    def test_frames_outside_the_scope_are_the_old_ones(self):
        for f in [*range(0, 3), *range(16, 40)]:
            for j in OLD_C.rotations:
                self.assertEqual(self.c.rotations[j][f], OLD_C.rotations[j][f])
            self.assertEqual(self.c.root[f], OLD_C.root[f])

    def test_scoped_edit_changes_what_was_asked_and_nothing_else(self):
        r = rv.compare(OLD_C, self.c, DEEP)
        self.assertEqual(r["broken"], [])
        self.assertGreater(r["changed"]["chest"]["most"], 15)
        self.assertGreater(r["after"]["twist"], r["before"]["twist"] + 10)

    def test_plain_edit_of_the_same_tracks_leaks(self):
        r = rv.compare(OLD_C, program.build(self.new, "raw"), DEEP)  # 不带 base：插值和自动放低骨盆会带到范围外
        self.assertTrue(any(x["what"] == "改动范围外的帧" for x in r["broken"]))

    def test_a_revision_can_be_revised_again(self):
        again = {k: v for k, v in copy.deepcopy(self.merged).items() if k != "base"}
        again["tracks"]["head"] = [[0, [0, 2, 0]], [30, [40, 2, 0]], [39, [0, 2, 0]]]
        scope = {"change": [{"parts": ["head"], "frames": [20, 39]}]}
        m, _ = rv.merge(self.merged, again, scope)
        c = program.build(m, "again")
        self.assertEqual(rv.compare(self.c, c, scope)["broken"], [])
        self.assertEqual(c.rotations["UpperTorso"][11], self.c.rotations["UpperTorso"][11])
        self.assertNotEqual(c.rotations["Head"][30], self.c.rotations["Head"][30])


class HoldTest(unittest.TestCase):
    def test_hand_stays_on_the_hip_while_the_chest_bends(self):
        def bend(p):
            p["tracks"]["chest"][1] = [11, [-25, 30, 0]]
            return p
        scope = {"change": [{"parts": ["chest"], "frames": [3, 15]}]}
        off = []
        for s in (scope, {**scope, "hold": {"hand_l": "p"}}):
            c = program.build(rv.merge(OLD, bend(punch()), s)[0], "n")
            off.append(max(math.dist(*(protect.where(mo.fk_frame(x, f), "hand_l", "p") for x in (OLD_C, c))) for f in range(40)))
            self.assertEqual(rv.compare(OLD_C, c, s)["broken"], [])
        self.assertGreater(off[0], 0.4)
        self.assertLess(off[1], rv.HOLD_TOL)


class MergeTest(unittest.TestCase):
    def test_pivot_goes_with_its_foot(self):
        old, new = punch(), deeper(punch())
        old["pivot"] = [{"part": "foot_r", "frames": [12, 16]}]
        new["pivot"] = [{"part": "foot_l", "frames": [14, 16]}]
        self.assertEqual(rv.merge(old, new, DEEP)[0]["pivot"], old["pivot"])
        t = rv.retime(old, TimeTest.TIME)
        self.assertEqual(t["pivot"][0]["frames"], [12, 16])
        self.assertEqual(rv.retime({**old, "pivot": [{"part": "foot_r", "frames": [22, 24]}]}, TimeTest.TIME)["pivot"][0]["frames"], [32, 34])

    def test_edits_outside_the_scope_are_put_back(self):
        new = deeper(punch())
        new["tracks"]["hand_l"][1] = [10, [2.0, 1.0, 0.0]]  # 没点名的轨道
        new["tracks"]["chest"][-1] = [38, [40, 2, 0]]       # 点名了，但在帧段外
        m, back = rv.merge(OLD, new, DEEP)
        self.assertEqual(m["tracks"]["hand_l"], OLD["tracks"]["hand_l"])
        self.assertEqual(m["tracks"]["chest"][-1], OLD["tracks"]["chest"][-1])
        self.assertIn("hand_l", back)
        self.assertTrue(any("chest" in x and "38" in x for x in back))

    def test_elbow_goes_with_the_hand(self):
        new = punch()
        new["tracks"]["elbow_r"] = [[10, [-1, 0, 0]]]
        m, back = rv.merge(OLD, new, {"change": [{"parts": ["hand_r"], "frames": [4, 15]}]})
        self.assertIn("elbow_r", m["tracks"])
        m, back = rv.merge(OLD, new, {"change": [{"parts": ["hand_l"], "frames": [4, 15]}]})
        self.assertNotIn("elbow_r", m["tracks"])
        self.assertEqual(back, ["elbow_r"])


class TimeTest(unittest.TestCase):
    TIME = [[0, 0], [20, 20], [22, 32], [39, 49]]

    def test_longer_hold_keeps_everything_else(self):
        new = rv.retime(OLD, self.TIME)
        self.assertEqual((new["frames"], new["hit"]), (50, 16))
        scope = {"change": [], "time": self.TIME, "lock": ["hit"]}
        self.assertEqual(rv.check_scope(scope, OLD, 50), [])
        m, back = rv.merge(OLD, new, scope)
        self.assertEqual(back, [])
        c = program.build(m, "held")
        self.assertEqual(rv.compare(OLD_C, c, scope)["broken"], [])
        for a, b in ((10, 10), (20, 20), (22, 32), (35, 45)):
            self.assertEqual(c.rotations["RightUpperArm"][b], OLD_C.rotations["RightUpperArm"][a])

    def test_time_maps_are_inverse(self):
        go, back = rv.to_new(self.TIME), rv.to_old(self.TIME)
        for f in (0, 7, 20, 21, 22, 39):
            self.assertAlmostEqual(back(go(f)), f)

    def test_length_change_without_time_is_refused(self):
        self.assertIn("time", rv.check_scope({"change": []}, OLD, 50)[0])

    def test_locks_catch_a_moved_hit_or_step(self):
        t = [[0, 0], [9, 14], [39, 44]]
        text = "".join(rv.check_scope({"change": [], "time": t, "lock": ["hit", "feet", "length"]}, OLD, 45))
        for word in ("hit", "length", "左脚"):
            self.assertIn(word, text)
        self.assertNotIn("右脚", text)  # 右脚一直踩着，时间怎么挪都一样


class ScopeTest(unittest.TestCase):
    def bad(self, scope):
        return "".join(rv.check_scope(scope, OLD, 40))

    def test_mistakes_are_named(self):
        self.assertIn("又锁又改", self.bad({"change": [{"parts": ["torso"], "frames": [0, 9]}], "lock": ["chest"]}))
        self.assertIn("'arm'", self.bad({"change": [{"parts": ["arm"], "frames": [0, 9]}]}))
        self.assertIn("frames", self.bad({"change": [{"parts": ["head"], "frames": [30, 60]}]}))
        self.assertIn("locks", self.bad({"change": [], "locks": []}))
        self.assertIn("hold", self.bad({"change": [], "hold": {"foot_l": "w"}}))
        self.assertIn("拿掉", self.bad({"change": [{"parts": ["hand_l"], "frames": [0, 9]}], "hold": {"hand_l": "p"}}))
        self.assertIn("expect", self.bad({"change": [], "expect": {"lean": [5, 2]}}))
        self.assertEqual(self.bad(DEEP), "")

    def test_a_locked_stretch_of_frames(self):
        deep = {**DEEP, "lock": [[16, 30]]}
        self.assertEqual(self.bad(deep), "")
        self.assertIn("第 8–30 帧", self.bad({**DEEP, "lock": [[8, 30]]}))
        self.assertIn("time", self.bad({"change": [], "time": [[0, 0], [20, 25], [39, 39]], "lock": [[16, 30]]}))

    def test_locking_a_hit_that_was_never_marked(self):
        self.assertIn("--hit", "".join(rv.check_scope({"change": [], "lock": ["hit"]}, {k: v for k, v in OLD.items() if k != "hit"}, 40)))

    def test_weights_fade_in_at_the_edges_only(self):
        w = rv.weights([{"parts": ["chest"], "frames": [10, 30]}], 40)["chest"]
        self.assertEqual((w[10], w[14], w[20], w[30]), (0, 1, 1, 0))
        self.assertEqual(rv.weights([{"parts": ["chest"], "frames": [0, 20]}], 40)["chest"][0], 1)  # 片头不用过渡


class CompareTest(unittest.TestCase):
    def shifted(self, joint, frames, rad):
        c = copy.deepcopy(OLD_C)
        for f in frames:
            c.rotations[joint][f][1] += rad
        return c

    def test_finds_the_part_that_moved(self):
        r = rv.compare(OLD_C, self.shifted("Head", range(6, 9), math.radians(20)), DEEP)
        self.assertEqual([x["what"] for x in r["broken"]], ["头朝向"])
        self.assertEqual(r["broken"][0]["frames"], [6, 7, 8])

    def test_late_strike_is_reported_even_with_the_same_hit_number(self):
        c = copy.deepcopy(OLD_C)
        for tr in (*c.rotations.values(), c.root):
            tr[8:] = [copy.deepcopy(x) for x in tr[5:-3]]
        r = rv.compare(OLD_C, c, {"change": [{"parts": ["all"], "frames": [0, 39]}], "lock": ["hit"]})
        self.assertIn("命中时刻", [x["what"] for x in r["broken"]])

    def test_expectation_direction(self):
        c = program.build(rv.merge(OLD, deeper(punch()), DEEP)[0], "n")
        ok = {e["name"]: e["ok"] for e in rv.compare(OLD_C, c, {**DEEP, "expect": {"twist": "+", "speed": "-", "nope": "+"}})["expect"]}
        self.assertEqual(ok, {"twist": True, "speed": False, "nope": False})

    def test_expectation_range_and_frames(self):
        def ok(want):
            return rv.compare(OLD_C, OLD_C, {"change": [], "expect": {"pelvis_low": want}})["expect"][0]["ok"]
        now = rv.compare(OLD_C, OLD_C, {"change": []})["after"]["pelvis_low"]
        self.assertTrue(ok([now - 0.1, now + 0.1]))
        self.assertFalse(ok([now + 0.1, now + 0.2]))
        self.assertTrue(ok({"want": [now - 0.1, now + 0.1], "frames": [10, 20]}))
        self.assertFalse(ok({"want": [now - 0.1, now + 0.02], "frames": [0, 2]}))  # 片头还没蹲下去

    def test_one_frame_twitch(self):
        r = rv.compare(OLD_C, self.shifted("LeftUpperArm", [27], math.radians(25)), {"change": [{"parts": ["all"], "frames": [0, 39]}]})
        self.assertEqual([(x["what"], x["at"]) for x in r["broken"]], [("单帧抽动", 27)])

    def test_untouched_frames_are_listed(self):
        r = rv.compare(OLD_C, self.shifted("Head", [20, 21], 0.3), {"change": [{"parts": ["head"], "frames": [15, 25]}], "lock": [[19, 20]]})
        self.assertEqual(r["same"], "0–19、22–39")
        self.assertIn("锁住的帧", [x["what"] for x in r["broken"]])


class TaskTest(unittest.TestCase):
    def test_open_check_and_reopen(self):
        with tempfile.TemporaryDirectory() as t:
            src, d = Path(t) / "p.json", Path(t) / "r"
            src.write_text(json.dumps(OLD), encoding="utf-8")
            revise.open_task(CFG, src, "蓄力深一点，命中和脚步别动", out=d)
            self.assertFalse(revise.check(CFG, d, render=False)["ok"])  # 范围还没写
            (d / "candidate.json").write_text("{}", encoding="utf-8")
            revise.check(CFG, d, render=False)
            self.assertFalse((d / "candidate.json").exists())  # 没过就不留上一次的
            (d / "scope.json").write_text(json.dumps(DEEP), encoding="utf-8")
            (d / "new.json").write_text(json.dumps(deeper(punch())), encoding="utf-8")
            r = revise.check(CFG, d, render=False)
            self.assertTrue(r["ok"], r)
            self.assertEqual(json.loads((d / "result.json").read_text(encoding="utf-8"))["base"]["change"], DEEP["change"])
            with self.assertRaises(ValueError):
                revise.open_task(CFG, src, "再来", out=d)  # 不覆盖已有的改稿
            revise.open_task(CFG, d / "candidate.json", "头再低一点", out=Path(t) / "r2")
            self.assertNotIn("base", json.loads((Path(t) / "r2" / "new.json").read_text(encoding="utf-8")))
            self.assertIn("base", json.loads((Path(t) / "r2" / "old.json").read_text(encoding="utf-8")))

    def test_retime_does_not_overwrite_work(self):
        with tempfile.TemporaryDirectory() as t:
            src, d = Path(t) / "p.json", Path(t) / "r"
            src.write_text(json.dumps(OLD), encoding="utf-8")
            revise.open_task(CFG, src, "多停一会儿", out=d)
            (d / "scope.json").write_text(json.dumps({"change": [], "time": TimeTest.TIME}), encoding="utf-8")
            self.assertEqual(revise.retime(d)["frames"], 50)
            self.assertEqual(revise.retime(d)["frames"], 50)
            (d / "new.json").write_text(json.dumps(deeper(punch())), encoding="utf-8")
            with self.assertRaises(ValueError):
                revise.retime(d)


if __name__ == "__main__":
    unittest.main()
