"""发布流程（假 Studio）：dry run → 上传 → 内容不变跳过 → 改了发新版本 → game kit。"""

import json
import tempfile
import unittest
from pathlib import Path

from animgen import publish, steps
from animgen.config import REPO_ROOT, load_config


class PublishTest(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config(REPO_ROOT / "config" / "animgen.fake.toml")
        self.tmp = Path(tempfile.mkdtemp())
        self.cfg.pipeline["out_dir"] = str(self.tmp / "out")
        # 发布记录写到临时 library，模板等仍从 repo 的 library 读
        self.lib = self.tmp / "lib"
        (self.lib / "published").mkdir(parents=True)
        for d in ("vfx_templates", "vfx_recipes", "rubric", "poses", "specs"):
            (self.lib / d).symlink_to(REPO_ROOT / "library" / d)
        self.cfg.pipeline["library_dir"] = str(self.lib)
        spec = self.tmp / "spec.json"
        spec.write_text(json.dumps({"clip": "t_clip", "category": "emote", "text": "测试", "router_hint": "fake",
                                    "frames": 30, "n_candidates": 2, "start_pose": None, "end_pose": None}))
        res = steps.preview(self.cfg, spec, verbose=False)
        Path(res["reviews_path"]).write_text(json.dumps(
            {"reviews": [{"candidate_id": c, "score": 0.5, "notes": []} for c in res["candidates"]]}))
        steps.rank(self.cfg, "t_clip")
        plan = {"markers": [{"name": "hit", "frame": 10}],
                "effects": [{"marker": "hit", "template": "element_burst", "attach": "RightHand"}],
                "procedural": [{"layer": "foot_plant"}]}
        (self.tmp / "out" / "t_clip" / "vfx.json").write_text(json.dumps(plan))
        steps.vfx(self.cfg, "t_clip", verbose=False)

    def test_creator_parse(self):
        self.assertEqual(publish.parse_creator("group:42"), {"type": "Group", "id": 42})
        with self.assertRaises(SystemExit):
            publish.parse_creator("team:1")

    def test_dry_run_does_not_write(self):
        res = publish.publish(self.cfg, ["t_clip"], verbose=False)
        self.assertTrue(res["dry_run"])
        self.assertEqual(res["plan"][0]["action"], "new")
        self.assertEqual(res["plan"][0]["markers"], ["hit"])
        self.assertFalse((self.lib / "published" / "animations.json").exists())

    def test_upload_needs_creator(self):
        with self.assertRaises(SystemExit):
            publish.publish(self.cfg, ["t_clip"], upload=True, verbose=False)

    def test_upload_skip_update_and_kit(self):
        res = publish.publish(self.cfg, ["t_clip"], upload=True, creator="user:7", verbose=False)
        aid = res["plan"][0]["asset_id"]
        reg = publish.load_registry(self.cfg)["animations"]["t_clip"]
        self.assertEqual((reg["creator"], reg["version"]), ("user:7", 1))
        self.assertEqual(reg["bundle"]["effects"][0]["template"], "element_burst")
        again = publish.publish(self.cfg, ["t_clip"], upload=True, verbose=False)
        self.assertEqual(again["plan"][0]["action"], "skip")
        # 改 marker → 同一个资产发新版本
        kf_path = self.tmp / "out" / "t_clip" / "export" / "t_clip.keyframes.json"
        kf = json.loads(kf_path.read_text())
        kf["markers"][0]["frame"] = 12
        kf_path.write_text(json.dumps(kf))
        upd = publish.publish(self.cfg, ["t_clip"], upload=True, verbose=False)
        self.assertEqual((upd["plan"][0]["action"], upd["plan"][0]["asset_id"]), ("update", aid))
        with self.assertRaises(SystemExit):  # 已发布的资产不能换所有者
            kf["markers"][0]["frame"] = 14
            kf_path.write_text(json.dumps(kf))
            publish.publish(self.cfg, ["t_clip"], upload=True, creator="group:9", verbose=False)
        kit = Path(res["game_kit"])
        mod = (kit / "AnimgenAnimations.luau").read_text(encoding="utf-8")
        self.assertIn(f'animationId = "rbxassetid://{aid}"', mod)
        for f in ("AnimgenPlayer.luau", "VfxRuntime.luau", "ProceduralLayers.luau", "FxKit.luau",
                  "Templates/element_burst.luau"):
            self.assertTrue((kit / f).exists(), f)

    def test_loop_and_travel_reach_the_kit_without_reupload(self):
        publish.publish(self.cfg, ["t_clip"], upload=True, creator="user:7", verbose=False)
        # 发布记录里是旧的表（没有位移）；动画没变，只刷新表，不重传
        reg = publish.load_registry(self.cfg)
        reg["animations"]["t_clip"]["bundle"].pop("travel", None)
        publish.save_registry(self.cfg, reg)
        kf_path = self.tmp / "out" / "t_clip" / "export" / "t_clip.keyframes.json"
        kf = json.loads(kf_path.read_text())
        kf["root"] = [[0, 0, -0.1 * i] for i in range(kf["frames"])]
        kf_path.write_text(json.dumps(kf))
        publish.publish(self.cfg, ["t_clip"], upload=True, verbose=False)
        reg["animations"]["t_clip"]["hash"] = publish.content_hash(kf)
        publish.save_registry(self.cfg, reg)
        res = publish.publish(self.cfg, ["t_clip"], upload=True, verbose=False)
        self.assertEqual(res["plan"][0]["action"], "skip")
        mod = (Path(res["game_kit"]) / "AnimgenAnimations.luau").read_text(encoding="utf-8")
        self.assertIn("travel = {", mod)
        self.assertIn("loop = false", mod)
        kf["meta"]["loop"] = {"period_s": 1.0, "speed": 3.7}
        kf_path.write_text(json.dumps(kf))
        res = publish.publish(self.cfg, ["t_clip"], upload=True, verbose=False)
        self.assertEqual(res["plan"][0]["action"], "skip")
        mod = (Path(res["game_kit"]) / "AnimgenAnimations.luau").read_text(encoding="utf-8")
        self.assertIn("natural_speed = 3.7", mod)
        self.assertNotIn("travel = {", mod)

    def test_grant_dry_run(self):
        publish.publish(self.cfg, ["t_clip"], upload=True, creator="user:7", verbose=False)
        res = publish.grant(self.cfg, ["t_clip"], 123)
        self.assertEqual(res["request"]["subjectType"], "Universe")
        self.assertEqual(res["request"]["action"], "Use")


if __name__ == "__main__":
    unittest.main()
