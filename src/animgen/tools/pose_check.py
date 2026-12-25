"""离线检查 keypose（不需要 Studio、PC、numpy）：把 spec 里的骨骼朝向摆到 R15 上，算手、膝、脚落在哪。

坐标统一用 [左, 上, 前]，单位 stud。手的位置相对 UpperTorso 中心给出（躯干自己的左/上/前），离地高度相对地面。
`solve_arm` 反过来：给手的目标位置，算上臂、前臂的朝向，直接写进 keypose，不用凭感觉猜方向。
"""

from __future__ import annotations

import math
from typing import Any

from .. import r15
from ..datatypes import Candidate
from . import mixamo as mx
from . import motion_ops as mo

V3 = list[float]

# 骨骼（只留影响 R15 的）父子和 T-pose 朝向，[左, 上, 前]
UP, DOWN, LEFT, RIGHT = [0.0, 1.0, 0.0], [0.0, -1.0, 0.0], [1.0, 0.0, 0.0], [-1.0, 0.0, 0.0]
FOOT = [0.0, -0.31, 0.95]  # 脚踝 → 脚趾根，平放在地上时的朝向（SOMA 静止姿势实测）
BONES: dict[str, tuple[str | None, V3]] = {
    "Hips": (None, UP), "Spine1": ("Hips", UP), "Spine2": ("Spine1", UP), "Chest": ("Spine2", UP),
    "Neck1": ("Chest", UP), "Neck2": ("Neck1", UP), "Head": ("Neck2", UP),
    "LeftShoulder": ("Chest", LEFT), "LeftArm": ("LeftShoulder", LEFT), "LeftForeArm": ("LeftArm", LEFT),
    "LeftHand": ("LeftForeArm", LEFT),
    "RightShoulder": ("Chest", RIGHT), "RightArm": ("RightShoulder", RIGHT), "RightForeArm": ("RightArm", RIGHT),
    "RightHand": ("RightForeArm", RIGHT),
    "LeftLeg": ("Hips", DOWN), "LeftShin": ("LeftLeg", DOWN), "LeftFoot": ("LeftShin", FOOT),
    "RightLeg": ("Hips", DOWN), "RightShin": ("RightLeg", DOWN), "RightFoot": ("RightShin", FOOT),
}
# 和 scripts/kimodo_tools.py 的 POSES["idle"] 一样的站姿
IDLE = {"Chest": [0, 1, 0.02], "LeftArm": [0.18, -1.0, 0.02], "RightArm": [-0.18, -1.0, 0.02],
        "LeftForeArm": [0.1, -1.0, 0.12], "RightForeArm": [-0.1, -1.0, 0.12]}
C = [[-1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, -1.0]]  # [左, 上, 前] → Roblox [右, 上, 后]；自逆


def _yaw(deg: float) -> mx.M3:
    a = math.radians(deg)
    return [[math.cos(a), 0.0, math.sin(a)], [0.0, 1.0, 0.0], [-math.sin(a), 0.0, math.cos(a)]]


def _bone_rots(pose: dict[str, V3], yaw: dict[str, float], bones: Any = None,
               G: dict[str, mx.M3] | None = None) -> dict[str, mx.M3]:
    """每根骨骼相对 T-pose 的世界旋转，规则同 scripts/kimodo_tools.py 的 pose_local_rots。"""
    G = dict(G or {})
    for b in bones or BONES:
        parent, rest = BONES[b]
        Gp = G[parent] if parent else mx.I3
        Gn = Gp
        if b in pose:
            Gn = mx.mul(mx.align(mx.mv(Gp, rest), pose[b]), Gp)
        if b in yaw:
            Gn = mx.mul(_yaw(float(yaw[b])), Gn)
        G[b] = Gn
    return G


_REST = {part: mx.align(DOWN, mx.mv(C, BONES[a][1])) for part, (a, _) in mx.SOMA_LIMB_DIR.items()}


