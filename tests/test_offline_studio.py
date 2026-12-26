"""不开 Studio 的截帧、跟着位移调的机位，以及把选定的动作带到 Mac 上接着做。"""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from animgen import auto, r15, steps
from animgen.config import REPO_ROOT, load_config
from animgen.datatypes import Candidate
from animgen.tools import mixamo
from animgen.tools.offline_studio import OfflineStudio
from animgen.tools.studio import CAPTURE_CAM, FakeStudio, MCPStudio, camera_scale, capture_view, client_kind, make_studio, sheet_crop


def cand(end=(0.0, 0.0, 0.0), n=31, cid="c0"):
    root = [[v * f / (n - 1) for v in end] for f in range(n)]
    return Candidate(cid, "program", "R15", 30, n, {j: [[0, 0, 0]] * n for j in r15.JOINTS}, root)


def has_renderer():
    try:
        mixamo.blender_cmd("box_sheet.py", [])
        return True
    except RuntimeError:
        return False


class ClientTest(unittest.TestCase):
    def test_auto_uses_studio_only_when_installed(self):
        with tempfile.TemporaryDirectory() as t:
            exe = Path(t) / "StudioMCP"
            cfg = {"client": "auto", "mcp_binary": str(exe)}
            self.assertEqual(client_kind(cfg), "offline")
            self.assertIsInstance(make_studio(cfg), OfflineStudio)
            exe.write_text("")
            self.assertEqual(client_kind(cfg), "mcp")
            self.assertIsInstance(make_studio(cfg), MCPStudio)
        self.assertIsInstance(make_studio({"client": "fake"}), FakeStudio)

    def test_what_needs_studio_says_so(self):
        s = OfflineStudio()
        for name in ("preview_vfx", "procedural_check", "locomotion_check", "publish_animation", "install_viewer"):
            with self.assertRaisesRegex(RuntimeError, "Studio"):
                getattr(s, name)("x")
        cfg = load_config(REPO_ROOT / "config/animgen.fake.toml")
        cfg.studio["client"] = "offline"
        with self.assertRaisesRegex(SystemExit, "Studio"):
            steps.vfx(cfg, "none")


class CaptureTest(unittest.TestCase):
    def run_job(self, c, **kw):
        jobs = []

        def fake_run(cmd, **_):
            jobs.append(json.loads(Path(cmd[-1]).read_text()))
            for shot in jobs[-1]["shots"]:
                for f in shot["frames"]:
                    Path(f["out"]).write_bytes(b"x")
            return subprocess.CompletedProcess(cmd, 0, "", "")

        s, trace = OfflineStudio(), {}
        with tempfile.TemporaryDirectory() as t, mock.patch("animgen.tools.offline_studio.blender_cmd", lambda s, a, b=None: ["x", *a]), \
                mock.patch("animgen.tools.offline_studio.subprocess.run", fake_run):
            res = s.capture(s.build_keyframe_sequence(c), ["Masculine", "Feminine", "Block"], Path(t), trace=trace, **kw)
        return jobs[0]["shots"], res, trace

    def test_same_camera_and_frames_as_studio(self):
        shots, res, trace = self.run_job(cand(), n_frames=4)
        self.assertEqual([len(v) for v in res.values()], [4, 4, 4])
        self.assertEqual([round(t * 30) for t in trace["Masculine"]["track_s"]], [0, 10, 20, 30])
        self.assertEqual(trace["Masculine"]["mode"], "offline")
        for shot in shots:
            k = shot["eye"][0] / CAPTURE_CAM["clip"][0][0]
            self.assertGreaterEqual(k, 1.0)
            for a, b in zip(shot["eye"], CAPTURE_CAM["clip"][0]):
                self.assertAlmostEqual(a, k * b)
        self.assertGreater(shots[0]["eye"][0], shots[1]["eye"][0])  # Masculine 高大，镜头更远
        self.assertEqual(camera_scale(4.0, 2.0), 1.0)

    def test_loop_leaves_out_the_repeated_frame(self):
        _, _, trace = self.run_job(cand(), n_frames=3, loop=True)
        self.assertEqual([round(t * 30) for t in trace["Block"]["track_s"]], [0, 10, 20])

    def test_failed_render_is_an_error(self):
        s = OfflineStudio()
        with tempfile.TemporaryDirectory() as t, mock.patch("animgen.tools.offline_studio.blender_cmd", lambda s, a, b=None: ["x"]), \
                mock.patch("animgen.tools.offline_studio.subprocess.run", return_value=subprocess.CompletedProcess([], 1, "", "boom")):
            with self.assertRaisesRegex(RuntimeError, "boom"):
                s.capture(s.build_keyframe_sequence(cand()), ["Block"], Path(t), 2)

    @unittest.skipUnless(has_renderer(), "没有 Blender 也没有 bpy")
    def test_real_render(self):
        s = OfflineStudio()
        with tempfile.TemporaryDirectory() as t:
            res = s.capture(s.build_keyframe_sequence(cand((0, 0, -2.0))), ["Feminine"], Path(t), 2)
            a, b = (Path(p).read_bytes() for p in res["Feminine"])
            self.assertGreater(len(a), 5000)
            self.assertNotEqual(a, b)
            sheet = steps.contact_sheet(list(res.values()), Path(t) / "s.png", 200, sheet_crop(cand()))
            self.assertTrue(sheet.exists())


