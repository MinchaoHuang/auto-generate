"""tools/beats（节奏点和 selected.json 交接文件）的单测，用合成候选，不需要 Studio。"""

import json
import math
import unittest

from animgen import r15
from animgen.datatypes import Candidate, MotionSpec
from animgen.tools import beats as B


def smooth(f, a, b):
    """a→b 帧之间的 smoothstep，0..1。"""
    if f <= a:
        return 0.0
    if f >= b:
        return 1.0
    x = (f - a) / (b - a)
    return x * x * (3 - 2 * x)


def make(frames, fn=lambda j, f: [0.0, 0.0, 0.0], root=lambda f: [0.0, 0.0, 0.0], meta=None):
    return Candidate("t_c0", "test", "R15", 30, frames, {j: [fn(j, f) for f in range(frames)] for j in r15.JOINTS},
                     [root(f) for f in range(frames)], meta=meta or {})


def punch(j, f):
    """0–40 帧慢慢抬右臂到水平、弯肘；40–50 停住；50–54 快速伸肘（出拳），之后定住。"""
    if j == "RightUpperArm":
        return [math.pi / 2 * smooth(f, 0, 40), 0.0, 0.0]
    if j == "RightLowerArm":
        return [2.0 * smooth(f, 0, 40) - 2.0 * smooth(f, 50, 54), 0.0, 0.0]
    return [0.0, 0.0, 0.0]


def jump_root(f):
    """15–25 帧下蹲 0.5 stud，25–45 帧抛物线跳起 2 stud，之后站着。"""
    if 15 <= f < 25:
        return [0.0, -0.5 * math.sin(math.pi * (f - 15) / 10), 0.0]
    if 25 <= f <= 45:
        return [0.0, 2.0 * math.sin(math.pi * (f - 25) / 20), 0.0]
    return [0.0, 0.0, 0.0]


def raise_arms(j, f):
    """5–20 帧双臂举过头顶，20–60 定格，60–80 放下回到站立。"""
    if j in ("RightUpperArm", "LeftUpperArm"):
        return [math.pi * (smooth(f, 5, 20) - smooth(f, 60, 80)), 0.0, 0.0]
    return [0.0, 0.0, 0.0]


def kinds(beats, kind):
    return [b for b in beats if b["kind"] == kind]


class TestBeats(unittest.TestCase):
    def test_punch_windup_release_impact(self):
        bs = B.detect_beats(make(90, punch))
        rel = [b for b in kinds(bs, "release") if 48 <= b["frame"] <= 55]
        self.assertEqual(len(rel), 1, bs)
        self.assertEqual(rel[0]["joint"], "RightHand")
        r = rel[0]["frame"]
        wind = [b for b in kinds(bs, "windup") if r - 18 <= b["frame"] < r]
        imp = [b for b in kinds(bs, "impact") if r < b["frame"] <= r + 9]
        self.assertTrue(wind, bs)
        self.assertTrue(imp, bs)
        self.assertLessEqual(imp[0]["frame"], 57)
        for b in bs:
            self.assertAlmostEqual(b["t"], b["frame"] / 30, places=3)
            self.assertTrue(0.0 <= b["strength"] <= 1.0)

    def test_jump_airborne_land(self):
        bs = B.detect_beats(make(75, root=jump_root))
        air, land = kinds(bs, "airborne"), kinds(bs, "land")
        self.assertEqual(len(air), 1, bs)
        self.assertEqual(len(land), 1, bs)
        self.assertLessEqual(abs(air[0]["frame"] - 26), 2)
        self.assertLessEqual(abs(land[0]["frame"] - 45), 2)
        self.assertEqual(air[0]["joint"], "Root")
        crouch = [b for b in kinds(bs, "windup") if b["joint"] == "Root"]
        self.assertTrue(crouch and abs(crouch[0]["frame"] - 20) <= 3, bs)

    def test_raise_peak_hold(self):
        bs = B.detect_beats(make(90, raise_arms))
        pk = kinds(bs, "peak")
        self.assertEqual(len(pk), 1, bs)
        self.assertEqual(pk[0]["joint"], "BothHands")
        self.assertLessEqual(abs(pk[0]["frame"] - 18), 3)
        hs, he = kinds(bs, "hold_start"), kinds(bs, "hold_end")
        self.assertEqual((len(hs), len(he)), (1, 1), bs)
        self.assertLessEqual(abs(hs[0]["frame"] - 20), 4)
        self.assertLessEqual(abs(he[0]["frame"] - 60), 4)
        # 放下手回站立是收势，不算 release
        self.assertFalse([b for b in kinds(bs, "release") if b["frame"] > 55], bs)

    def test_static_has_no_beats(self):
        self.assertEqual(B.detect_beats(make(40)), [])

    def test_sorted_and_deduped(self):
        bs = B.detect_beats(make(90, raise_arms))
        self.assertEqual([b["frame"] for b in bs], sorted(b["frame"] for b in bs))
        for a in bs:
            for b in bs:
                if a is not b and a["kind"] == b["kind"] and a["joint"] == b["joint"]:
                    self.assertGreater(abs(a["frame"] - b["frame"]), B.DEDUP_FRAMES)

    def test_curves_shape(self):
        c = B.curves(make(30, punch))
        self.assertEqual(set(c), {"hand_speed", "foot_speed", "root_height", "root_speed"})
        self.assertEqual(set(c["hand_speed"]), {"RightHand", "LeftHand"})
        self.assertEqual(len(c["hand_speed"]["RightHand"]), 30)
        self.assertEqual(len(c["root_height"]), 30)

    def test_handoff(self):
        cand = make(60, punch, meta={"fade": {"in": 0.27, "out": 0.43}})
        spec = MotionSpec(clip="t_punch", category="combat", text="右手直拳", frames=60)
        h = B.handoff(cand, spec, {"score": 0.8, "notes": ["干脆"], "tags": ["good_timing"]}, "out/t/candidates/t_c0.json")
        for k in ("clip", "text", "category", "candidate", "candidate_file", "fps", "frames", "duration_s", "score",
                  "notes", "tags", "fade", "beats", "curves", "version"):
            self.assertIn(k, h)
        self.assertEqual(h["fade"], {"in_s": 0.27, "out_s": 0.43})
        self.assertEqual(h["candidate"], "t_c0")
        self.assertEqual(h["version"], 1)
        self.assertAlmostEqual(h["duration_s"], 2.0)
        json.dumps(h, ensure_ascii=False)
        v = h["curves"]["hand_speed"]["RightHand"][45]
        self.assertEqual(v, round(v, 3))
        # 没有评审、没有淡入淡出建议时也能生成
        h2 = B.handoff(make(20), spec)
        self.assertIsNone(h2["fade"])
        self.assertEqual(h2["tags"], [])
        json.dumps(h2)


if __name__ == "__main__":
    unittest.main()
