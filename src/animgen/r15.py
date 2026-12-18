"""标准 R15 骨架：关节名和父子层级。

和 studio/src/R15Hierarchy.luau 保持一致；KeyframeSequence 的 Pose 树按这个层级搭。
来源：https://create.roblox.com/docs/art/characters/export-avatar-animations-from-maya
"""

# 子 → 父。HumanoidRootPart 是根。
PARENT: dict[str, str | None] = {
    "HumanoidRootPart": None,
    "LowerTorso": "HumanoidRootPart",
    "UpperTorso": "LowerTorso",
    "Head": "UpperTorso",
    "LeftUpperArm": "UpperTorso",
    "LeftLowerArm": "LeftUpperArm",
    "LeftHand": "LeftLowerArm",
    "RightUpperArm": "UpperTorso",
    "RightLowerArm": "RightUpperArm",
    "RightHand": "RightLowerArm",
    "LeftUpperLeg": "LowerTorso",
    "LeftLowerLeg": "LeftUpperLeg",
    "LeftFoot": "LeftLowerLeg",
    "RightUpperLeg": "LowerTorso",
    "RightLowerLeg": "RightUpperLeg",
    "RightFoot": "RightLowerLeg",
}

# 动画里实际带旋转的关节（根以外的 15 个部件）
JOINTS: list[str] = [j for j, p in PARENT.items() if p is not None]
FEET = ("LeftFoot", "RightFoot")


def validate_joint_names(names) -> list[str]:
    """返回不属于 R15 的关节名。"""
    return [n for n in names if n not in PARENT]


# 默认 R15 rig（CreateHumanoidModelFromDescription，BodyTypeScale 0）的关节 Attachment 位置，stud。
# 部件 → (父部件上的 Attachment0.Position, 本部件上的 Attachment1.Position)；Attachment 旋转都是单位阵。
# 2026-12-17 在 Studio 0.751 读出。FK：子.CFrame = 父.CFrame * CF(a0) * Transform * CF(a1)^-1
JOINT_OFFSETS: dict[str, tuple[list[float], list[float]]] = {
    "LowerTorso": ([0, -1, 0], [0, -0.2002, 0]),
    "UpperTorso": ([0, 0.2003, 0], [0, -0.849, 0]),
    "Head": ([0, 0.849, 0], [0, -0.5758, 0]),
    "LeftUpperArm": ([-0.9716, 0.5975, 0], [0.5005, 0.4189, 0]),
    "LeftLowerArm": ([0.0005, -0.3549, 0], [0.0005, 0.2748, 0]),
    "LeftHand": ([0.0005, -0.5322, 0], [0.0005, 0.1316, 0]),
    "RightUpperArm": ([0.9716, 0.5975, 0], [-0.5005, 0.4189, 0]),
    "RightLowerArm": ([0, -0.355, 0], [0, 0.2747, 0]),
    "RightHand": ([0, -0.5322, 0], [0, 0.1316, 0]),
    "LeftUpperLeg": ([-0.4979, -0.2002, 0], [0, 0.4714, 0]),
    "LeftLowerLeg": ([0, -0.4493, 0], [0, 0.4132, 0]),
    "LeftFoot": ([0, -0.5965, 0], [0, 0.106, 0]),
    "RightUpperLeg": ([0.4979, -0.2002, 0], [0, 0.4714, 0]),
    "RightLowerLeg": ([0, -0.4492, 0], [0, 0.4134, 0]),
    "RightFoot": ([0, -0.5965, 0], [0, 0.106, 0]),
}
PART_SIZES: dict[str, list[float]] = {
    "HumanoidRootPart": [2, 2, 1], "LowerTorso": [1.9914, 0.4007, 1.004], "UpperTorso": [1.9432, 1.698, 1.004],
    "Head": [1.159, 1.182, 1.1606], "LeftUpperArm": [1.0011, 1.2416, 1.0019], "RightUpperArm": [1.0011, 1.2416, 1.0019],
    "LeftLowerArm": [1.0011, 1.1175, 1.0019], "RightLowerArm": [1.0011, 1.1175, 1.0019],
    "LeftHand": [0.9843, 0.3158, 1.0283], "RightHand": [0.9843, 0.3158, 1.0283],
    "LeftUpperLeg": [0.9928, 1.3629, 0.9727], "RightUpperLeg": [0.9928, 1.3629, 0.9727],
    "LeftLowerLeg": [0.9928, 1.3007, 0.9728], "RightLowerLeg": [0.9928, 1.3007, 0.9728],
    "LeftFoot": [1.0089, 0.312, 1.0011], "RightFoot": [1.0089, 0.312, 1.0011],
}
