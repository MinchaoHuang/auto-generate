"""把动作换到真人体型（Masculine / Feminine）上，不需要 Studio。自查图和“手在躯干上哪里”用它。

动画只存关节角，同一套角度在肩窄、手臂细长的体型上，手会落到别处。Studio 播放前会先按体型贴地（rootFit）、
对齐接触（contactFit），这里是 studio/src/ProceduralLayers.luau 那两个函数的 Python 版，**改那边时这边要一起改**。
体型尺寸在 library/bodies.json，是从 Studio 的测试体型量出来的。
"""

from __future__ import annotations

import json
import math
from functools import lru_cache
from typing import Any

from .. import r15
from ..datatypes import Candidate
from . import airborne
from . import mixamo as mx
from . import motion_ops as mo

V3 = list[float]
CF = tuple[Any, V3]
NAMES = ("Masculine", "Feminine")
REF_LEG = 1.9305
SIDES = ("Left", "Right")
ORDER = ("LowerTorso", "UpperTorso", "Head", *(s + p for s in SIDES for p in ("UpperArm", "LowerArm", "Hand", "UpperLeg", "LowerLeg", "Foot")))


@lru_cache(maxsize=4)
def load(body: str) -> dict[str, Any]:
    d = json.loads((mx.REPO / "library" / "bodies.json").read_text(encoding="utf-8"))[body]
    for rows in d["outline"].values():  # 最顶、最底一圈可能只剩一个点，给个最小半宽
        rows[:] = [[cx, cz, max(rx, 0.05), max(rz, 0.05)] for cx, cz, rx, rz in rows]
    return d


def _add(a: V3, b: V3, k: float = 1.0) -> V3:
    return [x + k * y for x, y in zip(a, b)]


def _len(a: V3) -> float:
    return math.sqrt(mx.dot(a, a))


def _clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def _axis(axis: V3, rad: float) -> Any:
    h = rad / 2
    return mo.q_to_m((math.cos(h), *(math.sin(h) * x for x in axis)))


def _align(a: V3, b: V3) -> Any:
    if _len(a) < 1e-5 or _len(b) < 1e-5:
        return mo.I3
    u, v = mx.norm(a), mx.norm(b)
    ax = mx.cross(u, v)
    n = _len(ax)
    return mo.I3 if n < 1e-6 else _axis([x / n for x in ax], math.atan2(n, mx.dot(u, v)))


def _lowest(cf: CF, size: V3) -> float:
    return cf[1][1] - sum(abs(cf[0][1][k]) * size[k] for k in range(3)) / 2


def _half(rel: Any, size: V3) -> V3:
    return [sum(abs(rel[i][k]) * size[k] / 2 for k in range(3)) for i in range(3)]


def _map_axis(c: float, t: float, t2: float, h: float, h2: float) -> float:
    a = abs(c)
    out = a * t2 / t if a <= t else t2 + (a - t) * h2 / h if a <= t + h else t2 + h2 + (a - t - h)
    return -out if c < 0 else out


def _sample(track: dict[str, Any] | None, x: float) -> list[float] | None:
    if not track:
        return None
    x -= track["start"]
    rows = track["rows"]
    if x <= -1 or x >= len(rows):
        return None
    return rows[int(_clamp(x, 0, len(rows) - 1))]


