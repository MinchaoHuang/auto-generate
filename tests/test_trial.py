"""可复现的本地构建、试玩范围与实际判定路径。"""
import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import MagicMock, patch

from animgen.playtest import guard, session, validate_build
from animgen.trial import build, PLACE
from scripts.check_trial_play import verify


class TestTrial(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.temp.name)
        cls.info = build(cls.out)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_offline_rebuild(self):
        self.assertEqual(self.info, build(self.out / "again"))
        self.assertEqual(validate_build(self.out, PLACE), self.info)
        doc = ET.parse(self.out/PLACE)
        names = {el.findtext("Properties/string"): el for el in doc.iter("Item")}
        self.assertEqual(len(names), len(list(doc.iter("Item"))))
        self.assertIn("Build_"+self.info["build"], names)
        for obj in names.values():
            if obj.get("class") in ("Script", "LocalScript"):
                self.assertIn("game.PlaceId == 0", obj.findtext("Properties/ProtectedString"))
        for key in "QFX":
            clip = self.info["clips"][key]
            data = names["Motion"+key].findtext("Properties/ProtectedString")
            motion = json.loads(data.split("[==[")[1].split("]==]")[0])
            self.assertEqual(motion["id"], clip["candidate"])
            self.assertEqual(len(motion["root"]), motion["frames"])
            self.assertEqual(motion["markers"], [{"name": "impact", "frame": clip["frame"]-clip["start"]}])
            self.assertTrue(all(len(t) == motion["frames"] for t in motion["rotations"].values()))

    def test_changed_place_blocked(self):
        target = self.out / "changed"
        target.mkdir()
        (target/"build.json").write_text(json.dumps(self.info))
        (target/PLACE).write_text("changed")
        with self.assertRaisesRegex(RuntimeError, "变化"):
            validate_build(target, PLACE)

    def studio(self, **changes):
        m = MagicMock(studio_id="ours")
        studio = dict(mode="Edit", file=PLACE, persistedToCloud=False, id="ours")
        m.call_text.return_value = json.dumps({"studios": [{**studio, **changes}]})
        m.luau.return_value = "true"
        return m

    def test_invalid_instance_not_touched(self):
        for changes in ({"mode": "Play"}, {"persistedToCloud": True}, {"file": "other.rbxlx"}):
            m = self.studio(**changes)
            with self.assertRaises(RuntimeError):
                guard(m, self.info)
            m.luau.assert_not_called()
        m = self.studio()
        m.luau.return_value = "false"
        with self.assertRaises(RuntimeError):
            guard(m, self.info)

    @patch("animgen.playtest.MCPStudio")
    def test_failure_saved_and_only_own_play_stopped(self, studio):
        m = studio.return_value.mcp = self.studio()
        m.luau.side_effect = ["true", '{"Phase":"Battle"}']
        with self.assertRaisesRegex(RuntimeError, "lost"):
            with session(self.out, PLACE, "read") as player:
                raise RuntimeError("lost")
        self.assertEqual([c.args[1]["is_start"] for c in m.call.call_args_list], [True, False])
        log = json.loads((player.folder/"play.json").read_text())
        self.assertFalse(log["pass"])
        self.assertEqual(log["steps"][0]["state"]["Phase"], "Battle")
        self.assertEqual(log["error"], "lost")
        report = (player.folder/"index.html").read_text()
        self.assertIn('src="failure.png"', report)
        self.assertIn("检查失败", report)
        self.assertNotIn("<video", report)
        m.close.assert_called_once()

    def test_impact_sync_and_hud(self):
        row = {"EnemyHP": 0, "Reward": 0, "PlayerHP": 70, "vitals": "70 / 100", "boss": "0 / 100",
               "client": {"FxCast": 3, "FxHit": 3}}
        for key, seconds in zip("QFX", (.42, .45, .65)):
            row["Cast"+key] = row["Hit"+key] = 1
            row["client"]["Marker"+key] = seconds
            row["client"]["MarkerAt"+key] = row["client"]["HitAt"+key] = 1
        verify(row)
        for values in ({"boss": "44 / 100"}, {"HitF": 2}, {"Reward": 1},
                       {"client": {**row["client"], "MarkerAtX": .6}}):
            with self.assertRaises(RuntimeError):
                verify({**row, **values})
