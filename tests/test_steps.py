"""用假数据配置测工具链：preview → （模拟 agent 写 reviews）→ rank → pick。"""

import json
import tempfile
import unittest
from pathlib import Path

from animgen import steps
from animgen.config import REPO_ROOT, load_config


class StepsTest(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config(REPO_ROOT / "config" / "animgen.fake.toml")
        self.tmp = Path(tempfile.mkdtemp())
        self.cfg.pipeline["out_dir"] = str(self.tmp)
        self.spec = self.tmp / "spec.json"
        self.spec.write_text(json.dumps({"clip": "t_clip", "category": "emote", "text": "测试", "router_hint": "fake",
                                         "frames": 30, "n_candidates": 3, "start_pose": None, "end_pose": None}))

    def test_round_trip(self):
        res = steps.preview(self.cfg, self.spec, verbose=False)
        self.assertEqual(len(res["candidates"]), 3)
        self.assertTrue(Path(res["critic_task"]).exists())
        ids = list(res["candidates"])
        Path(res["reviews_path"]).write_text(json.dumps(
            {"reviews": [{"candidate_id": c, "score": 0.1 * (i + 1), "notes": []} for i, c in enumerate(ids)]}))
        ranked = steps.rank(self.cfg, "t_clip", reviewer="test")
        self.assertEqual(ranked["ranking"][0]["candidate_id"], ids[-1])
        rec = steps.pick(self.cfg, "t_clip", ids[0])
        self.assertEqual(rec["agent_rank"], 3)

    def test_rank_rejects_missing_candidate(self):
        res = steps.preview(self.cfg, self.spec, verbose=False)
        Path(res["reviews_path"]).write_text(json.dumps({"reviews": [{"candidate_id": list(res["candidates"])[0], "score": 1}]}))
        with self.assertRaises(SystemExit):
            steps.rank(self.cfg, "t_clip")

    def test_vfx_round_trip(self):
        res = steps.preview(self.cfg, self.spec, verbose=False)
        ids = list(res["candidates"])
        Path(res["reviews_path"]).write_text(json.dumps(
            {"reviews": [{"candidate_id": c, "score": 0.5, "notes": []} for c in ids]}))
        steps.rank(self.cfg, "t_clip")
        plan = {"markers": [{"name": "hit", "frame": 10}],
                "effects": [{"marker": "hit", "template": "element_burst", "attach": "RightHand"}],
                "procedural": [{"layer": "foot_plant"}]}
        (self.tmp / "t_clip" / "vfx.json").write_text(json.dumps(plan))
        out = steps.vfx(self.cfg, "t_clip", verbose=False)
        self.assertEqual(out["max_sync_error_frames"], 0)
        lua = (self.tmp / "t_clip" / "export" / "t_clip.vfx.luau").read_text(encoding="utf-8")
        self.assertIn('template = "element_burst"', lua)
        self.assertTrue(lua.strip().endswith("}"))

    def test_vfx_plan_validation(self):
        errs = steps.validate_vfx_plan(
            {"markers": [{"name": "a", "frame": 99}],
             "effects": [{"marker": "b", "template": "nope"}], "procedural": [{"layer": "x"}]},
            frames=30, templates=["element_burst"])
        self.assertEqual(len(errs), 4)


if __name__ == "__main__":
    unittest.main()
