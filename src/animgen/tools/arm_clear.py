"""手和前臂压进头、胸口、地面时，把上臂绕肩转开到刚好不碰。

生成模型的骨架比 R15 方块身体细，照搬过来手臂常常穿进头或胸口（盲评里最常见的扣分点）。每帧单独找最小的转动：
优先不转、举过肩的手不往下压（蓄力时本来就要举高）、和上一帧接近；全部帧解完再平滑，平滑后又碰到的帧重解。
只改上臂一个关节，手肘和手腕的弯法不变。实在躲不开的帧停在压得最浅的位置，留给评审。
"""

from __future__ import annotations

import math
from functools import lru_cache
from typing import Any

from .. import r15
from ..datatypes import Candidate
from . import mixamo as mx
from . import motion_ops as mo

V3 = list[float]
SIDES = ("Left", "Right")
ALLOW = {"Head": 0.04, "UpperTorso": 0.08, "ground": 0.03}  # 允许压进去多深（stud）
MAX_TURN = 60.0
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


def _solve(parts: dict[str, Any], side: str, near: V3, allow: dict[str, float] = ALLOW) -> V3:
    """一帧的最小转动。near：上一帧的结果，既是起点也是希望接近的值。"""
    arm = mx.sub(parts[f"{side}Hand"][1], shoulder(parts, side))
    raised = arm[1] > 0.1  # 手举过肩才怕压低；抱臂、抚胸这类往下让反而不挡脸

    def cost(r: V3) -> float:
        drop = max(0.0, arm[1] - mx.mv(_turn(r), arm)[1]) if raised else 0.0
        return 400 * excess(parts, side, r, allow) + math.sqrt(mx.dot(r, r)) + 0.6 * math.dist(r, near) + 15 * drop

    best = min(([0.0, 0.0, 0.0], list(near)), key=cost)
    low = cost(best)
    step = 16.0
    while step >= 1.0:
        tries = [[best[i] + step * a[i] for i in range(3)] for a in _AXES]
        tries = [r for r in tries if mx.dot(r, r) <= MAX_TURN ** 2]
        c, r = min(((cost(r), r) for r in tries), key=lambda x: x[0], default=(9e9, best))
        if c < low - 1e-6:
            low, best = c, r
        else:
            step /= 2
    return best


def clear_arms(cand: Candidate, cyclic: bool = False, ease: int = 5,
               allow: dict[str, float] = ALLOW) -> dict[str, dict[str, Any]]:
    """原地修改。返回 {手: {frames: 压进去的帧数, max_turn: 最多转多少度, left: 还剩多深}}。"""
    n = cand.frames - 1 if cyclic else cand.frames  # 循环的最后一帧就是第 0 帧
    fk = [mo.fk_frame(cand, f) for f in range(n)]
    out: dict[str, dict[str, Any]] = {}
    zero = [0.0, 0.0, 0.0]

    def smooth(track: list[V3], w: int) -> list[V3]:
        res = []
        for f in range(n):
            idx = [i % n if cyclic else min(n - 1, max(0, i)) for i in range(f - w, f + w + 1)]
            ks = [w + 1 - abs(i) for i in range(-w, w + 1)]
            res.append([sum(k * track[i][j] for k, i in zip(ks, idx)) / sum(ks) for j in range(3)])
        return res

    for s in SIDES:
        bad = [f for f in range(n) if excess(fk[f], s, None, allow) > 0]
        if not bad:
            continue
        turn: list[V3] = [list(zero) for _ in range(n)]
        for back in (False, True):  # 正着、倒着各走一遍，两头的帧看得到对方
            prev = zero
            for f in reversed(bad) if back else bad:
                near = prev if not back else [(prev[i] + turn[f][i]) / 2 for i in range(3)]
                turn[f] = prev = _solve(fk[f], s, near, allow)
        # 压进去的区间之外 ease 帧内放回 0；区间里的空档用两头插值
        isbad = set(bad)
        for f0, f1 in zip(bad, bad[1:]):
            if 1 < f1 - f0 <= 2 * ease:
                for f in range(f0 + 1, f1):
                    t = (f - f0) / (f1 - f0)
                    turn[f] = [turn[f0][i] * (1 - t) + turn[f1][i] * t for i in range(3)]
        for _ in range(3):
            soft = smooth(turn, ease)
            again = [f for f in range(n) if excess(fk[f], s, soft[f], allow) > 0.02]
            turn = soft
            if not again:
                break
            for f in again:
                turn[f] = _solve(fk[f], s, soft[f], allow)
        # 逐帧补解会让手一抽一抽的（待机里单帧 5 stud/s）：在不明显压进去的前提下取最宽的平滑
        worst = max(excess(fk[f], s, turn[f], allow) for f in range(n))
        turn = next((t for w in (6, 4, 3, 2) for t in [smooth(turn, w)]
                     if max(excess(fk[f], s, t[f], allow) for f in range(n)) <= max(0.06, worst + 0.02)), None) or smooth(turn, 1)
        for f in range(n):
            if mx.dot(turn[f], turn[f]) < 0.01:
                continue
            R = mx.mul(_turn(turn[f]), fk[f][f"{s}UpperArm"][0])
            cand.rotations[f"{s}UpperArm"][f] = [round(x, 5) for x in mx.euler_xyz(mx.mul(mx.tr(fk[f]["UpperTorso"][0]), R))]
        if cyclic:
            cand.rotations[f"{s}UpperArm"][n] = list(cand.rotations[f"{s}UpperArm"][0])
        out[s] = {"frames": len(isbad), "max_turn": round(max(math.sqrt(mx.dot(r, r)) for r in turn)),
                  "left": round(max(excess(fk[f], s, turn[f], allow) for f in range(n)), 2)}
    return out
