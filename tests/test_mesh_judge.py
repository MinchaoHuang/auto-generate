"""Tiny GLBs made without Blender or animgen so both benchmark arms use the same judge."""
import json
import struct
import tempfile
import unittest
from pathlib import Path

from animgen.mesh_judge import evaluate


TASK = {"id": "test", "target": "Lid", "axis": "z", "fixed_side": "min", "increase": .25,
        "triangle_budget": 8, "sockets": {"Pin": [0, .5, 1]},
        "parts": {"Body": [[0, 0, 0], [1, 1, 1]], "Lid": [[0, 0, 1], [1, 1, 2]]}}


def glb(height=1.25, lift=1, shift=0, roughness=.5, socket=.5, reverse=False, bad=False, **node):
    # Tetrahedra in glTF Y-up. Shift the apex horizontally without changing the bounding box.
    payload = bytearray()
    views, accessors, meshes = [], [], []
    for h, dx in [(1, shift), (height, 0)]:
        views.append({"buffer": 0, "byteOffset": len(payload), "byteLength": 48})
        payload.extend(struct.pack("<12f", 0, 0, 0, 1, 0, 0, 0, 0, -1, dx, h, 0))
        views.append({"buffer": 0, "byteOffset": len(payload), "byteLength": 12})
        faces = [0, 1, 1 if bad else 2, 1, 3, 2, 2, 3, 0, 0, 3, 1]
        payload.extend(reversed(faces) if reverse else faces)
        i = len(accessors)
        accessors.extend([
            {"bufferView": i, "componentType": 5126, "type": "VEC3", "count": 4, "max": [0, 0, 0]},
            {"bufferView": i+1, "componentType": 5121, "type": "SCALAR", "count": 12},
        ])
        meshes.append({"primitives": [{"attributes": {"POSITION": i}, "indices": i+1, "material": 0}]})
    doc = {"asset": {"version": "2.0"}, "scenes": [{"nodes": [0, 1, 2]}],
           "nodes": [{"name": "Body", "mesh": 0, **node},
                     {"name": "Lid", "mesh": 1, "translation": [0, lift, 0]},
                     {"name": "Pin", "translation": [0, 1, -socket]}],
           "meshes": meshes, "bufferViews": views, "accessors": accessors,
           "materials": [{"pbrMetallicRoughness": {"roughnessFactor": roughness}}],
           "buffers": [{"byteLength": len(payload)}]}
    meta = json.dumps(doc).encode()
    meta += b" " * (-len(meta) % 4)
    return (struct.pack("<4sIII4s", b"glTF", 2, 28+len(meta)+len(payload), len(meta), b"JSON")
            + meta + struct.pack("<I4s", len(payload), b"BIN\0") + payload)


class TestMeshJudge(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base, self.edit = (Path(temp.name)/name for name in ["base.glb", "edit.glb"])
        self.base.write_bytes(glb(height=1))
        self.edit.write_bytes(glb(reverse=True))

    def test_world_coordinates_from_binary_not_accessor_hints(self):
        report = evaluate(TASK, self.base, self.edit)
        self.assertTrue(report["pass"], report)
        self.assertEqual(report["edit"]["parts"]["Lid"]["bounds"], [[0, 0, 1], [1, 1, 2.25]])
        self.assertEqual(report["edit"]["triangles"], 8)

    def test_center_anchor(self):
        task = dict(TASK, fixed_side="center")
        self.assertFalse(evaluate(task, self.base, self.edit)["pass"])
        self.edit.write_bytes(glb(lift=.875))
        self.assertTrue(evaluate(task, self.base, self.edit)["pass"])

    def test_wrong_edit_and_collateral_changes(self):
        for kwargs, reason in [({"height": 1}, "Lid expected bounds"), ({"shift": .25}, "protected geometry"),
                               ({"socket": .4}, "socket Pin"), ({"roughness": .3}, "PBR material"),
                               ({"name": "Other"}, "names mismatch"), ({"bad": True}, "degenerate")]:
            with self.subTest(kwargs=kwargs):
                self.edit.write_bytes(glb(**kwargs))
                report = evaluate(TASK, self.base, self.edit)
                self.assertFalse(report["pass"])
                self.assertIn(reason, str(report["failures"]))

    def test_reject_budget_overrun_on_both_versions(self):
        report = evaluate(dict(TASK, triangle_budget=7), self.base, self.edit)
        self.assertEqual(len(report["failures"]), 2)

    def test_duplicate_face_replacing_a_side_preserves_bounds_but_opens_shell(self):
        data = bytearray(glb())
        data[-3:] = data[-6:-3]
        self.edit.write_bytes(data)
        report = evaluate(TASK, self.base, self.edit)
        self.assertFalse(report["pass"])
        self.assertIn("nonmanifold_edges", str(report["failures"]))
        self.assertIn("duplicate_faces", str(report["failures"]))

    def test_malformed_or_unsupported_inputs(self):
        for data in [glb()[:-1], glb(name="Lid"), glb(scale=[2, 2, 2]), glb(shift=float("nan"))]:
            self.edit.write_bytes(data)
            with self.assertRaises(ValueError):
                evaluate(TASK, self.base, self.edit)
        with self.assertRaises(ValueError):
            evaluate(dict(TASK, axis="xyz"), self.base, self.base)
