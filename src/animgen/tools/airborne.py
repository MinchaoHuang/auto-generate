"""腾空段的物理检查和修正。人离地以后，重心只能走抛物线；中途慢下来、停住再往下掉，看起来就像被线吊着。
静帧联系表看不出这个，所以用代码量。只看竖直方向。

  coms(frames_fk)            每帧重心（按部件体积加权，参考体型）
  spans(low)                 离地的帧段
  check(frames_fk, fps)      每个腾空段：时长、升高、等效重力、离最贴合的抛物线多远、下落途中慢了多少
  air_spans(cand)            导出给 rootFit 的腾空段；on_ground 是贴地权重，和 ProceduralLayers.luau 的 onGround 一致
  lift(com_y, a, b, fps, g)  把 [a, b] 的重心改成抛物线，每帧整个人要抬高（负数是放低）多少
"""

from __future__ import annotations

from typing import Any

from .. import r15
from ..datatypes import Candidate
from . import motion_ops as mo

GRAVITY = 35.0      # stud/s²：1 stud ≈ 0.28 m，真实重力
OFF_GROUND = 0.05   # 全身最低点高过这么多算离地
MIN_FRAMES = 8      # 更短的腾空（跑步的飞行段、小垫步）量不准，也看不出来
OFF_ARC = 0.2       # 离抛物线超过这么多 stud 提醒。初定值，没有拿真人评分标定
STALL = 2.0         # 或者下落途中减速超过这么多 stud/s
AIR_BLEND = 4       # 和 ProceduralLayers.luau 的 AIR_BLEND 一致
BODY = [p for p in r15.PART_SIZES if p != "HumanoidRootPart"]
MASS = {p: r15.PART_SIZES[p][0] * r15.PART_SIZES[p][1] * r15.PART_SIZES[p][2] for p in BODY}


def com_y(parts: dict[str, Any], sizes: dict[str, Any] | None = None) -> float:
    mass = MASS if sizes is None else {p: sizes[p][0] * sizes[p][1] * sizes[p][2] for p in BODY}
    return sum(mass[p] * parts[p][1][1] for p in BODY) / sum(mass.values())


def lowest(parts: dict[str, Any]) -> float:
    """全身（含手）最低点离地多高。"""
    return min((mo._capsule_lowest_y if "Leg" in p else mo.part_lowest_y)(*parts[p], r15.PART_SIZES[p]) for p in BODY) - mo.ground_y()


def spans(low: list[float], min_frames: int = MIN_FRAMES) -> list[list[int]]:
    return [s for s in mo.true_spans([y > OFF_GROUND for y in low]) if s[1] - s[0] + 1 >= min_frames]


def air_spans(cand: Candidate) -> list[list[int]]:
    return spans([lowest(mo.fk_frame(cand, f)) for f in range(cand.frames)])


def on_ground(air: list[list[int]], x: float) -> float:
    """贴地的权重：地上是 1，腾空中段是 0，起跳和落地各过渡 AIR_BLEND 帧。"""
    for a, b in air:
        e = min(x - a + 1, b + 1 - x) / min(AIR_BLEND, (b - a + 2) / 2)
        if e > 0:
            e = min(e, 1.0)
            return 1 - e * e * (3 - 2 * e)
    return 1.0


def _fit(ys: list[float], dt: float) -> tuple[float, list[float]]:
    """最小二乘抛物线：(等效重力, 每帧残差)。时间以中点为 0，奇次项和偶次项互不影响，可以直接解。"""
    n = len(ys)
    t = [(i - (n - 1) / 2) * dt for i in range(n)]
    s2, s4 = sum(x ** 2 for x in t), sum(x ** 4 for x in t)
    sy, sty, stty = sum(ys), sum(x * y for x, y in zip(t, ys)), sum(x * x * y for x, y in zip(t, ys))
    a = (n * stty - s2 * sy) / (n * s4 - s2 * s2)
    b, c = sty / s2, (sy - a * s2) / n
    return -2 * a, [y - (a * x * x + b * x + c) for x, y in zip(t, ys)]


def check(frames_fk: list[dict[str, Any]], fps: float, low: list[float] | None = None, sizes: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """换体型时 low 传参考体型的离地高度（腾空段按它定），sizes 传这个体型的部件尺寸。"""
    ys = [com_y(p, sizes) for p in frames_fk]
    out = []
    for a, b in spans([lowest(p) for p in frames_fk] if low is None else low):
        g, res = _fit(ys[a:b + 1], 1 / fps)
        v = [(y1 - y0) * fps for y0, y1 in zip(ys[a:b], ys[a + 1:b + 1])]
        worst = max(range(len(res)), key=lambda i: abs(res[i]))
        fast, stall, at = 0.0, 0.0, a
        for i, x in enumerate(v):  # 已经在往下掉，却又慢下来
            fast = min(fast, x)
            if x - fast > stall and fast < 0:
                stall, at = x - fast, a + i
        out.append({"frames": [a, b], "seconds": round((b - a + 1) / fps, 2), "rise": round(max(ys[a:b + 1]) - ys[a], 2), "gravity": round(g, 1),
                    "off_arc": round(abs(res[worst]), 2), "off_at": a + worst, "stall": round(stall, 1), "stall_at": at})
    return out


def floaty(row: dict[str, Any]) -> bool:
    return row["off_arc"] > OFF_ARC or row["stall"] > STALL


def lift(ys: list[float], a: int, b: int, fps: float, g: float = GRAVITY) -> list[float]:
    """第 a 帧（起跳）和第 b 帧（落地）的重心不动，中间改走重力 g 的抛物线。"""
    out = [0.0] * len(ys)
    for f in range(a + 1, b):
        u = (f - a) / (b - a)
        out[f] = ys[a] + (ys[b] - ys[a]) * u + g / 2 * (f - a) * (b - f) / fps ** 2 - ys[f]
    return out