def _part_rot(part: str, G: dict[str, mx.M3]) -> mx.M3:
    D = mx.mul(mx.mul(C, G[mx.SOMA_BONE_MAP[part]]), C)
    return mx.mul(D, _REST[part]) if part in _REST else D


def keypose_candidate(pose: dict[str, V3], yaw: dict[str, float] | None = None) -> Candidate:
    """把 keypose 摆到 R15 上（1 帧），重定向规则同 mixamo.dump_to_candidate。"""
    G = _bone_rots(pose, yaw or {})
    W: dict[str, mx.M3] = {"HumanoidRootPart": mx.I3, **{part: _part_rot(part, G) for part in mx.SOMA_BONE_MAP}}
    rot = {j: [mx.euler_xyz(mx.mul(mx.tr(W[r15.PARENT[j]]), W[j]))] for j in r15.JOINTS}
    return Candidate("keypose", "keypose", "R15", 30, 1, rot, [[0.0, 0.0, 0.0]])


def measure(cand: Candidate, f: int = 0) -> dict[str, Any]:
    """这一帧的手（相对躯干、相对头）、膝和脚离地高度。脚或膝的最低点当地面。"""
    parts = mo.fk_frame(cand, f)
    ground = _ground(parts)
    out: dict[str, Any] = {}
    Rt, pt = parts["UpperTorso"]
    Rh, ph = parts["Head"]
    for side in ("Left", "Right"):
        R, p = parts[f"{side}Hand"]
        rel = mx.mv(mx.tr(Rt), mx.sub(p, pt))
        head = mx.mv(mx.tr(Rh), mx.sub(p, ph))
        out[f"{side}Hand"] = {"torso": [round(x, 2) for x in mx.mv(C, rel)], "head": [round(x, 2) for x in mx.mv(C, head)],
                              "ground": round(mo.part_lowest_y(R, p, r15.PART_SIZES[f"{side}Hand"]) - ground, 2)}
        for part in ("LowerLeg", "Foot"):
            out[f"{side}{part}"] = {"ground": round(mo.part_lowest_y(*parts[side + part], r15.PART_SIZES[side + part]) - ground, 2)}
    return out


def _gap(p: V3, half: V3) -> float:
    """点到盒子表面的距离，盒子内为 0。"""
    return math.sqrt(sum(max(0.0, abs(x) - h) ** 2 for x, h in zip(p, half)))


CLEARANCE = {"Head": 0.4, "UpperTorso": 0.3}  # 手臂中心线到头/躯干表面的最小间距；手臂半粗约 0.5，方块体贴着胸口时允许陷一点


def pose_problems(pose: dict[str, V3], yaw: dict[str, float] | None = None) -> list[str]:
    c = keypose_candidate(pose, yaw)
    parts = mo.fk_frame(c, 0)
    out: list[str] = []
    if "Hips" in pose and not {"LeftLeg", "RightLeg"} <= set(pose):
        out.append("写了 Hips 朝向但没写 LeftLeg/RightLeg：腿会跟着骨盆一起歪，直立的腿写 [0, -1, 0]")
    for side in ("Left", "Right"):
        if f"{side}Shin" in pose and f"{side}Foot" not in pose:
            out.append(f"写了 {side}Shin 但没写 {side}Foot：脚会跟着小腿一起歪，平放写 {FOOT}")
        for seg in ("Hand", "LowerArm"):
            p = parts[side + seg][1]
            for body, name in (("Head", "头"), ("UpperTorso", "躯干")):
                R, b = parts[body]
                g = _gap(mx.mv(mx.tr(R), mx.sub(p, b)), [s / 2 for s in r15.PART_SIZES[body]])
                if g < CLEARANCE[body]:
                    out.append(f"{side}{seg} 插进{name}（表面间距 {g:.2f}，应 ≥ {CLEARANCE[body]}）")
    return out


