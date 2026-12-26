"""考试流程：封存校验、对照组不带修饰、匿名、拆分差距。假 Studio、假样本，不联网。"""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from animgen import exam
from animgen.config import REPO_ROOT, load_config

ITEMS = [{"id": "x01", "category": "attack", "loop": False, "request": "测试一"}, {"id": "x02", "category": "idle", "loop": True, "request": "测试二"}]


class ExamTest(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config(REPO_ROOT / "config" / "animgen.fake.toml")
        self.tmp = Path(tempfile.mkdtemp())
        self.cfg.pipeline["out_dir"] = str(self.tmp)

    def test_seal(self):
        p = self.tmp / "e.json"
        p.write_text(json.dumps({"items": ITEMS}))
        self.assertEqual(len(exam.load_items(p, hashlib.sha256(p.read_bytes()).hexdigest())), 2)
        with self.assertRaises(SystemExit):
            exam.load_items(p, "0" * 64)

    def test_control_is_plain(self):
        s = exam.plain_spec(ITEMS[1], "A person stands.", 12)
        self.assertEqual((s.kimodo, s.frames), ({"prompt": "A person stands.", "duration": 10.0}, 300))
        self.assertFalse(s.loop)
        self.assertFalse(any(s.conform.values()))
        from animgen.tools.force_layer import auto_plan

        self.assertFalse(auto_plan(s))

    def test_briefs_do_not_mention_our_tricks(self):
        c, _ = exam.brief(self.cfg, ITEMS)
        t = Path(c).read_text()
        for w in ("关键姿势", "分段", "keypose", "animgen", "0.7"):
            self.assertNotIn(w, t)

    def fake_caps(self, n):
        f = self.tmp / "shot"
        f.mkdir(exist_ok=True)
        (f / "Block_00.png").write_bytes(b"x")
        return {"sheet": None, "duration_s": 2.0 + n, "frames": {"Block": [str(f / "Block_00.png")]}}

    def test_final_is_blind_and_gaps_add_up(self):
        arms = {"plain_one": ("examc_x01", "p0", None), "plain_best": ("examc_x01", "p3", None),
                "full_first": ("exam_x01", "f1", 0), "full_final": ("exam_x01", "f1_w21", 1)}
        with mock.patch.object(exam, "arms_of", return_value=arms), mock.patch.object(exam, "_caps", side_effect=lambda *a: self.fake_caps(0)), \
                mock.patch.object(exam, "_same_camera", side_effect=lambda cfg, c, *a: c):
            t = Path(exam.final(self.cfg, ITEMS[:1])[0])
        text = t.read_text().replace(str(self.tmp), "")  # 随机的临时目录名里偶尔会带 f1、p3
        for w in ("examc_", "f1", "p3", "full", "plain"):
            self.assertNotIn(w, text)
        key = json.loads((t.parent / "key.json").read_text())
        want = {"p0": 0.3, "p3": 0.5, "f1": 0.6, "f1_w21": 0.8}
        for j in "ab":
            (t.parent / f"reviews_{j}.json").write_text(json.dumps({"reviews": [
                {"candidate_id": k, "score": want[v.split("|")[1]]} for k, v in key.items()]}))
        r = exam.report(self.cfg, ITEMS, 0.7)
        self.assertEqual((r["total"], r["waiting"], r["pass"]["full_final"], r["pass"]["plain_best"]), (1, ["x02"], 1, 0))
        g = [v["mean"] for v in r["gap"].values()]
        self.assertAlmostEqual(g[0], g[1] + g[2] + g[3], places=6)


if __name__ == "__main__":
    unittest.main()
