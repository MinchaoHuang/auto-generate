"""自动返工：修法、选修法、匿名评审、状态推进、改写。用假 Studio 和假生成器，不联网。"""

import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from animgen import auto, rework
from animgen.config import REPO_ROOT, load_config
from animgen.datatypes import Candidate, MotionSpec
from animgen.tools import fixes, motion_ops as mo, pose_check as pc

SPEC = {"clip": "t_rw", "category": "emote", "text": "测试", "router_hint": "fake", "frames": 30, "n_candidates": 3,
        "start_pose": None, "end_pose": None}
TABLE = {"tags": {"jitter": {"fixes": ["steady"]}, "stiff": {"fixes": ["follow_through"]}, "weak_strike": {"fixes": ["drive", "snap"]},
                  "wrong_action": {"fixes": []}, "no_tag": {"fixes": ["follow_through", "exaggerate"]}}}


def lying(frames=40):
    """站着往后倒，倒平后离地 1 stud 悬着。"""
    c = pc.keypose_candidate(pc.IDLE, {})
    idle = {j: tr[0] for j, tr in c.rotations.items()}
    c.frames, c.fps = frames, 30
    c.rotations = {j: [list(v) for _ in range(frames)] for j, v in idle.items()}
    c.root = [[0.0, 0.0, 0.0] for _ in range(frames)]
    for f in range(frames):
        k = min(1.0, max(0.0, (f - 5) / 15))
        c.rotations["LowerTorso"][f] = [1.5708 * k, 0.0, 0.0]
        c.root[f] = [0.0, -1.0 * k, 2.0 * k]
    c.foot_pos = mo.compute_feet(c)
    return c


class FixesTest(unittest.TestCase):
    spec = MotionSpec(clip="x", category="reaction", text="", frames=40, fps=30, start_pose=None, end_pose=None)

    def test_settle_ground_puts_back_down(self):
        c = lying()
        o, log = fixes.apply(c, [("settle_ground", [22, 39])], self.spec, "o")
        self.assertTrue(log[0]["note"], log)
        low = lambda x: min(fixes._low(mo.fk_frame(x, 35), p) for p in ("UpperTorso", "LowerTorso"))  # noqa: E731
        self.assertGreater(low(c), 0.4)
        self.assertLess(abs(low(o)), 0.1)
        self.assertEqual(o.meta["reworked_from"], c.id)

    def test_launch_arc_leaves_ground(self):
        c = lying()
        o, log = fixes.apply(c, [("launch_arc", [5, 20])], self.spec, "o")
        self.assertTrue(log[0]["note"], log)
        self.assertGreater(max(b[1] - a[1] for a, b in zip(c.root, o.root)), 0.3)
        self.assertAlmostEqual(o.root[0][1], c.root[0][1], places=3)

    def test_retime_keeps_ends(self):
        c = lying()
        for op, cmp in (("speed_up", self.assertLess), ("slow_down", self.assertGreater)):
            o, _ = fixes.apply(c, [(op, [5, 25])], self.spec, "o")
            cmp(o.frames, c.frames)
            self.assertEqual(len(o.root), o.frames)
            self.assertTrue(all(len(t) == o.frames for t in o.rotations.values()))

    def test_input_untouched_and_all_ops_run(self):
        c = lying()
        before = copy.deepcopy(c.to_dict())
        for op in fixes.FIXES:
            fixes.apply(c, [(op, [5, 30])], self.spec, "o")
        self.assertEqual(before, c.to_dict())

    def test_mirror_twice_is_identity(self):
        c = lying()
        m = fixes.mirror(fixes.mirror(c))
        a, b = mo.fk_frame(c, 15), mo.fk_frame(m, 15)
        for p in a:
            for x, y in zip(a[p][1], b[p][1]):
                self.assertAlmostEqual(x, y, places=3)

    def test_table_only_names_known_fixes(self):
        t = json.loads((REPO_ROOT / "library/rubric/error_tags.json").read_text(encoding="utf-8"))["tags"]
        for k, v in t.items():
            self.assertLessEqual(set(v.get("fixes", [])), set(fixes.FIXES), k)

    def test_back_track_only_when_lying(self):
        tr = mo.contact_track(lying())["back"]
        self.assertGreater(tr["start"], 5)
        c = pc.keypose_candidate(pc.IDLE, {})
        self.assertNotIn("back", mo.contact_track(c) or {})


