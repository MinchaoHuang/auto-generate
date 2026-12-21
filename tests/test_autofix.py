"""错误标签表 + 自动修复循环（不用 GPU：生成器和硬指标都用假的）。"""

import unittest

from animgen.config import REPO_ROOT
from animgen.datatypes import Candidate, CheckResult, Issue, MotionSpec
from animgen.tools.autofix import autofix, load_tag_table, plan_repair, tags_from_check, validate_tags

TABLE = load_tag_table(REPO_ROOT / "library")


def cand(cid="c0", n=120):
    return Candidate(id=cid, source="kimodo", rig="R15", fps=30, frames=n, rotations={}, root=[(0, 0, 0)] * n,
                     meta={"kimodo_prompt": "A person punches."})


def spec():
    return MotionSpec.from_dict({"clip": "t", "category": "combat", "text": "punch", "duration_s": 4.0,
                                 "kimodo": {"prompt": "A person punches."}})


class FakeGen:
    def __init__(self):
        self.calls = []

    def repair(self, c, frames, rspec):
        self.calls.append((c.id, list(frames), rspec.kimodo["repair_prompt"]))
        return cand(f"{c.id}_fix{frames[0]}_{frames[1]}", c.frames)


def checker(bad_ids):
    def f(c):
        bad = c.id in bad_ids if isinstance(bad_ids, set) else bad_ids
        issues = [Issue("joint_flip", [40, 41], "flip")] if bad else []
        return CheckResult(c.id, not issues, issues)
    return f


class TestTagTable(unittest.TestCase):
    def test_hard_check_names_are_tags(self):
        for name in ["rig", "duration", "start_pose", "end_pose", "ground_penetration", "foot_slide",
                     "joint_flip", "loop_seam"]:
            self.assertIn(name, TABLE["tags"])
        for k, v in TABLE["tags"].items():
            self.assertIn(v["action"], {"repair", "reject", "ignore"}, k)
            if v["action"] == "repair":
                self.assertTrue(v.get("prompt_hint"), k)

    def test_validate(self):
        self.assertEqual(validate_tags([{"tag": "stiff"}], TABLE), [])
        self.assertEqual(len(validate_tags([{"tag": "ugly"}], TABLE)), 1)

    def test_tags_from_check_skips_warn(self):
        chk = CheckResult("c", False, [Issue("joint_flip", [3, 4], "x"), Issue("start_pose", [0], "y", "warn")])
        self.assertEqual([t["tag"] for t in tags_from_check(chk)], ["joint_flip"])
        self.assertEqual(len(tags_from_check(chk, include_warn=True)), 2)


class TestPlan(unittest.TestCase):
    def test_pad_to_min_len_centered(self):
        p = plan_repair([{"tag": "joint_flip", "frames": [40, 41]}], TABLE, 120)
        self.assertEqual(p["action"], "repair")
        lo, hi = p["frames"]
        self.assertEqual(hi - lo + 1, TABLE["min_len"])
        self.assertTrue(lo <= 40 and hi >= 41)

    def test_pad_clamps_at_end(self):
        p = plan_repair([{"tag": "foot_slide", "frames": [115, 119]}], TABLE, 120)
        self.assertEqual(p["frames"][1], 119)

    def test_merge_and_hints(self):
        p = plan_repair([{"tag": "joint_flip", "frames": [10, 11]}, {"tag": "stiff", "frames": [60, 90]}], TABLE, 120)
        self.assertEqual(p["frames"], [10, 90])
        self.assertEqual(len(p["hints"]), 2)

    def test_reject_wins(self):
        p = plan_repair([{"tag": "joint_flip", "frames": [1, 2]}, {"tag": "wrong_action"}], TABLE, 120)
        self.assertEqual(p["action"], "reject")

    def test_ignore_is_ok(self):
        self.assertEqual(plan_repair([{"tag": "start_pose", "frames": [0]}], TABLE, 120)["action"], "ok")


class TestLoop(unittest.TestCase):
    def run_fix(self, bad, critic=None):
        gen = FakeGen()
        out, log = autofix(cand(), spec(), gen, checker(bad), lambda c: c, TABLE, critic_tags=critic, say=lambda *a: None)
        return out, log, gen

    def test_passed(self):
        out, log, gen = self.run_fix(set())
        self.assertEqual(log["status"], "passed")
        self.assertEqual(gen.calls, [])

    def test_fixed_first_round(self):
        out, log, gen = self.run_fix({"c0"})
        self.assertEqual(log["status"], "fixed")
        self.assertEqual(out.id, "c0_fix15_64")
        self.assertIn("no sudden twists", gen.calls[0][2])
        self.assertTrue(gen.calls[0][2].startswith("A person punches."))

    def test_gives_up_after_max_rounds(self):
        out, log, gen = self.run_fix(True)
        self.assertIsNone(out)
        self.assertEqual(log["status"], "gave_up")
        self.assertEqual(len(gen.calls), TABLE["max_rounds"])

    def test_critic_tag_needs_review(self):
        out, log, gen = self.run_fix(set(), critic=[{"tag": "self_penetration", "frames": [70, 100]}])
        self.assertEqual(log["status"], "needs_review")
        self.assertEqual(len(gen.calls), 1)

    def test_critic_reject(self):
        out, log, gen = self.run_fix({"c0"}, critic=[{"tag": "timing_off"}])
        self.assertIsNone(out)
        self.assertEqual(log["status"], "rejected")


if __name__ == "__main__":
    unittest.main()
