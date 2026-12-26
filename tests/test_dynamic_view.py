"""动态回放仅嵌入数据，离线可读，不让候选描述提前关闭 script。"""
import json
import unittest

from animgen import r15
from animgen.dynamic_view import render


def sample(fps=30, frames=2):
    pose = {j: [0, 0, 0] for j in r15.JOINTS}
    speeds = {j: [0] * frames for j in ("LeftHand", "RightHand", *r15.FEET)}
    return {"id": "预览", "frames": frames, "fps": fps, "poses": [pose] * frames,
            "speeds": speeds, "events": []}


class TestDynamicView(unittest.TestCase):
    def test_standalone_preserves_timebase_and_rig(self):
        reports = [sample(24, 1), sample(60, 6)]
        html = render(reports)
        self.assertNotIn(" src=", html)
        self.assertNotIn(" href=", html)
        data = json.loads(html.split('id="data">')[1].split('</script>')[0])
        self.assertEqual(data["reports"], reports)
        self.assertEqual(data["parent"], r15.PARENT)

    def test_script_escape(self):
        report = sample()
        report["id"] = '</ScRipt><img src="invalid">'
        report["events"] = [dict(note=report["id"], joint="LeftHand", level="review",
                                 kind="joint_jump", value=31, unit="deg", frame=1, start=0, end=1)]
        html = render([report])
        self.assertNotIn(report["id"], html)
        self.assertEqual(json.loads(html.split('id="data">')[1].split('</script>')[0])["reports"], [report])
        self.assertNotIn("innerHTML", html)
        self.assertEqual(html.lower().count("</script>"), 2)

    def test_bad_inputs(self):
        for reports in ([], [sample()] * 3, [sample(0)], [sample(frames=0)],
                        [dict(sample(), frames=5)], [dict(sample(), speeds={"x": [float("nan")]})]):
            with self.subTest(reports=reports), self.assertRaises(ValueError):
                render(reports)
