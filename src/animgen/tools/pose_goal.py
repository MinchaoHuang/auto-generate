"""keypose 的目标点写法：spec 只写脚钉在哪、重心压在哪只脚、手到哪，这里用 IK 解成骨骼朝向。全部在 Mac 上算，不需要 PC 更新代码。

keypose 里用 "goal" 代替 "pose"（单位 stud；水平坐标 [左, 前]，原点是起始站姿的骨盆正下方）：
  {"frame": 26, "goal": {
    "feet": {"Left": [0.7, 1.1], "Right": [-0.6, -0.7]},   脚块中心落点；不写就是站姿的位置。第三个数是离地高度
    "foot_yaw": {"Right": -35}, "heel": {"Right": 35},       脚尖朝向（正数向左）、脚跟抬起的角度
    "weight": 0.7,                                           压在左脚上的重量，0–1；骨盆放在两脚连线的对应位置
    "pelvis": [0.1, 0.5], "drop": 0.3,                       或者直接写骨盆落点；drop 是比站直低多少，腿够不到会自动再降
    "hands": {"Right": [-0.2, 3.6, 2.4]}, "space": "world",  手块中心 [左, 手底离地高度, 前]；space = torso 时同 pose solve，也可以按手分开写 {"Left": "torso"}
    "elbow": [-1, 0, 0], "straight": ["Right"],              肘朝哪边；哪只手臂要完全伸直指向目标（出拳命中帧用）
    "palms": {"Left": "up", "Right": "up"},                  手心朝哪：up / down / in / out / front / back，或 [左, 上, 前]；直接写 pose 的 keypose 放在外层
    "pose": {"Chest": [...]}, "yaw": {"Hips": 30, "Chest": 20}}}   躯干和头；写了某条腿的朝向就不解那条腿（跪地、踢腿）
手够不到而且没写 Chest 时，会自动加一点前倾和转胸（写在结果的 notes 里）。

骨盆位移怎么到成品里：PC 现在的代码把每个约束帧的骨盆水平位置钉在原点，所以发过去的是“脚相对骨盆”的正确姿势；
生成回来后 `anchor` 按踩地脚的目标点把整个人平移回去，重心就真的往前走了，踩地脚用腿 IK 钉住（`lock_feet`），
迈步时会抬脚。
PC 更新到支持 root_dz 之后，也不用改 spec。
"""

from __future__ import annotations

import copy
import json
import math
from functools import lru_cache
from typing import Any

from .. import r15
from ..datatypes import Candidate
from . import mixamo as mx
from . import motion_ops as mo
from . import pose_check as pc

V3 = list[float]
SIDES = ("Left", "Right")
UPPER, LOWER = 0.4714 + 0.4493, 0.4132 + 0.5965  # 髋到膝、膝到踝，见 r15.JOINT_OFFSETS
MAX_LEG = 0.999 * (UPPER + LOWER)
ARM_REACH = 1.75


def _parts(pose: dict[str, V3], yaw: dict[str, float]) -> dict[str, Any]:
    return mo.fk_frame(pc.keypose_candidate(pose, yaw), 0)


def _low(parts: dict[str, Any], part: str) -> float:
    return mo.part_lowest_y(*parts[part], r15.PART_SIZES[part])


@lru_cache(maxsize=1)
def stand() -> dict[str, Any]:
    """站姿：骨盆中心离地高度、两脚中心的 [左, 前]。"""
    p = _parts(pc.IDLE, {})
    hip = p["LowerTorso"][1]
    return {"height": hip[1] - pc._ground(p),
            "feet": {s: [-(p[f"{s}Foot"][1][0] - hip[0]), -(p[f"{s}Foot"][1][2] - hip[2])] for s in SIDES}}


def _joint(parts: dict[str, Any], part: str) -> V3:
    """这个部件和父部件相连的关节位置。"""
    R, p = parts[r15.PARENT[part]]
    v = mx.mv(R, r15.JOINT_OFFSETS[part][0])
    return [p[i] + v[i] for i in range(3)]


def _two_bone(d: V3, bend: V3, l1: float = UPPER, l2: float = LOWER) -> tuple[V3, V3, float]:
    """从髋到踝的向量 d，膝盖朝 bend 弯：返回大腿、小腿朝向和够不到的距离。l1、l2 是两段骨头的长度，默认是腿。"""
    full = math.sqrt(mx.dot(d, d))
    n = min(max(full, abs(l1 - l2) + 0.05), 0.999 * (l1 + l2))
    u = mx.norm(d)
    b = [bend[i] - mx.dot(bend, u) * u[i] for i in range(3)]
    b = mx.norm(b) if mx.dot(b, b) > 1e-6 else [0.0, 0.0, 1.0]
    ca = (l1 ** 2 + n ** 2 - l2 ** 2) / (2 * l1 * n)
    ca = max(-1.0, min(1.0, ca))
    sa = math.sqrt(1 - ca * ca)
    thigh = [ca * u[i] + sa * b[i] for i in range(3)]
    shin = mx.norm([u[i] * n - thigh[i] * l1 for i in range(3)])
    return thigh, shin, abs(full - n)


def _foot_dir(yaw: float, heel: float) -> V3:
    e = math.atan2(pc.FOOT[1], pc.FOOT[2]) - math.radians(heel)
    y = math.radians(yaw)
    return [math.cos(e) * math.sin(y), math.sin(e), math.cos(e) * math.cos(y)]


