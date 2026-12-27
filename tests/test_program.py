"""动作程序：编译、写法检查、路由，以及“没过线就改程序、和原版同轮复评”的流程。用假 Studio，不开 Blender。"""

import json
import math
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from animgen import auto, lessons, rework, steps
from animgen.config import REPO_ROOT, load_config
from animgen.datatypes import MotionSpec
from animgen.tools import hard_check as hc, motion_ops as mo, program
from animgen.tools.force_layer import auto_plan
from animgen.tools.generators import make_generators, route

EXAMPLES = sorted((REPO_ROOT / "library/programs").glob("*.json"))
WAVE = {"frames": 30, "tracks": {"pelvis": [[0, [0, -.08, 0]]], "hand_r": [[0, [-1.5, -1.02, .15]], [12, [-1.2, 1.2, .6]], [29, [-1.5, -1.02, .15]]]}}
SPEC = {"clip": "t_pg", "category": "emote", "request": "抬手打招呼", "text": "抬手", "router_hint": "program", "frames": 30,
        "program": {"variants": [WAVE, {**WAVE, "frames": 36}]}}


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


class CompileTest(unittest.TestCase):
    cfg = load_config(REPO_ROOT / "config" / "animgen.toml")

    def test_examples_pass_hard_check(self):
        self.assertTrue(EXAMPLES)
        for p in EXAMPLES:
            prog = load(p)
            self.assertEqual(program.validate(prog), [], p.name)
            spec = MotionSpec("x", "x", "", frames=prog["frames"], loop=bool(prog.get("loop")), start_pose=None, end_pose=None)
            chk = hc.hard_check(program.build(prog, "x"), spec, self.cfg.hard_check, REPO_ROOT / "library")
            self.assertTrue(chk.ok, (p.name, chk.issues))

    def test_legs_face_the_same_way_as_idle(self):
        """腿绕自身转了 180° 时方块人图一模一样，但从 idle 淡入会拧一圈。"""
        c = program.build(WAVE, "x")
        ref = hc.load_pose(REPO_ROOT / "library", "idle_default")
        for j, e in ref.items():
            d = math.degrees(mo.angle_between(mo.euler_m(c.rotations[j][0]), mo.euler_m(e)))
            self.assertLess(d, 60, j)

    def test_hand_reaches_target(self):
        c = program.build({**WAVE, "drag": 0, "life": 0}, "x")
        parts = mo.fk_frame(c, 12)
        d = [a - b for a, b in zip(parts["RightHand"][1], parts["UpperTorso"][1])]
        for got, want in zip(d, (1.2, 1.2, -.6)):  # Roblox：x 右、-z 前
            self.assertAlmostEqual(got, want, delta=.12)

    def test_real_bodies_match_studio(self):
        """换到真人体型后的部件位置和 Studio 里按体型修好的动作一致（tests/data/studio_bodies.json 是从 Studio 读的）。"""
        from animgen.tools import bodies
        from animgen.tools.generators import ProgramGenerator

        cfg = load_config(REPO_ROOT / "config/animgen.toml")
        for clip, truth in json.loads((REPO_ROOT / "tests/data/studio_bodies.json").read_text()).items():
            spec = MotionSpec.from_dict(json.loads((REPO_ROOT / f"library/specs/{clip}.json").read_text()))
            c = mo.conform(program.build(ProgramGenerator.programs(spec)[0], "v0"), spec, steps.load_spec_poses(cfg, spec))
            for body, frames in truth.items():
                for f, parts in frames.items():
                    got = bodies.fit(c, body, [int(f)])[0]
                    for name, at in parts.items():
                        self.assertLess(math.dist(got[name][1], at), 0.01, f"{clip} {body} 第 {f} 帧 {name}")

    def test_validate_names_the_problem(self):
        bad = {"frames": 30, "speeed": 1, "tracks": {"hand_r": [[0, [1, 2]], [40, [1, 2, 3], "zoom"]], "tail": [[0, [0]]]}}
        text = "；".join(program.validate(bad))
        for w in ("speeed", "hand_r 第 0 帧要 3 个数", "第 40 帧超出", "zoom", "tail"):
            self.assertIn(w, text)
        with self.assertRaises(ValueError):
            program.build(bad, "x")

    def test_hit_marks_the_kicking_foot(self):
        from animgen.tools.strike_sheet import kick_foot

        prog = {"frames": 40, "hit": 22, "tracks": {
            "foot_l": [[0, [0.7, 0.1, 0, 12, 0]]],
            "foot_r": [[0, [-0.7, -0.1, 0, -12, 0]], [16, [-0.4, 0.4, 1.8, 0, 0]], [22, [-0.3, 2.4, 2.2, 0, -60]], [39, [-0.7, -0.1, 0, -12, 0]]]}}
        c = program.build(prog, "kick")
        self.assertEqual(c.meta["strike_at"], 22)
        self.assertEqual(kick_foot(c), "RightFoot")
        self.assertTrue(any("hit" in x for x in program.validate({**prog, "hit": 40})))

    def test_run_loop_reports_contacts(self):
        lp = program.build(load(REPO_ROOT / "library/programs/exam_x05.json"), "x").meta["loop"]
        self.assertEqual({s["foot"] for s in lp["footsteps"]}, {"LeftFoot", "RightFoot"})


