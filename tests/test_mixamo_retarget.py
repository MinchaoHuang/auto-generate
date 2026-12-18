"""Mixamo → R15 重定向的数学自检：用合成骨架（Blender 坐标，Z 朝上，角色面朝 -Y）。"""

import math
import random
import unittest

from animgen.tools.mixamo import angles_to_m, dump_to_candidate, mul

HEADS = {
    "Hips": (0, 0, 1.0), "Spine2": (0, 0, 1.3), "Head": (0, 0, 1.6),
    "RightArm": (-0.2, 0, 1.45), "RightForeArm": (-0.5, 0, 1.45), "RightHand": (-0.75, 0, 1.45),
    "LeftArm": (0.2, 0, 1.45), "LeftForeArm": (0.5, 0, 1.45), "LeftHand": (0.75, 0, 1.45),
    "RightUpLeg": (-0.1, 0, 0.95), "RightLeg": (-0.1, 0, 0.5), "RightFoot": (-0.1, 0, 0.08),
    "RightToeBase": (-0.1, -0.1, 0.0),
    "LeftUpLeg": (0.1, 0, 0.95), "LeftLeg": (0.1, 0, 0.5), "LeftFoot": (0.1, 0, 0.08),
    "LeftToeBase": (0.1, -0.1, 0.0),
}


def _dump(frame_rot: dict[str, list[list[float]]]):
    rnd = random.Random(1)
    # 每块骨骼的静止朝向随便给，重定向结果应该和它无关
    rest_m = {b: angles_to_m(rnd.uniform(-3, 3), rnd.uniform(-1.5, 1.5), rnd.uniform(-3, 3)) for b in HEADS}
    rest = {b: {"head": list(h), "tail": list(h), "mat": rest_m[b]} for b, h in HEADS.items()}
    anim = {}
    for b, h in HEADS.items():
        R = frame_rot.get(b)
        anim[b] = [{"head": list(h), "mat": rest_m[b]}, {"head": list(h), "mat": mul(R, rest_m[b]) if R else rest_m[b]}]
    return {"fps": 30, "frames": 2, "source": "synthetic", "rest": rest, "anim": anim}


def _close(a, b, tol=1e-3):
    return all(abs(x - y) < tol for x, y in zip(a, b))


def test_tpose_maps_to_horizontal_arms():
    c = dump_to_candidate(_dump({}), "t")
    # 静止姿势（T-pose）：R15 右臂绕 Z 转 +90°（下垂 → 指向 +X），左臂 -90°，其余关节不动
    assert _close(c.rotations["RightUpperArm"][0], [0, 0, math.pi / 2])
    assert _close(c.rotations["LeftUpperArm"][0], [0, 0, -math.pi / 2])
    for j in ("RightLowerArm", "UpperTorso", "Head", "LeftUpperLeg", "RightLowerLeg", "LeftFoot"):
        assert _close(c.rotations[j][0], [0, 0, 0]), j
    assert _close(c.root[0], [0, 0, 0])


def test_arm_down_maps_to_r15_rest():
    # 在 Blender 世界里绕前后轴（Y）转 -90°，右臂从 -X 转到 -Z（垂下），R15 右肩应回到单位旋转
    th = -math.pi / 2
    Ry = [[math.cos(th), 0, math.sin(th)], [0, 1, 0], [-math.sin(th), 0, math.cos(th)]]
    c = dump_to_candidate(_dump({b: Ry for b in ("RightArm", "RightForeArm", "RightHand")}), "t")
    assert _close(c.rotations["RightUpperArm"][1], [0, 0, 0])
    assert _close(c.rotations["RightLowerArm"][1], [0, 0, 0])
    assert _close(c.rotations["RightHand"][1], [0, 0, 0])


class RetargetTest(unittest.TestCase):
    def test_tpose(self):
        test_tpose_maps_to_horizontal_arms()

    def test_arm_down(self):
        test_arm_down_maps_to_r15_rest()