class _Rig:
    """一个体型在某一帧的姿势；rot、move 是各关节的 Transform。"""

    def __init__(self, body: str):
        d = load(body)
        self.sizes, self.joints = d["sizes"], d["joints"]
        g = []
        for s in SIDES:
            y = 0.0
            for n in ("LowerTorso", s + "UpperLeg", s + "LowerLeg", s + "Foot"):
                y += self.joints[n][0][1] - self.joints[n][1][1]
            g.append(y - self.sizes[s + "Foot"][1] / 2)
        self.ground = min(g)
        j = self.joints
        self.leg = (j["LeftUpperLeg"][1][1] - j["LeftLowerLeg"][0][1] + j["LeftLowerLeg"][1][1] - j["LeftFoot"][0][1]) / REF_LEG

    def pose(self, cand: Candidate, f: int) -> None:
        self.rot = {j: mo.euler_m(cand.rotations[j][f]) if j in cand.rotations else mo.I3 for j in r15.JOINTS}
        self.move = {j: [0.0, 0.0, 0.0] for j in r15.JOINTS}
        if cand.root:
            self.move["LowerTorso"] = list(cand.root[f])

    def cf(self, name: str) -> CF:
        if name == "HumanoidRootPart":
            return mo.I3, [0.0, 0.0, 0.0]
        R, p = self.cf(r15.PARENT[name])
        c0, c1 = self.joints[name]
        q = mx.mul(R, self.rot[name])
        return q, mx.sub(_add(p, mx.mv(R, _add(c0, self.move[name]))), mx.mv(q, c1))

    def at(self, name: str, local: V3) -> V3:
        R, p = self.cf(name)
        return _add(p, mx.mv(R, local))

    def pin(self, name: str) -> V3:
        """这个部件自己的关节点。"""
        return self.at(name, self.joints[name][1])

    def put(self, name: str, parent: CF, want: CF) -> None:
        c0, c1 = self.joints[name]
        back = mx.tr(parent[0])
        self.rot[name] = mx.mul(back, want[0])
        joint = _add(want[1], mx.mv(want[0], c1))
        self.move[name] = mx.sub(mx.mv(back, mx.sub(joint, parent[1])), c0)

    def reach(self, side: str, limb: str, goal: V3) -> None:
        """手或脚移到 goal，自己的朝向和弯曲方向不变（两段骨骼 IK）。"""
        n1, n2, n3 = (side + x for x in (("UpperArm", "LowerArm", "Hand") if limb == "arm" else ("UpperLeg", "LowerLeg", "Foot")))
        P, A, B, C = self.cf(r15.PARENT[n1]), self.cf(n1), self.cf(n2), self.cf(n3)
        S, E, W = self.pin(n1), self.pin(n2), self.pin(n3)
        to = mx.sub(_add(W, mx.sub(goal, C[1])), S)
        a, b, dist = _len(mx.sub(E, S)), _len(mx.sub(W, E)), _len(to)
        if dist < 1e-4:
            return
        d = _clamp(dist, abs(a - b) + 0.02, (a + b) * 0.998)
        u = mx.norm(to)
        W2 = _add(S, u, d)
        Q = _align(mx.sub(W, S), to)
        e1 = mx.mv(Q, mx.sub(E, S))
        perp = _add(e1, u, -mx.dot(e1, u))
        if _len(perp) < 1e-3:
            z = mx.mv(Q, [row[2] for row in A[0]])
            perp = _add(z, u, -mx.dot(z, u))
        ca = _clamp((a * a + d * d - b * b) / (2 * a * d), -1, 1)
        E2 = _add(_add(S, u, a * ca), mx.norm(perp), a * math.sqrt(1 - ca * ca))
        R1 = mx.mul(_align(e1, mx.sub(E2, S)), Q)
        R2 = mx.mul(_align(mx.mv(R1, mx.sub(W, E)), mx.sub(W2, E2)), R1)
        A2 = mx.mul(R1, A[0]), _add(S, mx.mv(R1, mx.sub(A[1], S)))
        B2 = mx.mul(R2, B[0]), _add(E2, mx.mv(R2, mx.sub(B[1], E)))
        self.put(n1, P, A2)
        self.put(n2, A2, B2)
        self.put(n3, B2, (C[0], _add(C[1], mx.sub(W2, W))))

    def lean(self, side: str, goal: V3, w: float) -> None:
        """手够不着时上身往前俯，头保持原来的朝向。"""
        S, E, wrist = self.pin(side + "UpperArm"), self.pin(side + "LowerArm"), self.pin(side + "Hand")
        to = mx.sub(_add(wrist, mx.sub(goal, self.cf(side + "Hand")[1])), S)
        short = _len(to) - (_len(mx.sub(E, S)) + _len(mx.sub(wrist, E))) * 0.995
        if short <= 0:
            return
        T, H, P, waist = self.cf("UpperTorso"), self.cf("Head"), self.cf("LowerTorso"), self.pin("UpperTorso")
        ax = mx.cross(mx.sub(S, waist), mx.norm(to))
        n = _len(ax)
        if n < 0.05:
            return
        R = _axis([x / n for x in ax], min(short / n, math.radians(30)) * w)
        T2 = mx.mul(R, T[0]), _add(waist, mx.mv(R, mx.sub(T[1], waist)))
        self.put("UpperTorso", P, T2)
        c0, c1 = self.joints["Head"]
        neck = _add(T2[1], mx.mv(T2[0], c0))
        self.put("Head", T2, (H[0], mx.sub(neck, mx.mv(H[0], c1))))

    def low(self, name: str) -> float:
        return (mo._capsule_lowest_y if "Leg" in name else lambda R, p, s: _lowest((R, p), s))(*self.cf(name), self.sizes[name])


