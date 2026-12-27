"""证据采样与回调的回归。"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from animgen import steps
from animgen.config import REPO_ROOT, load_config
from animgen.tools import evidence as E
from animgen.tools.studio import MCPStudio
from scripts.check_frontier import attribution
from test_beats import make, punch, jump_root, raise_arms


class EvidenceTest(unittest.TestCase):
    def test_uniform_and_short(self):
        self.assertEqual(E.uniform(60, 6), [0, 12, 24, 35, 47, 59])
        self.assertEqual(E.sample(2, 6, []), [0, 1])
        self.assertEqual(E.sample(1, 1, []), [0])
        with self.assertRaises(ValueError):
            E.plan(make(5), 3, "unknown")

    def test_event_budget_and_no_hint_leak(self):
        c = make(90, punch)
        a = E.plan(c, 6, "events")
        self.assertIn(54, a["frames"])
        c.meta = {"kimodo_constraints": ["fullbody:custom@14+yaw"]}
        b = E.plan(c, 6, "events")
        self.assertEqual(a["frames"], b["frames"])
        c.meta["strike_at"] = 15  # 作者写的命中帧例外：一定拍到，张数不变
        self.assertIn(15, E.plan(c, 6, "events")["frames"])
        self.assertEqual(len(E.plan(c, 6, "events")["frames"]), 6)
        self.assertEqual(b["planned"][0]["frame"], 14)
        for n in range(1, 20):
            for k in range(1, 12):
                g = E.sample(n, k, [{"frame": i} for i in range(n)]*2)
                self.assertEqual(len(g), min(k, n))
                self.assertEqual(g, sorted(set(g)))
                if len(g) > 1:
                    self.assertEqual((g[0], g[-1]), (0, n-1))

    def test_retime_and_crop(self):
        c = make(11, meta={"src_window": [10, 30], "kimodo_constraints":
                          ["fullbody:idle@0", "hands:custom@20+yaw", "fullbody:idle@30", "other"]})
        self.assertEqual([x["frame"] for x in E.planned(c)], [None, 5, 10])

    def test_other_motion_types(self):
        self.assertIn(35, E.plan(make(75, root=jump_root), 6, "events")["frames"])
        self.assertIn(20, E.plan(make(85, raise_arms), 6, "events")["frames"])
        self.assertEqual(E.plan(make(60), 6, "events")["frames"], E.uniform(60, 6))

    def test_marker_clock(self):
        markers = [{"name": name, "frame": 10} for name in ("on", "missing", "twice", "early", "late")]
        hits = [{"marker": n, "time": t / 30} for n,t in
                (("on",11), ("twice",10), ("twice",11), ("early",7), ("late",13))]
        rows = E.marker_sync(markers, hits, 30)
        self.assertEqual([r["status"] for r in rows], ["ok", "missing", "duplicate", "early", "late"])
        self.assertIsNone(rows[1]["delta_ms"])
        # Studio 的时间是单精度，正好晚 1 帧时读出来是 1.000002 帧
        one = E.marker_sync(markers[:1], [{"marker": "on", "time": 11.000002 / 30}], 30)
        self.assertEqual((one[0]["status"], one[0]["error_frames"]), ("ok", 1.0))
        self.assertEqual(rows[-2]["delta_ms"], -100)
        self.assertTrue(steps.validate_vfx_plan({"markers": markers*2}, 60, []))

    def test_stop_stale_capture(self):
        studio = MCPStudio()
        studio._mcp = Mock()
        studio._session = "session123"
        studio._scope = "local _G = _G.AnimgenPreview "
        studio._mcp.luau.side_effect = ["0.8","nan","1.00001"]
        for _ in range(2):
            with self.assertRaises(RuntimeError):
                studio._seek(1.0)
        self.assertAlmostEqual(studio._seek(1.0), 1.00001)
        self.assertIn("session123", studio._mcp.luau.call_args.args[0])

    def test_fake_preview(self):
        cfg = load_config(REPO_ROOT / "config/animgen.fake.toml")
        with tempfile.TemporaryDirectory() as d, patch.object(steps, "contact_sheet", return_value=None):
            cfg.pipeline.update(out_dir=d, sampling="events", side=True)
            spec = Path(d)/"spec.json"
            spec.write_text(json.dumps(dict(clip="test", category="combat", text="punch", router_hint="fake",
                                            n_candidates=1, start_pose=None, end_pose=None)))
            res = steps.preview(cfg, spec, verbose=False)
            state = json.loads((Path(d)/"test/preview.json").read_text())
            self.assertIn("间距不等", Path(res["critic_task"]).read_text())
            ev = next(iter(state["candidates"].values()))["evidence"]
            self.assertEqual(ev["policy"], "events")
            self.assertIsNone(ev["captured"]["Masculine"]["track_s"])
            side = ev["side"]
            self.assertIn(side["peak"]["frame"], side["frames"])
            self.assertEqual(len(side["images"]["Masculine"]), len(side["frames"]))
            self.assertIn("侧视补拍", Path(res["critic_task"]).read_text())

    def test_combined_changes_are_not_single_evidence(self):
        rows = [dict(clip="a", tag="weak", op="drive", delta=.2, **{"with":["lift"]}),
                dict(clip="b", tag="weak", op="snap", delta=.1, **{"with":[]})]
        result = attribution(rows, {"weak":{"fixes":["drive","snap"]}})
        self.assertEqual(result["combined_rows"], 1)
        self.assertTrue(result["tags"]["weak"]["changed"])
        self.assertEqual(result["tags"]["weak"]["single_only"][0]["op"], "snap")
