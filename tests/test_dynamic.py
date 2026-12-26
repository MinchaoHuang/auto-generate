"""动态复核的合成正反例，不需要 Studio、Blender 或本地候选库。"""
import json
import math
import unittest

from animgen.datatypes import Candidate
from animgen.tools.dynamic import analyze
from animgen.tools.evidence import uniform
from animgen.tools.motion_ops import fk_frame


def motion(angles, joint="RightHand", axis=0, fps=30):
    track = [[math.radians(a) if k == axis else 0.0 for k in range(3)] for a in angles]
    return Candidate("example", "test", "R15", fps, len(track), {joint: track}, [])


def reviews(c):
    return [e for e in analyze(c)["events"] if e["level"] == "review"]


class TestDynamic(unittest.TestCase):
    def test_reversal_between_identical_samples(self):
        base = motion([0] * 21, "RightUpperArm")
        c = motion([25 if i == 7 else 0 for i in range(21)], "RightUpperArm")
        for i in uniform(c.frames, 5):
            self.assertEqual(fk_frame(base, i), fk_frame(c, i))
        self.assertEqual(reviews(base), [])
        event, = reviews(c)
        self.assertEqual((event["kind"], event["joint"]), ("joint_reversal", "RightUpperArm"))
        self.assertEqual((event["start"], event["frame"], event["end"]), (6, 7, 8))
        self.assertAlmostEqual(event["value"], 25)
        # 同一次折返即使超过跳变阈值，也只报一个区间。
        self.assertEqual(len(reviews(motion([0, 90, 0]))), 1)

    def test_spin_and_small_jitter_are_not_jumps(self):
        for angles in ([170, 179, -179, -170], [0, 360, 0], [0, 3, -3, 3],
                       [0, 40, 80, 120], [0, 10, 30, 40, 30, 10, 0]):
            with self.subTest(angles=angles):
                self.assertEqual(reviews(motion(angles)), [])
        self.assertEqual(reviews(motion([0, 20, 0], fps=10)), [])

    def test_spike_during_turn_and_legacy(self):
        base = [140, 155, 170, -175, -160, -145, -130]
        self.assertEqual(reviews(motion(base)), [])
        for frame in (1, 3, 5):
            for delta in (25, -25):
                with self.subTest(frame=frame, delta=delta):
                    angles = base.copy()
                    angles[frame] += delta
                    c = motion(angles)
                    old = analyze(c, legacy=True)
                    self.assertNotIn("trend_error_ratio", old["thresholds"])
                    self.assertFalse(any(e["kind"] == "joint_reversal" for e in old["events"]))
                    event, = reviews(c)
                    self.assertEqual((event["kind"], event["frame"]), ("joint_reversal", frame))
                    self.assertEqual(event["detector"], "so3_trend")
                    self.assertAlmostEqual(event["value"], 25)

    def test_mixed_axis_trend_and_aliasing(self):
        # 匀速绕 X 转动时，插入绕 Z 的错误。左右邻帧的变化不应跟着报。
        c = motion([0, 15, 30, 45, 60, 75, 90])
        c.rotations["RightHand"][3][2] = math.radians(42)
        event, = reviews(c)
        self.assertEqual((event["frame"], event["value"]), (3, 42))
        self.assertEqual(reviews(motion([0, 100, 200, 300, 400])), [])

    def test_intentional_strike_stop_and_smooth_acceleration(self):
        for angles in ([0, 40, 80, 120, 120, 120], [0, 0, 0, -35, -70, -105],
                       [0, 5, 20, 45, 80, 125, 180], [0, 5, 20, 50, 85, 100, 105]):
            with self.subTest(angles=angles):
                self.assertEqual(reviews(motion(angles)), [])

    def test_hinge_exemption_is_not_for_axial_twist(self):
        angles = [0, 0, 55, 55]
        self.assertEqual(reviews(motion(angles, "RightLowerArm")), [])
        event, = reviews(motion(angles, "RightLowerArm", axis=1))
        self.assertEqual((event["kind"], event["frame"]), ("joint_jump", 2))
        self.assertAlmostEqual(event["value"], 55)

    def test_thresholds_include_equal_steps(self):
        self.assertEqual(reviews(motion([0, 29.9, 29.9])), [])
        event, = reviews(motion([0, 30, 30]))
        self.assertEqual(event["kind"], "joint_jump")
        self.assertEqual(reviews(motion([0, 14.9, 0])), [])
        event, = reviews(motion([0, 15, 0]))
        self.assertEqual(event["kind"], "joint_reversal")

    def test_root_and_world_speed(self):
        c = motion([0] * 4)
        c.root = [[x, 0, 0] for x in (0, 0.2, 0, 0)]
        original = c.to_dict()
        data = analyze(c)
        self.assertEqual(c.to_dict(), original)
        self.assertEqual(data, json.loads(json.dumps(analyze(c), allow_nan=False)))
        event, = reviews(c)
        self.assertEqual((event["kind"], event["frame"]), ("root_reversal", 1))
        self.assertEqual(set(data["speeds"]), {"LeftHand", "RightHand", "LeftFoot", "RightFoot"})
        for values in data["speeds"].values():
            self.assertEqual(values, [0, 6, 6, 0])
        peaks = [e for e in data["events"] if e["kind"] == "hand_peak"]
        self.assertEqual([(e["frame"], e["value"]) for e in peaks], [(1, 6), (1, 6)])
        self.assertEqual(data["poses"][1]["LeftFoot"], fk_frame(c, 1)["LeftFoot"][1])
        c.root = [[x, 0, 0] for x in (0, 0.4, 0.8, 1.2)]
        self.assertEqual(reviews(c), [])
        c.root = [[x, 0, 0] for x in (0, 0.4, 0.4, 0.4)]
        event, = reviews(c)
        self.assertEqual((event["kind"], event["frame"]), ("root_jump", 1))

    def test_palms_follow_parent_rotation(self):
        data = analyze(motion([0, 90], "UpperTorso", axis=2))
        for side, sign in (("LeftHand", 1), ("RightHand", -1)):
            rest, rotated = data["palms"][side]
            self.assertEqual(rest, [sign, 0, 0])
            self.assertAlmostEqual(rotated[1], sign)
            self.assertAlmostEqual(math.hypot(*rotated), 1)

    def test_short_and_malformed_inputs(self):
        self.assertEqual(analyze(motion([0]))["events"], [])
        self.assertEqual(reviews(motion([0, 90])), [])
        for c in (motion([]), motion([0], fps=0), motion([0], fps=math.nan),
                  motion([math.inf]), motion([0], joint="Other")):
            with self.assertRaises(ValueError):
                analyze(c)
        c = motion([0, 0])
        for bad_root in ([[0, 0, 0]], [[0, 0], [0, 0]], [[0, 0, 0], [0, 0, math.nan]]):
            c.root = bad_root
            with self.assertRaises(ValueError):
                analyze(c)
