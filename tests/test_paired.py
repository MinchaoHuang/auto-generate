import json
import tempfile
import unittest
from pathlib import Path

from animgen.paired import compare


class TestPaired(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.path = Path(root.name)/"study.json"
        self.study = {"version": 1, "tasks": ["a", "b"], "seeds": [3, 7]}
        for arm in ("baseline", "tools"):
            self.study[arm] = dict(model="model", conditions="fixed", budget_s=90, budget_tokens=100,
                                   runs=[dict(task=t, seed=s, status="pass", elapsed_s=8, tokens=40, human_s=0)
                                         for t in self.study["tasks"] for s in self.study["seeds"]])

    def report(self):
        self.path.write_text(json.dumps(self.study))
        return compare(self.path)

    def test_paired_by_task_and_seed_including_failures(self):
        self.study["baseline"]["runs"][0].update(status="fail", elapsed_s=20, tokens=70, human_s=5)
        self.study["baseline"]["runs"][1].update(status="timeout", elapsed_s=90)
        self.study["tools"]["runs"][3].update(status="fail")
        self.study["tools"]["runs"].reverse()
        result = self.report()
        self.assertTrue(result["complete"])
        self.assertEqual(result["planned_pairs"], 4)
        self.assertEqual(result["changed_outcomes"], {"gained": 2, "lost": 1, "unchanged": 1})
        self.assertEqual(result["counts"]["baseline"], {"pass": 2, "fail": 1, "timeout": 1})
        self.assertEqual(result["tasks"]["a"]["success"]["delta"], 1)
        self.assertEqual(result["tasks"]["b"]["success"]["delta"], -.5)
        self.assertEqual(result["summary"]["success"]["delta"], .25)
        self.assertEqual(result["summary"]["tokens"]["delta"], -7.5)
        self.assertEqual(result["summary"]["elapsed_s"]["delta"], -23.5)
        self.assertEqual(result["summary"]["human_s"]["delta"], -1.25)

    def test_missing_cost_is_not_zero(self):
        self.study["tools"]["runs"][0]["tokens"] = None
        del self.study["baseline"]["runs"][0]["human_s"]
        result = self.report()
        self.assertTrue(result["complete"])
        self.assertIsNone(result["summary"]["tokens"]["delta"])
        self.assertEqual(result["summary"]["tokens"]["observed_pairs"], 3)
        self.assertIsNone(result["tasks"]["a"]["human_s"]["tools"])
        self.assertEqual(result["tasks"]["b"]["human_s"]["tools"], 0)

    def test_missing_even_from_both_arms(self):
        self.study["baseline"]["runs"].pop()
        self.study["tools"]["runs"].pop()
        result = self.report()
        self.assertFalse(result["complete"])
        self.assertEqual(len(result["missing"]), 2)
        self.assertIsNone(result["summary"]["success"]["delta"])
        self.assertEqual(result["tasks"]["a"]["success"]["observed_pairs"], 2)
        self.assertIsNone(result["tasks"]["b"]["success"]["delta"])

    def test_ambiguous_plan(self):
        self.path.write_text('{"tasks":["a"], "tasks":["b"]}')
        with self.assertRaisesRegex(ValueError, "重复字段"):
            compare(self.path)
        for tasks in [[], ["a", "a"], [" a", "b"]]:
            with self.subTest(tasks=tasks), self.assertRaisesRegex(ValueError, "tasks"):
                self.study["tasks"] = tasks
                self.report()

    def test_mismatched_settings(self):
        for field, value in [("model", "other"), ("conditions", "other"), ("budget_s", 100),
                             ("budget_tokens", 200)]:
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "不一致"):
                self.study["tools"][field] = value
                self.report()
            self.study["tools"][field] = self.study["baseline"][field]

    def test_bad_rows(self):
        runs = self.study["tools"]["runs"]
        original = runs[0]
        for change in [dict(task="extra"), dict(seed=7), dict(seed=True), dict(status="unknown"),
                       dict(tokens=-1), dict(tokens=101), dict(elapsed_s=float("nan")), dict(human_s=False),
                       dict(model="other"), dict(elapsed_s=95), dict(tokens=1.2)]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                runs[0] = {**original, **change}
                self.report()
