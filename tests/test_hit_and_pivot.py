"""出手部位（hit_part）、截图拍到命中帧、以前脚掌为轴转身（pivot）。"""
import copy
import json
import math
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from animgen import rework, steps
from animgen.config import REPO_ROOT, load_config
from animgen.datatypes import Candidate, MotionSpec
from animgen.tools import bodies, evidence, fixes, force_card, motion_ops as mo, program, strike_sheet as ss
from animgen.tools.hard_check import hard_check
from animgen.tools.offline_fx import find_luau

try:
    LUAU = find_luau(os.environ.get("LUAU"))
except RuntimeError:
    LUAU = None


def spec_prog(name, i, **extra):
    return {**copy.deepcopy(json.loads((REPO_ROOT / f"library/specs/{name}.json").read_text(encoding="utf-8"))["program"]["variants"][i]), **extra}


# 左脚原地拧半圈，之后迈回站姿
TURN = {"frames": 50, "life": 0, "tracks": {
    "pelvis": [[0, [0, -0.3, 0]]], "hips": [[0, [0, 0, 0]], [10, [0, 0, 0]], [25, [120, 0, 0]], [49, [120, 0, 0]]],
    "foot_l": [[0, [0.3, 0, 0, 0, 0]], [10, [0.3, 0, 0, 0, 20]], [25, [0.3, 0, 0, 120, 20]], [30, [0.3, 0, 0, 120, 0]],
               [36, [0.3, 0, 0.2, 120, 0]], [42, [0.3, 0, 0, 120, 0]], [49, [0.3, 0, 0, 120, 0]]],
    "foot_r": [[0, [-0.5, 0, 0, 0, 0]], [12, [-0.5, 0, 0.3, 0, 0]], [25, [0.2, 0.8, 0, 120, 0]], [49, [0.2, 0.8, 0, 120, 0]]]}}
PIVOT = [{"part": "foot_l", "frames": [10, 25]}]


def ball_drift(poses, size):
    at = [mo.ball(*p["LeftFoot"], size) for p in poses]
    return max(math.hypot(a[0] - at[0][0], a[2] - at[0][2]) for a in at)


