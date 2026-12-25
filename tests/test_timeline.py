"""tools/timeline（多段描述时间轴）的单测，用合成候选，不需要 Kimodo 和 Studio。"""

import unittest

from animgen.datatypes import MotionSpec
from animgen.tools import timeline as T
from test_beats import make, punch

SEGS = [
    {"label": "windup", "duration": 0.8, "prompt": "A person raises the right arm and pulls it back."},
    {"label": "strike", "duration": 0.5, "prompt": "A person drives the right arm straight forward."},
    {"label": "recover", "duration": 0.7, "prompt": "A person lowers the arm and stands relaxed."},
]


def spec(**kimodo):
    return MotionSpec(clip="t", category="combat", text="t", router_hint="kimodo", frames=60, kimodo=kimodo)


def hands_on_head(j, f):
    """双手抱头：上臂前举再向内收，前臂弯回来，手落在头两侧（暴力搜出来的角度）。"""
    if j.endswith("UpperArm"):
        return [2.1, 0.0, 1.5 if j.startswith("Left") else -1.5]
    if j.endswith("LowerArm"):
        return [1.2, 0.0, 0.0]
    return [0.0, 0.0, 0.0]


class TestTimeline(unittest.TestCase):
    def test_normalize_frames(self):
        segs = T.normalize(SEGS)
        self.assertEqual([(s["start"], s["end"]) for s in segs], [(0, 24), (24, 39), (39, 60)])
        self.assertEqual(T.total_frames(SEGS), 60)
        self.assertIn(" | ", T.joined_prompt(SEGS))

    def test_normalize_rejects(self):
        with self.assertRaises(ValueError):
            T.normalize([{"prompt": "x", "duration": 0.2}])  # 6 帧，太短
        with self.assertRaises(ValueError):
            T.normalize([{"duration": 1.0}])
        with self.assertRaises(ValueError):
            T.normalize([{"prompt": "x", "duration": 6}, {"prompt": "y", "duration": 5}])  # 11 秒

    def test_validate_spec(self):
        self.assertEqual(T.validate_spec(spec(segments=SEGS)), [])
        self.assertEqual(T.validate_spec(spec(prompt="A person punches.")), [])
        errs = T.validate_spec(spec(segments=SEGS[:2]))  # 39 帧对 spec 60 帧
        self.assertTrue(errs and "60" in errs[0])
        self.assertTrue(T.validate_spec(spec()))  # 没有 prompt 也没有 segments
        # variant 各自写法：一个分段一个一句话
        ok = spec(variants=[{"label": "seg", "segments": SEGS}, {"label": "one", "prompt": "A person punches."}])
        self.assertEqual(T.validate_spec(ok), [])
        bad = spec(variants=[{"label": "seg", "segments": SEGS}, {"label": "empty"}])
        self.assertTrue(T.validate_spec(bad))

    def test_candidate_segments_after_conform(self):
        segs = T.normalize(SEGS)
        c = make(60, meta={"kimodo_segments": segs})
        self.assertEqual([(s["start"], s["end"]) for s in T.candidate_segments(c)], [(0, 24), (24, 39), (39, 60)])
        # 源 61 帧整段变速成 60 帧：段界几乎不动
        c = make(60, meta={"kimodo_segments": segs, "src_frames": 61, "src_window": [0.0, 60.0]})
        self.assertEqual([s["start"] for s in T.candidate_segments(c)], [0, 24, 38])
        # 裁掉开头 10 帧：第一段变短
        c = make(50, meta={"kimodo_segments": segs, "src_frames": 60, "src_window": [10.0, 59.0]})
        self.assertEqual([(s["start"], s["end"]) for s in T.candidate_segments(c)], [(0, 14), (14, 29), (29, 50)])
        self.assertIsNone(T.candidate_segments(make(10)))

    def test_timing_peak_segment(self):
        # punch()：50–54 帧快速伸肘，手速峰应落在 strike 段（第 45–59 帧）
        segs = [{"label": "windup", "prompt": "a", "start": 0, "end": 45},
                {"label": "strike", "prompt": "b", "start": 45, "end": 60},
                {"label": "recover", "prompt": "c", "start": 60, "end": 70}]
        t = T.timing(make(70, punch), segs)
        self.assertEqual(t["peak_segment"], "strike")
        self.assertTrue(50 <= t["peak_frame"] <= 56)
        self.assertEqual(len(t["segments"]), 3)

    def test_hands_near_head(self):
        self.assertEqual(T.hands_near_head(make(10))["ratio"], 0.0)
        hh = T.hands_near_head(make(10, hands_on_head))
        self.assertEqual(hh["ratio"], 1.0)
        self.assertEqual(hh["longest"], 10)


if __name__ == "__main__":
    unittest.main()
