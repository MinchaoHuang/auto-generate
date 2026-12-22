"""特效贴图：读描述、规格和元素表对得上、生成的 Luau 表、上传清单。"""

import json
import re
import tempfile
import unittest
from pathlib import Path

from animgen.config import REPO_ROOT, load_config
from animgen import textures as tx
from animgen.steps import ART_ROLES, validate_look

LIB = REPO_ROOT / "library"


class LookTest(unittest.TestCase):
    def look(self, t):
        return tx.read_look(t, LIB)

    def test_elements_and_colors(self):
        self.assertEqual(self.look("e2e_lightning_slash_v4 右手斜劈"), {"element": "lightning"})
        self.assertEqual(self.look("冰霜重锤砸地")["element"], "ice")
        purple = self.look("紫色闪电拳")
        self.assertEqual(purple["element"], "lightning")
        self.assertGreater(purple["colors"]["main"][2], 200)

    def test_motifs(self):
        self.assertEqual(self.look("樱花漫天的一剑"), {"art": {"ember": "petal"}})
        self.assertEqual(self.look("开出超稀有晶石"), {"art": {"ember": "shard"}})  # 晶石不是土元素
        self.assertEqual(self.look("脚下亮起法阵")["art"], {"ring": "rune"})

    def test_no_false_hits(self):
        for t in ("水平横扫一脚，很有风格", "windup then punch", "start walking", "向玩家鞠躬", "a rockstar pose", "明白了，点点头"):
            self.assertEqual(self.look(t), {}, t)


class LibraryTest(unittest.TestCase):
    def test_elements_use_real_textures(self):
        specs = tx.load_specs(LIB)
        src = (LIB / "vfx_templates" / "Elements.luau").read_text(encoding="utf-8")
        blocks = re.findall(r"art = \{([^}]*)\}", src)
        self.assertEqual(len(blocks), 7)
        for b in blocks:
            for role, name in re.findall(r'(\w+) = "(\w+)"', b):
                self.assertIn(role, ART_ROLES)
                self.assertIn(name, specs)
                self.assertEqual(specs[name]["kind"] == "trail", role in ("trail", "core"), name)

    def test_drawn_and_clean(self):
        stats = json.loads((LIB / "vfx_textures" / "stats.json").read_text(encoding="utf-8"))
        for n in tx.load_specs(LIB):
            self.assertTrue((LIB / "vfx_textures" / f"{n}.png").exists(), n)
            self.assertEqual(stats[n]["problems"], [], n)

    def test_module_is_current(self):
        stats = json.loads((LIB / "vfx_textures" / "stats.json").read_text(encoding="utf-8"))
        want = tx.textures_module(tx.load_specs(LIB), stats, tx.load_registry(LIB))
        self.assertEqual((LIB / "vfx_templates" / "FxTextures.luau").read_text(encoding="utf-8"), want)

    def test_module_ids(self):
        m = tx.textures_module({"a": {"kind": "burst", "grid": 4}, "b": {"kind": "trail"}}, {"a": {"scale": 1.2}},
                               {"textures": {"a": {"asset_id": 12}}})
        self.assertIn("rbxassetid://12", m)
        self.assertIn('id = ""', m)

    def test_upload_needs_confirm(self):
        res = tx.upload(load_config(REPO_ROOT / "config" / "animgen.fake.toml") if (REPO_ROOT / "config" / "animgen.fake.toml").exists() else load_config())
        self.assertTrue(res["dry_run"])

    def test_pending_follows_hash(self):
        with tempfile.TemporaryDirectory() as t:
            lib = Path(t)
            (lib / "vfx_textures").mkdir()
            (lib / "published").mkdir()
            (lib / "vfx_textures" / "textures.json").write_text('{"textures": {"a": {"kind": "burst", "use": "flash"}}}')
            p = lib / "vfx_textures" / "a.png"
            p.write_bytes(b"1")
            self.assertEqual(tx.pending(lib), ["a"])
            (lib / tx.REGISTRY).write_text(json.dumps({"textures": {"a": {"asset_id": 1, "hash": tx.file_hash(p)}}}))
            self.assertEqual(tx.pending(lib), [])
            p.write_bytes(b"2")
            self.assertEqual(tx.pending(lib), ["a"])

    def test_validate_look(self):
        ok = {"look": {"element": "fire", "art": {"ember": "petal"}, "colors": {"main": [1, 2, 3]}}, "effects": []}
        self.assertEqual(validate_look(ok), [])
        bad = {"look": {"art": {"trail": "petal", "nose": "petal"}, "colors": {"main": [1, 2]}},
               "effects": [{"template": "particle_burst", "params": {"art": {"flash": "nope"}}}]}
        self.assertEqual(len(validate_look(bad)), 4)


if __name__ == "__main__":
    unittest.main()
