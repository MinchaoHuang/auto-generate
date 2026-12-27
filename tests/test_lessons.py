"""返工经验账本：比对前后差异、判断管不管用、挑哪几条给作者看。"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from animgen import lessons
from animgen.config import REPO_ROOT
from animgen.rework import order_fixes


def row(clip="a", tag="stiff", old=(.5, .5), new=(.6, .6), resolved=True, category="combat", stage="program", how="x", extra=()):
    return lessons.rows(stage, clip, category, [{"tag": tag, "how": how}], [], list(old), list(new), {tag: resolved}, list(extra))[0]


class LessonsTest(unittest.TestCase):
    def test_changed(self):
        a = {"frames": 84, "hit": 32, "note": "甲", "tracks": {"pelvis": [[0, [0, 0, 0]], [9, [0, 1, 0]]], "head": [[0, [0, 0, 0]]]}, "air": [[1, 2]]}
        b = {"frames": 86, "hit": 32, "note": "乙", "tracks": {"pelvis": [[0, [0, 0, 0]], [9, [0, 2, 0]], [12, [0, 0, 0]]], "head": [[0, [0, 0, 0]]]}}
        self.assertEqual(lessons.changed(a, b), ["frames 84→86", "pelvis 改 2 帧", "air"])
        self.assertEqual(lessons.changed({"layers": [{"a": 1}, {"a": 2}]}, {"layers": [{"a": 1}, {"a": 3}, {"a": 4}]}), ["layers 2→3 条，改 2 条"])

    def test_verdict(self):
        self.assertEqual(lessons.verdict(row()), "管用")
        self.assertEqual(lessons.verdict(row(resolved=False)), "涨了分但毛病还在")
        self.assertEqual(lessons.verdict(row(new=(.51, .51))), "没管用")  # 差得太少
        self.assertEqual(lessons.verdict(row(new=(.7, .49))), "没管用")  # 两位评审方向相反

    def test_section_picks_same_tag_and_category_first(self):
        led = [row("far", category="emote", new=(.9, .9)), *(row(f"near{i}", new=(.6 + i / 100,) * 2) for i in range(3)),
               row("bad", new=(.4, .4), extra=["jitter"]), row("other", tag="jitter"), row("fx", stage="vfx")]
        text = "\n".join(lessons.section(led, "program", {"stiff": "僵硬"}, "combat"))
        self.assertLess(text.index("near2"), text.index("near0"))
        for gone in ("far", "other", "fx"):
            self.assertNotIn(gone, text)
        self.assertIn("没管用（bad，-0.10，带出新毛病 jitter）", text)
        self.assertEqual(lessons.section(led, "program", {"too_slow": "太慢"}, None), [])

    def test_how_file(self):
        p = Path(tempfile.mkdtemp()) / "how.json"
        for bad in ("[]", "{", '[{"tag": "stiff"}]', '[{"tag": "stiff", "how": " "}]', '[{"tag": "nope", "how": "x"}]',
                    '[{"tag": "stiff", "how": "x"}, {"tag": "stiff", "how": "y"}]', '[{"tag": "stiff", "how": 3}]', "3"):
            p.write_text(bad)
            with self.assertRaises(ValueError, msg=bad):
                lessons.read_how(p, ["stiff"])
        p.write_text(json.dumps([{"tag": "stiff", "how": " 胸晚三帧 "}]))
        self.assertEqual(lessons.read_how(p, ["stiff"]), [{"tag": "stiff", "how": "胸晚三帧"}])

    def test_auto_fixes_ignore_edit_rows(self):
        led = lessons.read_ledger(REPO_ROOT / "library/rework/ledger.jsonl")
        old = [r for r in led if r["op"] != "edit"]
        self.assertEqual(order_fixes("body_floating", ["settle_ground"], led), order_fixes("body_floating", ["settle_ground"], old))
        self.assertEqual(lessons.section(old, "program", {"body_floating": "悬空"}, None), [])


if __name__ == "__main__":
    unittest.main()