def _solve_legs(pose: dict[str, V3], yaw: dict[str, float], g: dict[str, Any], feet: dict[str, V3], pelvis: V3,
                height: float, sides: list[str]) -> tuple[dict[str, V3], dict[str, float]]:
    out, miss = dict(pose), {}
    for s in sides:
        fy, heel = float((g.get("foot_yaw") or {}).get(s, 0.0)), float((g.get("heel") or {}).get(s, 0.0))
        t = feet[s]
        want = [t[0] - pelvis[0], (t[2] if len(t) > 2 else 0.0) - height, t[1] - pelvis[1]]  # 脚底 y，相对骨盆
        bend = [math.sin(math.radians(fy)), 0.0, math.cos(math.radians(fy))]
        out[f"{s}Foot"] = _foot_dir(fy, heel)
        aim = [want[0], want[1] + 0.262, want[2]]  # 踝关节的初值
        err = 0.0
        for _ in range(5):  # 脚块中心和踝关节差一小段，按 FK 结果修正几次
            parts = _parts(out, yaw)
            hip = parts["LowerTorso"][1]
            j = mx.mv(pc.C, mx.sub(_joint(parts, f"{s}UpperLeg"), hip))
            out[f"{s}Leg"], out[f"{s}Shin"], _ = _two_bone([aim[i] - j[i] for i in range(3)], bend)
            parts = _parts(out, yaw)
            c = mx.mv(pc.C, mx.sub(parts[f"{s}Foot"][1], hip))
            got = [c[0], _low(parts, f"{s}Foot") - hip[1], c[2]]
            err = math.dist(got, want)
            if err < 0.01:
                break
            aim = [aim[i] + want[i] - got[i] for i in range(3)]
        miss[s] = round(err, 3)
    return out, miss


def _help_reach(pose: dict[str, V3], yaw: dict[str, float], hands: dict[str, V3], pelvis: V3, height: float) -> tuple[V3, float]:
    """手离肩太远时，找最小的前倾和转胸，让肩膀够得到。返回 Chest 朝向和要加的转角。"""
    best, arg = 9e9, ([0.0, 1.0, 0.02], 0.0)
    for lean in (0.02, 0.15, 0.3, 0.45, 0.6, 0.8):
        for dy in (0, -10, 10, -20, 20, -30, 30, -40, 40):
            p, y = {**pose, "Chest": [0.0, 1.0, lean]}, {**yaw, "Chest": yaw.get("Chest", 0.0) + dy}
            parts = _parts(p, y)
            hip = parts["LowerTorso"][1]
            far = 0.0
            for s, t in hands.items():
                sh = mx.mv(pc.C, mx.sub(_joint(parts, f"{s}UpperArm"), hip))
                far += max(0.0, math.dist(sh, [t[0] - pelvis[0], t[1] + 0.2 - height, t[2] - pelvis[1]]) - ARM_REACH)
            cost = 10 * far + lean * 0.5 + abs(dy) / 80
            if cost < best:
                best, arg = cost, ([0.0, 1.0, lean], float(dy))
    return arg


def solve_goal(g: dict[str, Any]) -> dict[str, Any]:
    """目标点 → {"pose", "yaw", "shift": 骨盆 [左, 前], "plant": {脚: [左, 前]}, "miss", "notes", "problems"}。"""
    st = stand()
    pose: dict[str, V3] = {**pc.IDLE, **copy.deepcopy(g.get("pose") or {})}
    yaw = {k: float(v) for k, v in (g.get("yaw") or {}).items()}
    feet = {s: [float(x) for x in (g.get("feet") or {}).get(s, st["feet"][s])] for s in SIDES}
    fixed = [s for s in SIDES if f"{s}Leg" in (g.get("pose") or {})]  # 直接给了朝向的腿
    free = [s for s in SIDES if s not in fixed]
    for s in free:
        pose.setdefault(f"{s}Leg", [0.0, -1.0, 0.0])
        pose.setdefault(f"{s}Shin", [0.0, -1.0, 0.0])
    pose.setdefault("Hips", [0.0, 1.0, 0.0])
    notes: list[str] = []

    if g.get("pelvis") is not None:
        pelvis = [float(x) for x in g["pelvis"][:2]]
    else:
        w = float(g.get("weight", 0.5))
        pelvis = [w * feet["Left"][i] + (1 - w) * feet["Right"][i] for i in range(2)]
    drop = float(g.get("drop", 0.0))
    if fixed and len(fixed) < 2 and "drop" not in g:  # 一条腿跪地等：高度由那条腿决定
        p = _parts(pose, yaw)
        s = fixed[0]
        low = min(_low(p, f"{s}LowerLeg"), _low(p, f"{s}Foot"))
        if g.get("kneel") == s:
            drop = st["height"] - (p["LowerTorso"][1][1] - low)
    asked = drop
    if free:
        while drop < 1.8:  # 腿够不到就把骨盆再放低
            # 直接按真解出来的脚踝看够不够得到。按脚块中心估会把抬脚跟的后腿算远，骨盆多压下去、后膝跪得很深
            ok = max(_solve_legs(pose, yaw, g, feet, pelvis, st["height"] - drop, free)[1].values()) <= 0.03
            if ok:
                break
            drop += 0.02
        if drop > asked + 0.03:
            notes.append(f"腿够不到，骨盆自动降低到 {drop:.2f} stud")
    height = st["height"] - drop
    pose, miss = _solve_legs(pose, yaw, g, feet, pelvis, height, free)

    hands = {s: [float(x) for x in v] for s, v in (g.get("hands") or {}).items()}
    sp = g.get("space", "world")
    spaces = {s: sp.get(s, "world") if isinstance(sp, dict) else sp for s in hands}
    world = {s: t for s, t in hands.items() if spaces[s] == "world"}
    if world and "Chest" not in (g.get("pose") or {}):
        chest, dy = _help_reach(pose, yaw, world, pelvis, height)
        pose["Chest"] = chest
        if dy:
            yaw["Chest"] = yaw.get("Chest", 0.0) + dy
            yaw["Head"] = yaw.get("Head", 0.0) - dy
        if dy or chest[2] > 0.02:
            notes.append(f"为了让手够到，胸前倾 {chest[2]}、转 {dy:.0f}°")
    elbow = g.get("elbow")
    elbows: dict[str, int] = {}  # 肘角，180 = 手臂伸直；出拳命中帧看这个数
    for s, t in hands.items():
        space = spaces[s]
        tgt = t if space == "torso" else [t[0] - pelvis[0], t[1], t[2] - pelvis[1]]
        e = elbow.get(s) if isinstance(elbow, dict) else elbow
        arm, miss[f"{s}Hand"] = pc.solve_arm(s, tgt, pose, yaw, "torso" if space == "torso" else "ground", e,
                                              straight=s in (g.get("straight") or []))
        pose.update(arm)
        bend = math.degrees(math.acos(max(-1.0, min(1.0, mx.dot(mx.norm(arm[f"{s}Arm"]), mx.norm(arm[f"{s}ForeArm"]))))))
        elbows[s] = round(180 - bend)
    pose = {k: [round(x, 3) for x in v] for k, v in pose.items()}
    problems = pc.pose_problems(pose, yaw)
    problems += [f"{k} 离目标差 {v:.2f} stud" for k, v in miss.items() if v > (0.35 if "Hand" in k else 0.08)]
    plant = {s: feet[s][:2] for s in free if (feet[s][2] if len(feet[s]) > 2 else 0.0) < 0.02} if not g.get("air") else {}
    return {"pose": pose, "yaw": yaw, "shift": [round(x, 3) for x in pelvis], "plant": plant,
            "drop": round(drop, 3), "elbow_deg": elbows, "miss": miss, "notes": notes, "problems": problems}