class PlanTest(unittest.TestCase):
    def test_combined_then_single(self):
        r = {"tags": [{"tag": "stiff", "frames": [0, 9]}, {"tag": "jitter", "frames": [3, 6]}]}
        p = rework.plans(r, TABLE, [], set(), 30)
        self.assertEqual([[o for _, o, _ in x] for x in p], [["follow_through", "steady"], ["follow_through"]])

    def test_second_choice_and_tried(self):
        r = {"tags": [{"tag": "weak_strike", "frames": [0, 9]}]}
        self.assertEqual([x[0][1] for x in rework.plans(r, TABLE, [], set(), 30)], ["drive", "snap"])
        self.assertEqual([x[0][1] for x in rework.plans(r, TABLE, [], {("weak_strike", "drive")}, 30)], ["snap"])
        self.assertEqual(rework.plans({"tags": [{"tag": "wrong_action", "frames": [0, 9]}]}, TABLE, [], set(), 30), [])

    def test_no_tag_has_fallback(self):
        self.assertEqual(rework.plans({"tags": []}, TABLE, [], set(), 30)[0][0][1], "follow_through")

    def test_ledger_reorders_and_drops(self):
        led = [{"tag": "weak_strike", "op": "snap", "delta": 0.1}] * 2 + [{"tag": "weak_strike", "op": "drive", "delta": -0.1}] * 3
        self.assertEqual(rework.order_fixes("weak_strike", ["drive", "snap"], led), ["snap"])
        self.assertEqual(rework.order_fixes("weak_strike", ["drive", "snap"], led[:2]), ["snap", "drive"])

    def test_merge(self):
        a = {"c": {"score": 0.6, "tags": [{"tag": "stiff", "frames": [0, 20], "note": "x"}]}}
        b = {"c": {"score": 0.8, "tags": [{"tag": "stiff", "frames": [10, 30]}, {"tag": "jitter", "frames": [1, 2]}]}}
        m = rework.merge_judges([a, b], ["c"])["c"]
        self.assertEqual(m["score"], 0.7)
        self.assertEqual([(t["tag"], t["votes"], t["frames"]) for t in m["tags"]], [("stiff", 2, [10, 20]), ("jitter", 1, [1, 2])])


