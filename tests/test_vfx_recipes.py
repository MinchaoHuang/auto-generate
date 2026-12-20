"""特效配方展开：占位挂点、强度相乘、参数覆盖、跳过、错开，以及仓库里的配方都引用了存在的模板。"""

import json
import unittest

from animgen.config import REPO_ROOT
from animgen.vfx_recipes import expand, list_recipes

RECIPES = REPO_ROOT / "library" / "vfx_recipes"
TEMPLATES = {p.stem for p in (REPO_ROOT / "library" / "vfx_templates").glob("*.luau") if p.stem[:1].islower()}


class RecipeTest(unittest.TestCase):
    def test_library_recipes_use_real_templates(self):
        recipes = list_recipes(RECIPES)
        self.assertGreaterEqual(len(recipes), 5)
        for name, r in recipes.items():
            self.assertTrue(r.get("beat"), name)
            for e in r["effects"]:
                self.assertIn(e["template"], TEMPLATES, f"{name}: {e['template']}")

    def test_expand(self):
        plan = {"markers": [{"name": "peak", "frame": 21}],
                "effects": [{"marker": "peak", "recipe": "peak", "attach": "$hands", "intensity": 2,
                             "params": {"light_rig": {"brightness": 3}}, "skip": ["camera_impulse"], "delay": 0.1},
                            {"marker": "peak", "template": "glow", "attach": "Head"}]}
        out, errs = expand(plan, RECIPES)
        self.assertEqual(errs, [])
        effs = out["effects"]
        bursts = [e for e in effs if e["template"] == "particle_burst"]
        self.assertEqual(sorted(e["attach"] for e in bursts), ["LeftHand", "RightHand"])
        self.assertFalse(any(e["template"] == "camera_impulse" for e in effs))
        light = next(e for e in effs if e["template"] == "light_rig")
        self.assertEqual(light["params"]["brightness"], 3)
        self.assertEqual(light["params"]["intensity"], 2)
        self.assertTrue(all(e.get("delay") == 0.1 for e in effs if e.get("recipe")))
        self.assertEqual(effs[-1], {"marker": "peak", "template": "glow", "attach": "Head"})
        json.dumps(out)

    def test_unknown_recipe(self):
        _, errs = expand({"effects": [{"marker": "a", "recipe": "nope"}]}, RECIPES)
        self.assertEqual(len(errs), 1)


if __name__ == "__main__":
    unittest.main()
