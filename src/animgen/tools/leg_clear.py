"""手和前臂有没有插进腿里，在真人体型上量（不需要 Studio）。

方块人的手臂和腿都粗 1 stud，手垂在身边就碰着腿，量不出真假，所以按 library/bodies.json 里真人体型的外形算。
贴着放（扶膝、撑大腿）不算，压进去超过 ALLOW 才算。arm_clear.clear_arms(legs=True) 用它躲，report() 给作者看还剩多少。
"""

from __future__ import annotations

import math
from functools import lru_cache

from ..datatypes import Candidate
from . import bodies
from . import mixamo as mx

V3 = list[float]
SIDES = ("Left", "Right")
ALLOW = 0.08
DEEP = 0.15  # 超过这么深，图上一眼看得出来
LEGS = tuple(s + p for s in SIDES for p in ("UpperLeg", "LowerLeg", "Foot"))


@lru_cache(maxsize=32)
def _points(body: str, part: str) -> tuple[V3, ...]:
    pts = bodies.surface(body, part, 8)  # 一圈 8 个，隔一圈取一圈，最后一圈总要
    rings = [pts[k:k + 8] for k in range(0, len(pts), 8)]
    return tuple(q for ring in [*rings[:-1:2], rings[-1]] for q in ring)


@lru_cache(maxsize=32)
def _shape(body: str, part: str) -> tuple[V3, float, list[tuple[float, float, float, float]]]:
    """半尺寸、离中轴最远多少、每一圈的（中心 x、中心 z、半径 x、半径 z），都是 stud。"""
    d = bodies.load(body)
    h = [x / 2 for x in d["sizes"][part]]
    rows = [(cx * h[0], cz * h[2], rx * h[0], rz * h[2]) for cx, cz, rx, rz in d["outline"][part]]
    return h, max(math.hypot(cx, cz) + max(rx, rz) for cx, cz, rx, rz in rows), rows


def inside(body: str, part: str, v: V3) -> float:
    """部件本地坐标里的一点离表面多深（stud），在外面是 0。"""
    h, _, rows = _shape(body, part)
    end = h[1] - abs(v[1])
    if end <= 0:
        return 0.0
    y = (v[1] / h[1] + 1) / 2 * (len(rows) - 1)
    i = min(int(y), len(rows) - 2)
    a, b, t = rows[i], rows[i + 1], y - i
    rx, rz = a[2] + (b[2] - a[2]) * t, a[3] + (b[3] - a[3]) * t
    n = math.hypot((v[0] - a[0] - (b[0] - a[0]) * t) / rx, (v[2] - a[1] - (b[1] - a[1]) * t) / rz)
    return max(0.0, min((1 - n) * min(rx, rz), end))


def _apart(o: V3, u: V3, hu: float, hv: float) -> float:
    """两根中轴离多远。第二根是 y 轴上 ±hv，第一根过 o、朝 u、两头各 hu。"""
    clamp = lambda x, h: max(-h, min(h, x))  # noqa: E731
    k = 1 - u[1] * u[1]
    s = clamp((u[1] * o[1] - mx.dot(u, o)) / k, hu) if k > 1e-6 else 0.0
    t = clamp(o[1] + s * u[1], hv)
    s = clamp(t * u[1] - mx.dot(u, o), hu)
    t = clamp(o[1] + s * u[1], hv)
    return math.sqrt((o[0] + s * u[0]) ** 2 + (o[1] + s * u[1] - t) ** 2 + (o[2] + s * u[2]) ** 2)


class Legs:
    """一段动作在两种真人体型上的手臂和腿。turn 是手臂绕肩再转多少（旋转向量，度）。"""

    def __init__(self, cand: Candidate, n: int | None = None, names: tuple[str, ...] = bodies.NAMES):
        self.frames = cand.frames if n is None else n
        self.fits = {b: bodies.fit(cand, b, list(range(self.frames))) for b in names}

    def depth(self, f: int, side: str, turn: V3 | None = None, body: str | None = None) -> float:
        from .arm_clear import _turn

        T, deep = _turn(turn) if turn else None, 0.0
        for b in [body] if body else self.fits:
            parts = self.fits[b][f]
            if T:
                R, p = parts[side + "UpperArm"]
                pin = bodies.load(b)["joints"][side + "UpperArm"][1]
                sh = [x + y for x, y in zip(p, mx.mv(R, pin))]
            for arm in (side + "LowerArm", side + "Hand"):
                R, p = parts[arm]
                if T:
                    R, p = mx.mul(T, R), [x + y for x, y in zip(sh, mx.mv(T, mx.sub(p, sh)))]
                ha, ra, _ = _shape(b, arm)
                for leg in LEGS:
                    hl, rl, _ = _shape(b, leg)
                    Rl, pl = parts[leg]
                    if math.dist(p, pl) > ha[1] + hl[1] + ra + rl:
                        continue
                    back = mx.tr(Rl)
                    M, o = mx.mul(back, R), mx.mv(back, mx.sub(p, pl))
                    if ra + rl - _apart(o, [M[0][1], M[1][1], M[2][1]], ha[1], hl[1]) <= deep:
                        continue  # 中轴离得够远，不可能更深
                    for x, y, z in _points(b, arm):
                        deep = max(deep, inside(b, leg, [o[k] + M[k][0] * x + M[k][1] * y + M[k][2] * z for k in range(3)]))
        return deep

    def excess(self, f: int, side: str, turn: V3 | None = None) -> float:
        return max(0.0, self.depth(f, side, turn) - ALLOW)


def report(cand: Candidate) -> list[str]:
    """给作者看的提醒：收尾之后哪几帧的手还插在腿里。"""
    from .motion_ops import true_spans

    legs, out = Legs(cand), []
    for side in SIDES:
        d = [legs.depth(f, side) for f in range(cand.frames)]
        spans = true_spans([x > DEEP for x in d])
        if spans:
            worst = max(range(len(d)), key=d.__getitem__)
            out.append(f"{side}Hand 或前臂在 {'、'.join(f'{a}–{b}' for a, b in spans)} 帧插进腿里，最深 {d[worst]:.2f} stud（第 {worst} 帧，真人体型）：把手往外或往前挪一点")
    return out
