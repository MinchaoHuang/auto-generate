"""自动流程套力度层：只对右手单次直拳、上勾拳、斜劈，套完硬指标不过就退回原候选。"""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from animgen import steps
from animgen.datatypes import MotionSpec
from animgen.tools import force_layer as fl


def spec(clip, text, **k):
    return MotionSpec(clip=clip, category="combat", text=text, **k)


class ForceAutoTest(unittest.TestCase):
    def test_which_clips_get_the_layer(self):
        self.assertEqual(fl.auto_plan(spec("p", "右手直拳"))["mode"], "replace")
        self.assertEqual(fl.auto_plan(spec("u", "右手上勾拳"))["preset"], "uppercut_right")
        self.assertEqual(fl.auto_plan(spec("s", "右手斜劈"))["mode"], "both")
        for s in (spec("c", "左直拳右直拳连招"), spec("k", "回旋踢"), spec("w", "双手往上掀"), spec("p", "右手直拳", loop=True),
                  spec("p", "右手直拳", force={"mode": "off"})):
            self.assertEqual(fl.auto_plan(s), {})
        goal = {"keyposes": [{"frame": 5, "goal": {"drop": 0.1}}]}
        self.assertEqual(fl.auto_plan(spec("p", "右手直拳", kimodo=goal))["mode"], "both")
        self.assertEqual(fl.auto_plan(spec("s", "右手斜劈", kimodo=goal)), {})

    def _run(self, text, ok=True):
        c = SimpleNamespace(id="a")
        new = SimpleNamespace(id="a_force", to_dict=lambda: {})
        chk = SimpleNamespace(ok=ok, issues=[])
        checks = {"a": SimpleNamespace(ok=True)}
        with tempfile.TemporaryDirectory() as d, mock.patch.object(fl, "apply_checked", return_value=(new, None, chk, 4)), \
                mock.patch("animgen.tools.arm_clear.clear_arms", return_value={}):
            return [x.id for x in steps._add_force([c], spec("x", text), checks, None, Path(d), lambda *a: None)]

    def test_layered_version_replaces_or_joins_the_plain_one(self):
        self.assertEqual(self._run("右手直拳"), ["a_force"])
        self.assertEqual(self._run("右手斜劈"), ["a", "a_force"])
        self.assertEqual(self._run("右手直拳", ok=False), ["a"])
        self.assertEqual(self._run("回旋踢"), ["a"])


if __name__ == "__main__":
    unittest.main()