def run_contact_fit(rig, data, f, part):
    """真的 ProceduralLayers.contactFit 在假角色上跑一遍，返回 part 的位置。rig 是 bodies._Rig，用它现在的姿势。"""
    flat = lambda R, p: [*p, *(x for row in R for x in row)]  # noqa: E731
    joints = {n: {"parent": mo.r15.PARENT[n], "c0": rig.joints[n][0], "c1": rig.joints[n][1], "size": rig.sizes[n],
                  "t": flat(rig.rot[n], rig.move[n])} for n in bodies.ORDER}
    lua = lambda x: "{" + ",".join(f"[{json.dumps(k)}]={lua(v)}" for k, v in x.items()) + "}" if isinstance(x, dict) else (  # noqa: E731
        "{" + ",".join(map(lua, x)) + "}" if isinstance(x, (list, tuple)) else json.dumps(x))
    shim = (REPO_ROOT / "studio/offline/RobloxShim.luau").read_text(encoding="utf-8")
    mod = (REPO_ROOT / "studio/src/ProceduralLayers.luau").read_text(encoding="utf-8")
    src = f"local Shim = (function()\n{shim}\nend)()\n" + f"""
local PL = (function() local game = {{ GetService = function() return {{}} end }}
{mod}
end)()
local J, D = {lua(joints)}, {lua(data)}
local parts, all = {{}}, {{}}
local function v(a) return Vector3.new(a[1], a[2], a[3]) end
local function inst(class, props) props.IsA = function(_, c) return c == class end; table.insert(all, props); return props end
parts.HumanoidRootPart = {{ Name = "HumanoidRootPart", Size = v({{2, 2, 1}}) }}
for n, j in J do parts[n] = {{ Name = n, Size = v(j.size) }} end
for n, j in J do parts[n].joint = inst("Motor6D", {{ Part0 = parts[j.parent], Part1 = parts[n], C0 = CFrame.new(v(j.c0)), C1 = CFrame.new(v(j.c1)), Transform = CFrame.new(table.unpack(j.t)) }}) end
local char = {{ FindFirstChild = function(_, n) return parts[n] end, GetDescendants = function() return all end }}
PL.contactFit(char, D)({f} / 30, 1)
local function cf(n) if n == "HumanoidRootPart" then return CFrame.identity end
	local j = parts[n].joint; return cf(J[n].parent) * j.C0 * j.Transform * j.C1:Inverse() end
local p = cf("{part}").Position
print(p.X, p.Y, p.Z)
"""
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "t.luau"
        p.write_text(src, encoding="utf-8")
        r = subprocess.run([LUAU, str(p)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout[-500:] + r.stderr[-1500:]
    return [float(x) for x in r.stdout.split()]


class HitPart(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ram = program.build(spec_prog("c1_shoulder_charge", 0, hit_part="shoulder_r"), "ram")
        cls.sweep = program.build(spec_prog("n3_water_sweep", 0, hit_part="foot_r"), "sweep")

    def test_card_measures_the_named_part(self):
        a, b = force_card.card(self.ram), force_card.card(self.sweep)
        self.assertEqual((a["hand"], b["hand"]), ("RightUpperArm", "RightFoot"))
        self.assertNotIn("score", a)
        self.assertIn("右肩", force_card.line(a))
        self.assertIn("右脚", force_card.line(b))
        self.assertNotIn("手臂", force_card.line(b))
        self.assertNotIn("24", force_card.line(a).split("）：")[0])  # 不说命中是第几帧

    def test_shoulder_card_follows_the_shoulder_not_the_arm(self):
        """别的 agent 做的反事实实验：冻住左臂不该有影响，去掉往前冲应该大变。"""
        base = force_card.card(self.ram)
        arm, still, back = (copy.deepcopy(self.ram) for _ in range(3))
        for j in ("LeftUpperArm", "LeftLowerArm", "LeftHand"):
            arm.rotations[j] = [arm.rotations[j][0]] * arm.frames
        for r in still.root:
            r[2] = 0.0
        for r in back.root:
            r[2] = -r[2]
        self.assertEqual(force_card.card(arm), base)
        self.assertLess(force_card.card(still)["forward"], 0.5 * base["forward"])
        self.assertLess(force_card.card(back)["forward"], 0)

    def test_old_programs_unchanged(self):
        p = spec_prog("n1_ground_punch", 0)
        old, new = force_card.card(program.build(p, "a")), force_card.card(program.build({**p, "hit_part": "hand_r"}, "a"))
        self.assertEqual(old, new)
        self.assertIn("score", old)

    def test_hand_only_fixes_leave_other_parts_alone(self):
        spec = MotionSpec(clip="x", category="combat", text="", frames=self.ram.frames)
        self.assertIsNone(fixes.drive(self.ram, [10, 30], spec))
        self.assertIsNone(fixes.drive(self.sweep, [10, 30], spec))
        self.assertIsNotNone(fixes.strike_window(self.ram))
        self.assertEqual(fixes.mirror(self.ram).meta["strike_part"], "LeftUpperArm")

    def test_validate(self):
        p = spec_prog("n3_water_sweep", 0)
        self.assertTrue(any("hit_part" in x for x in program.validate({**p, "hit_part": "leg"})))
        p.pop("hit")
        self.assertTrue(any("和 hit 一起写" in x for x in program.validate({**p, "hit_part": "foot_r"})))


class HitFrame(unittest.TestCase):
    def test_always_captured_same_count(self):
        for n in (30, 61, 90, 150):
            for count in (6, 12):
                for hit in range(1, n - 1):
                    g = evidence.through(n, count, hit)
                    self.assertIn(hit, g)
                    self.assertEqual((len(g), g[0], g[-1]), (count, 0, n - 1))
                    self.assertEqual(g, sorted(set(g)))

    def test_spacing_does_not_give_it_away(self):
        g = evidence.through(90, 12, 33)
        gaps = [b - a for a, b in zip(g, g[1:])]
        self.assertLessEqual(max(gaps) - min(gaps), 2)

    def test_every_view_has_it(self):
        for name, i, part in (("n3_water_sweep", 1, "foot_r"), ("n1_ground_punch", 0, "hand_r"), ("c1_shoulder_charge", 1, "shoulder_r")):
            c = program.build(spec_prog(name, i, hit_part=part), "c")
            hit = c.meta["strike_at"]
            for policy in ("uniform", "events"):
                self.assertIn(hit, evidence.plan(c, 12, policy)["frames"])
            strike = next(s for s in ss.sheets(c) if s["kind"] == "strike")
            self.assertTrue(any(x["label"].startswith(f"f{hit} ") for x in strike["cells"]))
        fast = [ss.strike_frames(Candidate("c", "t", "R15", 60, 120, {}, []), p, 50) for p in range(35, 56)]
        self.assertTrue(all(50 in f and len(f) == 8 for f in fast))

    def test_no_hit_stays_uniform(self):
        c = program.build(TURN, "c")
        self.assertEqual(evidence.plan(c, 12, "uniform")["frames"], evidence.uniform(50, 12))

    def test_judges_see_the_card_only_after_writing_saw(self):
        cfg = load_config(REPO_ROOT / "config/animgen.fake.toml")
        with tempfile.TemporaryDirectory() as d:
            cfg.pipeline.update(out_dir=d)
            c = program.build(spec_prog("n3_water_sweep", 0, hit_part="foot_r"), "c0")
            cap = {"frames": {"Block": []}, "sheet": None, "strike_sheets": {}, "duration_s": 2.9, "source": "program", "source_file": None, "hard_check": [],
                   "power": {"peak_hand_speed": 9, "hand": "LeftHand", "frame": 28, "hard_stop": True, "windup": True}, "force": force_card.card(c),
                   "evidence": evidence.plan(c, 12, "uniform")}
            spec = {"clip": "t", "category": "combat", "text": "扫堂腿", "request": "扫堂腿", "test_bodies": ["Block"]}
            (Path(d) / "t").mkdir()
            (Path(d) / "t/preview.json").write_text(json.dumps({"clip": "t", "spec": spec, "candidates": {"c0": cap}}), encoding="utf-8")
            task = rework.write_round(cfg, {"clip": "t", "round": 1, "attempt": 1}, ["c0"])[0]
            text, req = task.read_text(encoding="utf-8"), (task.parent / "request.md").read_text(encoding="utf-8")
        self.assertNotIn("力度卡（", text)
        self.assertNotIn("全片手速峰", text)
        self.assertNotIn("命中帧", text)
        self.assertIn("右脚", req)
        self.assertTrue(req.startswith("扫堂腿\n"))


class Pivot(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.free, cls.pin = program.build(TURN, "a"), program.build({**TURN, "pivot": PIVOT}, "b")

    def test_forefoot_stays_put_on_every_body(self):
        fr = list(range(10, 26))
        size = mo.r15.PART_SIZES["LeftFoot"]
        self.assertGreater(ball_drift([mo.fk_frame(self.free, f) for f in fr], size), 0.5)
        self.assertLess(ball_drift([mo.fk_frame(self.pin, f) for f in fr], size), 0.01)
        for b in bodies.NAMES:
            self.assertLess(ball_drift(bodies.fit(self.pin, b, fr), bodies.load(b)["sizes"]["LeftFoot"]), 0.02, b)

    def test_foot_stays_where_it_turned_until_the_next_step(self):
        feet = [mo.fk_frame(self.pin, f)["LeftFoot"][1] for f in range(50)]
        self.assertLess(ball_drift([mo.fk_frame(self.pin, f) for f in range(10, 31)], mo.r15.PART_SIZES["LeftFoot"]), 0.01)
        jump = max(math.hypot(b[0] - a[0], b[2] - a[2]) for a, b in zip(feet, feet[1:]))
        self.assertLess(jump, 0.25)
        want = program.authored(TURN, "foot_l")[49]
        self.assertAlmostEqual(-feet[49][0], want[0], delta=0.02)
        self.assertAlmostEqual(-feet[49][2], want[2], delta=0.02)

    def test_turning_is_not_reported_as_sliding(self):
        spec = MotionSpec(clip="x", category="combat", text="", frames=50, keyframes=[], start_pose=None, end_pose=None)
        cfg = load_config(REPO_ROOT / "config/animgen.toml").hard_check
        slid = lambda c: [i for i in hard_check(c, spec, cfg, REPO_ROOT / "library").issues if i.check == "foot_slide" and "Left" in i.detail]  # noqa: E731
        self.assertEqual(slid(self.pin), [])
        broken = copy.deepcopy(self.pin)  # 真滑了还是要报
        for f, r in enumerate(broken.root):
            r[0] += 0.05 * f
        broken.foot_pos = mo.compute_feet(broken)
        self.assertTrue(slid(broken))

    def test_keep_works_with_pivot(self):
        c = program.build({**TURN, "pivot": PIVOT, "keep": [{"part": "foot_l", "frames": [10, 25]}]}, "k")
        from animgen.tools.protect import broken
        self.assertEqual(broken(c), [])

    def test_retime_moves_the_span(self):
        meta = copy.deepcopy(self.pin.meta)
        mo.remap_planted(meta, lambda f: 2 * f, 99)
        self.assertEqual(meta["pivot"]["LeftFoot"], [[20, 50]])

    def test_validate(self):
        for bad in ([{"part": "hand_l", "frames": [1, 9]}], [{"part": "foot_l", "frames": 9}], [{"part": "foot_l", "frames": [10, 38]}],
                    [{"part": "foot_l", "frames": [10, 20]}, {"part": "foot_l", "frames": [15, 25]}]):
            self.assertTrue(any("pivot" in x for x in program.validate({**TURN, "pivot": bad})), bad)
        self.assertTrue(program.validate({**TURN, "loop": True, "pivot": PIVOT}))
        self.assertEqual(program.validate({**TURN, "pivot": PIVOT}), [])

    @unittest.skipUnless(LUAU, "没有 luau 命令行")
    def test_game_runtime_matches_python(self):
        """真的 ProceduralLayers.contactFit 在假角色上跑一遍，左脚位置要和 bodies.py 一样。"""
        body, f = "Masculine", 18
        rig = bodies._Rig(body)
        data = {"fps": 30, "pivots": mo.contact_track(self.pin)["pivots"]}
        rig.pose(self.pin, f)
        got = run_contact_fit(rig, data, f, "LeftFoot")
        bodies._fit_pivots(rig, data, f)
        want = rig.cf("LeftFoot")[1]
        for a, b in zip(got, want):
            self.assertAlmostEqual(a, b, places=3)


class ProgramCheck(unittest.TestCase):
    def test_author_sees_what_is_measured(self):
        cfg = load_config(REPO_ROOT / "config/animgen.fake.toml")
        with tempfile.TemporaryDirectory() as d:
            cfg.pipeline.update(out_dir=d)
            p = Path(d) / "a.json"
            p.write_text(json.dumps(spec_prog("n3_water_sweep", 0)), encoding="utf-8")
            self.assertTrue(any("hit_part" in x for x in steps.program_check(cfg, p, render=False)[0]["warnings"]))
            p.write_text(json.dumps(spec_prog("n3_water_sweep", 0, hit_part="foot_r")), encoding="utf-8")
            row = steps.program_check(cfg, p, render=False)[0]
            self.assertFalse(any("hit_part" in x for x in row["warnings"]))
            self.assertIn("右脚", row["strike"])


if __name__ == "__main__":
    unittest.main()
