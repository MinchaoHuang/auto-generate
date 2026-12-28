import json
import tempfile
import unittest
from pathlib import Path

from animgen import auto, lessons, fx_program, vfx_review
from animgen.config import REPO_ROOT, load_config
from animgen.vfx_recipes import expand

RECIPES = REPO_ROOT / "library/vfx_recipes"
ARC = {"kind": "arc", "frames": [10, 25], "radius": [[10, 1], [16, 3, "out"]], "span": 120, "width": 1}


class CompileTest(unittest.TestCase):
    def test_layers_become_effects_and_markers(self):
        plan = {"element": "wind", "markers": [{"name": "release", "frame": 10}],
                "layers": [ARC, {"kind": "light", "frames": [10, 20]}, {"kind": "ribbon", "at": "LeftHand", "frames": [4, 12]}]}
        got, errs = expand(plan, RECIPES)
        self.assertEqual(errs, [])
        self.assertEqual(got["element"], "air")  # 原句的“风”对上元素表里的名字
        self.assertNotIn("layers", got)
        self.assertEqual([(m["name"], m["frame"]) for m in got["markers"]], [("fx_4", 4), ("release", 10)])
        by = {e["marker"]: e["params"]["layers"] for e in got["effects"]}
        self.assertEqual([x["kind"] for x in by["release"]], ["arc", "light"])
        arc = by["release"][0]
        self.assertEqual(arc["radius"], [[0, 1], [0.2, 3, "out"]])  # 帧换成从这层开始算的秒
        self.assertEqual((arc["dur"], arc["follow"], arc["span_max"]), (0.5, False, 120))
        self.assertTrue(by["fx_4"][0]["follow"])
        self.assertIn("layers", plan)  # 不改传进来的计划

    def test_errors_name_the_layer(self):
        bad = [({**ARC, "kind": "slash"}, "kind"), ({**ARC, "frames": [9, 9]}, "frames"), ({**ARC, "colour": "main"}, "colour"),
               ({**ARC, "radius": [[12, 1], [10, 2]]}, "顺序"), ({**ARC, "at": "Hand"}, "部位"), ({**ARC, "color": "red"}, "color"),
               ({**ARC, "width": [[10, 1, "bounce"]]}, "缓动"), ({"kind": "shards", "frames": [0, 9]}, "缺"),
               ({"kind": "shards", "frames": [0, 9], "count": 5, "size": [1, 1], "fly": 20}, "fly"),
               ({"kind": "particles", "frames": [0, 9], "size": [1, 1], "life": [1, 1], "speed": [1, 1]}, "burst"),
               ({"kind": "shards", "frames": [0, 9], "count": 400, "size": [1, 1]}, "部件")]
        for layer, word in bad:
            errs = expand({"layers": [layer]}, RECIPES)[1]
            self.assertTrue(any(word in e for e in errs), (layer, errs))

    def test_shots_cover_start_and_end(self):
        fr = fx_program.shot_frames({"layers": [ARC, {**ARC, "frames": [40, 80]}]}, 60)
        self.assertLessEqual(fr[0], 12)
        self.assertGreater(fr[-1], 70)
        self.assertLessEqual(len(fr), 12)


class CostTest(unittest.TestCase):
    def test_beams_are_counted(self):
        got = fx_program.cost({"layers": [{**ARC, "id": "刃"}, {**ARC, "frames": [30, 40]}, {"kind": "ribbon", "at": "LeftHand", "frames": [12, 20]}]})
        self.assertEqual((got["pc"]["beams"], got["pc"]["frame"]), (8 * 16 + 16 * 16, 12))  # 不同时出现的不加在一起
        self.assertEqual(got["phone"]["beams"], (8 + 16) * 9)
        self.assertNotIn("warning", got)

    def test_warns_about_phones_and_min_quality_helps(self):
        ring = {**ARC, "span": 360}
        got = fx_program.cost({"layers": [{**ring, "id": f"环{i}"} for i in range(4)]})
        self.assertIn("环0", got["warning"])
        got = fx_program.cost({"layers": [ring, *[{**ring, "min_quality": 0.6}] * 3]})
        self.assertEqual((got["phone"]["beams"], got["pc"]["beams"]), (216, 4 * 384))
        self.assertNotIn("warning", got)

    def test_numbers_match_the_luau_template(self):
        """条数写在两处，改一处忘了另一处时这里会报。"""
        import re

        src = (REPO_ROOT / "library/vfx_templates/fx_layers.luau").read_text(encoding="utf-8")
        self.assertIn("local rich = env.quality > 0.5", src)  # 手机正好是 0.5，要落在省的一档
        tiers = [tuple(map(int, re.search(rf"local {k} = if rich then (\d+) else (\d+)", src).groups())) for k in ("layers", "cores")]
        self.assertEqual({"pc": sum(x[0] for x in tiers), "phone": sum(x[1] for x in tiers)}, fx_program.BANDS)
        for kind, n in fx_program.SEGMENTS.items():
            self.assertRegex(src.split(f"function BUILD.{kind}(")[1][:120], rf"local n = {n}\b")
        self.assertIn("math.clamp(math.ceil(L.span_max / 15), 8, 24)", src)


class ReviewGateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.cfg = load_config(REPO_ROOT / "config/animgen.toml")
        self.cfg.pipeline.update(out_dir=str(root / "out"), library_dir=str(root / "lib"), vfx_review=True)
        self.out = root / "out" / "c"
        self.out.mkdir(parents=True)
        self.dump("preview.json", {"spec": {"request": "甩出风刃", "fps": 30}})
        auto._save_auto(self.cfg, {"clip": "c", "state": "needs_vfx", "selected": "c1", "history": [], "reason": None})

    def dump(self, name, data):
        (self.out / name).parent.mkdir(parents=True, exist_ok=True)
        (self.out / name).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def export(self, tag):
        plan = {"candidate": "c1", "layers": [ARC], "note": tag}
        self.dump("vfx.json", plan)
        self.dump("vfx_preview.json", {"candidate": "c1", "plan": plan, "shot_frames": [11], "shots": {"air/Masculine": ["x/air_Masculine_011.png"]}})
        self.dump("vfx/sheet.png", tag)
        (self.out / "export").mkdir(exist_ok=True)
        (self.out / "export" / "c.vfx.luau").write_text(tag)

    def judge(self, k, **scores):
        """scores：v1=(a 的分, b 的分)，按版本给，由 key.json 换成字母。"""
        key = json.loads((self.out / f"vfx_rounds/r{k}/key.json").read_text())
        for n, j in enumerate("ab"):
            self.dump(f"vfx_rounds/r{k}/reviews_{j}.json", {"reviews": [
                {"id": x, "saw": "光", "score": scores[f"v{v}"][n], "problems": [{"tag": "hard_to_see", "frames": [1, 2], "note": f"v{v}太淡"}]} for x, v in key.items()]})

    def how(self, k, tag="hard_to_see"):
        self.dump(f"vfx_rounds/r{k}/how.json", [{"tag": tag, "how": "刃加宽一倍"}])

    def step(self):
        return auto.advance(self.cfg, ["c"])[0]

    def test_not_done_until_judges_pass(self):
        self.assertEqual(self.step()["state"], "needs_vfx")  # 还没导出
        self.export("v1")
        r = self.step()
        self.assertEqual(r["state"], "needs_vfx_review")
        task = Path(r["files"][0]).read_text(encoding="utf-8")
        self.assertIn("reviews_a.json", task)
        self.assertIn('"saw"', task)
        self.assertNotIn("两版", task)
        self.assertEqual(self.step()["state"], "needs_vfx_review")  # 评审没写完
        self.judge(1, v1=(0.6, 0.7))
        r = self.step()
        self.assertEqual(r["state"], "needs_vfx_edit")
        self.assertIn("太淡", Path(r["files"][0]).read_text(encoding="utf-8"))
        self.assertIn("还没改", self.step()["next_action"])
        self.export("v2")
        self.assertIn("还没写改法", self.step()["next_action"])
        self.how(1, "covers_body")
        self.assertIn("covers_body", self.step()["next_action"])  # 评审没提过的毛病
        self.how(1)
        self.assertEqual(self.step()["state"], "needs_vfx_review")
        self.judge(2, v1=(0.6, 0.6), v2=(0.7, 0.75))
        self.assertEqual(self.step()["state"], "done")

    def round(self, tag, **scores):
        self.export(tag)
        if tag != "v1":
            self.how(int(tag[1:]) - 1)
        self.assertEqual(self.step()["state"], "needs_vfx_review")
        self.judge(int(tag[1:]), **scores)
        return self.step()

    def test_old_and_new_are_judged_blind_in_one_round(self):
        self.round("v1", v1=(0.6, 0.6))
        self.export("v2")
        self.how(1)
        tasks = [Path(p).read_text(encoding="utf-8") for p in self.step()["files"]]
        d = self.out / "vfx_rounds/r2"
        key = json.loads((d / "key.json").read_text())
        self.assertEqual(sorted(key.values()), [1, 2])
        for x, v in key.items():
            self.assertEqual(json.loads((d / x / "sheet.png").read_text()), f"v{v}")
        for t in tasks:
            self.assertNotIn("/r1", t)  # 路径里看不出哪版是旧的
        a, b = ([line for line in t.splitlines() if line.startswith("### ")] for t in tasks)
        self.assertEqual(a, b[::-1])  # 两位评审看的先后相反
        self.judge(2, v1=(0.6, 0.6), v2=(0.6, 0.6))
        (d / "reviews_b.json").write_text(json.dumps({"reviews": [{"id": "A", "score": 0.8}]}))
        self.assertIn("要正好写这几版", self.step()["next_action"])

    def test_rounds_opened_before_this_format_still_advance(self):
        self.export("v1")
        self.step()
        (self.out / "vfx_rounds/r1/key.json").unlink()
        for j in "ab":
            self.dump(f"vfx_rounds/r1/reviews_{j}.json", {"saw": "光", "score": 0.6, "problems": [{"frames": [1, 2], "note": "x"}]})
        self.assertEqual(self.step()["state"], "needs_vfx_edit")
        st = auto._load_auto(self.cfg, "c")
        st["vfx_scores"] = [{"round": 1, "score": 0.6, "scores": [0.6, 0.6]}]
        auto._save_auto(self.cfg, st)
        self.assertEqual(self.round("v2", v1=(0.6, 0.6), v2=(0.5, 0.5))["state"], "needs_vfx_edit")
        self.assertEqual(json.loads((self.out / "vfx.json").read_text())["note"], "v1")

    def test_worse_edit_is_dropped_and_best_goes_on(self):
        shared = self.cfg.resolve("library_dir") / "vfx_plans" / "c.json"
        shared.parent.mkdir(parents=True, exist_ok=True)
        shared.write_text("{}")
        self.round("v1", v1=(0.6, 0.6))
        r = self.round("v2", v1=(0.6, 0.62), v2=(0.5, 0.5))
        self.assertEqual(r["state"], "needs_vfx_edit")
        self.assertEqual(json.loads((self.out / "vfx.json").read_text())["note"], "v1")
        self.assertEqual(json.loads(shared.read_text())["note"], "v1")
        task = Path(r["files"][0]).read_text(encoding="utf-8")
        self.assertIn("第 2 版改差了", task)
        self.assertLess(task.index("v1太淡"), task.index("v2太淡"))
        for old in ("v1", "v2"):  # 原样交回、或者交回评过的差版，都不算改过
            self.export(old)
            self.assertIn("还没改", self.step()["next_action"])
        r = self.round("v3", v1=(0.66, 0.66), v3=(0.6, 0.6))  # 分数高低只看同一轮
        self.assertEqual(r["state"], "vfx_failed")
        self.assertEqual((self.out / "export" / "c.vfx.luau").read_text(), "v1")
        self.assertIn("第 1 版（0.62）", r["reason"])  # 几轮的平均

    def test_edits_are_recorded_and_shown_next_time(self):
        self.round("v1", v1=(0.6, 0.6))
        r = self.round("v2", v1=(0.6, 0.6), v2=(0.66, 0.62))
        row, = lessons.read_ledger(self.cfg.resolve("library_dir") / "rework/ledger.jsonl")
        self.assertEqual((row["stage"], row["tag"], row["delta"], row["resolved"], row["changed"]), ("vfx", "hard_to_see", 0.04, False, []))
        self.assertIn("涨了分但毛病还在（c，+0.04）：刃加宽一倍", Path(r["files"][0]).read_text(encoding="utf-8"))
        self.round("v3", v2=(0.6, 0.6), v3=(0.5, 0.5))
        self.assertEqual([x["delta"] for x in lessons.read_ledger(self.cfg.resolve("library_dir") / "rework/ledger.jsonl")], [0.04, -0.1])

    def test_new_round_decides_even_when_scores_drift(self):
        self.round("v1", v1=(0.68, 0.68))
        self.round("v2", v1=(0.5, 0.5), v2=(0.6, 0.6))  # 这一轮打得严，新版仍然更好
        self.assertEqual(json.loads((self.out / "vfx.json").read_text())["note"], "v2")

    def test_old_version_cannot_pass_on_one_lucky_round(self):
        self.round("v1", v1=(0.6, 0.6))
        r = self.round("v2", v1=(0.74, 0.74), v2=(0.6, 0.6))
        self.assertEqual(r["state"], "needs_vfx_edit")  # 两轮平均 0.67
        r = self.round("v3", v1=(0.76, 0.76), v3=(0.72, 0.72))
        self.assertEqual(r["state"], "done")  # 平均到 0.70，这一轮也最高
        self.assertEqual((self.out / "export" / "c.vfx.luau").read_text(), "v1")


if __name__ == "__main__":
    unittest.main()
