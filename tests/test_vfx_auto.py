"""vfx-auto：用合成曲线测节拍检测和配方选择（不需要 FK 和 Studio）。"""

import json
import tempfile
import unittest
from pathlib import Path

from animgen.config import REPO_ROOT
from animgen.datatypes import Candidate, MotionSpec
from animgen.tools.generators import KimodoGenerator
from animgen import steps
from animgen.vfx_auto import _ram_part, classify, curves, detect_beats, plan_from_beats, strike_frame, vfx_auto
from animgen.vfx_recipes import expand, list_recipes

N, FPS = 60, 30


def flat(v=0.0):
    return [v] * N


def base_curves():
    return {"fps": FPS, "frames": N,
            "hand_speed": {"RightHand": flat(0.5), "LeftHand": flat(0.5)},
            "hand_reach": {"RightHand": flat(1.0), "LeftHand": flat(1.0)},
            "hand_above_head": {"RightHand": flat(-2.0), "LeftHand": flat(-2.0)},
            "root_height": flat(), "feet_height": flat(), "torso_speed": flat(0.5)}


class BeatTest(unittest.TestCase):
    def test_punch(self):
        c = base_curves()
        sp, reach = c["hand_speed"]["RightHand"], c["hand_reach"]["RightHand"]
        for i, v in enumerate([3, 8, 14, 18, 10, 4, 2, 1]):
            sp[16 + i] = v
        for i in range(10, 16):
            reach[i] = 0.6  # 先收
        for i in range(19, 25):
            reach[i] = 2.4  # 再推出去
        beats = detect_beats(c)
        rel = [b for b in beats if b["kind"] == "release"]
        self.assertEqual(len(rel), 1)
        self.assertEqual(rel[0]["joint"], "RightHand")
        self.assertTrue(any(b["kind"] == "windup" and b["frame"] < rel[0]["frame"] for b in beats))
        plan = plan_from_beats("t", "t_c0", beats, c, "右手一记直拳", "combat", N, FPS)
        recipes = [e["recipe"] for e in plan["effects"]]
        self.assertEqual(plan["auto"]["kind"], "strike")
        self.assertIn("impact", recipes)
        self.assertIn("swing", recipes)
        impact = next(e for e in plan["effects"] if e["recipe"] == "impact")
        self.assertEqual(impact["attach"], "RightHand")
        # 知道命中帧时以它为准；蓄力离得太近就提前，不把命中往后推
        hit = rel[0]["frame"] + 1
        near = [{"kind": "windup", "frame": hit - 6, "joint": "RightHand", "strength": 0.6}, rel[0]]
        p2 = plan_from_beats("t", "t_c0", near, c, "右手一记直拳", "combat", N, FPS, strike_at=hit)
        at = {m["name"]: m["frame"] for m in p2["markers"]}
        self.assertEqual((at["windup"], at["release"]), (hit - 9, hit))
        # 没有手位置曲线（老的 selected.json）时只加锁脚
        self.assertEqual(plan["procedural"], [{"layer": "foot_plant"}])
        c["hand_pos"] = {h: [[0.5, 1.0, -2.0]] * N for h in ("RightHand", "LeftHand")}
        c["head_pos"] = [[0.0, 1.7, -0.5]] * N
        plan = plan_from_beats("t", "t_c0", beats, c, "右手一记直拳", "combat", N, FPS)
        layers = {L["layer"]: L.get("params", {}) for L in plan["procedural"]}
        self.assertEqual(set(layers), {"foot_plant", "look_at", "hand_reach"})
        hr = layers["hand_reach"]
        hit = next(m["frame"] for m in plan["markers"] if m["name"] == "release")
        self.assertEqual((hr["side"], hr["target"], hr["window"]["peak"]), ("Right", "enemy", hit))
        self.assertEqual(steps.validate_procedural(plan["procedural"], {m["name"] for m in plan["markers"]}, N), [])


    def test_kick_effects_go_on_the_kicking_foot(self):
        from animgen.vfx_auto import HANDS, plan_from_beats

        n = 60
        foot = {"LeftFoot": [0.2] * n, "RightFoot": [0.2] * 24 + [20.0] * 8 + [0.2] * (n - 32)}
        c = {"hand_speed": {h: [3.0] * n for h in HANDS}, "hand_reach": {h: [1.0] * n for h in HANDS}, "foot_speed": foot,
             "root_height": [0.0] * n, "hand_pos": {h: [[0.0, 0.0, -1.0]] * n for h in HANDS}, "head_pos": [[0.0, 1.5, 0.0]] * n}
        p = plan_from_beats("t", "t_c0", [], c, "转身一记回旋踢", "combat", n, 30, strike_at=28)
        self.assertEqual({m["name"]: m["frame"] for m in p["markers"]}["release"], 28)
        self.assertEqual({e.get("attach") for e in p["effects"] if e["recipe"] in ("swing", "impact")}, {"RightFoot"})
        self.assertEqual([x["layer"] for x in p["procedural"]], ["foot_plant"])

    def test_known_strike_wins_over_a_far_beat(self):
        """斜劈先把手举过头，那一下的速度峰会被当成 release；命中帧已知时要用命中帧。"""
        from animgen.vfx_auto import HANDS, plan_from_beats

        n, hit = 60, 26
        speed = {h: [0.5] * n for h in HANDS}
        speed["RightHand"][14:17] = [18, 19, 18]
        speed["RightHand"][22:26] = [34, 43, 43, 30]
        c = {"hand_speed": speed, "hand_reach": {h: [1.0] * n for h in HANDS}, "root_height": [0.0] * n}
        beats = [{"kind": "release", "frame": 14, "t": 0.47, "joint": "RightHand", "strength": 0.3}]
        p = plan_from_beats("t", "t_c0", beats, c, "右手斜劈", "combat", n, 30, strike_at=hit)
        self.assertEqual({m["name"]: m["frame"] for m in p["markers"]}["release"], hit)
        self.assertEqual([e["attach"] for e in p["effects"] if e["recipe"] == "impact"], ["RightHand"])

    def test_jump(self):
        c = base_curves()
        for i in range(12, 20):
            c["root_height"][i] = -0.5  # 下蹲
        for i in range(22, 34):
            c["feet_height"][i] = 1.5
        beats = detect_beats(c)
        kinds = {b["kind"]: b["frame"] for b in beats}
        self.assertEqual(kinds["airborne"], 22)
        self.assertEqual(kinds["land"], 34)
        plan = plan_from_beats("t", "t_c0", beats, c, "原地蓄力起跳", "combat", N, FPS)
        self.assertEqual(plan["auto"]["kind"], "jump")
        self.assertEqual([e["recipe"] for e in plan["effects"]][-1], "land")

    def test_marker_gap(self):
        c = base_curves()
        beats = [{"kind": "peak", "frame": 20, "t": 0.67, "joint": "RightHand", "strength": 0.8},
                 {"kind": "land", "frame": 24, "t": 0.8, "joint": "Root", "strength": 0.5}]
        plan = plan_from_beats("t", "t_c0", beats, c, "欢呼", "emote", N, FPS)
        frames = [m["frame"] for m in plan["markers"]]
        self.assertGreaterEqual(frames[1] - frames[0], 9)

    def test_classify(self):
        self.assertEqual(classify("开晶石失望：垂头叹气", "emote"), "sad")
        self.assertEqual(classify("被正面击中", "reaction"), "hit")
        self.assertEqual(classify("友好地挥手打招呼", "emote"), "gesture")
        self.assertEqual(classify("", "npc"), "gesture")

    def test_classify_category_beats_contradicting_words(self):
        charge = "向前猛冲两步，侧过身用右肩狠狠撞开面前的敌人，撞完踉跄一步才站稳"
        self.assertEqual(classify(charge, "combat"), "strike")
        self.assertEqual(classify("push out an ice wave", "combat"), "strike")
        self.assertEqual(classify("被一拳打倒在地", "reaction"), "hit")
        self.assertEqual(classify("被正面击中，踉跄一步", ""), "hit")  # 没有类别时仍按关键词
        self.assertEqual(classify("原地蓄力起跳", "combat"), "jump")

    def test_shoulder_charge_hits_on_the_strike_frame(self):
        d = json.loads((REPO_ROOT / "library/selected/c1_shoulder_charge.json").read_text(encoding="utf-8"))
        cand = Candidate(**d["candidate"])
        c = curves(cand)
        plan = plan_from_beats("t", cand.id, detect_beats(c), c, d["spec"]["text"], "combat", cand.frames, cand.fps,
                               strike_frame(cand))
        at = {m["name"]: m["frame"] for m in plan["markers"]}
        impact = next(e for e in plan["effects"] if e["recipe"] == "impact")
        self.assertEqual(at[impact["marker"]], cand.meta["strike_at"])
        self.assertEqual(impact["attach"], "RightUpperArm")
        self.assertNotIn("hit_react", [e["recipe"] for e in plan["effects"]])
        self.assertNotIn("hand_reach", [p["layer"] for p in plan["procedural"]])

    def test_ram_part(self):
        self.assertEqual(_ram_part("用左肩撞过去"), "LeftUpperArm")
        self.assertEqual(_ram_part("向前冲两步，用肩膀狠狠撞过去"), "UpperTorso")
        self.assertEqual(_ram_part("低头用头撞向敌人"), "Head")
        self.assertIsNone(_ram_part("一拳把敌人撞到墙上"))
        self.assertIsNone(_ram_part("单手把冰矛举过肩膀，向前投掷"))

    def test_all_auto_recipes_exist_and_expand(self):
        recipes = list_recipes(REPO_ROOT / "library" / "vfx_recipes")
        for name in ("windup", "swing", "impact", "peak", "aura_reveal", "land", "hit_react", "deflate", "sparkle"):
            self.assertIn(name, recipes)
        c = base_curves()
        plan = plan_from_beats("t", "t_c0", [], c, "挥手", "emote", N, FPS)
        out, errs = expand(plan, REPO_ROOT / "library" / "vfx_recipes")
        self.assertEqual(errs, [])
        self.assertTrue(out["effects"])

    def test_does_not_overwrite_final_plan(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        tmp = Path(temp.name)
        # Use the checked-in motion run, independent of local preview output.
        spec = MotionSpec.from_dict(json.loads((REPO_ROOT/"library/specs/mvp4_aura_power_showcase.json").read_text()))
        cand = KimodoGenerator().generate(spec, 3, seed=0)[2]
        cid = cand.id
        out_dir, lib = tmp / "out", tmp / "library"
        clip = out_dir / "x"
        (clip / "candidates").mkdir(parents=True)
        (clip / "candidates" / f"{cid}.json").write_text(json.dumps(cand.to_dict()))
        (clip / "selected.json").write_text(json.dumps({"candidate": cid, "text": "获得新光环的力量展示", "category": "emote"}))
        (lib / "vfx_plans").mkdir(parents=True)
        (lib / "vfx_plans" / "x.json").write_text(json.dumps({"markers": [], "effects": []}))
        res = vfx_auto(out_dir, lib, "x", verbose=False)
        self.assertTrue(res["plan"].endswith("vfx.auto.json"))
        self.assertEqual(json.loads((lib / "vfx_plans" / "x.json").read_text()), {"markers": [], "effects": []})
        self.assertEqual([m for m, _ in res["markers"]], ["raise", "peak", "aura"])


if __name__ == "__main__":
    unittest.main()