PALMS = {"up": [0.0, 1.0, 0.0], "down": [0.0, -1.0, 0.0], "front": [0.0, 0.0, 1.0], "back": [0.0, 0.0, -1.0]}


def palm_dir(side: str, want: Any) -> V3:
    """手心朝向的写法 → [左, 上, 前] 单位向量。in / out 是朝身体中线 / 朝外。"""
    if isinstance(want, str):
        if want in ("in", "out"):
            return [(-1.0 if side == "Left" else 1.0) * (1.0 if want == "in" else -1.0), 0.0, 0.0]
        if want not in PALMS:
            raise ValueError(f"palms 只能写 {', '.join([*PALMS, 'in', 'out'])} 或 [左, 上, 前]：{want!r}")
        return PALMS[want]
    return mx.norm([float(x) for x in want])


def _palms(kp: dict[str, Any]) -> dict[str, V3]:
    raw = (kp.get("goal") or {}).get("palms") or kp.get("palms") or {}
    return {s: palm_dir(s, v) for s, v in raw.items()}


def palm_now(parts: dict[str, Any], side: str) -> V3:
    """手心现在朝哪（Roblox 世界坐标）：R15 手臂垂下时手心朝身体。"""
    sg = 1.0 if side == "Left" else -1.0
    return [r[0] * sg for r in parts[f"{side}Hand"][0]]


def _about(u: V3, a: float) -> mx.M3:
    """绕单位向量 u 转 a 弧度。"""
    c, s = math.cos(a), math.sin(a)
    x, y, z = u
    return [[c + x * x * (1 - c), x * y * (1 - c) - z * s, x * z * (1 - c) + y * s],
            [y * x * (1 - c) + z * s, c + y * y * (1 - c), y * z * (1 - c) - x * s],
            [z * x * (1 - c) - y * s, z * y * (1 - c) + x * s, c + z * z * (1 - c)]]


def _twist(axis: V3, have: V3, want: V3) -> tuple[float, float]:
    """绕前臂轴转多少度能让手心最接近 want，以及这个答案有多可靠（want 和前臂平行时转也没用，趋近 0）。"""
    a, b = ([v[i] - axis[i] * mx.dot(v, axis) for i in range(3)] for v in (have, want))
    trust = math.sqrt(mx.dot(b, b))
    if trust < 1e-3 or mx.dot(a, a) < 1e-6:
        return 0.0, 0.0
    return math.degrees(math.atan2(mx.dot(axis, mx.cross(a, b)), mx.dot(a, b))), min(1.0, max(0.0, (trust - 0.2) / 0.3))


FOREARM_SHARE = 0.6  # 转手心时前臂分担的比例，其余由手腕转，免得手腕拧成麻花


