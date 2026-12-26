"""验证动态回放的场景保护、配对和离线命令。不接触实际 Studio。"""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

from animgen import cli
from animgen.config import REPO_ROOT
from animgen.body_review import BODIES, _guard, capture_window
from animgen.datatypes import Candidate
from scripts.blind_body_pair import paired
from scripts.check_wrist_pairs import score, summarize


class RoundTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.c = Candidate("trial", "test", "R15", 30, 30,
                           {hand: [[0, 0, 0] for _ in range(30)] for hand in ("LeftHand","RightHand")}, [])

    def test_guard(self):
        m = Mock(studio_id="abc")
        row = dict(id="abc", mode="Edit", file="test.rbxl", persistedToCloud=False)
        for updates in (dict(mode="Play"), dict(file="test2.rbxl"),dict(id="other"),dict(persistedToCloud=True)):
            m.call_text.return_value = json.dumps({"studios":[{**row, **updates}]})
            with self.assertRaises(ValueError):
                _guard(m, "test")
        m.luau.assert_not_called()
        m.call_text.return_value = json.dumps({"studios":[row]})
        m.luau.return_value = "missing Block"
        with self.assertRaises(ValueError):
            _guard(m, "test")
        m.luau.return_value = "ok"
        _guard(m, "test")
        with self.assertRaises(ValueError):
            capture_window({"client":"mcp"}, None, None, None, 2, 2)

    def test_benchmark_negative_control(self):
        items = [score(self.c, 1, slot) for slot in range(6)]
        result = summarize(items)
        self.assertEqual(result["localized"], {"old":6,"new":6})
        self.assertEqual(result["correct"], result["proposed"])
        self.assertEqual(result["baseline_alerts"]["new"], 0)
        self.assertEqual(self.c.rotations["LeftHand"][0], [0,0,0])

    def test_offline_cli(self):
        source = self.folder/"sample.json"
        source.write_text(json.dumps(self.c.to_dict()))
        args = ["--config",str(REPO_ROOT/"config/animgen.fake.toml"),"dynamic"]
        with redirect_stdout(io.StringIO()) as buf:
            self.assertEqual(cli.main([*args, "bodies",str(source),"--frame","5","--out",str(self.folder/"body")]), 0)
        self.assertFalse(json.loads(buf.getvalue())["clock_verified"])
        with redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main([*args, "fix",str(source),"--out",str(self.folder/"skip")]), 1)
        self.assertFalse((self.folder/"skip/candidate.json").exists())

    def test_blind_camera_and_order(self):
        def fixture(name):
            folder = self.folder/name
            (folder/"frames").mkdir(parents=True)
            files, traces = {}, {}
            for body in BODIES:
                files[body] = [f"frames/{body}-{i}.jpg" for i in (0,1)]
                for file in files[body]:
                    (folder/file).write_text(name+file)
                traces[body] = dict(mode="edit", length_s=.1, requested_s=[0,.1], track_s=[0,.1],
                                    camera=[3,4,5], look_at=[0,0,0])
            report = dict(id=name, source_sha256=name, mode="edit", clock_verified=True, frames=[0,1],
                          fps=10, images=files, traces=traces)
            (folder/"report.json").write_text(json.dumps(report))
            return folder

        def sheet(rows, path, **kwargs):
            path.write_text(Path(rows[0][0]).read_text())
            return path
        a,b,target = fixture("first"),fixture("second"),self.folder/"bundle"
        with patch("scripts.blind_body_pair.contact_sheet", side_effect=sheet):
            paired(a,b,target)
        self.assertEqual((target/"seat1/A.png").read_bytes(), (target/"seat2/B.png").read_bytes())
        for seat in ("seat1","seat2"):
            page = (target/seat/"index.html").read_text()
            self.assertIn('"frames": [0, 1]', page)
            self.assertNotIn("key.json", page)
            self.assertNotIn(str(a), page)
        r = json.loads((b/"report.json").read_text())
        r["traces"]["Block"]["camera"][1] = 5
        (b/"report.json").write_text(json.dumps(r))
        with self.assertRaisesRegex(ValueError,"机位"):
            paired(a,b,self.folder/"other")