def solve_arm(side: str, target: V3, pose: dict[str, V3] | None = None, yaw: dict[str, float] | None = None,
              space: str = "torso", elbow: V3 | None = None, straight: bool = False) -> tuple[dict[str, V3], float]:
    """手块中心放到 target，返回上臂/前臂朝向和剩余误差（stud）。pose 给出躯干和腿的朝向（不给就是站直）。
    space：torso = 躯干坐标 [左, 上, 前]，相对 UpperTorso 中心；ground = [左, 手底离地高度, 前]，水平方向相对髋。
    elbow：希望肘朝哪边（默认向下、略向外）。
    straight：整条手臂伸直指向目标（出拳命中帧）。R15 的肩关节偏在上臂内侧，手最远时肘反而是弯的，所以伸直要单独求。"""
    s = 1.0 if side == "Left" else -1.0
    elbow = mx.norm(elbow or [0.5 * s, -1.0, 0.0])
    base = {k: v for k, v in (pose or IDLE).items() if not k.startswith((f"{side}Arm", f"{side}ForeArm"))}

    def build(a: list[float]) -> dict[str, V3]:
        def d(t: float, p: float) -> V3:
            return [math.cos(p) * math.sin(t), math.sin(p), math.cos(p) * math.cos(t)]
        return {f"{side}Arm": d(a[0], a[1]), f"{side}ForeArm": d(a[0], a[1]) if straight else d(a[2], a[3])}

    # 躯干和腿不动，只重算这条手臂（整副骨架 FK 太慢）
    G = _bone_rots(base, yaw or {})
    parts = mo.fk_frame(keypose_candidate(base, yaw), 0)
    Rt, pt = parts["UpperTorso"]
    hip, ground = parts["LowerTorso"][1], _ground(parts)

    def hand(p: dict[str, V3]) -> V3:
        g = _bone_rots(p, yaw or {}, (f"{side}Arm", f"{side}ForeArm", f"{side}Hand"), G)
        R, pos = Rt, pt
        for part in (f"{side}UpperArm", f"{side}LowerArm", f"{side}Hand"):
            a0, a1 = r15.JOINT_OFFSETS[part]
            Rn = _part_rot(part, g)
            v0, v1 = mx.mv(R, a0), mx.mv(Rn, a1)
            pos, R = [pos[i] + v0[i] - v1[i] for i in range(3)], Rn
        if space == "torso":
            return mx.mv(C, mx.mv(mx.tr(Rt), mx.sub(pos, pt)))
        rel = mx.mv(C, mx.sub(pos, hip))
        return [rel[0], mo.part_lowest_y(R, pos, r15.PART_SIZES[f"{side}Hand"]) - ground, rel[2]]

    def cost(a: list[float]) -> tuple[float, float]:
        p = build(a)
        err = math.dist(hand(p), target)
        return err * err + 0.004 * (1 - mx.dot(p[f"{side}Arm"], elbow)), err

    best, best_c = [0.0] * 4, (9e9, 9e9)
    for t in (-2.0, -0.7, 0.7, 2.0):
        for t2 in (0.0,) if straight else (-1.5, 0.0, 1.5):
            a, step = [t, -0.7, t2, 0.0], 0.5
            c = cost(a)
            while step > 0.004:
                moved = False
                for i in range(2 if straight else 4):
                    for sg in (1, -1):
                        b = list(a)
                        b[i] += sg * step
                        cb = cost(b)
                        if cb[0] < c[0] - 1e-9:
                            a, c, moved = b, cb, True
                if not moved:
                    step /= 2
            if c[0] < best_c[0]:
                best, best_c = a, c
    return {k: [round(x, 2) for x in v] for k, v in build(best).items()}, round(best_c[1], 3)


def solve(pose: dict[str, V3], yaw: dict[str, float] | None = None, right: V3 | None = None,
          left: V3 | None = None, space: str = "torso", elbow: V3 | None = None) -> dict[str, Any]:
    """在 pose（缺的部分用站姿补）上解一只或两只手的位置，返回能直接写进 keypose 的完整姿势和检查结果。"""
    full = {**IDLE, **pose}
    err = {}
    for side, target in (("Right", right), ("Left", left)):
        if target:
            arm, err[side] = solve_arm(side, list(target), full, yaw, space, elbow)
            full.update(arm)
    out: dict[str, Any] = {"pose": full, "miss_stud": err, **measure(keypose_candidate(full, yaw)),
                           "problems": pose_problems(full, yaw)}
    out["problems"] += [f"{side} 手够不到目标，差 {e:.2f} stud：把目标移近，或让躯干前倾/转向"
                        for side, e in err.items() if e > 0.3]
    return out


