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

    def test_vfx_keeps_the_authors_plan_when_the_clip_pivots(self):
        # 拧脚的参数曾写进作者的计划，导出收据和 vfx.json 对不上，自动流程停在 needs_vfx（2026-12-28）
        res = steps.preview(self.cfg, self.spec, verbose=False)
        out, cid = self.tmp / "t_clip", list(res["candidates"])[0]
        f = out / "candidates" / f"{cid}.json"
        cand = json.loads(f.read_text(encoding="utf-8"))
        cand["meta"]["pivot"] = {"LeftFoot": [[5, 12]]}
        f.write_text(json.dumps(cand), encoding="utf-8")
        plan = {"candidate": cid, "markers": [{"name": "hit", "frame": 10}],
                "effects": [{"marker": "hit", "template": "element_burst", "attach": "RightHand"}], "procedural": [{"layer": "foot_plant"}]}
        (out / "vfx.json").write_text(json.dumps(plan), encoding="utf-8")
        steps.vfx(self.cfg, "t_clip", verbose=False)
        self.assertEqual(json.loads((out / "vfx_preview.json").read_text(encoding="utf-8"))["plan"], plan)
        self.assertIn("pivots", (out / "export" / "t_clip.bundle.json").read_text(encoding="utf-8"))

    def test_vfx_plan_validation(self):
        errs = steps.validate_vfx_plan(
            {"markers": [{"name": "a", "frame": 99}],
             "effects": [{"marker": "b", "template": "nope"}], "procedural": [{"layer": "x"}]},
            frames=30, templates=["element_burst"])
        self.assertEqual(len(errs), 4)

    def test_procedural_validation(self):
        ok = [{"layer": "foot_plant", "params": {"step": 0.3}},
              {"layer": "look_at", "params": {"target": "enemy", "offset": [0, 1.8, -6]}},
              {"layer": "hand_reach", "params": {"side": "Left", "target": "enemy",
                                                 "window": {"start": "a", "peak": 12, "finish": 20}}}]
        self.assertEqual(steps.validate_procedural(ok, {"a"}, 30), [])
        bad = [{"layer": "foot_plant", "params": {"stride": 1}},          # 不认识的参数
               {"layer": "look_at", "params": {}},                        # 没目标
               {"layer": "hand_reach", "params": {"side": "Up", "offset": [0, 1], "window": {"start": "zz", "peak": 99}}}]
        errs = steps.validate_procedural(bad, {"a"}, 30)
        self.assertEqual(len(errs), 7, errs)


if __name__ == "__main__":
    unittest.main()