class FlowTest(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config(REPO_ROOT / "config" / "animgen.fake.toml")
        self.tmp = Path(tempfile.mkdtemp())
        self.cfg.pipeline.update(out_dir=str(self.tmp), rework=True, rework_ledger_out=str(self.tmp / "ledger.jsonl"))
        self.spec = self.tmp / "spec.json"
        self.spec.write_text(json.dumps(SPEC))
        self.out = self.tmp / "t_rw"
        for name, val in (("contact_sheet", None), ("_strike_sheets", {})):  # 不开 Blender
            p = mock.patch(f"animgen.steps.{name}", return_value=val)
            p.start()
            self.addCleanup(p.stop)

    def judge(self, score, tags=None):
        """score(cid) → 分数；写两份评审。"""
        st = json.loads((self.out / "auto.json").read_text())
        d = self.out / "rounds" / f"r{st['round']}"
        key = json.loads((d / "key.json").read_text())
        for j in "ab":
            (d / f"reviews_{j}.json").write_text(json.dumps({"reviews": [
                {"candidate_id": k, "saw": "右手往前打", "score": score(c), "tags": tags(c) if tags else [], "notes": []} for k, c in key.items()]}))
        return key

    def next(self):
        return auto.advance(self.cfg, ["t_rw"])[0]

    def test_pass_first_round(self):
        auto.start(self.cfg, [self.spec], verbose=False)
        self.assertEqual(self.next()["state"], "needs_review")  # 没写评审：原地等
        self.judge(lambda c: 0.8 if c.endswith("1") else 0.5, lambda c: [{"tag": "stiff", "frames": [0, 9], "note": ""}])
        r = self.next()
        self.assertEqual(r["state"], "needs_vfx")
        self.assertTrue(r["selected"].endswith("1"))
        self.assertTrue((self.out / "selected.json").exists())

    def test_judges_say_what_they_saw_before_the_request(self):
        line = "右手一拳打出去，拳头带着火"
        self.spec.write_text(json.dumps({**SPEC, "text": "作者改写的描述", "request": line}))
        auto.start(self.cfg, [self.spec], verbose=False)
        d = self.out / "rounds/r1"
        self.assertEqual((d / "request.md").read_text().strip(), line)
        self.assertEqual(json.loads((self.out / "preview.json").read_text())["spec"]["request"], line)  # 特效作者读这里
        for j in "ab":
            task = (d / f"task_{j}.md").read_text()
            self.assertNotIn(line, task)
            self.assertNotIn("作者改写的描述", task)
            self.assertIn("request.md", task)
        self.judge(lambda c: 0.6, lambda c: [{"tag": "stiff", "frames": [0, 29], "note": ""}])
        p = d / "reviews_b.json"
        good = json.loads(p.read_text())
        p.write_text(json.dumps({"reviews": [{**r, "saw": " "} for r in good["reviews"]]}))
        r = self.next()
        self.assertEqual(r["state"], "needs_review")
        self.assertIn("没写 saw", json.dumps(r, ensure_ascii=False))
        p.write_text(json.dumps(good))
        self.next()
        self.assertTrue((self.out / "rounds/r2").exists())

    def test_fix_round_is_blind_and_recorded(self):
        auto.start(self.cfg, [self.spec], verbose=False)
        self.judge(lambda c: 0.6, lambda c: [{"tag": "stiff", "frames": [0, 29], "note": ""}])
        r = self.next()
        self.assertEqual(r["state"], "needs_review")
        task = (self.out / "rounds/r2/task_a.md").read_text()
        key = json.loads((self.out / "rounds/r2/key.json").read_text())
        kids = [c for c in key.values() if "_w" in c]
        self.assertTrue(kids)
        self.assertTrue([c for c in key.values() if "_w" not in c])  # 原版在同一轮
        for c in key.values():
            self.assertNotIn(c, task)
        self.judge(lambda c: 0.75 if "_w" in c else 0.55)
        r = self.next()
        self.assertEqual(r["state"], "needs_vfx")
        self.assertIn("_w", r["selected"])
        led = rework.read_ledger(self.tmp / "ledger.jsonl")
        self.assertTrue(led and all(x["delta"] == 0.2 and x["resolved"] for x in led))

    def test_confirm_and_report(self):
        auto.start(self.cfg, [self.spec], verbose=False)
        self.judge(lambda c: 0.6, lambda c: [{"tag": "stiff", "frames": [0, 29], "note": ""}])
        self.next()
        self.judge(lambda c: 0.75 if "_w" in c else 0.55)
        self.next()
        st = json.loads((self.out / "auto.json").read_text())
        self.assertEqual(len(rework.confirm(self.cfg, st)), 2)
        d = self.out / "rounds/confirm"
        key = json.loads((d / "key.json").read_text())
        self.assertEqual(len(key), 2)
        for j in "ab":
            (d / f"reviews_{j}.json").write_text(json.dumps({"reviews": [
                {"candidate_id": k, "saw": "右手往前打", "score": 0.72 if "_w" in c else 0.5, "tags": []} for k, c in key.items()]}))
        rep = rework.report(self.cfg, ["t_rw"], 0.7)
        self.assertEqual([rep[k] for k in ("first_round_pass", "final_pass", "confirm_first_pass", "confirm_final_pass")], [0, 1, 0, 1])
        self.assertEqual(rep["rows"][0]["how"], "自动修")

    def test_wrong_action_goes_to_rewrite_then_fails(self):
        auto.start(self.cfg, [self.spec], verbose=False)
        bad = lambda c: [{"tag": "wrong_action", "frames": [0, 29], "note": "看不懂"}]  # noqa: E731
        for k in range(rework.MAX_REWRITES):
            self.judge(lambda c: 0.3, bad)
            r = self.next()
            self.assertEqual(r["state"], "needs_rewrite")
            self.assertIn("看不懂", (self.out / "rewrite_task.md").read_text())
            self.assertEqual(self.next()["state"], "needs_rewrite")  # spec 没改：不动
            self.spec.write_text(json.dumps({**SPEC, "text": f"测试{k}"}))
            self.assertEqual(self.next()["state"], "needs_review")
        self.judge(lambda c: 0.4, bad)
        r = self.next()
        self.assertEqual(r["state"], "failed")
        self.assertIn("0.40", r["reason"])


class StalePromptTest(unittest.TestCase):
    def test_edited_spec_is_detected(self):
        from animgen.tools.generators import stale_prompts

        k = {"segments": [{"prompt": "A person bows."}], "variants": [{"prompt": "A person kneels."}]}
        self.assertEqual(stale_prompts(k, [{"segments": [{"prompt": "A person bows."}]}, {"prompt": "A person kneels."}]), [])
        self.assertEqual(stale_prompts(k, [{"segments": [{"prompt": "A person waves."}]}]), ["A person waves."])


if __name__ == "__main__":
    unittest.main()
