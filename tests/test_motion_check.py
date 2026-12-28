"""动作程序的默认流程：不评审不返工，看图核对后选定。"""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import test_program
from animgen import auto, motion_check, rework
from animgen.config import REPO_ROOT, load_config

load = test_program.load


class CheckFlowTest(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config(REPO_ROOT / "config" / "animgen.fake.toml")
        self.tmp = Path(tempfile.mkdtemp())
        self.cfg.generators = {"enabled": ["program"]}
        self.cfg.pipeline.update(out_dir=str(self.tmp), rework=True, motion_review=False)
        self.spec = self.tmp / "spec.json"
        self.spec.write_text(json.dumps(test_program.SPEC))
        self.out = self.tmp / "t_pg"
        for name, val in (("contact_sheet", None), ("_strike_sheets", {})):
            p = mock.patch(f"animgen.steps.{name}", return_value=val)
            p.start()
            self.addCleanup(p.stop)
        auto.start(self.cfg, [self.spec], verbose=False)

    def next(self):
        return auto.advance(self.cfg, ["t_pg"])[0]

    def state(self):
        return load(self.out / "auto.json")

    def pick(self, **k):
        (self.out / "check.json").write_text(json.dumps(k))

    def test_pick_without_judges(self):
        st = self.state()
        self.assertEqual(st["state"], "needs_check")
        self.assertFalse((self.out / "rounds").exists())
        cid = st["pending"][0]
        self.assertIn("check.json", self.next()["next_action"])
        self.pick(candidate="nope", saw="挥手")
        self.assertEqual(self.next()["state"], "needs_check")
        self.pick(candidate=cid)
        self.assertIn("saw", self.next()["next_action"])
        self.pick(candidate=cid, saw="右手挥了一下", why="更清楚")
        r = self.next()
        self.assertEqual((r["state"], r["selected"]), ("needs_vfx", cid))
        self.assertIsNone(load(self.out / "selected.json")["score"])
        row, = rework.report(self.cfg, ["t_pg"], .7)["rows"]  # 没有评审分，不能算过线
        self.assertEqual((row["passed"], row["final"]), (False, None))
        self.assertEqual(rework._first_and_final(self.state())[1][1], cid)

    def test_fix_spec_then_recapture_with_a_limit(self):
        for i in range(motion_check.MAX_FIXES):
            self.pick(candidate="stale", saw="x")
            self.spec.write_text(json.dumps({**load(self.spec), "text": f"改 {i}"}))
            self.assertEqual(self.next()["state"], "needs_check")
            self.assertFalse((self.out / "check.json").exists())
            self.assertEqual(self.state()["fixes"], i + 1)
        self.spec.write_text(json.dumps({**load(self.spec), "text": "又改"}))
        self.assertEqual(self.next()["state"], "failed")

    def test_hard_check_failures_are_listed(self):
        bad = {"candidates": {}, "generator": "program", "rejected_by_hard_check": {
            "c9": [{"check": "joint_flip", "detail": "右肘 80°", "severity": "error"}]}}
        st = self.state()
        motion_check.begin(self.cfg, st, bad)
        self.assertIn("右肘 80°", Path(st["check_task"]).read_text())
        self.assertIn("硬指标", auto._report(self.cfg, st)["next_action"])

    def test_daily_config(self):
        self.assertTrue(motion_check.enabled(load_config(REPO_ROOT / "config" / "animgen.toml")))


if __name__ == "__main__":
    unittest.main()
