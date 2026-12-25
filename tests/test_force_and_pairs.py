import json
import math
import tempfile
import unittest
from pathlib import Path

from animgen import r15
from animgen.datatypes import Candidate
from animgen.tools import force_card, pairwise


def punch(extend=4, turn=40, step=0.5, n=45):
    """右臂从垂着抬到水平：extend 帧送出，上身同时转 turn 度，骨盆前移 step stud。"""
    rot = {j: [[0.0, 0.0, 0.0] for _ in range(n)] for j in r15.JOINTS}
    root = []
    for f in range(n):
        w = min(1.0, max(0.0, (f - 15) / extend))
        rot["RightUpperArm"][f][0] = math.radians(90 * w)
        rot["UpperTorso"][f][1] = math.radians(turn * w)
        root.append([0.0, 0.0, -step * w])
    return Candidate("c", "t", "R15", 30, n, rot, root)


class ForceCard(unittest.TestCase):
    def test_measures_what_was_built(self):
        c = force_card.card(punch())
        self.assertEqual(c["hand"], "RightHand")
        self.assertAlmostEqual(c["torso_turn"], 40, delta=4)
        self.assertAlmostEqual(c["weight_shift"], 0.5, delta=0.1)
        self.assertEqual(c["elbow_bend"], 0)

    def test_weaker_variants_score_lower(self):
        full = force_card.card(punch())
        for name, kw in (("slow", {"extend": 12}), ("no turn", {"turn": 0}), ("no weight", {"step": 0.0})):
            weak = force_card.card(punch(**kw))
            self.assertLess(weak["score"], full["score"], name)
        flags = " ".join(force_card.card(punch(turn=0, step=0.0))["flags"])
        self.assertIn("上身几乎没转", flags)
        self.assertIn("重心没动", flags)

    def test_no_strike_no_card(self):
        self.assertIsNone(force_card.card(punch(turn=0, step=0.0, n=10)))  # 还没出手就结束


class Pairwise(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.images = {}
        for c in "abc":
            (self.tmp / f"{c}.png").write_bytes(c.encode())
            self.images[c] = str(self.tmp / f"{c}.png")
        self.out = self.tmp / "pairs"
        self.tasks = pairwise.make(self.images, "punch", self.out)
        self.key = json.loads((self.out / "key.json").read_text())

    def vote(self, choose):
        for j, pairs in self.key.items():
            v = {n: {"winner": "X" if choose(x, y) == x else "Y", "margin": 0.5, "why": ""} for n, (x, y) in pairs.items()}
            (self.out / f"judge{j}" / "votes.json").write_text(json.dumps(v))

    def test_judges_see_swapped_order_and_no_names(self):
        a, b = ({tuple(p) for p in self.key[j].values()} for j in "12")
        self.assertEqual({p[::-1] for p in a}, b)
        for j in "12":
            for n, (x, y) in self.key[j].items():
                self.assertEqual((self.out / f"judge{j}" / f"{n}_X.png").read_bytes(), x.encode())
                self.assertEqual((self.out / f"judge{j}" / f"{n}_Y.png").read_bytes(), y.encode())
        self.assertNotIn("key.json", self.tasks[0].read_text(encoding="utf-8"))

    def test_consistent_votes_give_the_order(self):
        self.vote(max)
        r = pairwise.tally(self.out)
        self.assertEqual((r["order"], r["agreement"], r["first_shown_wins"]), (["c", "b", "a"], 1.0, 0.5))

    def test_position_bias_cancels_and_force_breaks_the_tie(self):
        self.vote(lambda x, y: x)  # 总选先看到的
        r = pairwise.tally(self.out, {"a": (0.2,), "b": (0.9,), "c": (0.5,)})
        self.assertEqual(set(r["points"].values()), {1.0})
        self.assertEqual((r["order"], r["agreement"], r["first_shown_wins"]), (["b", "c", "a"], 0.0, 1.0))

    def test_missing_or_bad_votes(self):
        with self.assertRaises(ValueError):
            pairwise.tally(self.out)
        self.vote(max)
        (self.out / "judge2" / "votes.json").write_text("{}")
        with self.assertRaises(ValueError):
            pairwise.tally(self.out)


if __name__ == "__main__":
    unittest.main()