class RouteTest(unittest.TestCase):
    def test_route(self):
        cfg = load_config(REPO_ROOT / "config" / "animgen.toml")
        g = make_generators(cfg.generators, None)
        of = lambda **k: route(g, MotionSpec("c", "emote", "", frames=30, **k), cfg.generators).name  # noqa: E731
        self.assertEqual(of(), "program")
        self.assertEqual(of(kimodo={"prompt": "x"}), "kimodo")
        self.assertEqual(of(router_hint="mixamo"), "mixamo")
        self.assertEqual(route(g, MotionSpec("c", "emote", ""), {**cfg.generators, "default": "kimodo"}).name, "kimodo")
        with self.assertRaises(ValueError):
            route({"kimodo": g["kimodo"]}, MotionSpec("c", "emote", "", router_hint="program"), {"enabled": ["kimodo"]})

    def test_daily_config_has_rework_on(self):
        self.assertTrue(rework.enabled(load_config(REPO_ROOT / "config" / "animgen.toml")))
        self.assertEqual(auto.MIN_SCORE, 0.7)

    def test_no_force_layer_on_programs(self):
        self.assertEqual(auto_plan(MotionSpec("c", "combat", "右手直拳", program={"variants": [WAVE]})), {})


class FlowTest(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config(REPO_ROOT / "config" / "animgen.fake.toml")
        self.tmp = Path(tempfile.mkdtemp())
        self.cfg.generators = {"enabled": ["program"]}
        self.cfg.pipeline.update(out_dir=str(self.tmp), rework=True, rework_ledger_out=str(self.tmp / "ledger.jsonl"))
        self.spec = self.tmp / "spec.json"
        self.spec.write_text(json.dumps(SPEC))
        self.out = self.tmp / "t_pg"
        for name, val in (("contact_sheet", None), ("_strike_sheets", {})):
            p = mock.patch(f"animgen.steps.{name}", return_value=val)
            p.start()
            self.addCleanup(p.stop)
        auto.start(self.cfg, [self.spec], verbose=False)

    def judge(self, score, tag="stiff"):
        d = self.out / "rounds" / f"r{load(self.out / 'auto.json')['round']}"
        key = load(d / "key.json")
        for j in "ab":
            (d / f"reviews_{j}.json").write_text(json.dumps({"reviews": [
                {"candidate_id": k, "saw": "右手往前打", "score": score(c), "tags": [{"tag": tag, "frames": [0, 9], "note": "手太直"}], "notes": []} for k, c in key.items()]}))

    def next(self):
        return auto.advance(self.cfg, ["t_pg"])[0]

    def edits(self):
        return [Path(e["file"]) for e in load(self.out / "auto.json")["edits"].values()]

    def edit(self, p, tag="stiff", **k):
        p.write_text(json.dumps({**load(p), **k}))
        p.with_name(p.stem + ".how.json").write_text(json.dumps([{"tag": tag, "how": "手腕多拖后两帧"}]))

    def test_edit_then_blind_rejudge(self):
        self.judge(lambda c: 0.6)
        r = self.next()
        self.assertEqual(r["state"], "needs_edit")
        self.assertIn("手太直", (self.out / "edit_task.md").read_text())
        self.assertEqual(self.next()["state"], "needs_edit")  # 没改：不动
        a, b = self.edits()
        self.edit(a, drag=.9)
        b.unlink()
        self.assertEqual(self.next()["state"], "needs_review")
        key = load(self.out / "rounds/r2/key.json")
        self.assertEqual(len(key), 2)  # 原版和改版在同一轮
        task = (self.out / "rounds/r2/task_a.md").read_text()
        self.assertFalse([c for c in key.values() if c in task])
        self.judge(lambda c: 0.8 if "_e" in c else 0.6)
        r = self.next()
        self.assertEqual(r["state"], "needs_vfx")
        self.assertIn("_e1", r["selected"])
        self.assertEqual(rework.report(self.cfg, ["t_pg"], .7)["rows"][0]["how"], "改程序")
        row, = rework.read_ledger(self.tmp / "ledger.jsonl")
        self.assertEqual((row["stage"], row["tag"], row["how"], row["delta"], row["deltas"]), ("program", "stiff", "手腕多拖后两帧", 0.2, [0.2, 0.2]))
        self.assertIs(row["resolved"], False)  # 这里的评审给每个候选都写了 stiff
        self.assertTrue([c for c in row["changed"] if c.startswith("drag ")])

    def test_edit_needs_how(self):
        self.judge(lambda c: 0.6)
        self.next()
        a, b = self.edits()
        b.unlink()
        how = a.with_name(a.stem + ".how.json")
        self.assertIn(str(how), (self.out / "edit_task.md").read_text())
        self.edit(a, tag="too_slow", drag=.9)
        self.assertIn("too_slow", self.next()["next_action"])  # 评审没提过的毛病
        how.unlink()
        r = self.next()
        self.assertEqual(r["state"], "needs_edit")
        self.assertIn("还没写改法", r["next_action"])
        st = load(self.out / "auto.json")
        for e in st["edits"].values():  # 加这一步之前开的任务没有 how，照旧能走
            del e["how"], e["tags"]
        (self.out / "auto.json").write_text(json.dumps(st))
        self.assertEqual(self.next()["state"], "needs_review")

    def test_past_lessons_reach_the_edit_task(self):
        lib = self.tmp / "lib"
        shutil.copytree(REPO_ROOT / "library/rubric", lib / "rubric")
        self.cfg.pipeline["library_dir"] = str(lib)
        lessons.append(lib / "rework/ledger.jsonl", lessons.rows(
            "program", "old", "combat", [{"tag": "stiff", "how": "胸比胯晚三帧"}], [], [.5, .5], [.6, .6], {"stiff": True}, []))
        self.judge(lambda c: 0.6)
        self.next()
        self.assertIn("管用（old，+0.10）：胸比胯晚三帧", (self.out / "edit_task.md").read_text())

    def test_broken_edit_waits_with_reason(self):
        self.judge(lambda c: 0.6)
        self.next()
        a, b = self.edits()
        b.unlink()
        self.edit(a, tracks={"tail": [[0, [0]]]})
        r = self.next()
        self.assertEqual(r["state"], "needs_edit")
        self.assertIn("tail", r["next_action"])

    def test_edits_run_out_then_rewrite_then_fail(self):
        for k in range(rework.MAX_FIX_ROUNDS):
            self.judge(lambda c: 0.5)
            self.assertEqual(self.next()["state"], "needs_edit")
            for p in self.edits():
                self.edit(p, drag=.1 * (k + 1))
            self.assertEqual(self.next()["state"], "needs_review")
        self.judge(lambda c: 0.5)
        r = self.next()
        self.assertEqual(r["state"], "needs_rewrite")
        self.assertIn("animgen-program-author", r["next_action"])
        self.assertIn("program.variants", (self.out / "rewrite_task.md").read_text())
        self.spec.write_text(json.dumps({**SPEC, "text": "换个演法"}))
        self.assertEqual(self.next()["state"], "needs_review")
        self.judge(lambda c: 0.3, "wrong_action")
        self.assertEqual(self.next()["state"], "failed")

    def test_program_check_without_render(self):
        rows = steps.program_check(self.cfg, self.spec, render=False)
        self.assertEqual([(r["problems"], r["ok"]) for r in rows], [([], True)] * 2)


if __name__ == "__main__":
    unittest.main()
