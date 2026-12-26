"""旧导出、模拟模式和播放证据分开报告。"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from animgen import auto, steps
from animgen.config import REPO_ROOT, load_config
from animgen.tools import delivery, evidence
from test_beats import make


class DeliveryTest(unittest.TestCase):
    def test_matrix_and_playtest(self):
        markers = [{"name": "hit", "frame": 6}]
        plan = {"markers": markers}
        rows = evidence.marker_sync(markers, [{"marker":"hit", "time":.2}], 30)
        sync = {"ice/Block": rows}
        report = {"elements": ["ice", "fire"], "bodies": ["Block"], "sync": sync, "sync_mode": "edit"}
        self.assertEqual(delivery.check_markers(report, plan), "edit_failed")
        sync["fire/Block"] = evidence.marker_sync(markers, [{"marker":"hit", "time":.24}], 30)
        self.assertEqual(delivery.check_markers(report, plan), "edit_failed")
        sync["fire/Block"] = rows
        self.assertEqual(delivery.check_markers(report, plan), "edit_passed")
        plan["procedural"] = [{"layer": "hand_reach"}]
        self.assertEqual(delivery.check_markers(report, plan), "playtest_missing")
        report["procedural"] = {"without": {"marker_sync": rows}, "with": {"marker_sync": []}}
        self.assertEqual(delivery.check_markers(report, plan), "playtest_failed")
        report["procedural"]["with"]["marker_sync"] = rows
        self.assertEqual(delivery.check_markers(report, plan), "edit_and_playtest_passed")
        report["procedural"] = {"cases": {}}  # 循环动作：playtest 只测走路脚滑
        self.assertEqual(delivery.check_markers(report, plan), "edit_passed")
        report["sync_mode"] = "fake"
        self.assertEqual(delivery.check_markers(report, plan), "unmeasured")

    def test_changed_files_and_fallback(self):
        cfg = load_config(REPO_ROOT / "config/animgen.fake.toml")
        with tempfile.TemporaryDirectory() as d, patch.object(steps, "contact_sheet", return_value=None):
            cfg.pipeline["out_dir"] = d
            out = Path(d)/"demo"
            (out/"candidates").mkdir(parents=True)
            cand = make(30)
            (out/"candidates"/f"{cand.id}.json").write_text(json.dumps(cand.to_dict()))
            (out/"preview.json").write_text('{"spec": {}}')
            (out/"auto.json").write_text(json.dumps(dict(clip="demo", state="done", selected=cand.id, fallback=True)))
            plan = {"candidate": cand.id, "markers": [{"name":"hit", "frame":6}], "effects": []}
            (out/"vfx.json").write_text(json.dumps(plan))

            def checks():
                return auto.status(cfg)[0]["checks"]

            self.assertEqual(checks()["files"], "unverified")
            steps.vfx(cfg, "demo", verbose=False)
            self.assertEqual(checks(), {"files":"current", "marker_check":"unmeasured", "fallback":True})
            (out/"vfx.json").write_text(json.dumps(dict(plan, markers=[])))
            self.assertEqual(checks()["files"], "stale")
            (out/"vfx.json").write_text(json.dumps(plan))
            (out/"export/demo.vfx.luau").write_text("return {}")
            self.assertEqual(checks()["files"], "stale")
            (out/"export/demo.keyframes.json").unlink()
            self.assertEqual(checks()["files"], "incomplete")
