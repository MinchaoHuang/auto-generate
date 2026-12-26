"""动态检查、CLI、匿名评审与已有流水线的交界。"""
import io
import json
import math
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from animgen import cli, dynamic_review, steps
from animgen.config import REPO_ROOT, load_config
from animgen.datatypes import Candidate


def example():
    return Candidate("private_id", "test", "R15", 30, 7, {
        "LeftHand": [[0, 0, math.radians(a)] for a in [0, 90, 90, 0, -90, 90, 0]]
    }, [], meta={"secret": "hidden_metadata"})


RULE = dict(joint="LeftHand", start=1, end=6, min_y=.5)


class TestDynamicReview(unittest.TestCase):
    def test_palm_intervals(self):
        r = dynamic_review.inspect_motion(example(), [RULE])
        self.assertEqual(r["palm_holds"], [{**RULE, "first_miss": 3, "missed": 3}])
        events = [(e["start"], e["frame"], e["end"]) for e in r["events"] if e["kind"] == "palm_hold"]
        self.assertEqual(events, [(3, 4, 4), (6, 6, 6)])
        held = dynamic_review.inspect_motion(example(), [{**RULE, "end": 2, "min_y": 1}])
        self.assertIsNone(held["palm_holds"][0]["first_miss"])

    def test_invalid_rules(self):
        for patch_ in [dict(start=True), dict(start=-1), dict(end=7), dict(end=0),
                       dict(joint="Head"), dict(min_y=float("nan")), dict(typo=1)]:
            with self.subTest(patch_=patch_), self.assertRaises(ValueError):
                dynamic_review.inspect_motion(example(), [{**RULE, **patch_}])

    def test_anonymous_material_and_stale_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            r = dynamic_review.capture(example(), folder/"private_id", [RULE])
            caps = {"B": {"evidence": {"dynamic": r}}}
            lines = dynamic_review.task_section(folder, caps)
            page = (folder/"dynamic/01.html").read_text()
            self.assertIn("3–4", str(lines))
            for word in ("private_id", "hidden_metadata"):
                self.assertNotIn(word, page + str(lines))
            Path(r["page"]).write_text("replaced")
            self.assertIn("不符", str(dynamic_review.task_section(folder, caps)))
            self.assertEqual(dynamic_review.task_section(folder, {"old": {}}), [])

    def test_cli_and_original_candidate(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b, rule, out = [Path(tmp)/s for s in ("a.json", "b.json", "hold.json", "pair")]
            raw = json.dumps(example().to_dict())
            a.write_text(raw)
            b.write_text(json.dumps({**example().to_dict(), "fps": 60}))
            rule.write_text(json.dumps([RULE]))
            with redirect_stdout(io.StringIO()) as buf:
                self.assertEqual(cli.main(["dynamic","motion",str(a),str(b),"--out",str(out),
                                           "--holds",str(rule)]), 0)
            self.assertEqual(len(json.loads(buf.getvalue())["candidates"]), 2)
            self.assertTrue((out/"index.html").exists())
            self.assertEqual([r["fps"] for r in json.loads((out/"report.json").read_text())["candidates"]], [30,60])
            self.assertEqual(a.read_text(), raw)
            with self.assertRaises(ValueError):
                dynamic_review.review_motion([a], out, [])

    def test_preview_forwards_evidence(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(steps, "contact_sheet", return_value=None):
            cfg = load_config(REPO_ROOT/"config/animgen.fake.toml")
            cfg.pipeline["out_dir"] = tmp
            spec = Path(tmp)/"spec.json"
            spec.write_text(json.dumps(dict(clip="demo", category="emote", text="摊手", router_hint="fake",
                                            frames=30, start_pose=None, end_pose=None, n_candidates=1,
                                            palm_holds=[RULE])))
            result = steps.preview(cfg, spec, verbose=False)
            task = Path(result["critic_task"])
            self.assertIn("dynamic/01.html", task.read_text())
            self.assertTrue((task.parent/"dynamic/01.html").is_file())
            state = json.loads((task.parent/"preview.json").read_text())
            cap, = state["candidates"].values()
            self.assertEqual(cap["evidence"]["dynamic"]["palm_holds"][0]["end"], 6)
            self.assertFalse((task.parent/"reviews.json").exists())