def hand_torso(c: Candidate, side: str, f: int = 0) -> V3:
    parts = mo.fk_frame(c, f)
    R, p = parts["UpperTorso"]
    return mx.mv(C, mx.mv(mx.tr(R), mx.sub(parts[f"{side}Hand"][1], p)))


def _ground(parts: dict[str, tuple[mx.M3, V3]]) -> float:
    """撑地的最低点：脚和小腿（跪地时膝盖着地）。"""
    return min(mo.part_lowest_y(*parts[p], r15.PART_SIZES[p]) for p in
               ("LeftFoot", "RightFoot", "LeftLowerLeg", "RightLowerLeg"))


def hand_ground(c: Candidate, side: str, f: int = 0) -> V3:
    parts = mo.fk_frame(c, f)
    R, p = parts[f"{side}Hand"]
    rel = mx.mv(C, mx.sub(p, parts["LowerTorso"][1]))
    return [rel[0], mo.part_lowest_y(R, p, r15.PART_SIZES[f"{side}Hand"]) - _ground(parts), rel[2]]


def limb_dir(cand: Candidate, f: int, part: str) -> V3:
    """第 f 帧这节肢体的世界朝向 [左, 上, 前]。"""
    return mx.mv(C, mx.mv(mo.fk_frame(cand, f)[part][0], DOWN))


def reached(cand: Candidate, f: int, pose: dict[str, V3], yaw: dict[str, float] | None = None) -> dict[str, float]:
    """候选第 f 帧和 keypose 的差：每节手臂/腿的朝向差（度）。只报 spec 写了的骨骼。"""
    want = keypose_candidate(pose, yaw)
    inv = {b: p for p, b in mx.SOMA_BONE_MAP.items() if p in mx.SOMA_LIMB_DIR}
    out = {}
    for b in pose:
        if b in inv and b not in ("LeftHand", "RightHand"):
            d = mx.dot(limb_dir(want, 0, inv[b]), limb_dir(cand, f, inv[b]))
            out[b] = round(math.degrees(math.acos(max(-1.0, min(1.0, d)))), 1)
    return out


def spec_keyposes(spec: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """spec 里所有直接写朝向的 keypose（有 variants 就看 variants，否则看顶层），去掉重复的。"""
    from . import pose_goal

    k = pose_goal.compile_kimodo(spec.get("kimodo") or {})
    groups = [(v.get("label", f"variant{i}"), v.get("keyposes") or []) for i, v in enumerate(k.get("variants") or [])]
    out, seen = [], set()
    for label, kps in groups or [("", k.get("keyposes") or [])]:
        for kp in kps:
            key = repr((kp.get("frame"), kp.get("pose"), kp.get("yaw")))
            if isinstance(kp.get("pose"), dict) and key not in seen:
                seen.add(key)
                out.append((label, kp))
    return out


def check_spec(spec: dict[str, Any]) -> list[dict[str, Any]]:
    """每个 keypose 的落点和问题，出候选前看。"""
    rows = []
    for label, kp in spec_keyposes(spec):
        c = keypose_candidate(kp["pose"], kp.get("yaw"))
        solved = kp.get("solved") or {}
        rows.append({"variant": label, "frame": kp["frame"], **measure(c),
                     **{k: solved[k] for k in ("shift", "drop", "elbow_deg", "notes") if k in solved},
                     "problems": solved.get("problems", pose_problems(kp["pose"], kp.get("yaw")))})
    from .pose_goal import palm_hint

    hint = palm_hint(spec)
    if hint and rows:
        rows[0]["problems"] = [*rows[0]["problems"], hint]
    return rows
