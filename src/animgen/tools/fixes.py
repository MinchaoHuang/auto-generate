"""修法库：评审给的毛病标签 → 确定性的修改动作。不调用大模型，不重新生成，不开 Studio。

每个修法是 `函数(cand, span, spec) -> 说明或 None`，原地改传进来的副本；None 表示这个候选上没有可改的。
span 是标签给的帧段 [起, 止]。选哪个修法、合不合起来用，由 rework.py 按标签表和历史战绩决定。
所有修法都是通用的：只看标签、帧段和动作本身的数据，不认 clip 名。
"""

from __future__ import annotations

import copy
import math
from typing import Any, Callable

from animgen import r15
from animgen.datatypes import Candidate, MotionSpec
from animgen.tools import force_layer as fl
from animgen.tools import mixamo as mx
from animgen.tools import motion_ops as mo
from animgen.tools import pose_goal as pg

SIDES = ("Left", "Right")
ARMS = [f"{s}{x}" for s in SIDES for x in ("UpperArm", "LowerArm", "Hand")]
LEGS = [f"{s}{x}" for s in SIDES for x in ("UpperLeg", "LowerLeg", "Foot")]
UPPER = ["UpperTorso", "Head", *ARMS]
GRAVITY = 35.0  # stud/s²：1 stud ≈ 0.28 m，按真实重力算腾空高度


