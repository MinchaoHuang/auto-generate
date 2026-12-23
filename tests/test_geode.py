"""独立用实际圆心距离校验晶石台求解和导出。"""
import itertools
import json
import math
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import Mock, patch

from animgen import geode
from animgen.config import load_config
from animgen.tools.mcp_stdio import StudioMCPClient, MCPError
from scripts.check_geode_play import verify_round


def prop(n=12, r=.2, c=.45, h=.2):
    return {"element": "water", "core_radius": c,
            "orbit": {"count": n, "bound_radius": r, "stagger": h}}


class GeodeTest(unittest.TestCase):
    def test_grid(self):
        for h, expected in [(0, 37), (.2, 44)]:
            accepted = 0
            for n, r, c in itertools.product([6, 8, 10, 12, 16], [.12, .16, .2, .24], [.3, .45, .6]):
                # 最大可用半径下仍有任意一对相交，向内缩环不可能补救。
                outer = 1.02-r
                positions = [(outer*math.cos(j*math.tau/n), (j%2)*h, outer*math.sin(j*math.tau/n))
                             for j in range(n)]
                if outer-c-r < .04-1e-9 or any(math.dist(a,b) < 2*r+.04-1e-9
                                               for a,b in itertools.combinations(positions, 2)):
                    with self.assertRaisesRegex(ValueError, "空间差"):
                        geode.solve(prop(n, r, c, h))
                    continue
                centers = geode.solve(prop(n, r, c, h))["centers"]
                self.assertEqual(len(centers), n)
                for x, y, z in centers:
                    self.assertLessEqual(math.hypot(x,z)+r, 1.02+1e-9)
                    self.assertGreaterEqual(math.hypot(x,z)-r-c, .04-1e-9)
                for a, b in itertools.combinations(centers, 2):
                    self.assertGreaterEqual(math.dist(a,b)-2*r, .04-1e-9)
                accepted += 1
            self.assertEqual(accepted, expected)

    def test_strict_and_deterministic(self):
        for field, value in [("count", True), ("count", 7), ("stager", .1), ("bound_radius", -.2),
                             ("stagger", float("nan")), ("count", 0), ("stagger", float("inf"))]:
            spec = prop()
            spec["orbit"][field] = value
            with self.assertRaisesRegex(ValueError, "prop.orbit." + field):
                geode.solve(spec)
        for spec in [[], None, {}, dict(prop(), element="fake"), dict(prop(), extra=True)]:
            with self.assertRaises(ValueError):
                geode.solve(spec)
        self.assertEqual(geode.solve(prop())["centers"], geode.solve(dict(prop(), element="fire"))["centers"])
        with self.assertRaisesRegex(ValueError, "adjacent"):
            geode.solve(prop(h=0))

    def test_offline(self):
        cfg = load_config()
        with tempfile.TemporaryDirectory() as d, patch.object(geode, "_capture") as capture:
            cfg.pipeline["out_dir"] = d
            result = geode.export(cfg, geode.EXAMPLE)
            capture.assert_not_called()
            self.assertIsNone(result["studio"])
            out = Path(d)/"geode"
            self.assertEqual(result, json.loads((out/"report.json").read_text()))
            source = (out/"demo.server.luau").read_text()
            self.assertTrue(source.index("game.PlaceId == 0") < source.index("workspace:Raycast"))
            self.assertIn("demo:bind()", source)
            self.assertNotIn("require(", source)
            self.assertIn("ProximityPrompt", source)
            place = ET.parse(out/"GeodeLab.rbxlx")
            scripts = {node.find("string[@name='Name']").text: node.find("ProtectedString[@name='Source']").text
                       for node in place.findall(".//Properties") if node.find("ProtectedString") is not None}
            self.assertEqual(set(scripts), {"GeodeClient", "GeodeStage", "GeodeDemo"})
            self.assertEqual(source, scripts["GeodeDemo"])
            self.assertEqual(scripts["GeodeClient"], (out/"demo.client.luau").read_text())
            for script in scripts.values():
                self.assertIn("game.PlaceId == 0", script)
                self.assertNotIn("require(", script)
            self.assertEqual(result["playable"]["effects"], 4)
            self.assertEqual([m["frame"] for m in result["playable"]["markers"]], [22,45])
            left = geode.export(cfg, geode.EXAMPLE, hand="Left")
            self.assertEqual(left["layout"], result["layout"])
            self.assertEqual(left["playable"], result["playable"])
            self.assertIn('SetAttribute("Hand", "Left")', (out/"demo.server.luau").read_text())
            with self.assertRaises(ValueError):
                geode.export(cfg, geode.EXAMPLE, hand="wrong")

    def test_play_measurements(self):
        client = dict(Hand="Right", Run=1, Playing=False, Samples=12, MaxError=.01, Slip=.02,
                      MaxAngle=2, peak=.5)
        row = dict(Result="complete", enabled=True, autoRotate=True, busy=0, client=client, Run=1)
        markers = [dict(name="peak", frame=15)]
        self.assertEqual(verify_round(row, "Right", markers, 30)[0]["status"], "ok")
        for fault in [dict(Samples=0), dict(MaxError=.4), dict(peak=.8), dict(Hand="Left"), dict(Playing=True)]:
            with self.assertRaises(RuntimeError):
                verify_round(dict(row, client={**client, **fault}), "Right", markers, 30)

    def test_studio_home_and_ambiguity(self):
        client = StudioMCPClient.__new__(StudioMCPClient)
        studios = [{"id":"0", "mode":"Unavailable", "name":None}, {"id":"1","name":"sample","mode":"Edit"}]
        client.call_text = Mock(return_value=json.dumps({"studios":studios}))
        self.assertEqual(client._pick_studio(None, 0), "1")
        studios.append({"id":"2","name":"other","mode":"Edit"})
        client.call_text.return_value = json.dumps({"studios":studios})
        with self.assertRaises(MCPError):
            client._pick_studio(None, 0)
        self.assertEqual(client._pick_studio("other", 0), "2")
