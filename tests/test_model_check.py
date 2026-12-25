"""模型检查应能拦下物理属性、重生挂接与零件预算退化。"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

from animgen.model_check import inspect, verify
from animgen.trial import build, PLACE, style_source


class ModelTests(unittest.TestCase):
    def test_palette_and_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            a = build(out)
            b = build(out/"blue", "moonrise")
            self.assertNotEqual(a["build"], b["build"])
            self.assertEqual(a["clips"], b["clips"])
            self.assertIn("87D9FF", style_source("moonrise"))
            with self.assertRaises(ValueError):
                build(out, "../missing")
            before = (out/PLACE).read_bytes()
            (out/(PLACE+".lock")).touch()
            with self.assertRaises(ValueError):
                build(out, "moonrise")
            self.assertEqual((out/PLACE).read_bytes(), before)

    def test_gear_invalid(self):
        gear = dict(parts=124, invalid=0, colliders=0, welds=124, mounts=12, bracers=2)
        verify({"gear": gear}, ["gear"])
        for patch in (dict(colliders=1), dict(invalid=1), dict(welds=123), dict(mounts=11),
                      dict(bracers=1), dict(parts=127, welds=127)):
            with self.subTest(patch=patch), self.assertRaises(RuntimeError):
                verify({"gear": {**gear, **patch}}, ["gear"])

    def test_staging(self):
        row = dict(parts=40, invalid=0, colliders=0, bottom=.1)
        verify({"shard": row, "warden": row}, ["warden", "shard"])
        verify({"stage": {**row, "colliders": 33, "parts": 1500}}, ["stage"])
        for name, patch in [("warden", {"parts": 201}), ("shard", {"parts": 66}),
                            ("stage", {"colliders": 33, "parts": 1501}), ("stage", {"colliders": 32}),
                            ("warden", {"bottom": 0}), ("shard", {"bottom": -.01})]:
            with self.subTest(name=name, patch=patch), self.assertRaises(RuntimeError):
                verify({name: {**row, **patch}}, [name])

    def test_missing_shard_keeps_diagnostic(self):
        p = MagicMock(log={})
        p.m.luau.return_value = json.dumps({"stage": {"parts": 800}})
        with self.assertRaises(RuntimeError):
            inspect(p, "drop", "shard")
        self.assertEqual(p.log["models"]["drop"]["stage"]["parts"], 800)
