"""实时播放时 marker 触发时刻的汇总。"""
import unittest

from animgen.tools.studio import marker_timing


class MarkerTiming(unittest.TestCase):
    def test_late_frames_and_missing(self):
        ss = [{"t": i / 30, "RightHand": [0, 0, i * 0.1, 1], "LeftHand": [0, 0, 0, 1], "RightKnee": 0, "LeftKnee": 0}
              for i in range(10)]
        run = {"samples": ss, "fired": [{"name": "hit", "frame": 3, "wall": 4 / 30, "ct": 4 / 30}]}
        got = marker_timing(run, 30, [{"name": "hit", "frame": 3}, {"name": "end", "frame": 8}])
        self.assertEqual(got[0]["late_frames"], 1.0)
        self.assertEqual(got[0]["right_hand"]["speed"], 3.0)
        self.assertFalse(got[1]["fired"])

    def test_empty_run(self):
        self.assertEqual(marker_timing({"samples": [], "fired": []}, 30, []), [])


if __name__ == "__main__":
    unittest.main()
