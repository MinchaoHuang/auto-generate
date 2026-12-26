"""用假数据配置跑 animgen auto 的整个状态机：start → （模拟 critic 写 reviews）→ next → …… → done / failed。"""

import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from animgen import auto
from animgen.config import REPO_ROOT, load_config


def _beats_stub():
    """animgen.tools.beats 还没写好时用的替身（只在测试里）。"""
    try:
        import animgen.tools.beats  # noqa: F401

        return {}
    except ImportError:
        m = types.ModuleType("animgen.tools.beats")
        m.handoff = lambda cand, spec, review=None, candidate_file=None: {
            "clip": spec.clip, "candidate": cand.id, "candidate_file": candidate_file, "review": review, "beats": []}
        return {"animgen.tools.beats": m}


class AutoTest(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config(REPO_ROOT / "config" / "animgen.fake.toml")
        self.tmp = Path(tempfile.mkdtemp())
        self.cfg.pipeline["out_dir"] = str(self.tmp)
        self.spec = self.tmp / "spec.json"
        self.spec.write_text(json.dumps({"clip": "t_auto", "category": "emote", "text": "测试", "router_hint": "fake",
                                         "frames": 30, "n_candidates": 3, "start_pose": None, "end_pose": None}))
        self.out = self.tmp / "t_auto"
        for name, val in (("contact_sheet", None), ("_strike_sheets", {})):  # 不开 Blender
            q = mock.patch(f"animgen.steps.{name}", return_value=val)
            q.start()
            self.addCleanup(q.stop)
        p = mock.patch.dict(sys.modules, _beats_stub())
        p.start()
        self.addCleanup(p.stop)

    def review(self, scores: dict, tags: dict | None = None):
        tags = tags or {}
        (self.out / "reviews.json").write_text(json.dumps({"reviewer": "test", "reviews": [
            {"candidate_id": c, "score": s, "tags": tags.get(c, []), "notes": []} for c, s in scores.items()]}),
            encoding="utf-8")

    def auto_state(self):
        return json.loads((self.out / "auto.json").read_text(encoding="utf-8"))

    def next(self):
        return auto.advance(self.cfg, ["t_auto"])[0]

    def start(self, seed=0):
        res = auto.start(self.cfg, [self.spec], seed=seed, verbose=False)
        self.assertEqual(res[0]["state"], "needs_review")
        return self.auto_state()["pending"]

    def finish_vfx(self, cid):
        (self.out / "vfx.json").write_text(json.dumps({"candidate": cid, "markers": [], "effects": []}))
        (self.out / "export").mkdir(exist_ok=True)
        (self.out / "export" / "t_auto.vfx.luau").write_text("return {}\n")

    def test_happy_path(self):
        ids = self.start()
        self.assertEqual(len(ids), 3)
        # 还没评审：原地等待，可以反复运行
        r = self.next()
        self.assertEqual(r["state"], "needs_review")
        self.assertIn("critic", r["next_action"])
        self.review({ids[0]: 0.6, ids[1]: 0.9, ids[2]: 0.4})
        r = self.next()
        self.assertEqual(r["state"], "needs_vfx")
        self.assertEqual(r["selected"], ids[1])
        picked = json.loads((self.out / "picked.json").read_text(encoding="utf-8"))
        self.assertEqual(picked["note"], "agent 自动选定")
        sel = json.loads((self.out / "selected.json").read_text(encoding="utf-8"))
        self.assertEqual(sel["candidate"], ids[1])
        self.assertEqual(self.next()["state"], "needs_vfx")  # 特效还没导出
        self.finish_vfx(ids[0])  # 计划的 candidate 不对：不算完成
        self.assertEqual(self.next()["state"], "needs_vfx")
        self.finish_vfx(ids[1])
        self.assertEqual(self.next()["state"], "done")
        self.assertEqual(self.next()["state"], "done")  # 幂等
        st = auto.status(self.cfg)
        self.assertEqual([(x["clip"], x["state"]) for x in st], [("t_auto", "done")])

    def test_combat_passers_are_ordered_by_pairs(self):
        self.spec.write_text(json.dumps({**json.loads(self.spec.read_text()), "category": "combat"}))
        ids = self.start()
        pv = json.loads((self.out / "preview.json").read_text(encoding="utf-8"))
        for c in ids:  # 假候选不一定有出手，直接放一张图
            (self.out / f"{c}.png").write_bytes(b"x")
            pv["candidates"][c]["strike_sheets"] = {"strike": str(self.out / f"{c}.png")}
        (self.out / "preview.json").write_text(json.dumps(pv), encoding="utf-8")
        self.review({ids[0]: 0.9, ids[1]: 0.85, ids[2]: 0.6})
        r = self.next()
        self.assertEqual(r["state"], "needs_pairs")
        self.assertEqual(self.auto_state()["pairs"]["candidates"], ids[:2])  # 差得远的不参加
        self.assertEqual(self.next()["state"], "needs_pairs")  # 还没投票：原地等
        key = json.loads((self.out / "pairs" / "key.json").read_text())
        for j, pairs in key.items():
            (self.out / "pairs" / f"judge{j}" / "votes.json").write_text(json.dumps(
                {n: {"winner": "X" if p[0] == ids[1] else "Y"} for n, p in pairs.items()}))
        r = self.next()
        self.assertEqual((r["state"], r["selected"]), ("needs_vfx", ids[1]))
        rk = json.loads((self.out / "ranking.json").read_text(encoding="utf-8"))["ranking"]
        self.assertEqual([(x["candidate_id"], x["score"]) for x in rk], [(ids[1], 0.85), (ids[0], 0.9), (ids[2], 0.6)])

    def test_repair_round_reviews_only_new(self):
        ids = self.start()
        stiff = [{"tag": "stiff", "frames": [5, 20], "note": "僵"}]
        self.review({ids[0]: 0.8, ids[1]: 0.7, ids[2]: 0.6}, {ids[0]: stiff})
        r = self.next()
        self.assertEqual(r["state"], "needs_review")
        self.assertEqual(r["review_round"], 1)
        new = self.auto_state()["pending"]
        self.assertEqual(len(new), 1)
        self.assertTrue(new[0].startswith(ids[0]) and new[0] != ids[0])
        task = (self.out / "critic_task.md").read_text(encoding="utf-8")
        self.assertIn(f"## {new[0]}", task)
        for c in ids:
            self.assertNotIn(f"## {c}\n", task)
        self.assertIn("auto 模式", task)
        self.assertEqual(self.next()["state"], "needs_review")  # 新候选还没评审
        # critic 只写新候选（覆盖了 reviews.json）：旧评审要合并回来
        self.review({new[0]: 0.95})
        r = self.next()
        self.assertEqual(r["state"], "needs_vfx")
        self.assertEqual(r["selected"], new[0])
        merged = {x["candidate_id"] for x in json.loads((self.out / "reviews.json").read_text(encoding="utf-8"))["reviews"]}
        self.assertEqual(merged, set(ids) | {new[0]})
        ranking = json.loads((self.out / "ranking.json").read_text(encoding="utf-8"))["ranking"]
        self.assertEqual({x["candidate_id"] for x in ranking}, {new[0], ids[1], ids[2]})

    def test_round_limit_excludes_still_tagged(self):
        ids = self.start()
        stiff = [{"tag": "stiff", "frames": [5, 20]}]
        self.review({ids[0]: 0.9, ids[1]: 0.75, ids[2]: 0.55}, {ids[0]: stiff})
        for rnd in range(1, 4):
            r = self.next()
            self.assertEqual((r["state"], r["review_round"]), ("needs_review", rnd))
            new = self.auto_state()["pending"]
            self.review({new[0]: 0.9}, {new[0]: stiff})
        r = self.next()  # 第 3 轮后不再修，还带标签的不选
        self.assertEqual(r["state"], "needs_vfx")
        self.assertEqual(r["selected"], ids[1])

    def test_fallback_to_tagged_original_when_repairs_worse(self):
        ids = self.start()
        pen = [{"tag": "self_penetration", "frames": [5, 20], "note": "需要近看"}]
        self.review({ids[0]: 0.75, ids[1]: 0.3, ids[2]: 0.2}, {ids[0]: pen})
        for rnd in range(1, 4):
            r = self.next()
            self.assertEqual((r["state"], r["review_round"]), ("needs_review", rnd))
            new = self.auto_state()["pending"]
            self.review({new[0]: 0.3 + 0.01 * rnd}, {new[0]: pen})
        r = self.next()
        self.assertEqual(r["state"], "needs_vfx")
        self.assertEqual(r["selected"], ids[0])
        sel = json.loads((self.out / "selected.json").read_text(encoding="utf-8"))
        self.assertIn("带标签选定，需近看", sel["notes"])
        picked = json.loads((self.out / "picked.json").read_text(encoding="utf-8"))
        self.assertIn("需近看", picked["note"])

    def test_no_fallback_when_a_repair_scores_higher(self):
        ids = self.start()
        pen = [{"tag": "self_penetration", "frames": [5, 20]}]
        self.review({ids[0]: 0.75, ids[1]: 0.3, ids[2]: 0.2}, {ids[0]: pen})
        for rnd in range(1, 4):
            self.next()
            new = self.auto_state()["pending"]
            self.review({new[0]: 0.4 if rnd < 3 else 0.85}, {new[0]: pen})
        r = self.next()
        # 原版有一个修复版比它高 → 原版不算；最高的修复版自己没有更高的子版本 → 选它
        self.assertEqual(r["state"], "needs_vfx")
        self.assertNotEqual(r["selected"], ids[0])
        self.assertTrue(r["selected"].startswith(ids[0] + "_fix"))

    def test_failed_all_rejected_then_retry(self):
        ids = self.start()
        wrong = [{"tag": "wrong_action", "frames": [0, 29]}]
        self.review({c: 0.8 for c in ids}, {c: wrong for c in ids})
        r = self.next()
        self.assertEqual(r["state"], "failed")
        self.assertIn("淘汰", r["reason"])
        self.assertIn("改写 spec", r["next_action"])
        self.assertEqual(self.next()["state"], "failed")  # 幂等
        # 改写后换 seed 重来：旧 reviews.json 存档，状态回到 needs_review
        ids2 = self.start(seed=1)
        self.assertTrue(all("_r1_" in c for c in ids2))
        self.assertFalse((self.out / "reviews.json").exists())
        st = self.auto_state()
        self.assertEqual(st["attempt"], 1)
        self.assertIn("failed", [h["state"] for h in st["history"] if "state" in h])
        self.review({c: 0.7 for c in ids2})
        self.assertEqual(self.next()["state"], "needs_vfx")

    def test_skip_repair_when_clean_candidate_wins(self):
        ids = self.start()
        stiff = [{"tag": "stiff", "frames": [5, 20], "note": "僵"}]
        self.review({ids[0]: 0.6, ids[1]: 0.8, ids[2]: 0.5}, {ids[0]: stiff})
        r = self.next()
        self.assertEqual(r["state"], "needs_vfx")
        self.assertEqual(r["selected"], ids[1])
        self.assertTrue(any(h.get("event") == "skip_autofix" for h in self.auto_state()["history"]))

    def test_failed_low_score(self):
        ids = self.start()
        self.review({c: 0.3 for c in ids})
        r = self.next()
        self.assertEqual(r["state"], "failed")
        self.assertIn("最高分太低", r["reason"])

    def test_bar_is_070(self):
        ids = self.start()
        self.review({ids[0]: 0.69, ids[1]: 0.6, ids[2]: 0.5})
        r = self.next()
        self.assertEqual(r["state"], "failed")
        self.assertIn("最高分太低", r["reason"])
        ids = self.start(seed=1)
        self.review({ids[0]: 0.7, ids[1]: 0.6, ids[2]: 0.5})
        self.assertEqual(self.next()["selected"], ids[0])

    def test_tagged_fallback_uses_the_same_bar(self):
        ids = self.start()
        pen = [{"tag": "self_penetration", "frames": [5, 20]}]
        self.review({ids[0]: 0.69, ids[1]: 0.3, ids[2]: 0.2}, {ids[0]: pen})
        for _ in range(3):
            self.next()
            self.review({self.auto_state()["pending"][0]: 0.3}, {self.auto_state()["pending"][0]: pen})
        r = self.next()
        self.assertEqual((r["state"], r["selected"]), ("failed", None))

    def test_bad_tag_waits(self):
        ids = self.start()
        self.review({c: 0.8 for c in ids}, {ids[0]: [{"tag": "ugly"}]})
        r = self.next()
        self.assertEqual(r["state"], "needs_review")
        self.assertIn("ugly", r["next_action"])


if __name__ == "__main__":
    unittest.main()
