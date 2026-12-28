"""自造画笔：agent 写的 Luau 层走同一套编译、检查、预览、导出。"""
import json
import re
import tempfile
import unittest
from pathlib import Path

from animgen import fx_brush, fx_program, publish, vfx_review
from animgen.config import REPO_ROOT
from animgen.vfx_recipes import expand
from tests.test_offline_fx import LUAU, cand, run

DOC = (REPO_ROOT / ".agents/skills/animgen-vfx/brush.md").read_text(encoding="utf-8")
RING = re.search(r"```lua\n(.*?)```", DOC, re.S)[1]  # 说明里的例子，要一直能跑
HEAD = '--[[brush {"about": "测试", "fields": {}} ]]\n'


def brush(body, build="", head=HEAD):
    return f"{head}return function(env, L)\n{build}\nreturn function(t, alpha, cf, s)\n{body}\nend end"


class Case(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.lib, self.own = Path(t.name) / "library", Path(t.name) / "out/brushes"
        for d in (self.lib / "vfx_brushes", self.lib / "vfx_plans", self.lib / "vfx_recipes", self.own):
            d.mkdir(parents=True)

    def plan(self, code, name="ring", **kw):
        (self.own / f"{name}.luau").write_text(code, encoding="utf-8")
        self.raw = {"layers": [{"kind": name, "frames": [5, 15], **kw}]}
        return expand(self.raw, self.lib / "vfx_recipes", self.own)

    def ok(self, code, **kw):
        plan, errs = self.plan(code, **kw)
        self.assertEqual(errs, [])
        return plan


class CompileTest(Case):
    def test_fields_get_defaults_and_keyframes(self):
        L = self.ok(RING, radius=[[5, 1], [15, 2, "out"]])["effects"][0]["params"]["layers"][0]
        self.assertEqual((L["radius"], L["count"], L["brush"], L["n"]), ([[0, 1], [0.3333, 2, "out"]], 6, True, 0))

    def test_errors_name_the_field(self):
        for kw, word in (({"radius": "a"}, "radius"), ({"count": "a"}, "count"), ({"look": "x"}, "look"), ({"edge": "red"}, "edge"), ({"colour": 1}, "colour")):
            with self.subTest(kw):
                self.assertTrue(any(word in e for e in self.plan(RING, **kw)[1]))
        self.assertIn("brush.md", expand({"layers": [{"kind": "nope", "frames": [0, 5]}]}, self.lib / "vfx_recipes")[1][0])

    def test_required_field(self):
        code = RING.replace('"keys": true', '"keys": true, "required": true')
        self.assertTrue(any("radius 要写" in e for e in self.plan(code)[1]))
        self.ok(code, radius=2)

    def test_code_that_cannot_ship_is_refused(self):
        for bad, word in (("game.Players:ClearAllChildren()", "game"), ("local p = Instance.new('Part')", "env.new"), ("local x = math.random()", "L.seed"),
                          ("task.wait()", "t"), ("local x = 'rbxassetid://1'", "素材")):
            errs = self.plan(brush(bad))[1]
            self.assertTrue(any("第 5 行" in e and word in e for e in errs), (bad, errs))
        self.ok(brush("-- game, workspace 写在注释里没事\nlocal x = 'game'"))
        self.assertTrue(any("开头" in e for e in self.plan("return 1")[1]))

    def test_own_copy_wins_and_shared_one_is_protected(self):
        (self.lib / "vfx_brushes/ring.luau").write_text(RING, encoding="utf-8")
        new = RING.replace("t * 3", "t * 4")
        plan = self.ok(new)
        self.assertEqual(plan["brushes"]["ring"], new)
        self.assertEqual(fx_brush.clash(self.lib, "a", plan["brushes"]), [])
        (self.lib / "vfx_plans/b.json").write_text(json.dumps(self.raw), encoding="utf-8")
        self.assertIn("b", fx_brush.clash(self.lib, "a", plan["brushes"])[0])
        self.assertEqual(fx_brush.clash(self.lib, "b", plan["brushes"]), [])

    def test_changed_code_needs_a_new_export(self):
        out = self.own.parent
        self.plan(RING)
        (out / "vfx.json").write_text(json.dumps(self.raw), encoding="utf-8")
        (out / "vfx_preview.json").write_text(json.dumps({"candidate": "c", "plan": self.raw, "brushes": fx_brush.shas(self.own, ["ring"])}), encoding="utf-8")
        self.assertIsNotNone(vfx_review.exported(out, "c"))
        (self.own / "ring.luau").write_text(RING + "\n", encoding="utf-8")
        self.assertIsNone(vfx_review.exported(out, "c"))

    def test_game_kit_knows_which_brushes_to_ship(self):
        rec = {"bundle": {"effects": self.ok(RING)["effects"]}}
        self.assertEqual(publish._brushes({"animations": {"a": rec, "b": {}}}, None), ["ring"])
        self.assertEqual(publish._brushes({"animations": {"a": rec, "b": {}}}, ["b"]), [])


@unittest.skipUnless(LUAU, "没有 luau 命令行：bash scripts/setup_offline.sh")
class RunTest(Case):
    def check(self, code, **kw):
        plan = self.ok(code, **kw)
        measured, errs = fx_brush.check(cand(), plan)
        return fx_program.cost(self.raw, fx_brush.load({"ring"}, self.lib, self.own)[0], measured), errs

    def test_example_draws_and_is_counted(self):
        got, _ = run(self.ok(RING), [4, 10, 20])
        self.assertEqual([len(got[f]["parts"]) for f in (4, 10, 20)], [0, 6, 0])
        cost, errs = self.check(RING)
        self.assertEqual((errs, cost["pc"]["parts"], cost["phone"]["parts"]), ([], 6, 5))
        self.assertEqual(fx_program.over(cost), [])
        self.assertTrue(fx_program.over(self.check(RING, count=200)[0]))

    def test_problems_are_caught_before_drawing(self):
        part = "env.new('Part', {Size = Vector3.one, CFrame = cf})"
        for body, build, word in (("local x = nil + 1", "", "第 5 行"), (part, "", "同一时刻"),
                                  ("env.character:FindFirstChild('Head').Transparency = 1", "", "不能改角色"),
                                  ("env.new('Part', {Colour = cf})", "", "没有属性 Colour"),
                                  ("env.new('Part', {Parent = env.character})", "", "env.folder"),
                                  ("if t > last then last = t " + part + " end", "local last = -1", "60 次"), ("", "", "没画出东西")):
            with self.subTest(body):
                errs = self.check(brush(body, build))[1]
                self.assertTrue(any(word in e for e in errs), errs)

    def test_copy_of_a_body_part_keeps_its_shape_and_stays_put(self):
        code = brush("c.Transparency = 1 - alpha", "local c = env.copy(env.character:FindFirstChild('Head'), {Color = Color3.new(0, 0, 0)})")
        self.assertEqual(self.check(code)[1], [])
        got, _ = run(self.ok(code), [6, 10])
        self.assertEqual([p["body"] for p in got[6]["parts"]], ["Head"])
        self.assertEqual(got[6]["parts"][0]["cf"], got[10]["parts"][0]["cf"])

    def test_beams_and_trails_and_lights_work(self):
        code = brush("draw({cf.Position, cf.Position + Vector3.yAxis, cf.Position + Vector3.one * 2}, function() return 1 end, function() return alpha end)\n"
                     "p.CFrame = cf * CFrame.new(t * 5, 0, 0)",
                     "local draw = env.band(2)\nlocal p = env.new('Part', {Transparency = 1})\nlocal a, b = env.new('Attachment', {Parent = p}), env.new('Attachment', {Parent = p, Position = Vector3.yAxis})\n"
                     "env.new('Trail', {Parent = p, Attachment0 = a, Attachment1 = b, Lifetime = 0.2})\nenv.new('PointLight', {Parent = p, Range = 6})")
        self.assertEqual(self.check(code)[1], [])
        s = run(self.ok(code), [10])[0][10]
        self.assertTrue(s["beams"] and s["strips"] and s["lights"])


if __name__ == "__main__":
    unittest.main()