class ViewTest(unittest.TestCase):
    def test_standing_motions_keep_the_camera(self):
        self.assertEqual(capture_view(cand()), CAPTURE_CAM["clip"])
        self.assertEqual(capture_view(cand(), loop=True), CAPTURE_CAM["loop"])

    def test_travel_stays_in_the_picture(self):
        self.assertNotEqual(capture_view(cand((0, 0, -6.0))), CAPTURE_CAM["clip"])
        for end in ((0, 0, -6.0), (4.0, 0, 0), (0, 3.0, 5.0)):
            c = cand(end)
            view = capture_view(c)
            x0, y0, x1, y1 = sheet_crop(c, view=view)
            self.assertTrue(-0.85 < x0 < x1 < 0.85 and -0.5 < y0 < y1 < 0.5, end)


class CarryTest(unittest.TestCase):
    def test_selected_motion_goes_to_another_machine(self):
        with tempfile.TemporaryDirectory() as t, mock.patch("animgen.steps.contact_sheet", return_value=None), \
                mock.patch("animgen.steps._strike_sheets", return_value={}):
            cfg = load_config(REPO_ROOT / "config/animgen.fake.toml")
            cfg.pipeline.update(out_dir=f"{t}/cloud", library_dir=f"{t}/library", vfx_review=True)
            cfg.studio["client"] = "offline"
            spec = {"clip": "t_carry", "category": "combat", "text": "x", "frames": 31, "fps": 30, "loop": False}
            out = Path(t) / "cloud" / "t_carry"
            steps._dump(out / "candidates" / "c0.json", cand().to_dict())
            steps._dump(out / "preview.json", {"spec": spec, "candidates": {"c0": {}}})
            st = {"clip": "t_carry", "state": "needs_review", "history": [], "attempt": 0, "review_tasks": ["/gone/task_a.md"]}
            auto._handoff(cfg, st, "c0", {"score": 0.74, "notes": ["ok"], "tags": []})
            rep = auto._report(cfg, st)
            self.assertIn("auto resume t_carry.json", rep["next_action"])
            self.assertTrue(Path(rep["files"][0]).exists())

            cfg.studio["client"] = "fake"
            cfg.pipeline["out_dir"] = f"{t}/mac"
            rep = auto.resume(cfg, [Path("t_carry.json")])[0]
            self.assertEqual((rep["state"], rep["selected"]), ("needs_vfx", "c0"))
            mac = Path(t) / "mac" / "t_carry"
            self.assertEqual(json.loads((mac / "selected.json").read_text())["score"], 0.74)
            self.assertEqual(Candidate(**json.loads((mac / "candidates/c0.json").read_text())).rotations, cand().rotations)
            self.assertNotIn("review_tasks", json.loads((mac / "auto.json").read_text()))
            with self.assertRaises(SystemExit):  # 不覆盖已有进度
                auto.resume(cfg, [Path("t_carry.json")])


if __name__ == "__main__":
    unittest.main()