def _fit_root(rig: _Rig, clear: float, ground: float = 1.0) -> None:
    """ground 是贴地的权重：腾空中段是 0，只按腿长缩放高度（airborne.on_ground）。"""
    m = rig.move["LowerTorso"]
    x, z = m[0] * rig.leg, m[2] * rig.leg
    rest = rig.ground
    now = min(rig.low(p) for p in mo.BODY_PARTS)
    rig.move["LowerTorso"] = [x, (m[1] + rest + rig.leg * clear - now) * ground + m[1] * rig.leg * (1 - ground), z]


def _fit_contact(rig: _Rig, data: dict[str, Any], f: float) -> None:
    g, sizes = rig.ground, rig.sizes
    back = _sample(data.get("back"), f)
    flat = back[1] if back else 0.0
    if flat > 0:
        y = min(_lowest(rig.cf(p), sizes[p]) for p in ("UpperTorso", "LowerTorso")) - g
        rig.move["LowerTorso"][1] += (back[0] - y) * flat
        for i, s in enumerate(SIDES):
            foot = s + "Foot"
            d = _lowest(rig.cf(foot), sizes[foot]) - g - back[2 + i]
            if d > 1e-3:
                rig.reach(s, "leg", _add(rig.cf(foot)[1], [0, -d * flat, 0]))
            for _ in range(2):
                low = min(_lowest(rig.cf(foot), sizes[foot]), rig.low(s + "LowerLeg"))
                if low < g - 1e-3:
                    rig.reach(s, "leg", _add(rig.cf(foot)[1], [0, (g - low) * flat, 0]))
    drop, knee = 0.0, {"Left": 0.0, "Right": 0.0}
    for s in SIDES:
        r = _sample((data.get("knees") or {}).get(s), f)
        if r:
            size = sizes[s + "LowerLeg"]
            rad = min(size) / 2
            y = rig.at(s + "LowerLeg", [0, size[1] / 2 - rad, 0])[1] - rad - g
            knee[s] = r[1] * (1 - flat)
            drop = max(drop, (y - r[0]) * knee[s])
    if drop > 1e-3:
        feet = {s: rig.cf(s + "Foot")[1] for s in SIDES}
        rig.move["LowerTorso"][1] -= drop
        for s in SIDES:
            now = rig.cf(s + "Foot")
            up = max(0.0, g - _lowest(now, sizes[s + "Foot"]))
            to = _add(now[1], [0, up, 0])
            rig.reach(s, "leg", _add(feet[s], mx.sub(to, feet[s]), knee[s]))
    for s in SIDES:
        r, foot = _sample((data.get("feet") or {}).get(s), f), s + "Foot"
        if r and r[1] > 0:
            d = _lowest(rig.cf(foot), sizes[foot]) - g - r[0]
            if abs(d) > 1e-3:
                rig.reach(s, "leg", _add(rig.cf(foot)[1], [0, -d * r[1] * (1 - flat), 0]))
    for i, s in enumerate(SIDES):
        r, name = _sample((data.get("hands") or {}).get(s), f), s + "Hand"
        if r:
            H, size = rig.cf(name), sizes[name]
            acc, total = [0.0, 0.0, 0.0], 0.0
            for k, anchor in ((0, "UpperTorso"), (4, "Head")):
                w = r[k + 3]
                if w > 0:
                    A = rig.cf(anchor)
                    rel = mx.mul(mx.tr(A[0]), H[0])
                    h, h2 = _half(rel, r15.PART_SIZES["LeftHand"]), _half(rel, size)
                    v = [_map_axis(r[k + a], r15.PART_SIZES[anchor][a] / 2, sizes[anchor][a] / 2, h[a], h2[a]) for a in range(3)]
                    acc, total = _add(acc, _add(A[1], mx.mv(A[0], v)), w), total + w
            if r[9] > 0:
                hip = rig.cf("LowerTorso")[1]
                goal = [hip[0] + r[10] * rig.leg, H[1][1] + g + r[8] - _lowest(H, size), hip[2] + r[11] * rig.leg]
                rig.lean(s, goal, r[9])
                acc, total = _add(acc, goal, r[9]), total + r[9]
            if total > 1e-3:
                to = [x / total for x in acc]
                rig.reach(s, "arm", _add(H[1], mx.sub(to, H[1]), min(1.0, total)))
        if flat > 0:
            for _ in range(2):
                up = g + back[4 + i] - _lowest(rig.cf(name), sizes[name])
                if abs(up) > 1e-3:
                    rig.reach(s, "arm", _add(rig.cf(name)[1], [0, up * flat, 0]))
    st = _sample(data.get("strike"), f)
    if st and st[1] > 0:
        s = data["strike"]["side"]
        p = rig.cf(s + "Hand")[1]
        short = min(0.9, st[0] + p[2]) * st[1]
        if short > 0.02:
            goal = _add(p, [0, 0, -short])
            feet = {x: rig.cf(x + "Foot")[1] for x in SIDES}
            rig.move["LowerTorso"][2] -= min(short * 0.5, 0.3)
            for x in SIDES:
                rig.reach(x, "leg", feet[x])
            rig.lean(s, goal, 1.0)
            rig.reach(s, "arm", goal)


