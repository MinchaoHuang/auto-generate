"""仅模拟 Edit 回读。所有输入均为合成数据，不连接 Studio。"""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from animgen.body_review import BODIES, _FixedStudio
from animgen.datatypes import Candidate
from animgen.ground_studio import _height, _markdown, _summary, annotate, compare_studio


def feet(x=0, height=.02):
    foot = dict(x=x, z=0, size=[1, .25, 1], bottom=-2+height, ground=-2, groundPart="Baseplate")
    return {"LeftFoot": foot, "RightFoot": {**foot, "bottom": -1}}


class MockClient:
    studio_id = "mock"

    def __init__(self, bad_time=False):
        self.cleaned = 0
        self.bad_time = bad_time
        self.closed = False

    def call_text(self, command, args, *, with_studio):
        return json.dumps({"studios": [{"id": "mock", "mode": "Edit", "persistedToCloud": False,
                                         "file": "example.rbxl"}]})

    def luau(self, code, **kwargs):
        if "local s = _G.AnimgenGround_" in code:
            self.cleaned += 1
        elif "return _G.setup(" in code:
            return json.dumps(dict(root=[0, 3, 0], length_s=.3, rest=feet()))
        elif "return _G.sample()" in code:
            return json.dumps(dict(time_s=self.t + (.01 if self.bad_time else 0),
                                   **feet(self.t * (1 if self.cleaned else 2), -.01 if self.cleaned else -.1)))
        return "ok"

    def close(self):
        self.closed = True


class MockStudio(_FixedStudio):
    def __init__(self, client):
        super().__init__({})
        self._mcp = client

    def _seek(self, t):
        self.mcp.t = t
        return t


class TestGroundStudio(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.source, self.out = Path(root.name)/"sample.json", Path(root.name)/"measure"
        self.source.write_text(json.dumps(Candidate("id", "test", "R15", 30, 10, {}, []).to_dict()))

    def compare(self):
        return compare_studio({"client": "mcp"}, "example.rbxl", self.source, self.source, self.out, 9, 2)

    def test_mock_readback(self):
        client = MockClient()
        with patch("animgen.ground_studio._FixedStudio", return_value=MockStudio(client)):
            summary = self.compare()
            with self.assertRaises(ValueError):
                self.compare()
        self.assertTrue(client.closed)
        self.assertEqual(client.cleaned, 2)
        self.assertEqual(summary["max_error_ms"], 1)
        data = json.loads(Path(summary["report"]).read_text())
        self.assertEqual(set(data["summary"]), set(BODIES))
        self.assertEqual(data["frames"], [7, 8, 9])
        self.assertIn("共同帧对", Path(summary["markdown"]).read_text())
        for body in BODIES:
            pair = data["summary"][body]
            self.assertEqual(pair["common_pairs"], 2)
            self.assertAlmostEqual(pair["before"]["max_depth"], .1)
            self.assertAlmostEqual(pair["after"]["max_depth"], .01)
            self.assertAlmostEqual(pair["delta"]["max_slip"], -1)
            self.assertAlmostEqual(pair["delta"]["min_height"], .09)

    def test_missing_contact_is_not_zero_slip(self):
        a = dict(root=[0, 3, 0], rest=feet(), samples=[feet(), feet(1)])
        for row in [a["rest"], *a["samples"]]:
            for foot in row.values():
                _height(foot)
        b = copy.deepcopy(a)
        b["samples"][-1]["LeftFoot"]["height"] = .5
        pair = _summary(a, b, 30)
        self.assertIsNone(pair["delta"]["max_slip"])
        self.assertEqual(pair["common_pairs"], 0)
        self.assertEqual(pair["delta"]["near_frames"], -1)
        b["root"][1] += .1
        with self.assertRaises(ValueError):
            _summary(a, b, 30)

    def test_recompute_verdict_and_estimate_independently(self):
        with patch("animgen.ground_studio._FixedStudio", return_value=MockStudio(MockClient())):
            data = json.loads(Path(self.compare()["report"]).read_text())
        self.assertTrue(data["verdict"]["accepted"])
        # 第一帧 Block 需要抬升 0.05，Masculine 最多抬升 0.02。
        # 第二帧所有体型已经腾空，最后一帧只测边界。
        for body in BODIES:
            for key in ("before", "after"):
                data[key][body]["samples"][1]["LeftFoot"]["bottom"] = -1
        before = data["before"]["Masculine"]["samples"]
        after = data["after"]["Masculine"]["samples"]
        before[0]["LeftFoot"]["bottom"] = -1.94
        after[0]["LeftFoot"]["bottom"] = -1.91
        after[2]["LeftFoot"]["bottom"] = -1.92
        data["after"]["Block"]["samples"][2]["LeftFoot"]["bottom"] = -2.05
        result = annotate(data)
        self.assertFalse(result["verdict"]["accepted"])
        self.assertTrue(data["verdict"]["accepted"])
        self.assertEqual(result["verdict"]["per_body"]["Masculine"]["lost_support_frames"], [7])
        self.assertEqual(result["verdict"]["per_body"]["Block"]["resolved_depth_frames"], [7, 9])
        self.assertIsNone(result["lift_estimate"]["frames"][1]["max_lift"])
        self.assertIn("丢失支撑帧", _markdown(result))
        # 修复后若读数达标，即使统一上移的估算仍无解也不阻断。
        after[0]["LeftFoot"]["bottom"] = -1.93
        result = annotate(data)
        self.assertTrue(result["verdict"]["accepted"])
        self.assertEqual(result["lift_estimate"]["infeasible_frames"], [7])
        after[0]["LeftFoot"]["bottom"] = -2.051
        result = annotate(data)
        self.assertFalse(result["verdict"]["accepted"])
        self.assertEqual(result["verdict"]["per_body"]["Masculine"]["new_depth_frames"], [7])
        after[0]["frame"] = 8
        with self.assertRaises(ValueError):
            annotate(data)

    def test_clock_mismatch_cleans_and_fails(self):
        client = MockClient(bad_time=True)
        with patch("animgen.ground_studio._FixedStudio", return_value=MockStudio(client)):
            with self.assertRaisesRegex(ValueError, "时钟"):
                self.compare()
        self.assertTrue(client.closed)
        self.assertEqual(client.cleaned, 1)
        self.assertFalse(self.out.exists())

    def test_no_fake_measurement(self):
        with patch("animgen.ground_studio._FixedStudio") as cls:
            with self.assertRaises(ValueError):
                compare_studio({"client": "fake"}, "example", self.source, self.source, self.out, 0)
            with self.assertRaises(ValueError):
                compare_studio({"client": "mcp"}, "example", self.source, self.source, self.out, -1)
            cls.assert_not_called()

    def test_long_window_nested_sample_json(self):
        from animgen.ground_studio import _samples
        from unittest.mock import Mock
        studio = Mock()
        studio._capture_guard.return_value = "guard "
        times = [i / 30 for i in range(13)]
        studio.mcp.luau.side_effect = [json.dumps([json.dumps({"time_s": t}) for t in times[i:i+6]])
                                       for i in range(0, len(times), 6)]
        self.assertEqual([p["time_s"] for p in _samples(studio, times)], times)
        self.assertEqual(studio.mcp.luau.call_count, 3)
        studio.mcp.luau.side_effect = ["[]"]
        with self.assertRaises(ValueError):
            list(_samples(studio, times))
