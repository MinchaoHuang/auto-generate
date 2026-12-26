"""力度层：在已有候选上用代码补转胯、重心前移，再压缩出手时间。确定性，不重新生成，不需要 Studio。

生成模型给的攻击动作常常只有手在动：骨盆前后几乎不移，胯转的时候两只脚跟着在地上一起转。
这里分两步处理，都可以单独开关：
  retime  变速：命中帧不动，出手压到 strike_frames 帧，省下的时间加在蓄力定格，命中后停 hold 帧再收。
          返回的 Warp 能把旧帧号换成新帧号，特效 marker、节拍、分段用它同步。
  layer   补力度：脚锁在地上（可以在蓄力时迈一小步拉开前后脚），骨盆按“后移下沉 → 前移”走，胯先转、胸后转，
          再用 IK 把腿接回脚上、把出手的手接到目标点。

坐标是 Roblox 的（x 右、y 上、-z 前），角度单位度，向左转为正；`shift` 等写成 [右, 上, 前]，单位 stud。
"""

from __future__ import annotations

import copy
import math
from bisect import bisect_right
from dataclasses import dataclass, replace
from typing import Any

from animgen import r15
from animgen.datatypes import Candidate
from animgen.tools import motion_ops as mo
from animgen.tools.mixamo import align, cross, dot, euler_xyz, mul, mv, norm, sub, tr

V3 = list[float]

DEFAULTS: dict[str, Any] = {
    # ---- 变速
    "strike_frames": 4,      # 出手（蓄力最低点 → 命中）压到几帧；0 = 不变速
    "hold": 4,               # 命中后几乎停住几帧
    "hand_back": 0.65,       # 手在身体收招的前百分之几里收回来；越小收手越快
    # ---- 身体。每项是 [蓄力, 命中]，None = 保持原动作
    "hip_yaw": None,         # 骨盆朝向，绝对值（相对角色正前方）
    "chest_yaw": None,       # 胸朝向，绝对值
    "head_yaw": None,
    "chest_pitch": [0, 0],   # 胸前倾，加在原动作上，向前为正
    "shift": [[0, 0, 0], [0, 0, 0]],  # 骨盆位移 [右, 上, 前]，加在原动作上
    "overshoot": 0.12,       # 命中时骨盆和胸多冲过去的比例，hold 段里收回来
    "hip_lead": 2,           # 胯比拳早到几帧；胸早到一半
    # ---- 脚
    "plant": True,           # 接触段里把脚锁死
    "own_feet": False,       # True = 整段不用原动作的脚步，脚从第 0 帧的位置出发，只走下面 step 那一步。
                             # 原动作自己乱挪脚、出手时脚飘起来的要开；真的在走位或跳起的动作不能开
    "contact_h": 0.08,       # 脚底离地低于多少算接触
    "step": {},              # {"LeftFoot": [右, 前]} 蓄力时迈开、收招时迈回
    "step_lift": 0.22,
    "pivot": {},             # {"RightFoot": [左转角, 抬脚跟角]} 出手时后脚以前脚掌为轴
    # ---- 手：None = 跟着躯干走；{"RightHand": {"windup": [右, 上(离地), 前], "strike": [...]}}
    "hands": {},
    "hand_cap": 0,           # 护架时手心最高离地多少（stud），0 = 不管。手再高在真人体型上就挡脸
    "wrist_max": 0,          # 手相对前臂最多弯几度，0 = 不管。生成的手腕常常折成近 90°
}

PRESETS: dict[str, dict[str, Any]] = {
    # 右手直拳：左脚在前。后手拳靠后脚蹬、胯先转、重心压到前脚。
    # 幅度再大（胯 38°、前倾 10°、骨盆前移 0.5）评审会说前倾过头、后膝太低
    "straight_right": {
        "hold": 3, "hand_back": 0.45, "hip_yaw": [-18, 26], "chest_yaw": [-32, 40], "head_yaw": [0, 0], "chest_pitch": [-2, 5],
        "shift": [[0.06, -0.15, -0.22], [-0.06, -0.13, 0.42]],
        "step": {"LeftFoot": [0.0, 0.65], "RightFoot": [0.1, -0.4]}, "pivot": {"RightFoot": [26, 20]}, "own_feet": True,
        # 护架在胸口上沿：再高的话真人体型的手会挡住嘴（2026-12-22 两个 Studio 评审的头号扣分点）
        "hands": {"RightHand": {"windup": [0.9, 3.4, 0.6], "strike": [0.0, 3.8, 99]},
                  "LeftHand": {"windup": [-0.55, 3.5, 1.45], "strike": [-0.75, 3.45, 0.85], "elbow_down": True}},
        "hand_cap": 3.5,
    },
    # 右手从左肩斜劈到右胯：先向左拧、重心压左脚，再带着胯向右转、往前下方压。手的轨迹用原动作的
    "slash_right": {
        "hip_yaw": [28, -26], "chest_yaw": [55, -38], "head_yaw": [8, 0], "chest_pitch": [-4, 11],
        "shift": [[-0.18, -0.18, -0.22], [0.12, -0.28, 0.4]],
        "step": {"LeftFoot": [-0.1, -0.4], "RightFoot": [0.1, 0.55]}, "pivot": {"LeftFoot": [-22, 22]}, "strike_frames": 5, "own_feet": True,
    },
    # 右上勾拳：沉下去、右胯后收，再蹬起来，胯和胸一起往左上送
    "uppercut_right": {
        "hip_yaw": [-28, 36], "chest_yaw": [-45, 48], "head_yaw": [0, 0], "chest_pitch": [8, -8],
        "shift": [[0.15, -0.25, -0.12], [-0.05, 0.1, 0.36]],
        "step": {"LeftFoot": [0.0, 0.5], "RightFoot": [0.1, -0.3]}, "pivot": {"RightFoot": [28, 30]},
        "strike_frames": 5, "own_feet": True, "wrist_max": 20,
        # 拳从右胯外侧直着送到脸前偏上停住（只到下巴高时两位评审都说勾得不够高）；蓄力写得太靠里，方块人的手会陷进身体（剩下的由 clear_arms 转开）
        "hands": {"RightHand": {"windup": [1.6, 2.3, 0.6], "strike": [0.3, 5.1, 1.6]}},
    },
    # 双手往上掀：不转胯，靠下沉、前倾再蹬直
    "lift_both": {
        "chest_pitch": [10, -12], "shift": [[0, -0.3, -0.1], [0, 0.0, 0.15]], "strike_frames": 6, "hip_lead": 3,
    },
}