def aim_palms(cand: Candidate, kps: list[dict[str, Any]], ease: int = 8) -> dict[str, int]:
    """写了 palms 的关键帧，绕前臂轴把手心转到要求的方向；相邻两个都写了就中间一直保持，两头 ease 帧内放开。
    只转前臂和手，手的位置不变。返回每只手改了几帧。原地修改。"""
    out: dict[str, int] = {}
    kps = sorted((k for k in kps if k["frame"] < cand.frames), key=lambda k: k["frame"])
    for s in SIDES:
        marks = [(k["frame"], _palms(k).get(s)) for k in kps]
        want: list[tuple[V3, float] | None] = [None] * cand.frames
        for f, d in marks:
            if d:
                want[f] = (d, 1.0)
        for (f0, d0), (f1, d1) in zip(marks, marks[1:]):
            for f in range(f0 + 1, f1):
                t = (f - f0) / (f1 - f0)
                if d0 and d1:
                    mid = [d0[i] * (1 - t) + d1[i] * t for i in range(3)]
                    want[f] = (mx.norm(mid) if mx.dot(mid, mid) > 0.05 else (d0 if t < 0.5 else d1), 1.0)
                elif d0 and f - f0 < ease:
                    want[f] = (d0, 1 - (f - f0) / min(ease, f1 - f0))
                elif d1 and f1 - f < ease:
                    want[f] = (d1, 1 - (f1 - f) / min(ease, f1 - f0))
        if marks and marks[-1][1]:
            for f in range(marks[-1][0] + 1, min(cand.frames, marks[-1][0] + ease)):
                want[f] = (marks[-1][1], 1 - (f - marks[-1][0]) / ease)
        fk = {f: mo.fk_frame(cand, f) for f in range(cand.frames) if want[f]}
        turn: dict[int, tuple[float, float]] = {}
        for f, parts in fk.items():
            axis = mx.norm(mx.sub(_joint(parts, f"{s}Hand"), _joint(parts, f"{s}LowerArm")))
            turn[f] = _twist(axis, palm_now(parts, s), mx.mv(pc.C, want[f][0]))
        for span in mo.true_spans([f in turn for f in range(cand.frames)]):
            # 从关键帧往两边展开角度，免得在 ±180° 处忽然反着转
            mid = next(f for f in range(span[0], span[1] + 1) if want[f][1] == 1.0)
            deg = {mid: turn[mid][0]}
            for r in (range(mid + 1, span[1] + 1), range(mid - 1, span[0] - 1, -1)):
                prev = deg[mid]
                for f in r:
                    prev = deg[f] = prev + (turn[f][0] - prev + 180) % 360 - 180
            for f, d in deg.items():
                w = want[f][1]
                a = math.radians(d * w * w * (3 - 2 * w) * turn[f][1])
                parts = fk[f]
                axis = mx.norm(mx.sub(_joint(parts, f"{s}Hand"), _joint(parts, f"{s}LowerArm")))
                Rl = mx.mul(_about(axis, a * FOREARM_SHARE), parts[f"{s}LowerArm"][0])
                Rh = mx.mul(_about(axis, a), parts[f"{s}Hand"][0])
                for part, x, y in ((f"{s}LowerArm", parts[f"{s}UpperArm"][0], Rl), (f"{s}Hand", Rl, Rh)):
                    cand.rotations[part][f] = [round(v, 5) for v in mx.euler_xyz(mx.mul(mx.tr(x), y))]
            out[s] = out.get(s, 0) + span[1] - span[0] + 1
    if out:
        cand.meta["palms_aimed"] = out
    return out


def palm_hint(spec: dict[str, Any]) -> str | None:
    """描述里说了手心朝哪、关键姿势却没写 palms：约束会按默认朝向把手心压反，提醒补上。"""
    text = f"{spec.get('request', '')} {spec.get('text', '')} {json.dumps(spec.get('kimodo') or {}, ensure_ascii=False)}".lower()
    k = spec.get("kimodo") or {}
    kps = [kp for v in [k, *(k.get("variants") or [])] for kp in v.get("keyposes") or []]
    if not any(isinstance(kp.get("goal") or kp.get("pose"), dict) for kp in kps) or any(_palms(kp) for kp in kps):
        return None
    if any(x in text for x in ("手心", "掌心", "摊手", "一摊", "palm")):
        return "描述提到手心朝向，但没有一个 keypose 写 palms：在手的姿势那几帧加 \"palms\": {\"Left\": \"up\", \"Right\": \"up\"}"
    return None


@lru_cache(maxsize=512)
def _solve_cached(key: str) -> str:
    return json.dumps(solve_goal(json.loads(key)))


