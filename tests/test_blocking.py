"""先定关键姿势（试验功能）：几何检查、看图之后才能连、成品有没有经过。不开 Blender。"""

import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from animgen import auto, steps
from animgen.config import REPO_ROOT, load_config
from animgen.tools import blocking, program

BACK = {"pelvis": [0.1, -0.45, -0.25], "hips": [-35, 5, 0], "chest": [-60, 5, 0], "head": [-5, 5, 0], "foot_l": [0.6, 0.6, 0, 5, 0],
        "foot_r": [-0.7, -0.6, 0, -45, 0], "hand_l": [0.5, 0.2, 1.5], "hand_r": [-1.0, 0.1, 0.4]}
HIT = {**BACK, "pelvis": [0.1, -0.5, 0.4], "hips": [25, 8, 0], "chest": [45, 15, 0], "foot_r": [-0.7, -0.6, 0, -20, 40],
       "hand_l": [1.3, 0, 1.3], "hand_r": [-0.7, 0.3, 1.5]}
PROG = {"name": "a", "fps": 30, "loop": False, "frames": 60, "hit": 28,
        "poses": [{"name": "蓄", "frame": 16, "reads": "拳在后面", "pose": BACK}, {"name": "打", "frame": 28, "reads": "打出去", "pose": HIT}]}


def edit(**pose):
    p = copy.deepcopy(PROG)
    p["poses"][1]["pose"].update(pose)
    return p


class GeometryTest(unittest.TestCase):
    def test_good_poses_have_no_errors(self):
        self.assertEqual(blocking.validate(PROG), [])
        rep, hold = blocking.check(PROG)
        self.assertEqual([p["errors"] for p in rep["poses"]], [[], []])
        self.assertEqual(hold.frames, 2 * blocking.HOLD)

    def test_validate_names_what_is_wrong(self):
        p = edit()
        del p["poses"][0]["pose"]["head"]
        p["poses"][1]["frame"] = 10
        msg = "；".join(blocking.validate(p))
        self.assertIn("少了 head", msg)
        self.assertIn("比前一个姿势晚", msg)

    def test_unreachable_hand_and_buried_arm_are_reported(self):
        self.assertIn("右手离目标", blocking.check(edit(hand_r=[-0.7, 0.3, 3.5]))[0]["poses"][1]["errors"][0])
        self.assertIn("被挪开", blocking.check(edit(hand_l=[0.2, -0.2, 0.1]))[0]["poses"][1]["notes"][0])

    def test_balance_points_to_the_falling_side(self):
        self.assertEqual(blocking.check(PROG)[0]["poses"][0]["notes"], [])
        feet = {"foot_l": [0.5, 0, 0, 0, 0], "foot_r": [-0.5, 0, 0, 0, 0]}
        self.assertIn("前边", blocking.check(edit(pelvis=[0, -0.4, 1.3], **feet))[0]["poses"][1]["notes"][0])
        self.assertIn("左边", blocking.check(edit(pelvis=[1.4, -0.4, 0], **feet))[0]["poses"][1]["notes"][0])

    def test_between_flags_sliding_foot_rush_and_duplicates(self):
        self.assertIn("左脚两头都踩地", "".join(blocking.check(edit(foot_l=[0.6, 1.3, 0, 5, 0]))[0]["between"][0]["notes"]))
        rush = edit()
        rush["poses"][1]["frame"] = 18
        self.assertIn("太赶", "".join(blocking.check(rush)[0]["between"][0]["notes"]))
        self.assertIn("几乎一样", "".join(blocking.check(edit(**BACK))[0]["between"][0]["notes"]))


    def test_pivoting_foot_is_not_called_a_slide(self):
        turn = {**edit(foot_l=[0.6, 0.9, 0, 60, 10]), "pivot": [{"part": "foot_l", "frames": [14, 40]}]}
        self.assertNotIn("左脚两头", str(blocking.check(turn)[0]["between"]))
        done = blocking.connect(turn)
        self.assertNotIn("左脚", "".join(blocking.drift_lines(blocking.drift(done, program.build(done, "x")))))


class GateTest(unittest.TestCase):
    def test_connect_needs_shown_and_seen_and_result_passes_through(self):
        p = edit()
        self.assertIn("还没出过图", blocking.ready(p, [])[0])
        shown = [blocking.sha(p, x) for x in p["poses"]]
        self.assertIn("还没写 seen", blocking.ready(p, shown)[0])
        for x in p["poses"]:
            x["seen"] = "看到了"
        self.assertEqual(blocking.ready(p, shown), [])
        p["poses"][0]["frame"] = 15  # 只挪时间不用重看
        self.assertEqual(blocking.ready(p, shown), [])
        done = blocking.connect(p)
        self.assertEqual(program.validate(done), [])
        self.assertEqual([k["part"] for k in done["keep"]], ["hand_r"])  # 手在胸旁边，避穿会从旁边几帧带偏它
        c = program.build(done, "x")
        self.assertEqual(blocking.drift_lines(blocking.drift(done, c)), [])
        done["tracks"]["hand_r"][2][1] = [-1.4, -0.9, 0.3]
        self.assertIn("右手差", blocking.drift_lines(blocking.drift(done, program.build(done, "x")))[0])

    def test_auto_start_is_gated_only_when_switched_on(self):
        cfg = load_config(REPO_ROOT / "config" / "animgen.toml")
        self.assertFalse(cfg.pipeline["poses_first"])
        with tempfile.TemporaryDirectory() as d:
            cfg.pipeline["out_dir"] = d
            spec = Path(d) / "s.json"
            spec.write_text(json.dumps({"clip": "t_blk", "category": "combat", "text": "x", "frames": 60, "program": {"variants": [PROG]}}), encoding="utf-8")
            cfg.pipeline["poses_first"] = True
            self.assertEqual(auto.start(cfg, [spec])[0]["state"], "needs_poses")
            cfg.pipeline["poses_first"] = False
            with mock.patch.object(steps, "preview", side_effect=RuntimeError("到这里了")):
                self.assertIn("到这里了", auto.start(cfg, [spec])[0]["reason"])


if __name__ == "__main__":
    unittest.main()
