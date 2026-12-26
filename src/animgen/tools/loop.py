"""程序动作的周期接缝和脚步测量，复用 fb1349a 的四元数算法。"""
from __future__ import annotations

import math
from typing import Any

from animgen.datatypes import Candidate

# ---------------------------------------------------------------- 四元数小工具（只依赖 motion_ops）
def _quats(cand: Candidate) -> dict[str, list[tuple[float, float, float, float]]]:
    from animgen.tools.motion_ops import euler_m, m_to_q

    out = {}
    for j, tr in cand.rotations.items():
        qs = []
        for e in tr:
            q = m_to_q(euler_m(e))
            if qs and sum(a * b for a, b in zip(q, qs[-1])) < 0:  # 保持符号连续
                q = tuple(-x for x in q)
            qs.append(q)
        out[j] = qs
    return out


def _qmul(a, b):
    aw, ax, ay, az = a
    bw, bx, by, bz = b
    return (aw * bw - ax * bx - ay * by - az * bz,
            aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw)


def _qinv(q):
    return (q[0], -q[1], -q[2], -q[3])


def _qangle(a, b) -> float:
    d = abs(sum(x * y for x, y in zip(a, b)))
    return 2 * math.acos(min(1.0, d))


# ---------------------------------------------------------------- 找周期
def contact_steps(contacts: dict[str, str]) -> list[dict[str, Any]]:
    """触地串（循环里的 L 帧，"1" = 触地）→ 落脚帧：0 变 1 的那一帧，按首尾相接算。"""
    out = []
    for foot, c in contacts.items():
        L = len(c)
        out.extend({"foot": foot, "frame": f} for f in range(L) if c[f] == "1" and c[f - 1] == "0")
    return sorted(out, key=lambda s: s["frame"])


def contact_spans(c: str) -> list[list[int]]:
    """触地串 → 触地段 [起, 止]（不跨首尾；跨首尾的段拆成两段）。"""
    spans, start = [], None
    for f, ch in enumerate(c + "0"):
        if ch == "1" and start is None:
            start = f
        elif ch != "1" and start is not None:
            spans.append([start, f - 1])
            start = None
    return spans


def world_feet(cand: Candidate) -> dict[str, list[list[float]]]:
    """原地循环的脚位置加回被去掉的匀速平移：等于游戏里 Humanoid 以自然速度推着走时脚在世界里的位置。
    站立脚在这个坐标下不动，才说明“按自然速度播放时不滑”。"""
    from animgen.tools.motion_ops import compute_feet

    lp = cand.meta.get("loop") or {}
    feet = cand.foot_pos or compute_feet(cand)
    if not lp.get("in_place"):
        return feet
    L = lp["period_frames"]
    dx, dz = lp["drift"]
    return {foot: [[p[0] + dx * f / L, p[1], p[2] + dz * f / L] for f, p in enumerate(pos)] for foot, pos in feet.items()}


def _acc(qj, f0: int, f1: int, f2: int) -> float:
    """f0 → f1 → f2 两步角速度之差（°/帧²）。"""
    return math.degrees(_qangle(_qmul(qj[f1], _qinv(qj[f0])), _qmul(qj[f2], _qinv(qj[f1]))))


def seam_jerk(cand: Candidate, src: Candidate | None = None, a: int | None = None, b: int | None = None) -> dict[str, Any]:
    """接缝处的角加速度（°/帧²），和动作自身在切点的角加速度比。

    只看接缝的绝对值会误判：走路常常正好在脚跟落地那一帧最顺（姿势和速度都对得上），而落地那一帧
    脚本来就有 10° 以上的角加速度。所以每个关节拿接缝值减去原动作在第 a、b 帧的较大值，
    多出来的部分（seam_extra_deg）才是接缝带来的。没给原动作时退回和循环内部的 95 分位比。"""
    qs = _quats(cand)
    sq = _quats(src) if src is not None and a is not None and b is not None else None
    L = cand.frames - 1
    seam, extra, worst, inner = 0.0, 0.0, "", []
    for j, qj in qs.items():
        s = _acc(qj, L - 1, 0, 1)
        seam = max(seam, s)
        inner.extend(_acc(qj, f - 1, f, f + 1) for f in range(1, L))
        if sq is not None and 0 < a and b + 1 < src.frames:
            nat = max(_acc(sq[j], a - 1, a, a + 1), _acc(sq[j], b - 1, b, b + 1))
            if s - nat > extra:
                extra, worst = s - nat, j
    inner.sort()
    p95 = inner[int(0.95 * (len(inner) - 1))] if inner else 0.0
    out = {"seam_deg": round(seam, 2), "inner_p95_deg": round(p95, 2)}
    if sq is not None:
        out.update({"seam_extra_deg": round(extra, 2), "seam_worst_joint": worst})
    return out
