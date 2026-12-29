"""手和前臂压进头、胸口、地面时，把上臂绕肩转开到刚好不碰。

生成模型的骨架比 R15 方块身体细，照搬过来手臂常常穿进头或胸口（盲评里最常见的扣分点）。每帧单独找最小的转动：
优先不转、举过肩的手不往下压（蓄力时本来就要举高）、和上一帧接近；全部帧解完再平滑，平滑后又碰到的帧重解。
腿另外按真人体型量，只挪开一点（leg_clear.py）。

只改上臂一个关节，手肘和手腕的弯法不变。实在躲不开的帧停在压得最浅的位置，留给评审。

作者标了 keep 的帧换一种躲法（hold_arms）：手留在容差里，只绕“肩—手”轴转肘、把手稍微挪一点；还躲不开就保住手的位置，
由 program.build 报出冲突。前后几帧渐渐过渡回上面那种躲法。
"""

from __future__ import annotations

import math
from functools import lru_cache
from typing import Any, Callable

from .. import r15
from ..datatypes import Candidate
from . import leg_clear
from . import mixamo as mx
from . import motion_ops as mo

V3 = list[float]
SIDES = ("Left", "Right")
ALLOW = {"Head": 0.04, "UpperTorso": 0.08, "ground": 0.03}  # 允许压进去多深（stud）
MAX_TURN = 60.0
LEG_TURN = 15.0  # 躲腿时一遍最多转这么多（手约挪 0.45 stud）：抱膝、撑腿的手推远了就不是那个动作，剩下的报给作者
_AXES = [mx.norm([float(x), float(y), float(z)]) for x in (-1, 0, 1) for y in (-1, 0, 1) for z in (-1, 0, 1)
         if (x or y or z) and abs(x) + abs(y) + abs(z) != 2]  # 6 个面 + 8 个角


@lru_cache(maxsize=8)
def _surface(part: str) -> tuple[V3, ...]:
    size = r15.PART_SIZES[part]
    return tuple([a * size[0] / 2, (b / 2 - 1) * size[1] / 2, c * size[2] / 2]
                 for a in (-1, 0, 1) for b in range(5) for c in (-1, 0, 1) if a or c or b in (0, 4))