def compile_keyposes(kps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """把写了 goal 的 keypose 换成 PC 认识的 pose / yaw，goal 和解出来的 shift、plant 留着给 anchor 用。"""
    out = []
    for kp in kps:
        if isinstance(kp.get("goal"), dict):
            r = json.loads(_solve_cached(json.dumps(kp["goal"], sort_keys=True)))
            kp = {**kp, "pose": r["pose"], "yaw": r["yaw"], "solved": {k: r[k] for k in ("shift", "plant", "drop", "elbow_deg", "notes", "problems")}}
            if kp["goal"].get("air"):
                kp["root_dy"] = float(kp["goal"]["air"])
        out.append(kp)
    return out


def has_goals(kimodo: dict[str, Any]) -> bool:
    return any("goal" in kp for v in [kimodo, *(kimodo.get("variants") or [])] for kp in v.get("keyposes") or [])


def compile_kimodo(kimodo: dict[str, Any]) -> dict[str, Any]:
    if not has_goals(kimodo):
        return kimodo
    k = dict(kimodo)
    if k.get("keyposes"):
        k["keyposes"] = compile_keyposes(k["keyposes"])
    if k.get("variants"):
        k["variants"] = [{**v, "keyposes": compile_keyposes(v["keyposes"])} if v.get("keyposes") else v for v in k["variants"]]
    return k


def variant_keyposes(kimodo: dict[str, Any], label: str | None) -> list[dict[str, Any]]:
    for v in kimodo.get("variants") or []:
        if v.get("label") == label and "keyposes" in v:
            return v["keyposes"]
    return kimodo.get("keyposes") or []


def anchor(cand: Candidate, keyposes: list[dict[str, Any]], smooth: int = 2) -> Candidate:
    """按目标点把整个人水平平移：两个相邻关键帧里同一只脚踩在同一处，中间就让这只脚不动；
    没有共同踩地脚的区间（迈步、腾空）在两端的骨盆目标之间平滑过渡。原地修改。"""
    # 直接写 pose 的关键帧（比如腾空）不知道哪只脚踩地，当作没有踩地脚；idle 两脚都踩地
    kps = sorted((k if k.get("solved") or k.get("pose") == "idle" else {**k, "solved": {"shift": [0.0, 0.0], "plant": {}}}
                  for k in keyposes), key=lambda k: k["frame"])
    kps = [k for k in kps if k["frame"] < cand.frames]
    if not any(k.get("goal") for k in kps):
        return cand
    st = stand()["feet"]
    info = [(k["frame"], (k.get("solved") or {}).get("shift", [0.0, 0.0]), (k.get("solved") or {}).get("plant", st)) for k in kps]
    hip0 = r15.JOINT_OFFSETS["LowerTorso"]
    fk = [mo.fk_frame(cand, f) for f in range(cand.frames)]
    foot = [{s: [-p[f"{s}Foot"][1][0], -p[f"{s}Foot"][1][2]] for s in SIDES} for p in fk]
    cur = [[-r[0] - hip0[0][0], -r[2] - hip0[0][2]] for r in cand.root]
    pin: list[list[float] | None] = [None] * cand.frames

    def need(f: int, plant: dict[str, list[float]]) -> list[float]:
        return [sum(t[i] - foot[f][s][i] for s, t in plant.items()) / len(plant) for i in range(2)]

    for f, shift, plant in info:  # 关键帧：有踩地脚按脚，没有按骨盆
        pin[f] = need(f, plant) if plant else [shift[i] - cur[f][i] for i in range(2)]
    for (f0, s0, p0), (f1, s1, p1) in zip(info, info[1:]):
        same = {s: p0[s] for s in p0 if s in p1 and math.dist(p0[s], p1[s]) < 0.05}
        d0, d1 = pin[f0], pin[f1]
        for f in range(f0 + 1, f1):
            t = (f - f0) / (f1 - f0)
            t = t * t * (3 - 2 * t)
            if same:
                a, e0, e1 = need(f, same), need(f0, same), need(f1, same)
                pin[f] = [a[i] + (d0[i] - e0[i]) * (1 - t) + (d1[i] - e1[i]) * t for i in range(2)]
            else:
                pin[f] = [(cur[f0][i] + d0[i]) * (1 - t) + (cur[f1][i] + d1[i]) * t - cur[f][i] for i in range(2)]
    first, last = info[0][0], info[-1][0]
    for f in range(cand.frames):
        pin[f] = pin[f] or pin[first if f < first else last]
    for f in range(cand.frames):
        w = pin[max(0, f - smooth):f + smooth + 1]
        d = [sum(x[i] for x in w) / len(w) for i in range(2)]
        cand.root[f] = [round(cand.root[f][0] - d[0], 4), cand.root[f][1], round(cand.root[f][2] - d[1], 4)]
    sweep_kicks(cand, kps)
    held = settle_holds(cand, kps)
    if held:
        cand.meta["moving_holds"] = held
    hit = next((k["frame"] for k in kps if k.get("hit")), None)
    if hit is not None:
        cand.meta["strike_at"] = hit  # 命中帧，评审图和力度卡按它找出手窗口
    locked = lock_feet(cand, kps)
    if locked:
        cand.meta["feet_locked"] = locked
    cand.foot_pos = mo.compute_feet(cand)
    xs = [[-r[0], -r[2]] for r in cand.root]
    cand.meta["anchored"] = {"pelvis_forward_max": round(max(x[1] for x in xs), 2), "pelvis_forward_min": round(min(x[1] for x in xs), 2)}
    return cand


HOLD_JOINTS = {"UpperTorso": (0.35, 5.0), "Head": (0.3, 4.0), "LeftUpperArm": (0.35, 9.0), "RightUpperArm": (0.35, 9.0)}  # 冲过头的比例、上限（度）


def settle_holds(cand: Candidate, kps: list[dict[str, Any]], min_len: int = 6) -> list[list[int]]:
    """定格不冻住：同一个目标连写几遍的区间，约束会让全身一动不动（评审说像卡住）。开头按进来的方向冲过一点再收回，
    之后身体慢慢往下沉、胸口慢慢往前压，结束后 8 帧里还回去。只动上身和骨盆高度，脚由 lock_feet 接回地面。返回 [起, 止] 帧。"""
    runs: list[list[Any]] = []
    for k in kps:
        if runs and k.get("goal") and k["goal"] == runs[-1][2]:
            runs[-1][1] = k["frame"]
        else:
            runs.append([k["frame"], k["frame"], k.get("goal")])
    out = []
    g_y = mo.ground_y()
    for a, b, g in runs:
        if not g or b - a < min_len or a < 3:
            continue
        kneel = bool(g.get("kneel"))
        low = {s: mo.fk_frame(cand, a)[f"{s}Hand"][1][1] - g_y < 0.8 for s in SIDES}  # 手撑地、砸在地上的不要再往下冲
        step = {}
        for j, (k, cap) in HOLD_JOINTS.items():
            q0, q1 = (mo.m_to_q(mo.euler_m(cand.rotations[j][f])) for f in (a - 3, a))
            ang = math.degrees(mo.angle_between(mo.q_to_m(q0), mo.q_to_m(q1)))
            d = mx.mul(mx.tr(mo.q_to_m(q0)), mo.q_to_m(q1))
            step[j] = (mo.m_to_q(d), min(k, cap / ang) if ang > 1.0 else 0.0)
        still = (1.0, 0.0, 0.0, 0.0)
        planted = [s for s in SIDES if low[s]]
        # 砸到最低的那一帧手在哪，整个定格就撑在哪（生成的手会慢慢飘起来）
        spot = {}
        for s in planted:
            m0 = min(range(a, min(b, a + 5) + 1), key=lambda f: _low(mo.fk_frame(cand, f), f"{s}Hand"))
            p0 = mo.fk_frame(cand, m0)
            spot[s] = (m0, _joint(p0, f"{s}Hand"), max(0.0, _low(p0, f"{s}Hand") - g_y))
        for f in range(a, min(cand.frames - 1, b + 8) + 1):
            t = f - a
            end = max(0.0, min(1.0, (b + 2 - f) / 5))
            over = (t / 3) * math.exp(1 - t / 3) * end
            u = min(1.0, t / (b - a))
            back = max(0.0, min(1.0, (b + 8 - f) / 8))
            sink = u * u * (3 - 2 * u) * back * back * (3 - 2 * back)
            wrist = {s: _joint(mo.fk_frame(cand, f), f"{s}Hand") for s in planted}
            for j, (dq, k) in step.items():
                if j == "UpperTorso" or not (j[:4] == "Left" and low["Left"] or j[:5] == "Right" and low["Right"]):
                    m = mx.mul(mo.euler_m(cand.rotations[j][f]), mo.q_to_m(mo.slerp(still, dq, k * over)))
                else:
                    m = mo.euler_m(cand.rotations[j][f])
                if j == "UpperTorso":
                    # 手撑地时：砸完胸口往下压一下再弹回来，不往上抬（手臂是直的，一抬手就离地）；没撑地时慢慢往前压
                    lean = 3.0 * sink if not planted else 6.0 * math.exp(-t / 6) * (1 - math.cos(2 * math.pi * t / 11)) * end + 6.0 * min(1.0, t / 5) * back
                    p = -math.radians(lean)
                    m = mx.mul([[1.0, 0.0, 0.0], [0.0, math.cos(p), -math.sin(p)], [0.0, math.sin(p), math.cos(p)]], m)
                cand.rotations[j][f] = [round(x, 5) for x in mx.euler_xyz(m)]
            if not kneel:
                cand.root[f][1] = round(cand.root[f][1] - 0.06 * sink - 0.05 * over, 4)
            for s in planted:
                m0, at, gap = spot[s]
                k = 0.0 if f < m0 else back * back * (3 - 2 * back)
                _pin_hand(cand, f, s, [wrist[s][i] + (at[i] - (gap if i == 1 else 0.0) - wrist[s][i]) * k for i in range(3)])
        out.append([a, b])
    return out


def sweep_kicks(cand: Candidate, kps: list[dict[str, Any]], before: float = 14.0, after: float = 22.0, out: int = 7) -> None:
    """转身踢的命中帧连写两遍，腿会停在正前方不动（评审说没有横扫）。让伸直的腿顺着转身方向扫过目标再收：
    命中前落后 before 度，定格结束时扫过 after 度，之后 out 帧里还回去。只对转身（骨盆转过 60° 以上）的踢腿生效。"""
    for (p, k0, k1) in zip(kps, kps[1:], kps[2:]):
        g = k0.get("goal")
        if not g or g != k1.get("goal"):
            continue
        turn = float((g.get("yaw") or {}).get("Hips", 0)) - float(((p.get("goal") or {}).get("yaw") or {}).get("Hips", 0))
        if abs(turn) < 60:
            continue
        a, b = k0["frame"] - 2, k1["frame"] + 1
        for s in SIDES:
            leg = (g.get("pose") or {}).get(f"{s}Leg")
            if not leg or leg[1] < -0.5:
                continue
            lead = 4  # 进来时先慢慢落后
            for f in range(max(1, a - lead), min(cand.frames - 1, b + out) + 1):
                if f < a:
                    ang = -before * (f - a + lead) / lead
                elif f <= b:
                    ang = -before + (before + after) * (f - a) / (b - a)
                else:
                    t = (f - b) / out
                    ang = after * (1 - t * t * (3 - 2 * t))
                parts = mo.fk_frame(cand, f)
                R = mx.mul(pc._yaw(math.copysign(ang, turn) if ang >= 0 else -math.copysign(-ang, turn)), parts[f"{s}UpperLeg"][0])
                cand.rotations[f"{s}UpperLeg"][f] = [round(x, 5) for x in mx.euler_xyz(mx.mul(mx.tr(parts["LowerTorso"][0]), R))]


def tuck_feet(cand: Candidate, smooth: int = 3) -> dict[str, int]:
    """一只脚踩着地、另一只脚戳进地里（转身踢起腿、收腿时常见）：弯那条腿把脚提上来，不抬整个人，
    否则支撑脚会跟着离地飘起来。在 ground_fix 之前跑，返回每只脚改了几帧。"""
    n, g = cand.frames, mo.ground_y()
    low = {s: [_low(p, f"{s}Foot") - g for p in (mo.fk_frame(cand, f) for f in range(n))] for s in SIDES}
    out = {}
    for s, o in (SIDES, SIDES[::-1]):
        need = [-low[s][f] if low[s][f] < -0.02 and low[o][f] > low[s][f] + 0.03 else 0.0 for f in range(n)]
        if not any(need):
            continue
        top = [max(need[max(0, f - smooth):f + smooth + 1]) for f in range(n)]
        lift = [sum(top[max(0, f - smooth):f + smooth + 1]) / len(top[max(0, f - smooth):f + smooth + 1]) for f in range(n)]
        legs = [f"{s}{x}" for x in ("UpperLeg", "LowerLeg", "Foot")]
        keep = {j: [list(r) for r in cand.rotations[j]] for j in legs}

        def jump() -> list[float]:
            return [max(math.degrees(mo.angle_between(mo.euler_m(tr[f - 1]), mo.euler_m(tr[f]))) for f in range(1, n))
                    for tr in (cand.rotations[j] for j in legs)]

        before = jump()
        for f in range(n):
            d = max(lift[f], need[f])
            if d > 0.005:
                a = _joint(mo.fk_frame(cand, f), f"{s}Foot")
                _pin_hand(cand, f, s, [a[0], a[1] + d, a[2]], ("UpperLeg", "LowerLeg", "Foot"))
        if any(x > max(m, y) for x, y, m in zip(jump(), before, (43.0, 70.0, 43.0))):  # 弯腿弯出了单帧跳变，不如抬整个人
            cand.rotations.update(keep)
            continue
        out[s] = sum(1 for x in need if x)
    if out:
        cand.foot_pos = mo.compute_feet(cand)
    return out


def late_landing(cand: Candidate, high: float = 0.6) -> dict[str, list[int]]:
    """踢完收腿：脚先贴了地再拖到落点，看着像滑步。另一只脚踩着地时，把这只脚的下落拉长，走到落点才踩实。"""
    n, g = cand.frames, mo.ground_y()
    fk = [mo.fk_frame(cand, f) for f in range(n)]
    out: dict[str, list[int]] = {}
    for s, o in (SIDES, SIDES[::-1]):
        low = [_low(p, f"{s}Foot") - g for p in fk]
        pos = [_joint(p, f"{s}Foot") for p in fk]
        f = 1
        while f < n:
            if not (low[f] < 0.2 <= low[f - 1]) or max(low[max(0, f - 8):f]) < high:
                f += 1
                continue
            end = f  # 落点：之后水平方向基本不动
            while end + 1 < n and end < f + 10 and math.dist(pos[end][::2], pos[end + 1][::2]) * cand.fps > 1.5:
                end += 1
            a = f
            while a > 0 and low[a] < 0.45:
                a -= 1
            if math.dist(pos[f][::2], pos[end][::2]) > 0.3 and all(_low(fk[i], f"{o}Foot") - g < 0.3 for i in range(a, end + 1)):
                for i in range(a + 1, end):
                    t = (i - a) / (end - a)
                    d = low[a] * (1 - t * t * (3 - 2 * t)) - low[i]
                    if d > 0.01:
                        _pin_hand(cand, i, s, [pos[i][0], pos[i][1] + d, pos[i][2]], ("UpperLeg", "LowerLeg", "Foot"))
                out[s] = [a, end]
            f = end + 1
    if out:
        cand.foot_pos = mo.compute_feet(cand)
    return out


def _pin_hand(cand: Candidate, f: int, s: str, wrist: V3, limb: tuple[str, str, str] = ("UpperArm", "LowerArm", "Hand")) -> None:
    """躯干动了以后，用手臂 IK 把手腕放回原来的位置，手的朝向不变。limb 换成腿就是移脚踝。"""
    parts = mo.fk_frame(cand, f)
    up, lo, hd = (s + x for x in limb)
    base = r15.PARENT[up]
    sh, el, wr = _joint(parts, up), _joint(parts, lo), _joint(parts, hd)
    axis = mx.norm(mx.sub(wrist, sh))
    bend = mx.sub(el, [sh[i] + axis[i] * mx.dot(mx.sub(el, sh), axis) for i in range(3)])
    if up.endswith("Leg"):  # 腿几乎伸直时膝盖方向不可靠，偏向脚尖那边
        bend = [bend[i] - 0.1 * parts[hd][0][i][2] for i in range(3)]
    a, b, _ = _two_bone(mx.sub(wrist, sh), bend, math.dist(sh, el), math.dist(el, wr))
    Ru = mx.mul(mx.align(mx.norm(mx.sub(el, sh)), a), parts[up][0])
    Rl = mx.mul(mx.align(mx.norm(mx.sub(wr, el)), b), parts[lo][0])
    for part, x, y in ((up, parts[base][0], Ru), (lo, Ru, Rl), (hd, Rl, parts[hd][0])):
        cand.rotations[part][f] = [round(v, 5) for v in mx.euler_xyz(mx.mul(mx.tr(x), y))]


def _foot_rot(yaw: float, heel: float) -> mx.M3:
    """脚块的世界旋转（Roblox 坐标）：先抬脚跟，再转脚尖。"""
    a = -math.radians(heel)
    pitch = [[1.0, 0.0, 0.0], [0.0, math.cos(a), -math.sin(a)], [0.0, math.sin(a), math.cos(a)]]
    return mx.mul(pc._yaw(yaw), pitch)


def step_lift(dist: float) -> float:
    """迈一步抬脚多高（stud）。小碎步也要离地，不然看着是贴地拖过去。"""
    return min(0.35, 0.1 + 0.2 * dist)


def lock_feet(cand: Candidate, kps: list[dict[str, Any]], ease: int = 4) -> dict[str, int]:
    """相邻关键帧里都踩地的脚用腿 IK 钉在目标点上（位置和朝向）；落点变了就在中间走一步：
    什么时候迈看模型自己的脚走到一半的时刻，迈步时抬脚，免得贴着地面滑。腾空或直接写腿朝向的区间不管，边上 ease 帧内放开。
    返回每只脚钉住的帧数。原地改腿的关节，不动骨盆和上身。"""
    st = stand()["feet"]
    n = cand.frames
    out: dict[str, int] = {}
    held: dict[str, list[list[int]]] = {}
    plan: dict[str, tuple[list[float], list[Any]]] = {}
    g_y = mo.ground_y()
    for s in SIDES:
        w = [0.0] * n
        moving = [False] * n  # 正在迈步的帧
        aim: list[tuple[list[float], float | None, float, float]] = [([0.0, 0.0], 0.0, 0.0, 0.0)] * n  # 落点、脚尖朝向、脚跟抬起、离地
        keys = []
        kneels: dict[int, tuple[list[float], float, float]] = {}  # 跪着的脚：当时的位置、朝向、脚跟抬起
        for k in kps:
            g = k.get("goal") or {}
            plant = (k.get("solved") or {}).get("plant", st).get(s)
            yaw, heel = float((g.get("foot_yaw") or {}).get(s, 0.0)), float((g.get("heel") or {}).get(s, 0.0))
            keys.append((k["frame"], plant, yaw, heel))
            if g.get("kneel") == s:
                kneels[k["frame"]] = _foot_now(cand, k["frame"], s)
        for (f0, p0, y0, h0), (f1, p1, y1, h1) in zip(keys, keys[1:]):
            if not p0 and p1 and f0 in kneels:  # 跪姿起身：从跪着的位置抬脚迈回来，不贴地拖
                p0, y0, h0 = kneels[f0]
            elif p0 and not p1 and f1 in kneels:
                p1, y1, h1 = kneels[f1]
            if not p0 or not p1:
                continue
            dist = math.dist(p0, p1)
            dy = (y1 - y0 + 180) % 360 - 180  # 走最短的方向
            spin = abs(dy) > 30  # 原地转身：什么时候转跟着模型自己的脚，不然脚和胯不同步
            a, b = float(f0), float(f1)
            if dist >= 0.05:
                half = min((f1 - f0) / 2, max(3.0, 3.0 + 2.5 * dist))
                mid = _crossing(cand, s, f0, f1, p0, p1)
                mid = min(max(mid, f0 + half), f1 - half)
                a, b = mid - half, mid + half
            for f in range(f0, f1 + 1):
                u = min(1.0, max(0.0, (f - a) / max(1e-6, b - a)))
                t = u * u * (3 - 2 * u)
                lift = step_lift(dist) * math.sin(math.pi * u) if dist >= 0.05 else 0.0
                w[f] = 1.0
                moving[f] = moving[f] or (dist >= 0.05 and a < f < b)
                aim[f] = ([p0[i] + (p1[i] - p0[i]) * t for i in range(2)], None if spin and f0 < f < f1 else y0 + dy * t, h0 + (h1 - h0) * t, lift)
        full = [f for f in range(n) if w[f] == 1.0]
        if not full:
            continue
        held[s] = mo.true_spans([w[f] == 1.0 and not moving[f] for f in range(n)])
        for f in range(n):
            if w[f] < 1.0:
                near = min(full, key=lambda x: abs(x - f))
                if abs(near - f) <= ease:
                    t = 1 - abs(near - f) / (ease + 1)
                    w[f], aim[f] = t * t * (3 - 2 * t), aim[near]
        plan[s] = (w, aim)
        out[s] = len(full)
    cand.meta["planted"] = {f"{s}Foot": held.get(s, []) for s in SIDES}  # 硬指标只在这些帧里查脚滑
    for s, (w, aim) in plan.items():
        for f in range(n):
            if w[f] > 0:
                _pin_leg(cand, f, s, aim[f], w[f], g_y)
    # 骨盆太高、腿伸直也踩不到地（旋身时模型常常整个人往上飘）：把骨盆放低到刚好够得到，再接一次腿
    gap = [0.0] * n
    for s, (w, aim) in plan.items():
        for f in range(n):
            if w[f] == 1.0:
                R, p = mo.fk_frame(cand, f)[f"{s}Foot"]
                gap[f] = max(gap[f], mo.part_lowest_y(R, p, r15.PART_SIZES[f"{s}Foot"]) - g_y - aim[f][3])
    if max(gap) > 0.02:
        wide = [max(gap[max(0, f - 2):f + 3]) for f in range(n)]
        for f in range(n):
            near = wide[max(0, f - 2):f + 3]
            d = sum(near) / len(near)
            if d > 0.005:
                cand.root[f][1] = round(cand.root[f][1] - 1.1 * d, 4)
                for s, (w, aim) in plan.items():
                    if w[f] > 0:
                        _pin_leg(cand, f, s, aim[f], w[f], g_y)
    return out


def _foot_now(cand: Candidate, f: int, s: str) -> tuple[list[float], float, float]:
    """这一帧脚的位置 [左, 前]、朝向（度）和脚跟抬起（度）。"""
    R, p = mo.fk_frame(cand, min(f, cand.frames - 1))[f"{s}Foot"]
    toe = mx.mv(R, [0.0, 0.0, -1.0])
    return [-p[0], -p[2]], math.degrees(math.atan2(-toe[0], -toe[2])), math.degrees(math.asin(max(-1.0, min(1.0, -toe[1]))))


def _crossing(cand: Candidate, s: str, f0: int, f1: int, p0: list[float], p1: list[float]) -> float:
    """模型自己的脚从 p0 走到 p1 一半的帧。"""
    d = [p1[i] - p0[i] for i in range(2)]
    dd = d[0] ** 2 + d[1] ** 2
    for f in range(f0, f1 + 1):
        p = mo.fk_frame(cand, f)[f"{s}Foot"][1]
        if ((-p[0] - p0[0]) * d[0] + (-p[2] - p0[1]) * d[1]) / dd >= 0.5:
            return float(f)
    return (f0 + f1) / 2


def _pin_leg(cand: Candidate, f: int, s: str, aim: tuple[list[float], float | None, float, float], w: float, g_y: float) -> None:
    parts = mo.fk_frame(cand, f)
    up, lo, ft = f"{s}UpperLeg", f"{s}LowerLeg", f"{s}Foot"
    Rf, pf = parts[ft]
    toe = mx.mv(Rf, [0.0, 0.0, -1.0])
    Rt = _foot_rot(math.degrees(math.atan2(-toe[0], -toe[2])) if aim[1] is None else aim[1], aim[2])
    low = mo.part_lowest_y(Rt, [0.0, 0.0, 0.0], r15.PART_SIZES[ft])
    target = [-aim[0][0], g_y - low + aim[3], -aim[0][1]]
    pos = [pf[i] + w * (target[i] - pf[i]) for i in range(3)]
    R = mo.q_to_m(mo.slerp(mo.m_to_q(Rf), mo.m_to_q(Rt), w))
    a1 = mx.mv(R, r15.JOINT_OFFSETS[ft][1])
    ankle = [pos[i] + a1[i] for i in range(3)]
    hip, knee = _joint(parts, up), _joint(parts, lo)
    old_thigh = mx.norm(mx.sub(knee, hip))
    old_shin = mx.norm(mx.sub(_joint(parts, ft), knee))
    axis = mx.norm(mx.sub(ankle, hip))
    bend = mx.sub(knee, [hip[i] + axis[i] * mx.dot(mx.sub(knee, hip), axis) for i in range(3)])
    fwd = mx.mv(R, [0.0, 0.0, -1.0])
    bend = [bend[i] + 0.15 * fwd[i] for i in range(3)]  # 腿快伸直时膝盖方向不稳，用脚尖方向托底
    thigh, shin, _ = _two_bone(mx.sub(ankle, hip), bend)
    Ru = mx.mul(mx.align(old_thigh, thigh), parts[up][0])
    Rl = mx.mul(mx.align(old_shin, shin), parts[lo][0])
    parent = parts["LowerTorso"][0]
    for part, a, b in ((up, parent, Ru), (lo, Ru, Rl), (ft, Rl, R)):
        cand.rotations[part][f] = [round(x, 5) for x in mx.euler_xyz(mx.mul(mx.tr(a), b))]