# ---------------------------------------------------------------- 小工具
def _yaw_m(deg: float):
    a = math.radians(deg)
    return [[math.cos(a), 0.0, math.sin(a)], [0.0, 1.0, 0.0], [-math.sin(a), 0.0, math.cos(a)]]


def _axis_m(ax: V3, a: float):
    x, y, z = norm(ax)
    c, s, t = math.cos(a), math.sin(a), 1 - math.cos(a)
    return [[t * x * x + c, t * x * y - s * z, t * x * z + s * y],
            [t * x * y + s * z, t * y * y + c, t * y * z - s * x],
            [t * x * z - s * y, t * y * z + s * x, t * z * z + c]]


def yaw_of(R) -> float:
    """部件朝向（度，向左为正，正前方 0）。"""
    return math.degrees(math.atan2(R[0][2], R[2][2]))


def _wrap(d: float) -> float:
    return (d + 180) % 360 - 180


def _smooth(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def _add(a: V3, b: V3, k: float = 1.0) -> V3:
    return [a[i] + k * b[i] for i in range(3)]


def _lerp(a: V3, b: V3, t: float) -> V3:
    return [a[i] + t * (b[i] - a[i]) for i in range(3)]


def _slerp_m(a, b, t: float):
    return mo.q_to_m(mo.slerp(mo.m_to_q(a), mo.m_to_q(b), t))


# ---------------------------------------------------------------- 关键帧
@dataclass
class Keys:
    """start 开始蓄力；windup 蓄力到位；launch 出手；impact 命中；release 停完开始收；end 收完。"""

    start: float
    windup: float
    launch: float
    impact: float
    release: float
    end: float


def _strike_before(cand: Candidate, f: int, gap: int = 14) -> tuple[int, int] | None:
    """手速峰 f 其实是收拳时，返回前面那次出手的 (launch, impact)，否则 None。收拳常常比出拳快，只看手速会选错。
    收拳：f 前后伸得最远的那只手正在往回走，而且 gap 帧内刚往前送过（另一只手往前往后只是配重，不看）。"""
    parts = [mo.fk_frame(cand, x) for x in range(cand.frames)]
    a, z, b = max(0, f - 2), min(cand.frames - 1, f + 2), max(0, f - gap)
    exts = [[p["UpperTorso"][1][2] - p[h][1][2] for p in parts] for h in ("RightHand", "LeftHand")]  # 手在胸前多远
    ext = max(exts, key=lambda e: max(e[b:f + gap + 1]))
    top = max(ext[b:f + 1])
    if ext[z] - ext[a] > -0.3:
        return None
    impact = next(x for x in range(b, f + 1) if ext[x] >= top - 0.05)
    c = max(0, impact - gap)
    low = min(ext[c:impact + 1])
    if top - low < 0.5:
        return None
    return max(x for x in range(c, impact) if ext[x] <= low + 0.1 * (top - low)), impact


def find_keys(cand: Candidate, impact: int | None = None, launch: int | None = None, start: int | None = None) -> Keys:
    """用 beats 的手速找最强的一次出手；找不准时三个帧号都可以手动给。"""
    from animgen.tools.beats import detect_beats

    bs = detect_beats(cand)
    if impact is None or launch is None:
        rel = [b for b in bs if b["kind"] == "release"]
        if not rel:
            raise ValueError(f"{cand.id} 没有检出出手，请手动给 impact 和 launch")
        best = max(rel, key=lambda b: b["strength"])
        r = best["frame"]
        before = _strike_before(cand, r)
        if before:
            launch = before[0] if launch is None else launch
            impact = before[1] if impact is None else impact
        if launch is None:
            launch = max((b["frame"] for b in bs if b["kind"] == "windup" and b["frame"] < r), default=max(1, r - 5))
        if impact is None:
            impact = min((b["frame"] for b in bs if b["kind"] in ("impact", "peak") and b["frame"] > r), default=r + 3)
    n = cand.frames
    if not 0 < launch < impact < n - 2:
        raise ValueError(f"关键帧不合理：launch {launch}，impact {impact}，共 {n} 帧")
    start = max(0, launch - 14) if start is None else start
    return Keys(start, max(start + 1, launch - 3), launch, impact, min(n - 2, impact + 4), min(n - 1, impact + 22))


# ---------------------------------------------------------------- 变速
class Warp:
    """新帧 ↔ 旧帧的分段线性对应。"""

    def __init__(self, knots: list[tuple[float, float]]):
        self.new = [float(a) for a, _ in knots]
        self.old = [float(b) for _, b in knots]
        if any(b <= a for a, b in zip(self.new, self.new[1:])) or any(b <= a for a, b in zip(self.old, self.old[1:])):
            raise ValueError(f"变速节点要严格递增：{knots}")

    @staticmethod
    def _at(xs: list[float], ys: list[float], x: float) -> float:
        i = max(0, min(len(xs) - 2, bisect_right(xs, x) - 1))
        return ys[i] + (ys[i + 1] - ys[i]) * (x - xs[i]) / (xs[i + 1] - xs[i])

    def to_old(self, f: float) -> float:
        return self._at(self.new, self.old, f)

    def to_new(self, f: float) -> float:
        return self._at(self.old, self.new, f)


def make_warp(k: Keys, n: int, strike_frames: int, hold: int) -> Warp:
    """命中帧和总长不变：出手变快，省下的帧给蓄力定格；命中后慢放 hold 帧，之后匀速追回。"""
    launch = k.impact - strike_frames
    knots = [(0, 0)]
    if k.windup > 0:
        knots.append((k.windup, k.windup))
    if launch > k.windup:
        knots.append((launch, k.launch))
    knots.append((k.impact, k.impact))
    if hold and k.impact + hold < n - 3:
        knots.append((k.impact + hold, k.impact + min(1.5, hold * 0.4)))
    knots.append((n - 1, n - 1))
    return Warp(knots)


def retime(cand: Candidate, k: Keys, strike_frames: int, hold: int) -> tuple[Candidate, Keys, Warp]:
    w = make_warp(k, cand.frames, strike_frames, hold)
    out = copy.deepcopy(cand)
    ms = {j: [mo.m_to_q(mo.euler_m(e)) for e in t] for j, t in cand.rotations.items()}
    for f in range(cand.frames):
        x = min(cand.frames - 1.0, max(0.0, w.to_old(f)))
        a = min(int(x), cand.frames - 2)
        for j in ms:
            out.rotations[j][f] = euler_xyz(mo.q_to_m(mo.slerp(ms[j][a], ms[j][a + 1], x - a)))
        out.root[f] = _lerp(cand.root[a], cand.root[a + 1], x - a)
    launch = float(k.impact - strike_frames)
    k2 = Keys(k.start, min(k.windup, launch - 1), launch, k.impact, min(cand.frames - 2, k.impact + max(hold, 1)), k.end)
    return out, k2, w


# ---------------------------------------------------------------- 包络
class Env:
    """一个通道随时间的 (蓄力权重, 命中权重)。lead：比拳早到几帧。"""

    def __init__(self, k: Keys, lead: float = 0.0, delay: float = 0.0, overshoot: float = 0.0,
                 power: float = 1.7):
        self.k, self.over, self.power = k, overshoot, power  # power > 1：出手先慢后快，到点急停
        self.a = k.launch - 0.5 * lead + delay
        self.b = max(self.a + 1.5, k.impact - lead)

    def __call__(self, f: float) -> tuple[float, float]:
        k = self.k
        if f <= self.a:
            return _smooth((f - k.start) / max(1.0, k.windup - k.start)), 0.0
        if f < self.b:
            s = ((f - self.a) / (self.b - self.a)) ** self.power * (1 + self.over)
            return 1.0 - min(1.0, s), s
        if f <= k.release:
            return 0.0, 1.0 + self.over * (1 - _smooth((f - self.b) / max(1.0, k.release - self.b)))
        return 0.0, 1.0 - _smooth((f - k.release) / max(1.0, k.end - k.release))

    def mix(self, f: float, pair) -> Any:
        w, s = self(f)
        if isinstance(pair[0], (int, float)):
            return w * pair[0] + s * pair[1]
        return [w * a + s * b for a, b in zip(*pair)]


# ---------------------------------------------------------------- IK
def _pos_of(joint_child: str, R_parent, p_parent: V3, R_child) -> V3:
    a0, a1 = r15.JOINT_OFFSETS[joint_child]
    return sub(_add(p_parent, mv(R_parent, a0)), mv(R_child, a1))


def leg_ik(side: str, hip_part, foot_target, src_knee: V3, reach: float = 0.9995):
    """骨盆 (R, p) 和脚的目标 (R, p) → 大腿、小腿的世界旋转。够不到时返回的 short > 0。"""
    Rp, pp = hip_part
    Rf, pf = foot_target
    H = _add(pp, mv(Rp, r15.JOINT_OFFSETS[f"{side}UpperLeg"][0]))
    A = _add(pf, mv(Rf, r15.JOINT_OFFSETS[f"{side}Foot"][1]))
    l1 = r15.JOINT_OFFSETS[f"{side}UpperLeg"][1][1] - r15.JOINT_OFFSETS[f"{side}LowerLeg"][0][1]
    l2 = r15.JOINT_OFFSETS[f"{side}LowerLeg"][1][1] - r15.JOINT_OFFSETS[f"{side}Foot"][0][1]
    d = math.dist(H, A)
    short = max(0.0, d - (l1 + l2) * reach)
    d = max(abs(l1 - l2) + 1e-3, min(d, (l1 + l2) * reach))
    u = norm(sub(A, H))
    # 膝盖朝骨盆和脚尖的平均前方；原动作腿弯得明显时参考原来的膝盖方向
    fwd = [-(Rp[i][2] + Rf[i][2]) for i in range(3)]
    pole = _add(fwd, src_knee, 4.0)
    x = norm(cross(pole, [-c for c in u]))
    perp = norm(cross(u, x))
    if dot(perp, pole) < 0:
        perp = [-c for c in perp]
    ca = (l1 * l1 + d * d - l2 * l2) / (2 * l1 * d)
    ca = max(-1.0, min(1.0, ca))
    K = _add(_add(H, u, l1 * ca), perp, l1 * math.sqrt(1 - ca * ca))
    A2 = _add(H, u, d)

    def basis(top: V3, bottom: V3):
        y = norm(sub(top, bottom))
        z = norm(cross(x, y))
        xx = cross(y, z)
        return [[xx[i], y[i], z[i]] for i in range(3)]

    return basis(H, K), basis(K, A2), short


def _scale_rot(m, t: float):
    """旋转的角度乘 t（t 可以大于 1），转轴不变。"""
    q = mo.m_to_q(m)
    if q[0] < 0:
        q = tuple(-x for x in q)
    v = math.sqrt(sum(x * x for x in q[1:]))
    if v < 1e-6:
        return m
    return _axis_m([x / v for x in q[1:]], 2 * math.atan2(v, q[0]) * t)


def arm_ik(side: str, chest, Ru, Rl, Rh, target: V3):
    """改动最小的手臂 IK：先只改肘和腕的弯曲量让手到肩的距离对上，再整条手臂转过去。保留原来肘的朝向。
    够不到时手臂完全打直（肘角为 0）。R15 的肩关节在上臂内侧，肩、肘、手三个关节共线时看上去肘反而是弯的，
    所以“直”按部件对齐算，不按关节共线算。"""
    o = r15.JOINT_OFFSETS
    S = _add(chest[1], mv(chest[0], o[f"{side}UpperArm"][0]))
    El, Eh = mul(tr(Ru), Rl), mul(tr(Rl), Rh)
    if mo.angle_between(Ru, Rl) < math.radians(15):
        El = _axis_m([1.0, 0.0, 0.0], math.radians(60))  # 原来就是直的：往前弯
    v1 = sub(o[f"{side}LowerArm"][0], o[f"{side}UpperArm"][1])
    v2 = sub(o[f"{side}Hand"][0], o[f"{side}LowerArm"][1])

    def pose(t: float):
        L = _scale_rot(El, t)
        H = mul(L, _scale_rot(Eh, min(1.0, t)))
        return L, H, sub(_add(v1, mv(L, v2)), mv(H, o[f"{side}Hand"][1]))

    d = math.dist(S, target)
    lo, hi = 0.0, min(2.5, math.radians(150) / max(0.2, mo.angle_between(mo.I3, El)))
    # 留 0.01：手臂刚过全直时，弯 20° 左右也有同样的伸展距离，二分会找到那个弯的解
    if d < math.hypot(*pose(0.0)[2]) - 0.01:
        for _ in range(24):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if math.hypot(*pose(mid)[2]) > d else (lo, mid)
    L, H, v = pose(lo)
    R = mul(align(norm(mv(Ru, v)), norm(sub(target, S))), Ru)
    return R, mul(R, L), mul(R, H)


def _elbow_down(side: str, chest, Ru, Rl, Rh, w: float):
    """绕肩到手的连线转，让肘朝下、略向外，手的位置不变。w 是转过去的比例。"""
    o = r15.JOINT_OFFSETS
    v1 = mv(Ru, sub(o[f"{side}LowerArm"][0], o[f"{side}UpperArm"][1]))
    v = sub(_add(v1, mv(Rl, sub(o[f"{side}Hand"][0], o[f"{side}LowerArm"][1]))), mv(Rh, o[f"{side}Hand"][1]))
    ax = norm(v)
    want = [0.35 if side == "Right" else -0.35, -1.0, 0.0]
    p, q = _add(v1, ax, -dot(v1, ax)), _add(want, ax, -dot(want, ax))
    if math.hypot(*p) < 0.1 or math.hypot(*q) < 0.1:
        return Ru, Rl, Rh
    T = _axis_m(ax, w * math.atan2(dot(cross(p, q), ax), dot(p, q)))
    return mul(T, Ru), mul(T, Rl), mul(T, Rh)


# ---------------------------------------------------------------- 脚
def _foot_plan(cand: Candidate, frames: list[dict], k: Keys, o: dict[str, Any]):
    """每只脚每帧的 (目标旋转, 目标位置, 权重)。权重 0 = 跟着原动作。"""
    from animgen.tools.hard_check import auto_contacts

    g = mo.ground_y()
    feet = mo.compute_feet(cand)
    n = cand.frames
    plan = {}
    for foot in r15.FEET:
        lock: list[tuple[Any, V3] | None] = [None] * n
        wt = [0.0] * n
        size = r15.PART_SIZES[foot]
        for a, b in [(0, n - 1)] if o["own_feet"] else auto_contacts(feet[foot], float(o["contact_h"])):
            # 锁在这一段的起点（开头就着地）或离蓄力最近的那一帧
            ref = a if a == 0 else int(min(max(a + 1, k.windup), b))
            R, p = frames[ref][foot]
            R = _yaw_m(yaw_of(R))
            P = [p[0], g + size[1] / 2, p[2]]
            for f in range(max(0, a - 4), min(n, b + 5)):
                w = 1.0 if a <= f <= b else _smooth(1 - (a - f if f < a else f - b) / 5)
                if w > wt[f]:
                    lock[f], wt[f] = (R, P), w
        step, piv = o["step"].get(foot), o["pivot"].get(foot)
        # 两只脚错开迈，不会同时离地
        first = sorted(o["step"]).index(foot) if step else 0
        span = max(4.0, (k.windup - k.start) / max(1, len(o["step"])))
        t0 = k.start + first * span
        wait = 0.3 * (k.end - k.release)  # 身体先往回收，脚再迈，不然前倾着就抬后脚会像飘着
        back = max(4.0, (k.end - k.release - wait) / max(1, len(o["step"])))
        r0 = k.release + wait + (len(o["step"]) - 1 - first) * back
        env = Env(k, lead=1)
        out = []
        for f in range(n):
            if lock[f] is None:
                out.append(None)
                continue
            R, P = lock[f]
            if step:
                u = (f - t0) / span if f < k.impact else 1 - (f - r0) / back
                u = max(0.0, min(1.0, u))
                m = _smooth((u - 0.12) / 0.76)  # 先抬再移，落稳后不再移
                P = [P[0] + step[0] * m, P[1] + o["step_lift"] * math.sin(math.pi * u), P[2] - step[1] * m]
            if piv:
                s = max(0.0, env(f)[1])
                toe = [0.0, -size[1] / 2, -0.28]  # 前脚掌着地点
                R2 = mul(_yaw_m(piv[0] * s), mul(R, _axis_m([1, 0, 0], -math.radians(piv[1]) * s)))
                P = sub(_add(P, mv(R, toe)), mv(R2, toe))
                R = R2
                P[1] += max(0.0, g - mo.part_lowest_y(R, P, size))
            out.append((R, P, wt[f]))
        plan[foot] = out
    return plan


# ---------------------------------------------------------------- 主函数
def layer(cand: Candidate, k: Keys, opts: dict[str, Any]) -> Candidate:
    o = {**DEFAULTS, **opts}
    n = cand.frames
    src = [mo.fk_frame(cand, f) for f in range(n)]
    g = mo.ground_y()
    plan = _foot_plan(cand, src, k, o) if o["plant"] or o["step"] or o["pivot"] else {}
    hip = Env(k, lead=o["hip_lead"], overshoot=o["overshoot"])
    chest = Env(k, lead=o["hip_lead"] / 2, overshoot=o["overshoot"])
    hand = Env(replace(k, end=_hand_end(k, o["hand_back"])), delay=0.1 * (k.impact - k.launch), power=1.25)
    flat = Env(k, lead=1)

    def turn(R, env: Env, pair, f):
        """把朝向拉到目标角：权重 = 蓄力 + 命中权重，过冲按多转处理。"""
        if pair is None:
            return R
        w, s = env(f)
        tot = min(1.0, w + s)
        if tot <= 0:
            return R
        goal = (w * pair[0] + s * pair[1]) / max(1e-6, tot)
        return mul(_yaw_m(_wrap(goal - yaw_of(R)) * tot), R)

    # 第一遍：骨盆位置。腿够不到脚时往下沉，沉的量前后平滑，避免逐帧跳
    pel, sink = [], []
    for f in range(n):
        R, p = src[f]["LowerTorso"]
        d = hip.mix(f, o["shift"])
        R2 = turn(R, hip, o["hip_yaw"], f)
        P = [p[0] + d[0], p[1] + d[1], p[2] - d[2]]
        need = 0.0
        for foot, pl in plan.items():
            if pl[f] is None or pl[f][2] < 0.99:
                continue
            side = foot[:-4]
            H = _add(P, mv(R2, r15.JOINT_OFFSETS[f"{side}UpperLeg"][0]))
            A = _add(pl[f][1], mv(pl[f][0], r15.JOINT_OFFSETS[foot][1]))
            L = 1.93 * (0.998 - 0.013 * min(1.0, sum(hip(f))))  # 站着时腿是直的，发力时留一点弯
            hz = math.hypot(H[0] - A[0], H[2] - A[2])
            need = max(need, H[1] - A[1] - math.sqrt(max(0.05, L * L - hz * hz)))
        pel.append((R2, P))
        sink.append(max(0.0, need))
    mx = [max(sink[max(0, f - 1):f + 2]) for f in range(n)]
    sink = [max(sink[f], sum(mx[max(0, f - 1):f + 2]) / len(mx[max(0, f - 1):f + 2])) for f in range(n)]

    out = copy.deepcopy(cand)
    out.foot_pos = {}
    short_max = 0.0
    worlds: list[dict[str, tuple[Any, V3]]] = []
    for f in range(n):
        s = src[f]
        W: dict[str, tuple[Any, V3]] = {"HumanoidRootPart": s["HumanoidRootPart"]}
        Rp, Pp = pel[f]
        W["LowerTorso"] = (Rp, [Pp[0], Pp[1] - sink[f], Pp[2]])
        # 胸：保持原来的世界朝向，再转到目标、加前倾
        Rc = turn(s["UpperTorso"][0], chest, o["chest_yaw"], f)
        Rc = mul(Rc, _axis_m([1, 0, 0], -math.radians(chest.mix(f, o["chest_pitch"]))))
        W["UpperTorso"] = (Rc, _pos_of("UpperTorso", *W["LowerTorso"], Rc))
        Rh = turn(s["Head"][0], flat, o["head_yaw"], f)
        W["Head"] = (Rh, _pos_of("Head", *W["UpperTorso"], Rh))
        # 手臂先跟着胸走
        D = mul(Rc, tr(s["UpperTorso"][0]))
        for side in ("Left", "Right"):
            par = "UpperTorso"
            for part in ("UpperArm", "LowerArm", "Hand"):
                R = mul(D, s[side + part][0])
                W[side + part] = (R, _pos_of(side + part, *W[par], R))
                par = side + part
        worlds.append(W)

    for hname, goal in o["hands"].items():
        side = hname[:-4]
        if "strike" in goal:
            _carry_arm(worlds, side, k, o["hand_back"])
        for f in range(n):
            w, st = hand(f)
            if w + st <= 0:
                continue
            W = worlds[f]
            # 目标写成 [右, 离地高, 前]，前方相对这一帧的骨盆；99 = 手臂能伸多远就多远
            base = W["LowerTorso"][1]
            pts = []
            for key, wt in (("windup", w), ("strike", st)):
                if key in goal:
                    q = goal[key]
                    t = [base[0] + q[0], g + q[1], base[2] - q[2]]
                    if q[2] >= 90:
                        S = _add(W["UpperTorso"][1], mv(W["UpperTorso"][0], r15.JOINT_OFFSETS[f"{side}UpperArm"][0]))
                        t[2] = S[2] - math.sqrt(max(0.1, 1.78 ** 2 - (t[0] - S[0]) ** 2 - (t[1] - S[1]) ** 2))
                    pts.append((t, wt))
            if not pts:
                continue
            tot = sum(x[1] for x in pts)
            t = [sum(p[i] * wt for p, wt in pts) / max(1e-6, tot) for i in range(3)]
            t = _lerp(W[hname][1], t, min(1.0, tot))
            Ru, Rl, Rh = arm_ik(side, W["UpperTorso"], W[f"{side}UpperArm"][0], W[f"{side}LowerArm"][0], W[hname][0], t)
            if goal.get("elbow_down"):
                Ru, Rl, Rh = _elbow_down(side, W["UpperTorso"], Ru, Rl, Rh, min(1.0, tot))
            par = "UpperTorso"
            for part, R in (("UpperArm", Ru), ("LowerArm", Rl), ("Hand", Rh)):
                W[side + part] = (R, _pos_of(side + part, *W[par], R))
                par = side + part
        if "strike" in goal:
            r, e = int(round(k.release)), min(n - 1, int(math.ceil(_hand_end(k, o["hand_back"]))))
            _spread(worlds, side, int(math.floor(k.launch)), int(round(k.impact)), lambda f: hand(f)[1])
            _on_line(worlds, side, int(math.floor(k.launch)), int(round(k.impact)))
            _spread(worlds, side, r, e, lambda f: _smooth((f - r) / max(1, e - r)))

    if o["hand_cap"]:
        for side in ("Left", "Right"):
            struck = "strike" in o["hands"].get(side + "Hand", {})
            for f in range(n):
                W = worlds[f]
                t = list(W[side + "Hand"][1])
                over = t[1] - g - o["hand_cap"]
                # 出手那只手在出手路线上不压；其余时候超过的部分压回去（0.15 以内渐入，免得在边界上抖）
                k_ = (1.0 - hand(f)[1] if struck and side == "Right" else 1.0) * _smooth(over / 0.15)
                if over <= 0 or k_ <= 0:
                    continue
                t[1] -= over * k_
                Ru, Rl, Rh = arm_ik(side, W["UpperTorso"], W[f"{side}UpperArm"][0], W[f"{side}LowerArm"][0], W[side + "Hand"][0], t)
                par = "UpperTorso"
                for part, R in (("UpperArm", Ru), ("LowerArm", Rl), ("Hand", Rh)):
                    W[side + part] = (R, _pos_of(side + part, *W[par], R))
                    par = side + part

    if o["wrist_max"]:
        lim = math.radians(o["wrist_max"])
        for W in worlds:
            for side in ("Left", "Right"):
                Rl, Rh = W[side + "LowerArm"][0], W[side + "Hand"][0]
                ang = mo.angle_between(Rl, Rh)
                if ang > lim:
                    R = mul(Rl, _scale_rot(mul(tr(Rl), Rh), lim / ang))
                    W[side + "Hand"] = (R, _pos_of(side + "Hand", *W[side + "LowerArm"], R))

    for f in range(n):
        s, W = src[f], worlds[f]
        D = mul(W["LowerTorso"][0], tr(s["LowerTorso"][0]))
        for foot in r15.FEET:
            side = foot[:-4]
            par = "LowerTorso"
            rode = {}
            for part in ("UpperLeg", "LowerLeg", "Foot"):
                R = mul(D, s[side + part][0])
                rode[part] = (R, _pos_of(side + part, *(W[par] if par == "LowerTorso" else rode[par]), R))
                par = part
            pl = plan.get(foot, [None] * n)[f]
            if pl is not None:
                Rt, Pt, w = pl
                tgt = (_slerp_m(rode["Foot"][0], Rt, w), _lerp(rode["Foot"][1], Pt, w))
                kn = [-s[f"{side}UpperLeg"][0][i][1] - s[f"{side}LowerLeg"][0][i][1] * -1 for i in range(3)]
                Ru, Rl, sh = leg_ik(side, W["LowerTorso"], tgt, kn)
                if w > 0.99:
                    short_max = max(short_max, sh)
                Ru, Rl = _slerp_m(rode["UpperLeg"][0], Ru, w), _slerp_m(rode["LowerLeg"][0], Rl, w)
                rode["UpperLeg"], rode["LowerLeg"], rode["Foot"] = (Ru, None), (Rl, None), (tgt[0], None)
            for part in ("UpperLeg", "LowerLeg", "Foot"):
                W[side + part] = (rode[part][0], [0, 0, 0])
        for j in r15.JOINTS:
            out.rotations[j][f] = [round(v, 5) for v in euler_xyz(mul(tr(W[r15.PARENT[j]][0]), W[j][0]))]
        out.root[f] = _root_for(W["LowerTorso"])
    out.foot_pos = mo.compute_feet(out)
    out.meta["force_layer"] = {"opts": {a: b for a, b in opts.items()}, "keys": k.__dict__,
                               "leg_short": round(short_max, 3), "max_sink": round(max(sink), 3)}
    return out


def _carry_arm(worlds: list[dict], side: str, k: Keys, back: float) -> None:
    """给了目标点的手：从出手到停住，手臂都从出手那一帧的姿势（相对胸）出发再用 IK 伸到目标，
    去掉原动作出手时的绕路和扭转；收招时再平滑还给原动作。"""
    a, r, e = int(math.floor(k.launch)), k.release, _hand_end(k, back)
    parts = [side + x for x in ("UpperArm", "LowerArm", "Hand")]
    base = [mul(tr(worlds[a]["UpperTorso"][0]), worlds[a][p][0]) for p in parts]
    for f in range(a + 1, min(len(worlds), int(math.ceil(e)) + 1)):
        t = _smooth((f - r) / max(1.0, e - r))
        Rc = worlds[f]["UpperTorso"][0]
        par = "UpperTorso"
        for i, p in enumerate(parts):
            R = mul(Rc, _slerp_m(base[i], mul(tr(Rc), worlds[f][p][0]), t))
            worlds[f][p] = (R, _pos_of(p, *worlds[f][par], R))
            par = p


def _spread(worlds: list[dict], side: str, a: int, b: int, ease) -> None:
    """a、b 两帧之间按关节角均匀过渡。出手时：手走直线的话肘会在最后一帧猛地弹直（接近伸直时角度变化最快），
    看起来像翻转。收招时：原动作的手可能还停在前面，直接混合会收回来又伸出去。"""
    chain = [("UpperTorso", side + "UpperArm"), (side + "UpperArm", side + "LowerArm"), (side + "LowerArm", side + "Hand")]
    rel = {f: [mul(tr(worlds[f][p][0]), worlds[f][c][0]) for p, c in chain] for f in (a, b)}
    for f in range(a + 1, b):
        t = min(1.0, ease(f))
        for i, (p, c) in enumerate(chain):
            R = mul(worlds[f][p][0], _slerp_m(rel[a][i], rel[b][i], t))
            worlds[f][c] = (R, _pos_of(c, *worlds[f][p], R))


def _on_line(worlds: list[dict], side: str, a: int, b: int) -> None:
    """拳走直线：肘的弯曲量用 _spread 给的，只转整条手臂，让拳落在出手点到命中点的连线上。
    不做这步的话，胸已经转过去、手臂还没伸直，拳会先甩到身体另一侧再拐回来。"""
    parts = [side + x for x in ("UpperArm", "LowerArm", "Hand")]
    A, B = worlds[a][parts[2]][1], worlds[b][parts[2]][1]
    ab = sub(B, A)
    last = 0.0
    for f in range(a + 1, b):
        W = worlds[f]
        S = _add(W["UpperTorso"][1], mv(W["UpperTorso"][0], r15.JOINT_OFFSETS[parts[0]][0]))
        d = math.dist(S, W[parts[2]][1])
        q = sub(A, S)
        aa, bb, cc = dot(ab, ab), 2 * dot(ab, q), dot(q, q) - d * d
        disc = bb * bb - 4 * aa * cc
        t = (-bb + math.sqrt(disc)) / (2 * aa) if disc > 0 else -bb / (2 * aa)
        last = t = max(last, min(1.0, t))
        Rs = arm_ik(side, W["UpperTorso"], *(W[p][0] for p in parts), _add(A, ab, t))
        par = "UpperTorso"
        for p, R in zip(parts, Rs):
            W[p] = (R, _pos_of(p, *W[par], R))
            par = p


def _hand_end(k: Keys, back: float) -> float:
    """手比身体先收回来。"""
    return k.release + back * (k.end - k.release)


def auto_plan(spec: Any) -> dict[str, Any]:
    """自动流程要不要套力度层：返回 {"preset", "mode", ...}，不套返回 {}。
    直拳和上勾拳在 Studio 三种体型的盲评里都过了 0.7，套上顶替原候选；斩击只差在 Block（0.67），原版和套了的都送评审。
    只认右手单次出手；连招、左手、双手和循环动作不套。spec.force 写了 preset 就按写的来，mode = "off" 关掉。"""
    f = dict(spec.force or {})
    if f.get("mode") == "off" or spec.loop:
        return {}
    if f.get("preset"):
        return {"mode": "both", **f}
    if spec.program:  # 动作程序自己写了重心和出手，不再套一层
        return {}
    if spec.category != "combat":
        return {}
    t = f"{spec.clip} {spec.text}".lower()
    if any(w in t for w in ("连招", "连击", "连环", "combo", "左直拳", "左拳", "左勾", "双手", "双拳", "踢", "kick", "跃起", "跳")):
        return {}
    for preset, mode, words in (("uppercut_right", "replace", ("上勾拳", "uppercut")),
                                ("straight_right", "replace", ("直拳", "punch_straight", "straight punch", "cross punch")),
                                ("slash_right", "both", ("斜劈", "斜斩", "lightning_slash"))):
        if any(w in t for w in words):
            from animgen.tools.pose_goal import has_goals

            if has_goals(spec.kimodo) and preset == "slash_right":
                return {}  # 2026-12-22 Studio 盲评：目标点写的斜劈 0.70 / 0.65，套了之后 0.32 / 0.30（手到不了左肩、右腿塌）
            if has_goals(spec.kimodo):  # 目标点写法自己已经写了重心前移，再套一层不一定更好，两版都看
                mode = "both"
            return {**f, "preset": preset, "mode": mode}
    return {}


def _root_for(hip) -> V3:
    """让 LowerTorso 落在给定位置的根位移（fk_frame 的反解）。"""
    R, p = hip
    a0, a1 = r15.JOINT_OFFSETS["LowerTorso"]
    return [round(p[i] - a0[i] + mv(R, a1)[i], 4) for i in range(3)]


def apply(cand: Candidate, opts: dict[str, Any], suffix: str = "_force", do_layer: bool = True,
          do_retime: bool = True, **keys: int | None) -> tuple[Candidate, Warp | None]:
    """整套处理：找关键帧 → 变速 → 补力度。opts 可以写 {"preset": 名字, ...要改的字段}。"""
    o = {**DEFAULTS, **PRESETS.get(opts.get("preset", ""), {}), **{a: b for a, b in opts.items() if a != "preset"}}
    k = find_keys(cand, **keys)
    out, warp = cand, None
    if do_retime and o["strike_frames"]:
        out, k, warp = retime(cand, k, int(o["strike_frames"]), int(o["hold"]))
    if do_layer:
        out = layer(out, k, o)
    out = copy.deepcopy(out)
    out.id = cand.id + suffix
    if warp:
        out.meta["retime"] = {"knots": [list(x) for x in zip(warp.new, warp.old)]}
        if out.meta.get("segments"):
            out.meta["segments"] = remap(out.meta["segments"], warp)
        mo.remap_planted(out.meta, warp.to_new, out.frames)
        if out.meta.get("strike_at") is not None:
            out.meta["strike_at"] = int(round(warp.to_new(out.meta["strike_at"])))
    out.meta["force_from"] = cand.id
    out.foot_pos = mo.compute_feet(out)
    return out, warp


def remap(obj: Any, warp: Warp) -> Any:
    """特效计划、节拍、分段里的旧帧号换成新帧号（frame / start / end / frames，以及 window 里的全部字段）。"""
    if isinstance(obj, list):
        return [remap(x, warp) for x in obj]
    if not isinstance(obj, dict):
        return obj
    out = {}
    for a, b in obj.items():
        if a in ("frame", "start", "end") and isinstance(b, (int, float)) and not isinstance(b, bool):
            out[a] = int(round(warp.to_new(b)))
        elif a == "frames" and isinstance(b, list) and all(isinstance(x, (int, float)) for x in b):
            out[a] = [int(round(warp.to_new(x))) for x in b]
        elif a == "window" and isinstance(b, dict):
            out[a] = {x: int(round(warp.to_new(y))) for x, y in b.items()}
        else:
            out[a] = remap(b, warp)
    return out


def apply_checked(cand: Candidate, opts: dict[str, Any], check, **kw) -> tuple[Candidate, Warp | None, Any, int]:
    """apply 之后跑硬指标；关节单帧转太快（joint_flip）就把出手放宽 1 帧再来，直到通过或放回原来的速度。
    check：Candidate → CheckResult。返回 (候选, 变速对应, 检查结果, 实际出手帧数)。"""
    k = find_keys(cand, **{a: kw.get(a) for a in ("impact", "launch", "start")})
    o = {**DEFAULTS, **PRESETS.get(opts.get("preset", ""), {}), **opts}
    top = int(round(k.impact - k.launch))
    n = min(int(o["strike_frames"]) or top, top)
    while True:
        out, warp = apply(cand, {**opts, "strike_frames": n}, **kw)
        res = check(out)
        if n >= top or not kw.get("do_retime", True) or not any(i.check == "joint_flip" for i in res.issues):
            return out, warp, res, n
        n += 1


# ---------------------------------------------------------------- 测量
def measure(cand: Candidate, k: Keys) -> dict[str, float]:
    """处理前后对比用：重心前移、胯相对脚的扭转、转速、手速、骨盆是否落在两脚之间。"""
    from animgen.tools.beats import curves

    fr = [mo.fk_frame(cand, f) for f in range(cand.frames)]
    a, b = int(round(k.launch)), int(round(k.impact))
    hipy = [yaw_of(p["LowerTorso"][0]) for p in fr]
    chy = [yaw_of(p["UpperTorso"][0]) for p in fr]
    feet = [(yaw_of(p["LeftFoot"][0]) + yaw_of(p["RightFoot"][0])) / 2 for p in fr]
    tors = [_wrap(h - x) for h, x in zip(hipy, feet)]
    z = [-p["LowerTorso"][1][2] for p in fr]
    lo, hi = max(0, a - 6), min(cand.frames, b + 4)
    rate = lambda xs: max(abs(_wrap(xs[f] - xs[f - 1])) for f in range(lo + 1, hi)) * cand.fps
    front = max(-p["LeftFoot"][1][2] if i == 0 else -p["RightFoot"][1][2] for i in (0, 1) for p in [fr[b]]) + 0.5
    hs = curves(cand)["hand_speed"]
    return {"pelvis_forward": round(max(z[a:hi]) - min(z[lo:a + 2]), 2),
            "hip_vs_feet_deg": round(max(tors[lo:hi]) - min(tors[lo:hi]), 1),
            "hip_rate_dps": round(rate(hipy)), "chest_rate_dps": round(rate(chy)),
            "hand_speed": round(max(max(v[lo:hi]) for v in hs.values()), 1),
            "strike_frames": b - a, "support_margin": round(front - z[b], 2)}
