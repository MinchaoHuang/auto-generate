"""Kimodo SOMA → R15 重定向自检：合成 SOMA 骨架（Kimodo 坐标，Y 朝上，角色面朝 +Z，左手在 +X）。"""

import json
import tempfile
import unittest
from pathlib import Path

from animgen.datatypes import MotionSpec
from animgen.tools.generators import KimodoGenerator
from animgen.tools.mixamo import I3, angles_to_m, dump_to_candidate
from animgen.tools.motion_ops import fk_frame

HEADS = {
    "Hips": (0, 1.0, 0), "Chest": (0, 1.3, 0), "Neck1": (0, 1.5, 0), "Head": (0, 1.6, 0.02),
    "LeftShoulder": (0.05, 1.45, 0), "RightShoulder": (-0.05, 1.45, 0),
    "LeftArm": (0.2, 1.45, 0), "LeftForeArm": (0.5, 1.45, 0), "LeftHand": (0.75, 1.45, 0),
    "RightArm": (-0.2, 1.45, 0), "RightForeArm": (-0.5, 1.45, 0), "RightHand": (-0.75, 1.45, 0),
    "LeftLeg": (0.1, 0.95, 0), "LeftShin": (0.1, 0.5, 0), "LeftFoot": (0.1, 0.08, 0), "LeftToeBase": (0.1, 0.0, 0.1),
    "RightLeg": (-0.1, 0.95, 0), "RightShin": (-0.1, 0.5, 0), "RightFoot": (-0.1, 0.08, 0),
    "RightToeBase": (-0.1, 0.0, 0.1),
}


def _dump(rot1: dict | None = None):
    rest = {b: {"head": list(h), "mat": I3} for b, h in HEADS.items()}
    anim = {b: [{"head": list(h), "mat": I3}, {"head": list(h), "mat": (rot1 or {}).get(b, I3)}]
            for b, h in HEADS.items()}
    return {"fps": 30, "frames": 2, "source": "synthetic", "rest": rest, "anim": anim}


class TestSomaRetarget(unittest.TestCase):
    def test_tpose_arms_horizontal(self):
        c = dump_to_candidate(_dump(), "t", rig="soma")
        parts = fk_frame(c, 0)
        # R15：右手在 +X，左手在 -X；T-pose 时手和肩同高
        lh, rh = parts["LeftHand"][1], parts["RightHand"][1]
        self.assertLess(lh[0], -2.0)
        self.assertGreater(rh[0], 2.0)
        self.assertAlmostEqual(lh[1], parts["LeftUpperArm"][1][1], delta=0.05)

    def test_raise_left_arm_forward(self):
        # 左上臂（连同子骨骼）绕 Y 转 -90°：+X 方向 → +Z（Kimodo 里是角色前方）
        R = angles_to_m(0, -1.5708, 0)
        rot = {b: R for b in ("LeftArm", "LeftForeArm", "LeftHand")}
        c = dump_to_candidate(_dump(rot), "t", rig="soma")
        lh = fk_frame(c, 1)["LeftHand"][1]
        self.assertLess(lh[2], -1.5)  # Roblox 角色面朝 -Z
        self.assertAlmostEqual(lh[0], fk_frame(c, 1)["LeftUpperArm"][1][0], delta=0.2)

    def test_generator_reads_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp) / "clip_k" / "r0"
            run.mkdir(parents=True)
            (run / "sample_00.json").write_text(json.dumps(_dump()))
            gen = KimodoGenerator({"runs_dir": tmp})
            gen.repo = Path(tmp)
            spec = MotionSpec(clip="clip_k", category="emote", text="x", router_hint="kimodo", frames=2,
                              kimodo={"prompt": "A person stands."})
            cands = gen.generate(spec, 1)
            self.assertEqual(cands[0].source, "kimodo")
            self.assertEqual(cands[0].frames, 2)
            with self.assertRaises(RuntimeError):
                gen.generate(spec, 2)  # 只有 1 个样本、没开 wsl 模式


if __name__ == "__main__":
    unittest.main()