def _fit_pivots(rig: _Rig, data: dict[str, Any], f: float) -> None:
    """拧脚时前脚掌钉在一个点上：位置按腿长缩放，脚的朝向不变，只动腿。"""
    for s in SIDES:
        r = _sample((data.get("pivots") or {}).get(s), f)
        if r and r[2] > 0:
            R, p = rig.cf(s + "Foot")
            b = mo.ball(R, p, rig.sizes[s + "Foot"])
            rig.reach(s, "leg", _add(p, [r[0] * rig.leg - b[0], 0.0, r[1] * rig.leg - b[2]], r[2]))


def fit(cand: Candidate, body: str, frames: list[int] | None = None) -> list[dict[str, CF]]:
    """这几帧在这个体型上各部件的 (旋转, 中心)，HumanoidRootPart 坐标系，和 Studio 截帧时看到的姿势一致。"""
    rig, clear, contact = _Rig(body), mo.clearance(cand), mo.contact_track(cand)
    air, out = airborne.air_spans(cand), []
    for f in range(cand.frames) if frames is None else frames:
        rig.pose(cand, f)
        _fit_root(rig, clear[f], airborne.on_ground(air, f))
        if contact:
            _fit_contact(rig, contact, f)
            _fit_pivots(rig, contact, f)
        out.append({"HumanoidRootPart": (mo.I3, [0.0, 0.0, 0.0]), **{n: rig.cf(n) for n in ORDER}})
    return out


def ground(body: str) -> float:
    return _Rig(body).ground


def surface(body: str, part: str, around: int = 12) -> list[V3]:
    """部件外形的表面点（本地坐标），按高度一圈一圈。"""
    d = load(body)
    h = [x / 2 for x in d["sizes"][part]]
    rows = d["outline"][part]
    return [[(cx + rx * math.cos(t)) * h[0], (-1 + 2 * i / (len(rows) - 1)) * h[1], (cz + rz * math.sin(t)) * h[2]]
            for i, (cx, cz, rx, rz) in enumerate(rows) for t in (2 * math.pi * k / around for k in range(around))]


def point_gap(parts: dict[str, CF], body: str, q: V3) -> float:
    """一个点离躯干表面多远（stud），在里面是负数。按量出来的腰身轮廓算，不是按盒子。"""
    d, best = load(body), 9.0
    for torso in ("UpperTorso", "LowerTorso"):
        T, c = parts[torso]
        h, rows = [x / 2 for x in d["sizes"][torso]], d["outline"][torso]
        x, y, z = mx.mv(mx.tr(T), mx.sub(q, c))
        over = max(0.0, abs(y) - h[1])
        i = _clamp((y / h[1] + 1) / 2, 0, 1) * (len(rows) - 1)
        a, b, t = rows[int(i)], rows[min(int(i) + 1, len(rows) - 1)], i - int(i)
        cx, cz, rx, rz = (u + (v - u) * t for u, v in zip(a, b))
        dx, dz = x - cx * h[0], z - cz * h[2]
        n = math.hypot(dx / (rx * h[0]), dz / (rz * h[2]))
        side = math.hypot(dx, dz) * (1 - 1 / n) if n > 1e-6 else -min(rx * h[0], rz * h[2])
        best = min(best, math.hypot(max(0.0, side), over) if over > 0 else side)
    return best


def hand_place(parts: dict[str, CF], body: str, side: str) -> list[float]:
    """手在躯干上的哪里：[手最近处离躯干表面多远（负数是压进去）, 手心比腰高多少, 手心在躯干中心前方多少]，stud，跟着躯干转。"""
    R, p = parts[side + "Hand"]
    T, c = parts["UpperTorso"]
    near = min(point_gap(parts, body, _add(p, mx.mv(R, v))) for v in surface(body, side + "Hand"))
    at = mx.mv(mx.tr(T), mx.sub(p, c))
    return [round(near, 1), round(at[1] - load(body)["joints"]["UpperTorso"][1][1], 1), round(-at[2], 1)]
