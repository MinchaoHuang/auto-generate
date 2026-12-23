"""Recipe, non-destructive publishing and optional real Blender verification."""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from animgen.config import load_config
from animgen.mesh import EXAMPLE, build, prepare
from animgen.trial import style_palette

SOLSTICE = json.loads(EXAMPLE.read_text())
VESPER = EXAMPLE.with_name("vesper.json")


class TestMesh(unittest.TestCase):
    def test_styles_and_frozen_recipe(self):
        recipe = prepare(SOLSTICE)
        self.assertEqual(recipe["palette"], style_palette("eclipse"))
        self.assertEqual(prepare(recipe), recipe)
        recipe["palette"]["metal"] = "#123456"
        self.assertEqual(prepare(recipe)["palette"]["metal"], "#123456")
        self.assertEqual(prepare(recipe, "moonrise")["palette"], style_palette("moonrise"))
        self.assertNotIn("palette", SOLSTICE)
        self.assertGreater(prepare(json.loads(VESPER.read_text()))["tips"], recipe["tips"])

    def test_reject_invalid_specs_before_blender(self):
        for key, value in [("id", "../evil"), ("style", "invalid"), ("crown", float("nan")),
                           ("shaft", float("inf")), ("rays", 6.5), ("tips", True), ("tip", 1),
                           ("triangle_budget", 0), ("palette", {})]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                prepare({**SOLSTICE, key: value})

    @patch("animgen.mesh.find_blender", return_value="blender")
    @patch("animgen.mesh.subprocess.run")
    def test_protect_existing_work(self, run, blender):
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp)
            (out/"staff.blend").write_bytes(b"edits")
            with self.assertRaises(ValueError):
                build(load_config(), EXAMPLE, out)
            run.assert_not_called()
            self.assertEqual((out/"staff.blend").read_bytes(), b"edits")

    @patch("animgen.mesh.find_blender", return_value="blender")
    @patch("animgen.mesh.subprocess.run")
    def test_no_partial_results(self, run, blender):
        with tempfile.TemporaryDirectory() as temp:
            for code in (0, 1):
                run.return_value = subprocess.CompletedProcess([], code, stdout="incomplete")
                with self.assertRaisesRegex(RuntimeError, "incomplete"):
                    build(load_config(), EXAMPLE, Path(temp)/"asset", render=False)
                self.assertFalse(list(Path(temp).iterdir()))
                self.assertIn("--no-render", run.call_args.args[0])

    @unittest.skipUnless(os.getenv("ANIMGEN_TEST_BLENDER") == "1", "opt-in Blender integration")
    def test_real_glb_and_budget(self):
        with tempfile.TemporaryDirectory() as temp:
            cfg = load_config()
            root = Path(temp)
            for spec in [EXAMPLE, VESPER]:
                dest = root/spec.stem
                info = build(cfg, spec, dest, render=False)
                self.assertTrue(info["glb_round_trip"])
                self.assertTrue(0 < info["triangles"] <= info["budget"])
                self.assertEqual(info["bad_geometry"] + info["bad_uv"] + info["overlap_faces"], 0)
                self.assertEqual(len(info["materials"]), 6)
                # Losing UV selection before packing dropped the staff from .318 to .224.
                self.assertGreater(info["uv_area"], .25)
                self.assertEqual((dest/"staff.glb").read_bytes()[:4], b"glTF")
                self.assertEqual(info["sockets_z_up"]["GripSocket"], [0, 0, 0])
                self.assertFalse((dest/"preview.png").exists())
            tiny = root/"tiny.json"
            tiny.write_text(json.dumps({**SOLSTICE, "triangle_budget": 20}))
            with self.assertRaisesRegex(RuntimeError, "outside budget"):
                build(cfg, tiny, root/"rejected", render=False)
            self.assertFalse((root/"rejected").exists())