def _turn(r: V3) -> mx.M3:
    """旋转向量（度）→ 矩阵。"""
    deg = math.sqrt(mx.dot(r, r))
    if deg < 1e-6:
        return [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
    a = math.radians(deg) / 2
    return mo.q_to_m((math.cos(a), *(math.sin(a) * x / deg for x in r)))


def shoulder(parts: dict[str, Any], side: str) -> V3:
    R, p = parts["UpperTorso"]
    v = mx.mv(R, r15.JOINT_OFFSETS[f"{side}UpperArm"][0])
    return [p[i] + v[i] for i in range(3)]


def arm_depth(parts: dict[str, Any], side: str, turn: V3 | None = None, floor: float = 0.0) -> dict[str, float]:
    """这只手和前臂压进头、胸口、地面多深（stud，盒子表面取样）。turn：先把手臂绕肩转这么多（旋转向量，度）再量。
    floor 给负数时，没碰上的也返回（负的）间隙，用来要求留空。"""
    out = {k: floor for k in ALLOW}
    g_y = mo.ground_y()
    T, sh = (_turn(turn), shoulder(parts, side)) if turn else (None, None)
    for part in (f"{side}LowerArm", f"{side}Hand"):
        R, p = parts[part]
        if T:
            R, p = mx.mul(T, R), [sh[i] + v for i, v in enumerate(mx.mv(T, mx.sub(p, sh)))]
        size = r15.PART_SIZES[part]
        reach = math.sqrt(sum(x * x for x in size)) / 2
        if p[1] - reach < g_y:
            out["ground"] = max(out["ground"], g_y - mo.part_lowest_y(R, p, size))
        for box in ("Head", "UpperTorso"):
            Rb, pb = parts[box]
            half = [x / 2 for x in r15.PART_SIZES[box]]
            rel = mx.mv(mx.tr(Rb), mx.sub(p, pb))
            if any(abs(rel[i]) > half[i] + reach for i in range(3)):
                continue
            Rr = mx.mul(mx.tr(Rb), R)
            for q in _surface(part):
                v = mx.mv(Rr, q)
                out[box] = max(out[box], min(half[i] - abs(rel[i] + v[i]) for i in range(3)))
    return out


def excess(parts: dict[str, Any], side: str, turn: V3 | None = None, allow: dict[str, float] = ALLOW) -> float:
    """三处超出允许值的总和（stud），0 就是没有压进去。"""
    return sum(max(0.0, v - allow[k]) for k, v in arm_depth(parts, side, turn, -9.0 if min(allow.values()) < 0 else 0.0).items())


# ---------------------------------------------------------------- 手不动的躲法：转肘、微挪
def move_arm(parts: dict[str, Any], side: str, swivel: float, shift: V3) -> dict[str, tuple[mx.M3, V3]]:
    """手中心挪 shift（世界坐标），再绕“肩—手”轴转 swivel 度，返回新的三节手臂。手离肩的远近变了就改肘的弯度。"""
    names = [f"{side}{x}" for x in ("UpperArm", "LowerArm", "Hand")]
    off = [r15.JOINT_OFFSETS[n] for n in names]
    Ru, Rl, Rh = (parts[n][0] for n in names)
    E, W = mx.mul(mx.tr(Ru), Rl), mx.mul(mx.tr(Rl), Rh)
    sh = shoulder(parts, side)

    def chain(Ra: mx.M3, bend: float) -> list[tuple[mx.M3, V3]]:
        out, at = [], sh
        R = Ra
        for i, (c0, c1) in enumerate(off):
            if i:
                at = [p + v for p, v in zip(out[-1][1], mx.mv(R, c0))]
                R = mx.mul(R, mx.mul(mx.angles_to_m(bend, 0, 0), E) if i == 1 else W)
            out.append((R, [p - v for p, v in zip(at, mx.mv(R, c1))]))
        return out

    goal = [h + s - o for h, s, o in zip(parts[names[2]][1], shift, sh)]
    want = max(0.3, math.sqrt(mx.dot(goal, goal)))
    reach = lambda b: math.dist(chain(Ru, b)[2][1], sh)  # noqa: E731
    bend = 0.0
    if any(abs(x) > 1e-6 for x in shift):
        for _ in range(12):  # 手离肩多远随弯度单调变化，牛顿几步就到
            now = reach(bend)
            slope = (reach(bend + 1e-3) - now) / 1e-3
            if abs(now - want) < 1e-4 or abs(slope) < 1e-3:
                break
            bend += max(-0.3, min(0.3, (want - now) / slope))
    hand = mx.sub(chain(Ru, bend)[2][1], sh)
    u, v = mx.norm(hand), mx.norm(goal)
    ax = mx.cross(u, v)
    s = math.sqrt(mx.dot(ax, ax))
    aim = _turn([math.degrees(math.atan2(s, mx.dot(u, v))) * x / s for x in ax]) if s > 1e-9 else mo.I3
    new = chain(mx.mul(_turn([swivel * x for x in v]), mx.mul(aim, Ru)), bend)
    return dict(zip(names, new))


def hold_box(parts: dict[str, Any], side: str, box: list[list[float]], near: list[float], allow: dict[str, float],
             other: list[tuple[str, tuple[mx.M3, V3]]] | None = None) -> list[float]:
    """[转肘度数, 左, 上, 前]（胸坐标）：手在 box（各轴 [最小, 最大] 偏移）里，让手臂压进身体最浅、改动最小。
    other：另一只手臂的部件，也不要互相压进去。"""
    Rc = parts["UpperTorso"][0]

    def cost(x: list[float]) -> float:
        arm = move_arm(parts, side, x[0], mx.mv(Rc, [-x[1], x[2], -x[3]]))
        return (400 * excess({**parts, **arm}, side, None, allow) + (120 * max(0.0, arms_depth(arm, other) - ARMS_ALLOW) if other else 0.0)
                + 0.25 * abs(x[0]) + 40 * math.dist(x[1:], [0, 0, 0]) + 0.1 * abs(x[0] - near[0]) + 15 * math.dist(x[1:], near[1:]))

    best, low = [0.0] * 4, 9e9
    for x in ([0.0] * 4, list(near), [30.0, 0, 0, 0], [-30.0, 0, 0, 0], [0.0, 0, 0, box[2][1]]):
        c = cost(x)
        if c < low:
            best, low = list(x), c
    for step in (20.0, 10.0, 5.0, 2.0):
        for _ in range(6):
            hit = False
            for i in range(4):
                for sgn in (1, -1):
                    x = list(best)
                    x[i] += sgn * (step if i == 0 else step / 80)
                    x[i] = max(-80.0, min(80.0, x[i])) if i == 0 else max(box[i - 1][0], min(box[i - 1][1], x[i]))
                    c = cost(x)
                    if c < low - 1e-6:
                        best, low, hit = x, c, True
            if not hit:
                break
    return best


ARMS_ALLOW = 0.25  # R15 方块手臂粗 1 stud，双臂交叉时难免咬进去一点；真人体型的手臂细得多


def arms_depth(a: dict[str, tuple[mx.M3, V3]], b: list[tuple[str, tuple[mx.M3, V3]]]) -> float:
    """手臂 a 的手和前臂压进另一只手臂 b 多深（stud）。"""
    deep = 0.0
    for na, (Ra, pa) in a.items():
        if na.endswith("UpperArm"):
            continue
        for nb, (Rb, pb) in b:
            half = [x / 2 for x in r15.PART_SIZES[nb]]
            rel, R = mx.mv(mx.tr(Rb), mx.sub(pa, pb)), mx.mul(mx.tr(Rb), Ra)
            for q in _surface(na):
                v = mx.mv(R, q)
                deep = max(deep, min(half[i] - abs(rel[i] + v[i]) for i in range(3)))
    return deep


def hold_arms(cand: Candidate, keep: dict[str, dict[int, list[list[float]]]], cyclic: bool, allow: dict[str, float], ease: int = 4) -> None:
    """keep：{手: {帧: box}}。这些帧用 hold_box 躲，前后 ease 帧渐入渐出。原地修改手臂三节的旋转。"""
    n = cand.frames - 1 if cyclic else cand.frames
    for s in SIDES:
        want = keep.get(s) or {}
        if not want:
            continue
        found: dict[int, list[float]] = {}
        near = [0.0] * 4
        for f in sorted(want):
            parts = mo.fk_frame(cand, f)
            o = "Right" if s == "Left" else "Left"
            other = [(o + x, parts[o + x]) for x in ("LowerArm", "Hand")] if f in (keep.get(o) or {}) else None
            found[f] = near = hold_box(parts, s, want[f], near, allow, other)
        soft = {}
        for f in found:  # 逐帧解会抖，段内平滑
            ks = [(3 - abs(d), found[f + d]) for d in range(-2, 3) if f + d in found]
            x = [sum(k * x[i] for k, x in ks) / sum(k for k, _ in ks) for i in range(4)]
            soft[f] = [x[0], *(max(lo, min(hi, v)) for v, (lo, hi) in zip(x[1:], want[f]))]
        for f in range(n):
            d, g = min((min(abs(f - g), n - abs(f - g)) if cyclic else abs(f - g), g) for g in soft)
            w = 1.0 if d == 0 else _ramp(1 - d / (ease + 1))
            x = [w * v for v in soft[g]]
            if d > ease or (abs(x[0]) < 0.05 and max(map(abs, x[1:])) < 1e-4):
                continue
            parts = mo.fk_frame(cand, f)
            arm = move_arm(parts, s, x[0], mx.mv(parts["UpperTorso"][0], [-x[1], x[2], -x[3]]))
            R = parts["UpperTorso"][0]
            for name in (f"{s}UpperArm", f"{s}LowerArm", f"{s}Hand"):
                cand.rotations[name][f] = [round(v, 5) for v in mx.euler_xyz(mx.mul(mx.tr(R), arm[name][0]))]
                R = arm[name][0]
        if cyclic:
            for name in (f"{s}UpperArm", f"{s}LowerArm", f"{s}Hand"):
                cand.rotations[name][n] = list(cand.rotations[name][0])


def _ramp(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def _solve(parts: dict[str, Any], side: str, near: V3, press: Callable[[V3], float], most: float = MAX_TURN) -> V3:
    """一帧的最小转动。near：上一帧的结果，既是起点也是希望接近的值。press：手臂转这么多后还压进去多深。"""
    arm = mx.sub(parts[f"{side}Hand"][1], shoulder(parts, side))
    raised = arm[1] > 0.1  # 手举过肩才怕压低；抱臂、抚胸这类往下让反而不挡脸

    def cost(r: V3) -> float:
        drop = max(0.0, arm[1] - mx.mv(_turn(r), arm)[1]) if raised else 0.0
        return 400 * press(r) + math.sqrt(mx.dot(r, r)) + 0.6 * math.dist(r, near) + 15 * drop

    far = math.sqrt(mx.dot(near, near))
    best = min(([0.0, 0.0, 0.0], [x * min(1.0, most / far) for x in near] if far else [0.0, 0.0, 0.0]), key=cost)
    low = cost(best)
    step = 16.0
    while step >= 1.0:
        tries = [[best[i] + step * a[i] for i in range(3)] for a in _AXES]
        tries = [r for r in tries if mx.dot(r, r) <= most ** 2]
        c, r = min(((cost(r), r) for r in tries), key=lambda x: x[0], default=(9e9, best))
        if c < low - 1e-6:
            low, best = c, r
        else:
            step /= 2
    return best


def clear_arms(cand: Candidate, cyclic: bool = False, ease: int = 5,
               allow: dict[str, float] = ALLOW, keep: dict[str, dict[int, list[list[float]]]] | None = None, legs: bool = False) -> dict[str, dict[str, Any]]:
    """原地修改。legs：躲完身体再躲真人体型的腿（见 leg_clear.py）。换体型会重新对齐手的接触，转完的落点和预计的有出入，
    所以按新动作再量，还插着腿就补一点，一共最多三遍。keep：{手: {帧: 手能挪的范围}}，这些帧交给 hold_arms，不转上臂。返回 {手: {frames: 压进去的帧数, max_turn: 最多转多少度, left: 还剩多深}}。"""
    n = cand.frames - 1 if cyclic else cand.frames  # 循环的最后一帧就是第 0 帧
    if keep:
        hold_arms(cand, keep, cyclic, allow)
    held = {s: set((keep or {}).get(s) or ()) for s in SIDES}
    out = _clear_pass(cand, n, cyclic, ease, allow, held, SIDES)
    for most in (LEG_TURN, LEG_TURN / 3, LEG_TURN / 3) if legs else ():
        limbs = leg_clear.Legs(cand, n)
        left = [s for s in SIDES if any(limbs.excess(f, s) > 0.04 for f in range(n) if f not in held[s])]
        if not left:
            break
        for s, row in _clear_pass(cand, n, cyclic, ease, allow, held, left, limbs, most).items():
            was = out.get(s) or {"frames": 0, "max_turn": 0}
            out[s] = {"frames": max(was["frames"], row["frames"]), "max_turn": was["max_turn"] + row["max_turn"], "left": row["left"]}
    return out


def _clear_pass(cand: Candidate, n: int, cyclic: bool, ease: int, allow: dict[str, float], held_all: dict[str, set[int]],
                sides: tuple[str, ...] | list[str], limbs: leg_clear.Legs | None = None, most: float = MAX_TURN) -> dict[str, dict[str, Any]]:
    fk = [mo.fk_frame(cand, f) for f in range(n)]

    def over(f: int, s: str, turn: V3 | None) -> float:
        return excess(fk[f], s, turn, allow) + (limbs.excess(f, s, turn) if limbs else 0.0)

    out: dict[str, dict[str, Any]] = {}
    zero = [0.0, 0.0, 0.0]

    def smooth(track: list[V3], w: int) -> list[V3]:
        res = []
        for f in range(n):
            idx = [i % n if cyclic else min(n - 1, max(0, i)) for i in range(f - w, f + w + 1)]
            ks = [w + 1 - abs(i) for i in range(-w, w + 1)]
            res.append([sum(k * track[i][j] for k, i in zip(ks, idx)) / sum(ks) for j in range(3)])
        return res

    for s in sides:
        held = held_all[s]
        free = [f for f in range(n) if f not in held]
        bad = [f for f in free if (limbs.excess(f, s) if limbs else over(f, s, None)) > 0]  # 躲腿那几遍只动插着腿的帧，身体前面已经躲过
        if not bad:
            continue
        turn: list[V3] = [list(zero) for _ in range(n)]
        for back in (False, True):  # 正着、倒着各走一遍，两头的帧看得到对方
            prev = zero
            for f in reversed(bad) if back else bad:
                near = prev if not back else [(prev[i] + turn[f][i]) / 2 for i in range(3)]
                turn[f] = prev = _solve(fk[f], s, near, lambda r, f=f: over(f, s, r), most)
        # 压进去的区间之外 ease 帧内放回 0；区间里的空档用两头插值
        isbad = set(bad)
        for f0, f1 in zip(bad, bad[1:]):
            if 1 < f1 - f0 <= 2 * ease:
                for f in range(f0 + 1, f1):
                    t = (f - f0) / (f1 - f0)
                    turn[f] = [turn[f0][i] * (1 - t) + turn[f1][i] * t for i in range(3)]
        for _ in range(3):
            soft = smooth(turn, ease)
            again = [f for f in free if over(f, s, soft[f]) > 0.02]
            turn = soft
            if not again:
                break
            for f in again:
                turn[f] = _solve(fk[f], s, soft[f], lambda r, f=f: over(f, s, r), most)
        # 逐帧补解会让手一抽一抽的（待机里单帧 5 stud/s）：在不明显压进去的前提下取最宽的平滑
        worst = max(over(f, s, turn[f]) for f in free)
        turn = next((t for w in (6, 4, 3, 2) for t in [smooth(turn, w)]
                     if max(over(f, s, t[f]) for f in free) <= max(0.06, worst + 0.02)), None) or smooth(turn, 1)
        gap = lambda f, g: min(abs(f - g), n - abs(f - g)) if cyclic else abs(f - g)  # noqa: E731
        if limbs:  # 离插腿的帧 8 帧以外一点不动：平滑拖出来的几度尾巴会让后面抹平跳变时换一种抹法，手突然刹住
            turn = [[_ramp((8 - min(gap(f, g) for g in bad)) / 4) * x for x in turn[f]] for f in range(n)]
        if held:  # 越靠近保住的帧转得越少，到边上正好是 0
            turn = [[_ramp(min(gap(f, g) for g in held) / 5) * x for x in turn[f]] for f in range(n)]
        for f in range(n):
            if mx.dot(turn[f], turn[f]) < 0.01:
                continue
            R = mx.mul(_turn(turn[f]), fk[f][f"{s}UpperArm"][0])
            cand.rotations[f"{s}UpperArm"][f] = [round(x, 5) for x in mx.euler_xyz(mx.mul(mx.tr(fk[f]["UpperTorso"][0]), R))]
        if cyclic:
            cand.rotations[f"{s}UpperArm"][n] = list(cand.rotations[f"{s}UpperArm"][0])
        out[s] = {"frames": len(isbad), "max_turn": round(max(math.sqrt(mx.dot(r, r)) for r in turn)),
                  "left": round(max(over(f, s, turn[f]) for f in free), 2)}
    return out
