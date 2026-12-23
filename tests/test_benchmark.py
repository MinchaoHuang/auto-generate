import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from animgen.assembly import apply_patch, validate
from animgen.benchmark import SUITE, regression, tasks
from animgen.cli import main
from animgen.config import REPO_ROOT, load_config
from animgen.mesh import build, prepare
from animgen.trace_judge import evaluate_trace


def read(path):
    return json.loads(path.read_text())


class AssemblyTests(unittest.TestCase):
    def test_only_target_changed(self):
        for key, task in tasks().items():
            parent = read(SUITE/key/"base.json")
            child = apply_patch(prepare(parent), read(SUITE/key/"edit.json"))
            self.assertEqual(parent, read(SUITE/key/"base.json"))
            self.assertEqual(parent["sockets"], child["sockets"])
            self.assertEqual(parent["materials"], child["materials"])
            self.assertEqual([a["id"] for a, b in zip(parent["parts"], child["parts"]) if a != b],
                             [task["target"]])

    def test_reject_invalid_shapes_and_names(self):
        parent = read(SUITE/"chest"/"base.json")
        for fields in [{"id": "Hinge"}, {"id": "Lid"}, {"at": [0, 1]}, {"size": [1, 0, 2]},
                       {"bevel": True}, {"size": [1, 3, float("nan")]}, {"unknown": 1},
                       {"material": "Missing"}, {"cuts": [{"op": "box", "size": [1, 1, -1]}]}]:
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                validate({**parent, "parts": [{**parent["parts"][0], **fields}, *parent["parts"][1:]]})
        for change in [{"id": "Other"}, {"op": "lathe"}, {"material": "Brass"}, {"polygon": []},
                       {"polygon": [[0, 0], [1, 1], [1, 0]]}, {"depth": 2.4}]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                apply_patch(parent, {"target": "Lid", "set": change})
        with self.assertRaises(ValueError):
            prepare(parent, "eclipse")

    @patch("animgen.mesh.build", side_effect=RuntimeError("expected rejection"))
    def test_failure_keeps_all_declared_tasks(self, _):
        with tempfile.TemporaryDirectory() as temp:
            result = regression(load_config(), Path(temp), False)
            self.assertEqual((result["total"], result["passed"]), (2, 0))
            self.assertEqual(result["tasks"]["beacon"]["failures"], ["expected rejection"])
            with self.assertRaises(ValueError):
                regression(load_config(), Path(temp), False)

    @unittest.skipUnless(os.getenv("ANIMGEN_TEST_BLENDER") == "1", "opt-in Blender integration")
    def test_transfer_and_negative_controls(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            result = regression(load_config(), root, False)
            self.assertEqual(result["passed"], 2, result)
            for key, row in result["tasks"].items():
                self.assertEqual(row["rejected_controls"], 3)
                self.assertTrue(read(root/row["score"])["pass"])
                with redirect_stdout(StringIO()):
                    base = str(root/key/"base"/"asset.glb")
                    self.assertEqual(main(["bench", "score", key, base, base]), 1)

            # Synthetic rows exercise verified study ingestion, not a measured model comparison.
            row = {"task": "chest", "seed": 3, "status": "pass", "tokens": 20, "elapsed_s": 6,
                   "evidence": {"base": "chest/base/asset.glb", "edit": "chest/edit/asset.glb"}}
            arm = {"model": "test", "conditions": "test", "budget_s": 9, "budget_tokens": 50, "runs": [row]}
            study = {"version": 1, "tasks": ["chest"], "seeds": [3], "baseline": arm, "tools": arm}
            path = root/"study.json"
            path.write_text(json.dumps(study))
            args = ["bench", "compare", str(path), "--verify-mesh", str(SUITE)]
            with redirect_stdout(StringIO()) as stream:
                self.assertEqual(main(args), 0)
                self.assertEqual(len(json.loads(stream.getvalue())["verified_passes"]), 2)
            row["evidence"]["edit"] = row["evidence"]["base"]
            path.write_text(json.dumps(study))
            with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as error:
                main(args)
            self.assertEqual(error.exception.code, 2)

    @unittest.skipUnless(os.getenv("ANIMGEN_TEST_BLENDER") == "1", "opt-in Blender integration")
    def test_curves_boolean_and_sweep(self):
        spec = {"kind": "assembly", "id": "Probe", "triangle_budget": 3000, "sockets": {},
                "materials": {"Light": {"color": "#40CCEE", "glow": .5}},
                "parts": [
                    {"id": "Frame", "op": "box", "size": [2, 1, 1], "material": "Light",
                     "cuts": [{"op": "lathe", "profile": [[-1, .2], [1, .2]]}]},
                    {"id": "Cord", "op": "wire", "material": "Light", "radius": .01,
                     "points": [[-1, 0, 0, 1], [0, 0, 2, 1], [1, 0, 0, 1]]},
                    {"id": "Bow", "op": "sweep", "material": "Light",
                     "polygon": [[0, -1], [1, 0], [0, 1], [-1, 0]],
                     "stations": [[0, 1, .1, .1], [.25, 1.5, .12, .2], [0, 2, .05, .1]]}]}
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/"probe.json"
            path.write_text(json.dumps(spec))
            result = build(load_config(), path, Path(temp)/"test", render=False)
            self.assertEqual(result["nodes"], ["Bow", "Cord", "Frame"])
            self.assertEqual(result["curves"], 1)


class TraceTests(unittest.TestCase):
    def test_checked_in_logs_and_corruptions(self):
        for spec, filename in [("geode", "geode-play"), ("combat", "trial")]:
            task = read(REPO_ROOT/f"benchmarks/trace_v1/{spec}.json")
            log = read(REPO_ROOT/f"docs/research/evidence/{filename}.json")
            self.assertTrue(evaluate_trace(task, log)["pass"])
            self.assertFalse(evaluate_trace(task, {**log, "pass": False})["pass"])
            if spec == "geode":
                log["first"]["enabled"] = 1
                del log["other"]["client"]["Slip"]
                log["leave"]["Reveals"] += 1
            else:
                log["inputs"].pop()
                log["steps"][0]["t"] = 200
                log["steps"][-1]["PlayerHP"] = 0
            self.assertEqual(len(evaluate_trace(task, log)["failures"]), 3)

    def test_order_and_nested_state(self):
        task = {"id": "two", "format": "steps", "checkpoints": [
            {"name": n, "expect": {"x": {"min": 2}}} for n in ["a", "b"]]}
        log = {"pass": True, "steps": [{"name": n, "state": {"x": 3}, "t": 0} for n in "ab"]}
        self.assertTrue(evaluate_trace(task, log)["pass"])
        log["steps"].reverse()
        self.assertFalse(evaluate_trace(task, log)["pass"])
