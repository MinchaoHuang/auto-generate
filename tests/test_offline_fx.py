"""离线特效预览：真的特效模板在 luau 命令行里跑，画出来的东西在该在的位置。没装 luau 的机器跳过要运行的部分。"""

import importlib.util
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

from animgen import auto, fx_program, r15, steps
from animgen.config import REPO_ROOT, load_config
from animgen.datatypes import Candidate
from animgen.tools import offline_fx
from animgen.tools.offline_studio import OfflineStudio
from animgen.tools.studio import vfx_view
from animgen.vfx_recipes import expand

LIB = REPO_ROOT / "library"
# Studio 里 Random.new(种子) 的真实输出（2026-12-27）：NextNumber ×4、NextNumber(-0.5, 0.5)、NextUnitVector ×3、NextNumber
RANDOM = {1: "0.948434420619 0.061285879734 0.877015954806 0.698493278605 -0.134617153 0.5320317 -0.1018714 -0.8405739 -0.2351143 0.8743027 -0.4246363 0.6759436 -0.0005649 0.7369531 0.667764555825",
          5: "0.834072405847 0.167259996528 0.822923465915 0.222733201161 -0.015424596 -0.6152986 0.1639090 0.7710651 0.3692220 -0.2523659 0.8944197 0.2171362 0.9752924 -0.0406992 0.459378066322",
          24: "0.285677644963 0.029489792421 0.660603592913 0.518905211156 -0.317821512 -0.4328202 -0.3253179 -0.8407348 0.4295975 -0.8514581 -0.3007738 -0.3247827 -0.9451770 -0.0340099 0.610636478553"}


