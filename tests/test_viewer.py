import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from animgen import steps
from animgen.config import REPO_ROOT
from animgen.datatypes import Candidate


class ViewerTest(unittest.TestCase):
    def test_viewer_takes_markers_from_the_export(self):
        """特效程序的 vfx.json 只有 layers，没有 markers；装进查看器的动作要带导出时算出来的那些，不然特效不放。"""
        n = 10
        c = Candidate("demo_r0_c0", "program", "R15", 30, n, {}, [[0.0, 0.0, 0.0]] * n)
        with tempfile.TemporaryDirectory() as t:
            out = Path(t) / "demo"
            for d in ("candidates", "export"):
                (out / d).mkdir(parents=True)
            marks = [{"name": "fx_5", "frame": 5}]
            (out / "candidates" / f"{c.id}.json").write_text(json.dumps(c.to_dict()), encoding="utf-8")
            (out / "vfx_preview.json").write_text(json.dumps({"candidate": c.id}), encoding="utf-8")
            (out / "vfx.json").write_text(json.dumps({"candidate": c.id, "layers": []}), encoding="utf-8")
            (out / "export" / "demo.vfx.luau").write_text("return {}", encoding="utf-8")
            (out / "export" / "demo.keyframes.json").write_text(json.dumps({"markers": marks}), encoding="utf-8")
            studio = mock.Mock()
            studio.install_viewer.return_value = {}
            cfg = SimpleNamespace(studio={}, resolve=lambda k: Path(t) if k == "out_dir" else REPO_ROOT / "library")
            with mock.patch.object(steps, "make_studio", return_value=studio):
                steps.viewer(cfg, "demo", verbose=False)
            self.assertEqual(studio.build_keyframe_sequence.call_args.kwargs["markers"], marks)


if __name__ == "__main__":
    unittest.main()