# ---------------------------------------------------------------- 小工具
def _ss(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def _env(f: int, a: int, b: int, ease: int) -> float:
    """a–b 之间是 1，两边 ease 帧渐入渐出。"""
    if f < a:
        return _ss(1 - (a - f) / (ease + 1))
    return 1.0 if f <= b else _ss(1 - (f - b) / (ease + 1))


def _qs(c: Candidate, j: str) -> list[mo.Quat]:
    return [mo.m_to_q(mo.euler_m(e)) for e in c.rotations[j]]


def _put(c: Candidate, j: str, f: int, q: mo.Quat) -> None:
    c.rotations[j][f] = [round(v, 5) for v in mx.euler_xyz(mo.q_to_m(q))]


def _looped(c: Candidate) -> bool:
    lp = c.meta.get("loop") or {}
    return bool(lp) and "error" not in lp


def _close(c: Candidate) -> None:
    """循环动作的最后一帧必须等于第 0 帧。"""
    if _looped(c):
        for tr in c.rotations.values():
            tr[-1] = list(tr[0])
        if (c.meta["loop"]).get("in_place", True):
            c.root[-1] = list(c.root[0])


def _low(parts: dict[str, Any], part: str) -> float:
    return mo.part_lowest_y(*parts[part], r15.PART_SIZES[part]) - mo.ground_y()


def strike_window(c: Candidate, min_speed: float = 9.0) -> tuple[int, int] | None:
    """出手那几帧，平滑类的修法要绕开，不然力度就没了。"""
    if _looped(c):
        return None
    from animgen.tools.strike_sheet import find_strike, hit_part

    s = find_strike(c)
    if not s or s["speed"] < min_speed and not hit_part(c):  # 作者写明了出手部位，慢也算出手
        return None
    return max(0, s["peak"] - 4), min(c.frames - 1, s["contact"] + 2)


def _warp(c: Candidate, knots: list[tuple[float, float]]) -> Candidate:
    """按 (新帧, 旧帧) 节点变速，总长可以变；分段、命中帧跟着换算。"""
    w = fl.Warp(knots)
    n = int(round(knots[-1][0])) + 1
    out = copy.deepcopy(c)
    out.frames = n
    qs = {j: _qs(c, j) for j in c.rotations}
    out.rotations, out.root = {j: [] for j in qs}, []
    for f in range(n):
        x = max(0.0, min(c.frames - 1.0, w.to_old(f)))
        a = min(int(x), c.frames - 2)
        for j, q in qs.items():
            out.rotations[j].append([round(v, 5) for v in mx.euler_xyz(mo.q_to_m(mo.slerp(q[a], q[a + 1], x - a)))])
        out.root.append([round(c.root[a][i] + (c.root[a + 1][i] - c.root[a][i]) * (x - a), 4) for i in range(3)])
    mo.remap_planted(out.meta, w.to_new, out.frames)
    segs = out.meta.get("kimodo_segments")
    if segs:  # 评审看的分段按候选帧号换算好，不再走 src_window
        from animgen.tools.timeline import candidate_segments

        out.meta["kimodo_segments"] = [{**s, "start": int(round(w.to_new(s["start"]))), "end": int(round(w.to_new(s["end"] - 1))) + 1}
                                       for s in candidate_segments(c) or []]
        out.meta.pop("src_window", None)
    lp = out.meta.get("loop")
    if _looped(c):
        k = (c.frames - 1) / (n - 1)
        lp["period_frames"], lp["period_s"] = n - 1, round((n - 1) / c.fps, 3)
        lp["speed"] = round(lp["speed"] * k, 3)
        for key in ("contacts", "footsteps"):  # 按旧帧号记的，变速后对不上，让硬指标自己重新找
            lp.pop(key, None)
    out.foot_pos = mo.compute_feet(out)
    return out


def _copy_into(dst: Candidate, src: Candidate) -> None:
    dst.frames, dst.rotations, dst.root, dst.meta, dst.foot_pos = src.frames, src.rotations, src.root, src.meta, src.foot_pos


def _smooth(c: Candidate, joints: list[str], a: int, b: int, half: int, keep: tuple[int, int] | None, root: bool = True) -> None:
    n, cyc = c.frames, _looped(c)
    m = n - 1 if cyc else n

    from animgen.tools.protect import locked

    hold = locked(c)

    def width(f: int, fixed: set[int]) -> int:
        w = half if cyc and b - a >= m - 2 else min(half, f - a, b - f)
        if fixed:  # 命中帧和 keep 的帧不动，越靠近窗口越窄
            w = min(w, min(abs(f - x) for x in fixed))
        if keep:
            w = min(w, max(0, keep[0] - f, f - keep[1]))
        return max(0, w)

    for j in joints:
        qs = _qs(c, j)
        for f in range(max(0, a), min(m - 1, b) + 1):
            w = width(f, hold.get(j, set()))
            if not w:
                continue
            acc = [0.0] * 4
            for i in range(f - w, f + w + 1):
                q = qs[i % m if cyc else max(0, min(n - 1, i))]
                k = (w + 1 - abs(i - f)) * (1 if sum(x * y for x, y in zip(qs[f], q)) >= 0 else -1)
                acc = [x + k * y for x, y in zip(acc, q)]
            s = math.sqrt(sum(x * x for x in acc))
            _put(c, j, f, tuple(x / s for x in acc))  # type: ignore[arg-type]
    if root:
        src = [list(r) for r in c.root]
        for f in range(max(0, a), min(m - 1, b) + 1):
            w = min(2, width(f, hold.get("LowerTorso", set())))
            idx = [i % m if cyc else max(0, min(n - 1, i)) for i in range(f - w, f + w + 1)]
            c.root[f] = [round(sum(src[i][k] for i in idx) / len(idx), 4) for k in range(3)]
    _close(c)


# ---------------------------------------------------------------- 修法
def steady(c: Candidate, span: list[int], spec: MotionSpec) -> str | None:
    """抖动、抽动：标签帧段里上身和手臂做宽平滑，避开出手那几帧。"""
    a, b = max(0, span[0] - 4), min(c.frames - 1, span[1] + 4)
    if _looped(c):
        a, b = 0, c.frames - 1
    before = _jerk(c, a, b)
    _smooth(c, UPPER, a, b, 6, strike_window(c), root=False)
    if _lying(c, (a + b) // 2):  # 躺着不动时脚踝也不该翻
        _smooth(c, LEGS, a, b, 6, None)
    after = _jerk(c, a, b)
    return f"平滑 {a}–{b} 帧，抖动 {before:.1f} → {after:.1f}°/帧²" if after < 0.95 * before else None


def _jerk(c: Candidate, a: int, b: int) -> float:
    worst = 0.0
    for j in (*UPPER, *LEGS):
        qs = [mo.q_to_m(q) for q in _qs(c, j)]
        for f in range(max(1, a), min(c.frames - 2, b) + 1):
            d0 = mx.mul(mx.tr(qs[f - 1]), qs[f])
            d1 = mx.mul(mx.tr(qs[f]), qs[f + 1])
            worst = max(worst, math.degrees(mo.angle_between(d0, d1)))
    return worst


def follow_through(c: Candidate, span: list[int], spec: MotionSpec) -> str | None:
    """僵硬：前臂、手、头比躯干晚一点到（最多 2 帧），静止段加很轻的呼吸起伏。出手那几帧不拖。"""
    keep = strike_window(c)
    n, cyc = c.frames, _looped(c)
    m = n - 1 if cyc else n
    a, b = (0, n - 1) if cyc else (span[0], span[1])
    qs = {j: _qs(c, j) for j in ("UpperTorso", "Head", *ARMS)}
    lag = {"Head": 1.0, "LeftLowerArm": 1.0, "RightLowerArm": 1.0, "LeftHand": 2.0, "RightHand": 2.0}
    calm = [max(math.degrees(mo.angle_between(mo.q_to_m(q[max(0, f - 1)]), mo.q_to_m(q[min(n - 1, f + 1)]))) for q in qs.values())
            for f in range(n)]
    for f in range(m):
        w = 1.0 if cyc else _env(f, a, b, 6)
        if keep:
            w *= _ss(min(1.0, max(0, keep[0] - f, f - keep[1]) / 4))
        if w <= 0:
            continue
        for j, d in lag.items():
            x = f - d * w
            i = math.floor(x)
            q0, q1 = (qs[j][(k % m) if cyc else max(0, min(n - 1, k))] for k in (i, i + 1))
            _put(c, j, f, mo.slerp(q0, q1, x - i))
        quiet = w * _ss(1 - calm[f] / 2.5)
        if quiet > 0.01:
            per = m / max(1, round(m / (2.4 * c.fps))) if cyc else 2.4 * c.fps
            s = math.sin(2 * math.pi * f / per)
            for j, deg in (("UpperTorso", 1.6), ("LeftUpperArm", -2.2), ("RightUpperArm", -2.2)):
                h = math.radians(deg * s * quiet) / 2
                _put(c, j, f, mo.m_to_q(mx.mul(mo.q_to_m(qs[j][f]), mo.q_to_m((math.cos(h), math.sin(h), 0.0, 0.0)))))
    _close(c)
    return "手和头跟随滞后 1–2 帧，静止段加呼吸"


def exaggerate(c: Candidate, span: list[int], spec: MotionSpec, gain: float = 1.3) -> str | None:
    """幅度太小、姿势不到位：标签帧段里上身和手臂离开站姿的角度放大三成，关节总角度有上限。"""
    from animgen.tools import pose_check as pc

    if _lying(c, min(c.frames - 1, (span[0] + span[1]) // 2)):  # 躺着时离开站姿再放大只会把手脚抬离地面
        return None
    ref = pc.keypose_candidate(pc.IDLE, {})
    cyc = _looped(c)
    base = {}
    for j in UPPER:
        qs = _qs(c, j)
        if cyc:  # 循环按自己的平均姿势放大
            acc = [0.0] * 4
            for q in qs:
                k = 1 if sum(x * y for x, y in zip(qs[0], q)) >= 0 else -1
                acc = [x + k * y for x, y in zip(acc, q)]
            s = math.sqrt(sum(x * x for x in acc))
            base[j] = tuple(x / s for x in acc)
        else:
            base[j] = mo.m_to_q(mo.euler_m(ref.rotations[j][0]))
        for f in range(c.frames):
            w = 1.0 if cyc else _env(f, span[0], span[1], 6)
            if w <= 0:
                continue
            ang = math.degrees(mo.angle_between(mo.q_to_m(base[j]), mo.q_to_m(qs[f])))
            if ang < 1:
                continue
            cap = {"UpperTorso": 60, "Head": 45}.get(j, 150)
            g = 1 + (min(gain, max(1.0, cap / ang)) - 1) * w
            _put(c, j, f, _extrapolate(base[j], qs[f], g))
    _close(c)
    return f"{span[0]}–{span[1]} 帧上身幅度放大到 {gain} 倍"


def _extrapolate(a: mo.Quat, b: mo.Quat, t: float) -> mo.Quat:
    d = mo.m_to_q(mx.mul(mx.tr(mo.q_to_m(a)), mo.q_to_m(b)))
    if d[0] < 0:
        d = tuple(-x for x in d)  # type: ignore[assignment]
    half = math.acos(max(-1.0, min(1.0, d[0])))
    s = math.sin(half)
    if s < 1e-6:
        return b
    h = half * t
    return mo.m_to_q(mx.mul(mo.q_to_m(a), mo.q_to_m((math.cos(h), *(math.sin(h) * x / s for x in d[1:])))))


def _scale(c: Candidate, span: list[int], k: float) -> str | None:
    n = c.frames
    if _looped(c):
        m = max(12, round((n - 1) * k))
        _copy_into(c, _warp(c, [(0, 0), (m, n - 1)]))
        return f"一圈 {n - 1} → {m} 帧"
    a, b = max(0, span[0]), min(n - 1, span[1])
    if b - a < 3:
        a, b = max(0, a - 3), min(n - 1, b + 3)
    d = round((b - a) * k)
    if d == b - a or d < 2:
        return None
    knots = [(0, 0)] if a > 0 else []
    knots += [(a, a), (a + d, b)]
    if b < n - 1:
        knots.append((n - 1 + d - (b - a), n - 1))
    _copy_into(c, _warp(c, knots))
    return f"{a}–{b} 帧变成 {d} 帧"


def speed_up(c: Candidate, span: list[int], spec: MotionSpec) -> str | None:
    """太慢、拖沓：标签帧段压到七成。"""
    return _scale(c, span, 0.7)


def slow_down(c: Candidate, span: list[int], spec: MotionSpec) -> str | None:
    """太赶、看不清：标签帧段放慢到 1.4 倍。"""
    return _scale(c, span, 1.4)


def hold_longer(c: Candidate, span: list[int], spec: MotionSpec, extra: int = 9) -> str | None:
    """高潮停得太短：在标签帧段里最静的一帧附近多停约 0.3 秒（继续很慢地动，不冻住）。"""
    if _looped(c):
        return None
    e = mo.motion_energy(c)
    a, b = max(2, span[0]), min(c.frames - 4, span[1])
    if b < a:
        return None
    f = min(range(a, b + 1), key=lambda x: e[x] + e[x + 1])
    _copy_into(c, _warp(c, [(0, 0), (f, f), (f + 2 + extra, f + 2), (c.frames - 1 + extra, c.frames - 1)]))
    return f"第 {f} 帧多停 {extra} 帧"


def trim_extra(c: Candidate, span: list[int], spec: MotionSpec) -> str | None:
    """多余的小动作：在片头就裁掉，在片尾就直接收回站姿，在中间就从前一个姿势平着过渡到后一个。"""
    from animgen.tools import pose_check as pc

    if _looped(c):
        return None
    n = c.frames
    a, b = max(0, span[0]), min(n - 1, span[1])
    if b - a > 0.6 * n:
        return None
    if b >= n - 1 - max(4, 0.08 * n) and a >= 0.4 * n:
        ref = pc.keypose_candidate(pc.IDLE, {})
        d = min(14, n - a - 1)
        if d < 4 or not spec.end_pose:
            return None
        end = a + d
        from_q = {j: _qs(c, j) for j in c.rotations}
        upper_only = [j for j in c.rotations if j in UPPER]  # 腿照原来的走，脚才不滑
        for f in range(a, end + 1):
            w = _ss((f - a) / d)
            for j in upper_only:
                _put(c, j, f, mo.slerp(from_q[j][f], mo.m_to_q(mo.euler_m(ref.rotations[j][0])), w))
        keep = min(n, end + 5)
        for f in range(end, keep):
            for j in upper_only:
                c.rotations[j][f] = list(c.rotations[j][end])
        if keep < n:
            for tr in c.rotations.values():
                del tr[keep:]
            del c.root[keep:]
            c.frames = keep
        return f"第 {a} 帧起直接收回站姿，片长 {n} → {c.frames} 帧"
    if a <= 0.1 * n:
        if n - b < 15:
            return None
        cut = b - 4 if a < 3 else b - a
        _copy_into(c, _warp(c, [(0, max(0, cut)), (n - 1 - max(0, cut), n - 1)]))
        return f"裁掉片头 {max(0, cut)} 帧"
    keep = strike_window(c)
    if keep and a <= keep[1] and b >= keep[0]:
        return None
    qs = {j: _qs(c, j) for j in UPPER}
    for f in range(a + 1, b):
        t = _ss((f - a) / (b - a))
        for j in UPPER:
            _put(c, j, f, mo.slerp(qs[j][a], qs[j][b], t))
    return f"{a}–{b} 帧上身改成平着过渡"


def lower_hands(c: Candidate, span: list[int], spec: MotionSpec) -> str | None:
    """手挡脸、贴头：贴着头的手压到下巴以下、往外让一点。真的举过头顶的手不动，出手的那只手在出手窗口里不动。"""
    n, cyc = c.frames, _looped(c)
    keep = strike_window(c)
    from animgen.tools.strike_sheet import find_strike

    hot = (find_strike(c) or {}).get("hand") if keep else None
    a, b = (0, n - 1) if cyc else (max(0, span[0] - 3), min(n - 1, span[1] + 3))
    fk = [mo.fk_frame(c, f) for f in range(n)]
    moved = 0
    for s in SIDES:
        need = [0.0] * n
        for f in range(a, b + 1):
            if f"{s}Hand" == hot and keep and keep[0] <= f <= keep[1]:
                continue
            (Rh, ph), (_, hd) = fk[f]["Head"], fk[f][f"{s}Hand"]
            d = mx.mv(mx.tr(Rh), mx.sub(hd, ph))
            if math.hypot(d[0], d[2]) < 1.45 and -1.05 < d[1] < 0.75 and d[2] < 0.7:
                need[f] = d[1] + 1.05  # 手心压到头中心以下约 1 stud
        if not any(need):
            continue
        k = 5
        top = [max((need[i % (n - 1)] if cyc else need[i]) for i in range(f - k, f + k + 1) if cyc or 0 <= i < n) for f in range(n)]
        for f in range(n):
            w = [top[i % (n - 1)] if cyc else top[i] for i in range(f - k, f + k + 1) if cyc or 0 <= i < n]
            d = sum(w) / len(w)
            if d > 0.02:
                wrist = pg._joint(fk[f], f"{s}Hand")
                out = -0.12 if s == "Left" else 0.12
                pg._pin_hand(c, f, s, [wrist[0] + out * min(1.0, d), wrist[1] - d, wrist[2]])
                moved += 1
    _close(c)
    return f"{moved} 帧次的手压到下巴以下" if moved else None


def _lying(c: Candidate, f: int, parts: dict[str, Any] | None = None) -> bool:
    p = parts or mo.fk_frame(c, f)
    return abs(p["UpperTorso"][0][1][1]) < 0.55 and abs(p["LowerTorso"][0][1][1]) < 0.55 and \
        min(_low(p, "UpperTorso"), _low(p, "LowerTorso")) < 0.7


def settle_ground(c: Candidate, span: list[int], spec: MotionSpec) -> str | None:
    """悬空：躺着的帧让背贴地、手脚用 IK 落到地上；站着、跪着的帧把整个人放低到最低的脚或膝盖着地。腾空段（脚离地 0.6 以上）不动。"""
    n = c.frames
    fk = [mo.fk_frame(c, f) for f in range(n)]
    lie = [_lying(c, f, fk[f]) for f in range(n)]
    drop, on = [0.0] * n, [0.0] * n
    a, b = max(0, span[0] - 2), min(n - 1, span[1] + 2)
    if any(lie[a:b + 1]):  # 从第一帧躺平起，后面躺着的都一起处理，不留半截
        idx = [f for f in range(n) if lie[f]]
        for f in range(n):
            w = max((_ss(1 - abs(f - i) / 5) for i in idx if abs(f - i) < 5), default=0.0)
            on[f] = w
            drop[f] = w * min(_low(fk[f], "UpperTorso"), _low(fk[f], "LowerTorso"))
    else:
        for f in range(n):
            w = 1.0 if _looped(c) else _env(f, a, b, 4)
            low = min(_low(fk[f], p) for p in (*(f"{s}Foot" for s in SIDES), *(f"{s}LowerLeg" for s in SIDES)))
            if w > 0 and 0.02 < low < 0.6:
                drop[f] = w * low
    if max(map(abs, drop)) < 0.03:
        return None
    k = 2
    d = [sum(drop[max(0, f - k):f + k + 1]) / len(drop[max(0, f - k):f + k + 1]) for f in range(n)]
    g = mo.ground_y()
    for f in range(n):
        c.root[f][1] = round(c.root[f][1] - d[f], 4)
        if on[f] <= 0:
            continue
        for s in SIDES:
            for limb, cap in ((("UpperLeg", "LowerLeg", "Foot"), 0.6), (("UpperArm", "LowerArm", "Hand"), 0.9)):
                p = mo.fk_frame(c, f)
                end = s + limb[2]
                low = _low(p, end)
                lift = -low if low < 0 else -min(low, cap) * on[f]
                if abs(lift) > 0.01:
                    j = pg._joint(p, end)
                    pg._pin_hand(c, f, s, [j[0], j[1] + lift, j[2]], limb)
        p = mo.fk_frame(c, f)
        h = _low(p, "Head")
        if h < -0.02:  # 后脑勺压进地里：抬一点头
            for _ in range(12):
                q = mo.m_to_q(mo.euler_m(c.rotations["Head"][f]))
                t = -math.radians(3) / 2
                _put(c, "Head", f, mo.m_to_q(mx.mul(mo.q_to_m(q), mo.q_to_m((math.cos(t), math.sin(t), 0.0, 0.0)))))
                h2 = _low(mo.fk_frame(c, f), "Head")
                if h2 >= -0.02 or h2 <= h:
                    break
                h = h2
    _close(c)
    rest = [f for f in range(n) if on[f] > 0.99]
    if len(rest) > 12:  # 落定以后不再抖
        _smooth(c, [*UPPER, *LEGS], rest[0] + 6, rest[-1], 8, None, root=False)
    return f"{'背贴地，手脚落地' if rest else '放低到脚着地'}，最多降 {max(d):.2f} stud"


def launch_arc(c: Candidate, span: list[int], spec: MotionSpec) -> str | None:
    """该腾空却贴着地：标签帧段叠一段抛物线，高度按重力和滞空时间算；仰面落地时再轻轻弹一下。"""
    if _looped(c):
        return None
    a, b = max(1, span[0]), min(c.frames - 2, span[1])
    mid, need = (a + b) / 2, round(0.4 * c.fps)
    if b - a < need:
        a, b = max(1, round(mid - need / 2)), min(c.frames - 2, round(mid + need / 2))
    if b - a > 0.8 * c.fps:  # 帧段比真腾空长：取骨盆动得最快的 0.6 秒
        w = round(0.6 * c.fps)
        v = [math.dist(c.root[f], c.root[f - 1]) if f else 0.0 for f in range(c.frames)]
        a = max(range(a, b - w + 1), key=lambda x: sum(v[x:x + w]))
        b = a + w
    t = (b - a) / c.fps
    h = GRAVITY * t * t / 8
    feet = c.foot_pos or mo.compute_feet(c)
    have = max(min(feet[k][f][1] for k in r15.FEET) for f in range(a, b + 1))
    h -= have
    if h < 0.15:
        return None
    for f in range(a, b + 1):
        u = (f - a) / (b - a)
        c.root[f][1] = round(c.root[f][1] + 4 * h * u * (1 - u), 4)
    if _lying(c, min(c.frames - 1, b + 2)):
        for i in range(1, 8):
            if b + i < c.frames:
                u = i / 8
                c.root[b + i][1] = round(c.root[b + i][1] + 4 * 0.22 * u * (1 - u), 4)
    return f"{a}–{b} 帧腾空，离地 {h + have:.2f} stud"


def foot_lock(c: Candidate, span: list[int], spec: MotionSpec) -> str | None:
    """脚滑：标签帧段里贴着地的脚钉在这一段的平均落点上，段两头各 4 帧渐入渐出。"""
    if _looped(c):
        return None
    g_y, done = mo.ground_y(), 0
    feet = mo.compute_feet(c)
    for s in SIDES:
        tr = feet[f"{s}Foot"]
        runs: list[list[int]] = []
        for f in range(c.frames):
            v = math.dist(tr[f][::2], tr[max(0, f - 1)][::2]) * c.fps
            if tr[f][1] < 0.12 and v < 4.0:
                if runs and runs[-1][1] == f - 1:
                    runs[-1][1] = f
                else:
                    runs.append([f, f])
        for a, b in runs:
            if b - a < 4 or b < span[0] - 3 or a > span[1] + 3 or math.dist(tr[a][::2], tr[b][::2]) < 0.05:
                continue
            m = (a + b) // 2
            pos, yaw, heel = pg._foot_now(c, m, s)
            if abs(heel) < 12:
                heel = 0.0
            for f in range(max(0, a - 4), min(c.frames - 1, b + 4) + 1):
                pg._pin_leg(c, f, s, (pos, yaw, heel, 0.0), _env(f, a, b, 4), g_y)
            done += 1
    return f"钉住 {done} 段落脚" if done else None


def clear_wider(c: Candidate, span: list[int], spec: MotionSpec) -> str | None:
    """穿模：手臂离头和胸再留一点空隙（默认的修正允许陷进去一点，真人体型上就看得见）。"""
    from animgen.tools import arm_clear

    done = arm_clear.clear_arms(c, cyclic=_looped(c), allow={"Head": -0.1, "UpperTorso": -0.04, "ground": 0.0})
    return f"手臂再让开：{ {k: v['max_turn'] for k, v in done.items()} } 度" if done else None


def snap(c: Candidate, span: list[int], spec: MotionSpec) -> str | None:
    """出手软：只变速，出手压到 4 帧、命中停一下，不改身体姿势。"""
    if _looped(c):
        return None
    out, _, n = _force(c, {"strike_frames": 4, "hold": 4}, layer=False)
    _copy_into(c, out)
    return f"出手压到 {n} 帧，命中停 4 帧"


def drive(c: Candidate, span: list[int], spec: MotionSpec) -> str | None:
    """没有全身发力：按出手方向自动选力度层预设；左手出手先镜像成右手，套完再镜像回来。"""
    from animgen.tools.strike_sheet import find_strike, kick_foot

    if _looped(c) or "force_layer" in c.meta or kick_foot(c):
        return None
    s = find_strike(c)
    if not s or not s["hand"].endswith("Hand"):  # 力度层只会改出手的手，肩撞、肘击不套
        return None
    side = s["hand"][:-4]
    fk = [mo.fk_frame(c, f) for f in (max(0, s["peak"] - 3), s["contact"])]
    rel = [mx.sub(p[s["hand"]][1], p["UpperTorso"][1]) for p in fk]
    # 拍胸、鼓掌这类手往身上收的，套出拳的发力会把整个动作带歪（捶胸 0.61 掉到 0.34，2026-12-22）
    if spec.category != "combat" or math.hypot(*rel[1]) < math.hypot(*rel[0]) + 0.15:
        return None
    d = mx.sub(rel[1], rel[0])
    fwd, up, across = -d[2], d[1], abs(d[0])
    preset = "uppercut_right" if up > 1.1 * max(fwd, across) else "slash_right" if across > fwd or up < -0.8 * fwd else "straight_right"
    work = mirror(c) if side == "Left" else c
    out, _, n = _force(work, {"preset": preset}, layer=True)
    _copy_into(c, mirror(out) if side == "Left" else out)
    return f"{'左手镜像后' if side == 'Left' else ''}套力度层 {preset}，出手 {n} 帧"


def _force(c: Candidate, opts: dict[str, Any], layer: bool):
    from animgen.tools.hard_check import hard_check

    bare = MotionSpec(clip="x", category="combat", text="", frames=c.frames, fps=c.fps, start_pose=None, end_pose=None)
    out, warp, _, n = fl.apply_checked(c, opts, lambda x: hard_check(x, bare, {}, _LIB), do_layer=layer)
    return out, warp, n


def mirror(c: Candidate) -> Candidate:
    """左右镜像（关节互换，旋转按 X 轴镜像）。"""
    out = copy.deepcopy(c)
    swap = lambda j: j.replace("Left", "R#").replace("Right", "Left").replace("R#", "Right")  # noqa: E731
    out.rotations = {}
    for j, tr in c.rotations.items():
        out.rotations[swap(j)] = [[round(v, 5) for v in mx.euler_xyz([[m[0][0], -m[0][1], -m[0][2]], [-m[1][0], m[1][1], m[1][2]],
                                                                      [-m[2][0], m[2][1], m[2][2]]])]
                                  for m in (mo.euler_m(e) for e in tr)]
    out.root = [[-r[0], r[1], r[2]] for r in c.root]
    if out.meta.get("strike_part"):
        out.meta["strike_part"] = swap(out.meta["strike_part"])
    out.foot_pos = mo.compute_feet(out)
    return out


from animgen.config import REPO_ROOT as _ROOT  # noqa: E402

_LIB = _ROOT / "library"

FIXES: dict[str, Callable[[Candidate, list[int], MotionSpec], str | None]] = {
    f.__name__: f for f in (steady, follow_through, exaggerate, speed_up, slow_down, hold_longer, trim_extra, lower_hands,
                            settle_ground, launch_arc, foot_lock, clear_wider, snap, drive)}
# 合起来用时的先后：先改姿势，再改节奏，最后处理贴地和穿模。改长度的放在后面，前面的帧段才还对得上
ORDER = ["drive", "exaggerate", "lower_hands", "foot_lock", "launch_arc", "settle_ground", "steady", "follow_through",
         "clear_wider", "snap", "hold_longer", "slow_down", "speed_up", "trim_extra"]


def _errors(c: Candidate, spec: MotionSpec) -> set[str]:
    from animgen.tools.hard_check import hard_check

    t = copy.deepcopy(c)
    t.foot_pos = mo.compute_feet(t)
    if not _looped(t):
        mo.ground_fix(t)
    return {i.check for i in hard_check(t, spec, {}, _LIB).issues if i.severity == "error"}


def apply(cand: Candidate, plan: list[tuple[str, list[int]]], spec: MotionSpec, cid: str) -> tuple[Candidate, list[dict[str, Any]]]:
    """依次套几个修法，返回新候选和每一步做了什么；没有效果的步骤 note 为 None。"""
    c = copy.deepcopy(cand)
    c.id = cid
    log = []
    done = False
    before = _errors(c, spec)
    for op, span in sorted(plan, key=lambda x: (ORDER.index(x[0]), -x[1][0])):  # 同类的从后往前做，帧号不会错位
        span = [max(0, min(int(span[0]), c.frames - 1)), max(0, min(int(span[1]), c.frames - 1))]
        keep = copy.deepcopy(c)
        try:
            note = FIXES[op](c, span, spec)
        except (ValueError, ZeroDivisionError, IndexError) as e:
            note, c = None, keep
            log.append({"op": op, "frames": span, "note": None, "error": str(e)})
            continue
        new = _errors(c, spec) - before if note else set()
        if new:  # 修法带来新的硬伤（多半是关节翻转）就撤回这一步
            log.append({"op": op, "frames": span, "note": None, "error": f"带来新问题 {'、'.join(sorted(new))}，已撤回"})
            c = keep
            continue
        if note is None:
            c = keep
        done = done or note is not None
        log.append({"op": op, "frames": span, "note": note})
    c.id = cid
    c.foot_pos = mo.compute_feet(c)
    if done and not _looped(c) and mo.ground_fix(c) > 0.005:
        log.append({"op": "ground_fix", "note": "修完有脚穿地，抬高"})
    c.meta["reworked_from"] = cand.id
    c.meta["rework"] = log
    return c, log