def fx_render():
    spec = importlib.util.spec_from_file_location("fx_render", REPO_ROOT / "scripts" / "fx_render.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def works(fn, *a):
    try:
        fn(*a)
        return True
    except RuntimeError:
        return False


LUAU = works(offline_fx.find_luau)


def cand(n=31):
    return Candidate("c0", "program", "R15", 30, n, {j: [[0, 0, 0]] * n for j in r15.JOINTS}, [[0, 0, 0]] * n)


def run(plan, shots, element="fire", frames=31, views=("front",)):
    """跑一遍特效，返回 {帧: 快照} 和触发、提示信息。"""
    from animgen.tools import motion_ops as mo

    c = cand(frames)
    with tempfile.TemporaryDirectory() as t:
        scene, info = offline_fx.simulate(plan, {
            "fps": 30, "frames": frames, "ground": mo.ground_y(), "element": element, "sizes": {k: list(v) for k, v in r15.PART_SIZES.items()},
            "poses": [{n: offline_fx._flat(cf) for n, cf in mo.fk_frame(c, f).items()} for f in range(frames)], "markers": plan["markers"], "shots": shots,
            "views": [{"name": v, "eye": list(vfx_view(plan, 5, v)[0]), "look": list(vfx_view(plan, 5, v)[1])} for v in views]},
            offline_fx.find_luau(), Path(t))
        rows = [json.loads(x) for x in scene.read_text(encoding="utf-8").splitlines()]
    return {r["frame"]: r for r in rows}, info


def compiled(*layers, **kw):
    plan, errs = fx_program.compile_layers({"layers": list(layers), **kw})
    assert not errs, errs
    return plan


@unittest.skipUnless(LUAU, "没有 luau 命令行：bash scripts/setup_offline.sh")
class SimulateTest(unittest.TestCase):
    def test_random_is_the_same_as_in_studio(self):
        """冰刺、碎块的位置都从 Random 来，差一位就对不上。"""
        shim = (REPO_ROOT / "studio/offline/RobloxShim.luau").read_text(encoding="utf-8")
        code = f"local Shim = (function()\n{shim}\nend)()\n" + """for _, s in {1, 5, 24} do local r, o = Random.new(s), {}
            local function put(x) table.insert(o, string.format('%.12f', x)) end
            for i = 1, 4 do put(r:NextNumber()) end put(r:NextNumber(-0.5, 0.5))
            for i = 1, 3 do local v = r:NextUnitVector() put(v.X) put(v.Y) put(v.Z) end
            put(r:NextNumber()) print(s, table.concat(o, ' ')) end"""
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / "r.luau"
            f.write_text(code, encoding="utf-8")
            p = subprocess.run([offline_fx.find_luau(), str(f)], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        for line in p.stdout.splitlines():
            seed, *got = line.split()
            for a, b in zip(got, RANDOM[int(seed)].split(), strict=True):
                self.assertAlmostEqual(float(a), float(b), delta=5e-7)

    def test_every_template_and_recipe_runs(self):
        for f in sorted((LIB / "vfx_recipes").glob("*.json")):
            plan, errs = expand({"markers": [{"name": "m", "frame": 3}], "effects": [{"marker": "m", "recipe": f.stem, "attach": "RightHand"}]}, LIB / "vfx_recipes")
            self.assertEqual(errs, [])
            with self.subTest(recipe=f.stem):
                run(plan, [3, 10, 30])
        for f in sorted((LIB / "vfx_templates").glob("[a-z]*.luau")):
            if f.stem not in ("fx_layers", "sound"):  # sound 要音频资产 id
                with self.subTest(template=f.stem):
                    run({"markers": [{"name": "m", "frame": 3}], "effects": [{"marker": "m", "template": f.stem, "params": {}}]}, [3, 10, 30], "ice")

    def test_every_finished_program_runs(self):
        n = 0
        for f in sorted((LIB / "vfx_plans").glob("*.json")):
            raw = json.loads(f.read_text(encoding="utf-8"))
            if raw.get("layers"):
                n += 1
                plan = fx_program.compile_layers(raw)[0]
                with self.subTest(plan=f.stem):
                    got, _ = run(plan, fx_program.shot_frames(raw, 31), raw.get("element") or "fire")
                    self.assertTrue(any(s["beams"] or s["parts"] or s["particles"] for s in got.values()))
        self.assertGreater(n, 5)

    def test_layers_live_in_their_own_frames_and_place(self):
        # 坐标 [左, 上, 前]：左 = -x，前 = -z，原点在脚下
        got, info = run(compiled({"kind": "light", "frames": [10, 20], "pos": [1, 2, 3], "range": 8, "power": 2}), [9, 14, 25])
        self.assertEqual([len(got[f]["lights"]) for f in (9, 14, 25)], [0, 1, 0])
        from animgen.tools import motion_ops as mo
        x, y, z = got[14]["lights"][0][:3]
        k = -x  # 尺寸按 5 stud 高的人写，随体型放大
        self.assertAlmostEqual(k, 1.06, delta=0.03)
        self.assertAlmostEqual(z, -3 * k, delta=0.01)
        self.assertAlmostEqual(y, mo.ground_y() + 2 * k, delta=0.1)
        self.assertAlmostEqual(info["fired"][0]["time"], 10 / 30, places=5)

    def test_same_plan_gives_the_same_picture(self):
        plan = compiled({"kind": "particles", "frames": [2, 8], "texture": "smoke", "burst": 10, "size": [0.5, 1], "life": [0.3, 0.6], "speed": [2, 4]})
        a, b = run(plan, [6])[0], run(plan, [6])[0]
        self.assertTrue(a[6]["particles"])
        self.assertEqual(a, b)

    def test_what_is_not_drawn_is_said(self):
        _, info = run({"markers": [{"name": "m", "frame": 1}], "effects": [{"marker": "m", "template": "highlight", "params": {}}]}, [5])
        self.assertTrue(info["not_drawn"])

    def test_broken_effect_is_reported(self):
        """运行时用 pcall 包着模板，出错不会停，只能从 warnings 看出来。"""
        _, info = run({"markers": [{"name": "m", "frame": 1}], "effects": [{"marker": "m", "template": "fx_layers", "params": {"layers": [{"kind": "light"}]}}]}, [3])
        self.assertRegex(info["warnings"][0], "fx_layers 出错")


class ViewTest(unittest.TestCase):
    def test_zoom_and_shift(self):
        self.assertEqual([[round(x, 6) for x in p] for p in vfx_view({}, 5, "front")], [[3.825, 1.36, -7.225], [0, 0.255, -0.68]])
        eye, look = vfx_view({"view": {"zoom": 2, "shift": [1, 0.5, 3]}}, 5, "front")
        self.assertEqual([round(x, 6) for x in eye], [6.65, 3.22, -17.45])
        self.assertEqual([round(x, 6) for x in look], [-1, 1.01, -4.36])
        self.assertTrue(fx_program.compile_layers({"layers": [], "view": {"shift": 3}})[1])

    def test_missing_luau_says_how_to_install(self):
        with mock.patch("animgen.tools.offline_fx.shutil.which", return_value=None), mock.patch("animgen.tools.offline_fx.REPO_ROOT", Path("/nonexistent")):
            with self.assertRaisesRegex(RuntimeError, "setup_offline.sh"):
                offline_fx.find_luau()


@unittest.skipUnless(LUAU, "没有 luau 命令行：bash scripts/setup_offline.sh")
class DrawTest(unittest.TestCase):
    def test_colour_shows_up_where_the_layer_is(self):
        s = OfflineStudio()
        plan = compiled({"kind": "solid", "shape": "ball", "frames": [5, 20], "pos": [-3, 3, 0], "size": [1.5, 1.5, 1.5], "color": [255, 0, 0], "alpha": 1}, element="fire")
        with tempfile.TemporaryDirectory() as t:
            res = s.preview_vfx(s.build_keyframe_sequence(cand()), plan, ["Block"], ["fire"], Path(t), [2, 12], 30, ("front", "game"))
            self.assertEqual(sorted(res["shots"]), ["fire/Block", "fire/Block/game"])
            self.assertEqual(res["mode"], "offline")
            red = []
            for p in res["shots"]["fire/Block"]:
                im = np.asarray(Image.open(p).convert("RGB")).astype(int)
                self.assertEqual(im.shape, (800, 1200, 3))
                red.append(np.argwhere((im[..., 0] > 180) & (im[..., 1] < 90) & (im[..., 2] < 90)))
        self.assertEqual(len(red[0]), 0)
        self.assertGreater(len(red[1]), 500)
        self.assertLess(red[1][:, 1].mean(), 600)  # 角色右边 = 右前方机位看过去的画面左边


class TextureTest(unittest.TestCase):
    """带贴图的光带、拖尾：以前贴图被忽略，软烟画成实心方块。"""

    def draw(self, **more):
        fx = fx_render()
        scene = {"frame": 0, "view": "v", "parts": [], "beams": [], "strips": [], "lights": [], "particles": [], **more}
        job = {"views": {"v": {"eye": [0, 3, -10], "look": [0, 3, 0]}}, "fov_deg": 40, "size": [150, 100], "ground": 0, "body": {"sizes": {}, "shapes": {}}, "poses": {"0": {}}}
        empty = {**scene, "beams": [], "strips": []}
        a, b = (fx.render(job, s, fx.textures()).astype(int) for s in (scene, empty))
        return abs(a - b).max(-1)

    # 一张 4×4 的方片，正对镜头，画面里约占 55×55 像素
    BEAM = [-2, 3, 0, -2, 3, 0, 2, 3, 0, 2, 3, 0, 0, 1, 0, 0, 1, 0, 4, 4, 1, 0, 0, 1, 0, 0, 1, 1, 0, 1, 0, 1]
    SMOKE = {"name": "smoke_main", "rep": 1, "shift": 0}

    def test_smoke_beam_is_round_not_square(self):
        for name, got, solid in (
                ("beam", {"beams": [self.BEAM], "beam_tex": {"0": self.SMOKE}}, {"beams": [self.BEAM]}),
                ("trail", *({"strips": [{"points": [[x, 5, 0, x, 1, 0, 1, 0, 0, 1] for x in (-2, 0, 2)], "emission": 0, "bright": 1, **t}]} for t in ({"tex": self.SMOKE}, {})))):
            with self.subTest(name):
                smoke, square = self.draw(**got), self.draw(**solid)
                self.assertGreater(square[27, 52], 40)  # 没贴图的带子还是实心的，角上也有颜色
                self.assertLess(smoke[27, 52], 6)
                self.assertGreater(smoke[50, 75], 30)

    def test_colours_between_the_ends_are_drawn(self):
        b = [*self.BEAM[:26], 0, 0, *self.BEAM[28:31], 2]  # 两头全透明，中间不透明
        self.assertEqual(self.draw(beams=[b]).max(), 0)
        self.assertGreater(self.draw(beams=[b], beam_ramp={"0": [[1, 0, 0, 0], [1, 0, 0, 1], [1, 0, 0, 0]]})[50, 75], 40)

    @unittest.skipUnless(LUAU, "没有 luau 命令行：bash scripts/setup_offline.sh")
    def test_snapshot_carries_texture_and_ramp(self):
        shim = (REPO_ROOT / "studio/offline/RobloxShim.luau").read_text(encoding="utf-8")
        code = f"local Shim = (function()\n{shim}\nend)()\n" + """Shim.now = 0.25
            local p = Instance.new("Part") p.Parent = workspace
            local function at(x) local a = Instance.new("Attachment") a.Position = Vector3.new(x, 0, 0) a.Parent = p return a end
            local function beam(props) local b = Instance.new("Beam") b.Attachment0, b.Attachment1 = at(0), at(6) for k, v in props do b[k] = v end b.Parent = p end
            local smoke = "rbxasset://textures/particles/smoke_main.dds"
            beam({})
            beam({ Texture = smoke, TextureLength = 2 })
            beam({ Texture = smoke, TextureLength = 2, TextureMode = Enum.TextureMode.Wrap, TextureSpeed = 0, Segments = 2,
                Transparency = NumberSequence.new({ NumberSequenceKeypoint.new(0, 1), NumberSequenceKeypoint.new(0.5, 0), NumberSequenceKeypoint.new(1, 1) }) })
            print(Shim.json(Shim.snapshot(nil)))"""
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / "b.luau"
            f.write_text(code, encoding="utf-8")
            p = subprocess.run([offline_fx.find_luau(), str(f)], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(p.returncode, 0, p.stderr)
        s = json.loads(p.stdout)
        self.assertEqual(s["beam_tex"], {"1": {"name": "smoke_main", "rep": 2, "shift": 0.75}, "2": {"name": "smoke_main", "rep": 3, "shift": 0}})
        self.assertEqual([x[3] for x in s["beam_ramp"]["2"]], [0, 1, 0])


@unittest.skipUnless(LUAU, "没有 luau 命令行：bash scripts/setup_offline.sh")
class FlowTest(unittest.TestCase):
    def test_offline_effect_is_kept_but_never_passes_the_gate(self):
        with tempfile.TemporaryDirectory() as t:
            cfg = load_config(REPO_ROOT / "config/animgen.fake.toml")
            lib = Path(t) / "library"
            lib.mkdir()
            for d in ("vfx_templates", "vfx_recipes"):
                (lib / d).symlink_to(LIB / d)
            cfg.pipeline.update(out_dir=f"{t}/out", library_dir=str(lib), vfx_review=True)
            cfg.studio["client"] = "offline"
            out = Path(t) / "out" / "t_fx"
            steps._dump(out / "candidates" / "c0.json", cand().to_dict())
            steps._dump(out / "preview.json", {"spec": {"clip": "t_fx", "category": "combat", "text": "x", "frames": 31, "fps": 30, "loop": False}, "candidates": {"c0": {}}})
            st = {"clip": "t_fx", "state": "needs_review", "history": [], "attempt": 0}
            auto._handoff(cfg, st, "c0", {"score": 0.8, "tags": []})
            auto._save_auto(cfg, st)
            self.assertIn("--draft", auto.advance(cfg, ["t_fx"])[0]["next_action"])
            steps._dump(out / "vfx.json", {"candidate": "c0", "element": "fire", "layers": [{"kind": "light", "frames": [5, 12], "pos": [0, 2, 2]}]})

            draft = steps.vfx(cfg, "t_fx", draft=True, shots=[6], verbose=False)
            self.assertEqual((draft["mode"], draft["sheet_frames"]), ("offline", [6]))
            self.assertFalse((lib / "vfx_plans").exists())

            full = steps.vfx(cfg, "t_fx", bodies=["Block"], shots=[6], verbose=False)
            self.assertEqual((full["marker_check"], full["max_sync_error_frames"]), ("unmeasured", None))
            self.assertTrue((lib / "vfx_plans" / "t_fx.json").exists())
            rep = auto.advance(cfg, ["t_fx"])[0]
            self.assertEqual(rep["state"], "needs_vfx")  # 不评审、不算完成
            self.assertIn("特效已离线写好", rep["next_action"])
            with self.assertRaisesRegex(SystemExit, "Studio"):
                steps.vfx(cfg, "t_fx", playtest=True, verbose=False)


if __name__ == "__main__":
    unittest.main()
