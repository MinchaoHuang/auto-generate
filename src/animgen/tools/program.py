"""动作程序：大模型写分轨道的节奏和目标，这里用确定性的代码算成 R15 动作。不经过任何动作生成模型。

模型不写关节角，只写：骨盆走到哪、躯干和头朝哪、脚踩在哪和什么时候离地、手去哪、每一段是蓄力还是爆发。
各轨道的关键帧互相独立，所以胯、胸、手可以错开几帧（跟随、甩动），这是和“整身关键姿势”写法的主要区别。

坐标 [左, 上, 前]，单位 stud，原点是起始站姿骨盆正下方的地面。角度 [转向(左正), 前倾, 左倾]，都是世界朝向。
每个关键帧写成 [帧, 值, 缓动?]。缓动管的是“从上一帧到这一帧”：
  不写      过所有关键点的平滑曲线，极值处速度为 0，不会冲过头
  "in"/"in3" 越来越快（出手）  "out"/"out3" 先快后慢（收住）  "io" 两头慢  "lin" 匀速
轨道：
  pelvis            [左, 高度差, 前]，0 是站直
  hips/chest/head   [转向, 前倾, 左倾]
  foot_l/foot_r     [左, 前, 离地高度, 脚尖转向, 脚跟抬起(正)/脚尖抬起(负)]；数值不变就是踩死。
                    第 6 个写 "p" 就跟着骨盆走（翻滚、空翻）：[左, 前, 比骨盆中心高多少, 脚尖转向, 脚跟抬起, "p"]，都相对骨盆，站直约 [0.55, 0, -2.1, 0, 0, "p"]
  hand_l/hand_r     [左, 上, 前, "c"|"w"|"h"|"p"]：c 相对胸中心并跟着胸转，h 相对头，p 相对骨盆，w 世界（高度从地面算）
  elbow_l/elbow_r   肘朝哪边，胸坐标；不写按手的方向自动定
  knee_l/knee_r     膝朝哪边，世界坐标，第 4 个写 "p" 就相对骨盆；不写按骨盆和脚尖（人倒过来时只按骨盆）
  palm_l/palm_r     手心朝哪，世界坐标 [左, 上, 前]，[0,0,0] 表示不管
  line              [[起, 止], ...]：这些帧里手走直线（直拳）；其余绕肩走弧线
其他：follow {"head": [频率Hz, 阻尼]} 让这条轨道带惯性（会轻微过冲再稳住，已补偿延迟）；shake 冲击后的衰减抖动
[{"track","axis","at","amp","hz","decay"}]；life 呼吸和微小晃动的强度；drag 手腕拖后的强度；loop 首尾相接。
循环：frames 是一圈加 1（最后一帧等于第 0 帧），关键帧写在 0 到 frames−2；走跑另写 speed（stud/s），脚着地时按这个速度往后退。
air：腾空段 [[起跳帧, 落地帧, 重力?], ...]。起跳帧是最后踩地的一帧，落地帧是刚踩到的一帧；中间整个人的高度由重力算（默认 35 stud/s²，
  写小一点更飘、写大一点更重），重心走抛物线。姿势照写，写的骨盆高度和离地高度只当草稿。跳多高由时长定：0.5 秒约 1.1 stud，0.7 秒约 2.1。
allow：手可以压进躯干多深（stud），捂肚子这类贴身动作写大一点，默认 0.12。
hit：命中帧（打直、砸到、蹬到头那一帧）。评审截图一定拍到它；这一帧的姿势后处理不许改。
hit_part：用哪个部位打中的，和 hit 一起写：hand_l/r、elbow_l/r、shoulder_l/r、foot_l/r、knee_l/r、head、chest、hips。力度卡、出手逐帧图和特效挂点按它找；
  不写就按手的速度猜，踢腿、扫堂腿、肩撞会量错。
pivot：以前脚掌为轴转身 [{"part": "foot_l", "frames": [18, 46]}]。这段里前脚掌钉在第一帧的位置，脚轨道照写转向和脚跟抬起，[左, 前] 不管用。
  转完脚就留在转到的地方，后面写的 [左, 前] 整体跟着挪，直到下一次抬脚落地才回到写的位置。
keep：必须保住的帧和部位 [{"part": "foot_r", "frames": 35, "tol": 0.1, "why": "蹬到"}, {"part": "hands_cross", "frames": [12, 21]}]。
  part 是 hand_l/hand_r/foot_l/foot_r（离写的位置不超过 tol stud），或 hands_cross（两只手都越过身体中线）。
  避穿和平滑会绕开它们，绕不开就报冲突（硬指标 keep），不会悄悄改掉。只标真正要紧的，不要整段全标。
base：局部改稿的原版和改动范围，由 animgen revise 写（tools/revise.py），不要手写。
"""

from __future__ import annotations

import math
from typing import Any

from .. import r15
from ..datatypes import Candidate
from . import airborne
from . import mixamo as mx
from . import motion_ops as mo
from . import pose_goal as pg
from .strike_sheet import HIT_PARTS

V3 = list[float]
OFF = r15.JOINT_OFFSETS
THIGH, SHIN = pg.UPPER, pg.LOWER
TOE = [0.0, -0.156, -mo.BALL]  # 前脚掌在脚块里的位置
E_OUT, E_DOWN = 0.5, 0.7738   # 肩到肘：R15 的上臂方块偏在肩关节外侧半 stud
FORE = 0.2748 + 0.5322 + 0.1316  # 肘到手中心
ARM_MAX = math.sqrt(E_OUT ** 2 + (E_DOWN + FORE) ** 2)
ROT = ("hips", "chest", "head")
TORSO = ("UpperTorso", "LowerTorso", "Head", "LeftUpperLeg", "RightUpperLeg", "LeftLowerLeg", "RightLowerLeg")


# ---------------------------------------------------------------- 小工具
def _w(v: V3) -> V3:
    """[左, 上, 前] ↔ Roblox [右, 上, 后]。"""
    return [-v[0], v[1], -v[2]]


def _add(a: V3, b: V3, k: float = 1.0) -> V3:
    return [x + k * y for x, y in zip(a, b)]


def rot(ypr: V3) -> mx.M3:
    y, p, r = (math.radians(x) for x in ypr[:3])
    return mx.mul(mx.mul(mx.angles_to_m(0, y, 0), mx.angles_to_m(-p, 0, 0)), mx.angles_to_m(0, 0, r))


def _cols(x: V3, y: V3, z: V3) -> mx.M3:
    return [[x[i], y[i], z[i]] for i in range(3)]


def _perp(v: V3, n: V3) -> V3:
    return _add(v, n, -mx.dot(v, n))


EASE = {"lin": lambda u: u, "in": lambda u: u * u, "in3": lambda u: u ** 3, "out": lambda u: 1 - (1 - u) ** 2,
        "out3": lambda u: 1 - (1 - u) ** 3, "io": lambda u: u * u * (3 - 2 * u)}


def curve(keys: list[tuple[float, list[float], str | None]], t: float) -> list[float]:
    """单调三次插值（PCHIP），写了缓动的段按缓动走。keys 按时间排好。"""
    if t <= keys[0][0]:
        return list(keys[0][1])
    if t >= keys[-1][0]:
        return list(keys[-1][1])
    i = next(k for k in range(1, len(keys)) if keys[k][0] >= t)
    (t0, a, _), (t1, b, e) = keys[i - 1], keys[i]
    h = t1 - t0
    u = (t - t0) / h
    if e:
        k = EASE[e](u)
        return [x + (y - x) * k for x, y in zip(a, b)]

    def slope(j: int, c: int) -> float:
        if j <= 0 or j >= len(keys) - 1 or keys[j][2] in ("out", "out3", "io") or (j + 1 < len(keys) and keys[j + 1][2] in ("in", "in3", "io")):
            return 0.0
        h0, h1 = keys[j][0] - keys[j - 1][0], keys[j + 1][0] - keys[j][0]
        d0, d1 = (keys[j][1][c] - keys[j - 1][1][c]) / h0, (keys[j + 1][1][c] - keys[j][1][c]) / h1
        if d0 * d1 <= 0:
            return 0.0
        w0, w1 = 2 * h1 + h0, h1 + 2 * h0
        return (w0 + w1) / (w0 / d0 + w1 / d1)

    out = []
    for c in range(len(a)):
        m0, m1 = slope(i - 1, c) * h, slope(i, c) * h
        out.append((2 * u ** 3 - 3 * u ** 2 + 1) * a[c] + (u ** 3 - 2 * u ** 2 + u) * m0
                   + (-2 * u ** 3 + 3 * u ** 2) * b[c] + (u ** 3 - u ** 2) * m1)
    return out


def _spring(u: list[list[float]], hz: float, zeta: float, fps: float, loop: bool) -> list[list[float]]:
    """二阶惯性，输入提前 2ζ/ω 秒补掉延迟。"""
    n, w = len(u), 2 * math.pi * hz
    lead = 2 * zeta / w * fps

    def at(f: float) -> list[float]:
        f = f % (n - 1) if loop else max(0.0, min(n - 1.0, f))
        i = min(int(f), n - 2)
        return [a + (b - a) * (f - i) for a, b in zip(u[i], u[i + 1])]

    x, v, out, sub = at(0), [0.0] * len(u[0]), [], 16
    if loop:
        for f in range(2 * (n - 1)):
            x, v = _step(x, v, f, at, lead, w, zeta, fps, sub)
    for f in range(n):
        out.append(list(x))
        x, v = _step(x, v, f, at, lead, w, zeta, fps, sub)
    return out


def _step(x, v, f, at, lead, w, zeta, fps, sub):
    dt = 1 / fps / sub
    for s in range(sub):
        g = at(f + s / sub + lead)
        v = [vi + dt * (w * w * (gi - xi) - 2 * zeta * w * vi) for vi, gi, xi in zip(v, g, x)]
        x = [xi + dt * vi for xi, vi in zip(x, v)]
    return x, v


def _gauss(xs: list[float], sigma: float, loop: bool = False) -> list[float]:
    if sigma <= 0:
        return xs
    n, r = len(xs), int(3 * sigma) + 1
    ws = [math.exp(-k * k / 2 / sigma ** 2) for k in range(-r, r + 1)]
    get = (lambda i: xs[i % (n - 1)]) if loop else (lambda i: xs[max(0, min(n - 1, i))])
    return [sum(w * get(f + k) for w, k in zip(ws, range(-r, r + 1))) / sum(ws) for f in range(n)]


# ---------------------------------------------------------------- 肢体
def foot_part(v: list[float]) -> tuple[mx.M3, V3]:
    """[左, 前, 离地, 转向, 俯仰] → 脚块旋转和中心（Roblox 坐标，地面 y = 0）。绕脚尖或脚跟转，最低点正好在“离地”高度。"""
    left, fwd, h, yaw, pitch = v
    Y, R = rot([yaw, 0, 0]), rot([yaw, pitch, 0])
    piv = TOE if pitch >= 0 else [0.0, -0.156, 0.45]
    c = _add(_add([-left, 0.156, -fwd], mx.mv(Y, piv)), mx.mv(R, piv), -1.0)
    c[1] += h - mo.part_lowest_y(R, c, r15.PART_SIZES["LeftFoot"])
    return R, c


def _turn(a: mx.M3, b: mx.M3, u: float) -> mx.M3:
    """从朝向 a 沿最短的弧转到 b 的 u 处。"""
    if u <= 0 or u >= 1:
        return a if u <= 0 else b
    m = mx.mul(b, mx.tr(a))
    ang = math.acos(max(-1.0, min(1.0, (m[0][0] + m[1][1] + m[2][2] - 1) / 2)))
    if ang < 1e-6:
        return b
    ax = [m[2][1] - m[1][2], m[0][2] - m[2][0], m[1][0] - m[0][1]]
    if ang > math.pi - 1e-3:  # 正好转半圈时上面三个数都接近 0，从 m + I 里取轴
        i = max(range(3), key=lambda j: m[j][j])
        ax = [m[j][i] + (1.0 if j == i else 0.0) for j in range(3)]
    return mx.mul(pg._about(mx.norm(ax), ang * u), a)


def _on_body(v: list) -> bool:
    """这个关键帧是不是跟着骨盆走（末尾写了 "p"）。"""
    return bool(v) and v[-1] == "p"


def _foot_runs(keys: list) -> list[tuple[bool, list[tuple[float, list, str | None]]]]:
    """脚的关键帧按参考系切成一段段：[(跟不跟骨盆, 这一段的关键帧)]。"""
    runs: list[tuple[bool, list]] = []
    for t, v, e in _keys(keys):
        if not runs or runs[-1][0] != _on_body(v):
            runs.append((_on_body(v), []))
        runs[-1][1].append((t, v[:5], e))
    return runs


def foot_rows(keys: list, n: int, loop: bool = False) -> list[list[float]]:
    """脚轨道逐帧的世界坐标值。跟着骨盆的那些帧（含两头的过渡）这里给不出位置，只把离地写成 1：没踩住。"""
    runs = _foot_runs(keys)
    world = [k for body, ks in runs if not body for k in ks] or [(0.0, [0.0] * 5, None)]
    tr = _keys(world, n - 1 if loop else 0)
    rows = [curve(tr, f) for f in range(n)]
    if any(body for body, _ in runs):
        for f in range(n):
            if not any(ks[0][0] <= f <= ks[-1][0] or (i == 0 and f < ks[0][0]) or (i == len(runs) - 1 and f > ks[-1][0])
                       for i, (body, ks) in enumerate(runs) if not body):
                rows[f][2] = 1.0
    return rows


def _pin_pivots(val: dict[str, list[list[float]]], pivots: list[dict[str, Any]]) -> dict[str, float]:
    """pivot 段：把脚中心改到绕前脚掌转的位置上。val 是逐帧的轨道值，原地改；返回 {脚: 转完离写的位置多远}。"""
    left: dict[str, float] = {}
    for x in sorted(pivots, key=lambda x: x["frames"][0]):
        v, (a, b) = val[x["part"]], x["frames"]
        n = len(v)

        def toe(r: list[float]) -> list[float]:  # 脚中心 → 前脚掌，[左, 前]
            t = math.radians(r[3])
            return [r[0] - TOE[2] * math.sin(t), r[1] - TOE[2] * math.cos(t)]

        pin = toe(v[a])
        for f in range(a, b + 1):
            now = toe(v[f])
            off = [pin[i] - now[i] for i in (0, 1)]
            v[f][:2] = [v[f][i] + off[i] for i in (0, 1)]
        up = next((f for f in range(b + 1, n) if v[f][2] > 0.05), n)  # 下一次抬脚
        down = next((f for f in range(up, n) if v[f][2] <= 0.05), n - 1)
        for f in range(b + 1, n):
            if f >= down and up < n:
                break
            u = 0.0 if f < up else (f - up + 1) / max(1, down - up + 1)
            k = 1.0 - u * u * (3 - 2 * u)
            v[f][:2] = [v[f][i] + k * off[i] for i in (0, 1)]
        left[x["part"]] = round(math.hypot(*off), 2)
    return left


def leg(hip: V3, ankle: V3, pole: V3) -> tuple[mx.M3, mx.M3, float]:
    d = mx.sub(ankle, hip)
    full = math.sqrt(mx.dot(d, d))
    n = min(max(full, 0.45), 0.9995 * (THIGH + SHIN))
    u = mx.norm(d)
    b = mx.norm(_perp(pole, u))
    ca = max(-1.0, min(1.0, (THIGH ** 2 + n * n - SHIN ** 2) / (2 * THIGH * n)))
    th = _add([ca * x for x in u], b, math.sqrt(1 - ca * ca))
    sh = mx.norm(mx.sub([n * x for x in u], [THIGH * x for x in th]))
    x = mx.norm(mx.cross(u, b))  # 直立时 u=下(-y)，b=前(-z)：x 轴向右。反了的话腿会绕自身转 180°，方块人图上看不出来

    def seg(a: V3) -> mx.M3:
        y = [-k for k in a]
        return _cols(x, y, mx.cross(x, y))
    return seg(th), seg(sh), full - n


def arm(side: str, shoulder: V3, target: V3, pole: V3) -> tuple[mx.M3, mx.M3, float]:
    """肘只当铰链用。pole：肘尖（前臂弯曲的反方向）朝哪。"""
    s = -1.0 if side == "Left" else 1.0
    d = mx.sub(target, shoulder)
    full = math.sqrt(mx.dot(d, d))
    n = min(max(full, 0.75), 0.9995 * ARM_MAX)
    cb = max(-1.0, min(1.0, (n * n - E_OUT ** 2 - E_DOWN ** 2 - FORE ** 2) / (2 * E_DOWN * FORE)))
    b = math.acos(cb)
    h = [s * E_OUT, -E_DOWN - FORE * cb, -FORE * math.sin(b)]  # 手在上臂坐标系里的位置
    # 求 R：R h = d，且 R·(局部 +z) 尽量朝 pole
    hu, du = mx.norm(h), mx.norm(d)
    z = [0.0, 0.0, 1.0]
    a1 = mx.norm(_perp(z, hu))
    p1 = _perp(pole, du)
    p1 = mx.norm(p1) if mx.dot(p1, p1) > 1e-8 else mx.norm(_perp([0.123, 1.0, 0.0], du))
    A, B = _cols(hu, a1, mx.cross(hu, a1)), _cols(du, p1, mx.cross(du, p1))
    R = mx.mul(B, mx.tr(A))
    return R, mx.mul(R, mx.angles_to_m(b, 0, 0)), full - n


def _auto_pole(side: str, d: V3) -> V3:
    """胸坐标 [左, 上, 前] 里手的方向 → 肘尖默认朝向：垂手朝后，前伸朝下，上举朝前外。"""
    out = 1.0 if side == "Left" else -1.0
    u = mx.norm(d)
    return [out * (0.25 + 0.5 * max(0.0, u[1])), -u[2] - 0.25, u[1] - 0.15]


# ---------------------------------------------------------------- 主体
def _keys(tr: list, loop: int = 0) -> list[tuple[float, list, str | None]]:
    ks = sorted(((float(k[0]), k[1], k[2] if len(k) > 2 else None) for k in tr), key=lambda k: k[0])
    if loop:
        ks = [k for k in ks if 0 <= k[0] < loop]
        ks = [(t + d, v, e) for d in (-loop, 0, loop) for t, v, e in ks]
    return ks


def idle() -> dict[str, Any]:
    """起始站姿（idle_default）在各轨道里的值，方便首尾写回去。"""
    from .hard_check import load_pose

    q, _ = load_pose(mx.REPO / "library", "idle_default", True)
    c = Candidate("i", "i", "R15", 30, 1, {j: [q.get(j, [0, 0, 0])] for j in r15.JOINTS}, [[0, 0, 0]])
    p = mo.fk_frame(c, 0)
    g = min(mo.part_lowest_y(*p[f], r15.PART_SIZES[f]) for f in r15.FEET)
    hip, (Rt, pt) = p["LowerTorso"][1], p["UpperTorso"]
    out: dict[str, Any] = {"height": hip[1] - g}
    for s, k in (("Left", "l"), ("Right", "r")):
        R, f = p[f"{s}Foot"]
        out[f"foot_{k}"] = [round(-(f[0] - hip[0]), 2), round(-(f[2] - hip[2]), 2), 0, round(math.degrees(math.atan2(-R[0][2] * -1, R[2][2])), 0), 0]
        out[f"hand_{k}"] = [round(x, 2) for x in _w(mx.mv(mx.tr(Rt), mx.sub(p[f"{s}Hand"][1], pt)))]
    return out


STAND = 0.262 + 0.9995 * (THIGH + SHIN) + 0.2002  # 站直时骨盆中心离地


def _own_values(prog: dict[str, Any], tr: dict[str, Any], n: int) -> dict[str, list[list[float]]]:
    """骨盆、躯干、头和脚的轨道逐帧算出来：插值、惯性、抖动、呼吸、平滑都在里面。"""
    fps, loop = int(prog.get("fps", 30)), bool(prog.get("loop"))
    per = n - 1 if loop else 0
    val = {k: [curve(tr[k], f) for f in range(n)] for k in ("pelvis", *ROT)}
    val.update({k: foot_rows(tr[k], n, loop) for k in ("foot_l", "foot_r")})
    _pin_pivots(val, prog.get("pivot") or [])
    for k, (hz, z) in (prog.get("follow") or {}).items():
        val[k] = _spring(val[k], hz, z, fps, loop)
    for s in prog.get("shake") or []:
        for f in range(int(s["at"]), n):
            t = (f - s["at"]) / fps
            val[s["track"]][f][s["axis"]] += s["amp"] * math.exp(-t / s["decay"]) * math.sin(2 * math.pi * s["hz"] * t)
    life_tr = prog.get("life", 1.0)  # 数字，或 [[帧, 强度], ...]（倒地后要写成 0）
    life_tr = _keys([[k[0], [k[1]]] for k in life_tr]) if isinstance(life_tr, list) else [(0.0, [float(life_tr)], None)]
    if any(k[1][0] for k in life_tr):
        w = 2 * math.pi / (per or 1)
        for f in range(n):
            t = f / fps
            life = curve(life_tr, f)[0]
            sn = (lambda hz, ph: math.sin(w * f * max(1, round(hz * per / fps)) + ph)) if loop else (lambda hz, ph: math.sin(2 * math.pi * hz * t + ph))
            val["chest"][f] = _add(val["chest"][f], [0.7 * sn(.31, 1), 0.9 * sn(.45, 0), 0.5 * sn(.23, 2)], life)
            val["head"][f] = _add(val["head"][f], [1.2 * sn(.27, 3), 0.8 * sn(.45, .8), 0.6 * sn(.19, 1)], life)
            val["pelvis"][f] = _add(val["pelvis"][f], [0.02 * sn(.21, 0), 0.0, 0.012 * sn(.33, 2)], life)
    if prog.get("smooth"):  # 极轻的平滑，去掉缓动交界处的折角
        for k in ("pelvis", *ROT):
            cs = [_gauss([v[c] for v in val[k]], float(prog["smooth"]), loop) for c in range(3)]
            val[k] = [list(x) for x in zip(*cs)]
    return val


def _tracks(prog: dict[str, Any], n: int) -> dict[str, Any]:
    tr = {k: _keys(v, n - 1 if prog.get("loop") and not k.startswith("foot") else 0) for k, v in prog["tracks"].items()}
    zero = [(0.0, [0.0, 0.0, 0.0], None)]
    st = [[0, [0.55, 0.0, 0, 8, 0]], [0, [-0.55, 0.0, 0, -8, 0]]]
    tr.setdefault("pelvis", zero)
    tr.setdefault("hips", zero)
    tr.setdefault("chest", tr["hips"])
    tr.setdefault("head", zero)
    tr.setdefault("foot_l", _keys(st[:1]))
    tr.setdefault("foot_r", _keys(st[1:]))
    tr.setdefault("hand_l", _keys([[0, [1.25, -1.05, 0.15, "c"]]]))
    tr.setdefault("hand_r", _keys([[0, [-1.25, -1.05, 0.15, "c"]]]))
    return tr


class _Motion:
    """轨道在任意一帧的值。程序带 base（局部改稿，见 tools/revise.py）时，只有 change 里写的部位和帧用新写的轨道，
    其余直接取原版算出来的值，边上几帧平滑过渡。所以没点名的地方不会因为插值、惯性或呼吸微动跟着变。"""

    def __init__(self, prog: dict[str, Any], old: Candidate | None = None):
        self.prog, self.n = prog, int(prog["frames"])
        self.tr = _tracks(prog, self.n)
        self.val = _own_values(prog, self.tr, self.n)
        self.own = {k: list(v) for k, v in self.val.items()}
        self.body = {k: _foot_runs(self.tr[f"foot_{k}"]) for k in "lr" if any(_on_body(x[1]) for x in self.tr[f"foot_{k}"])}
        self.under: _Motion | None = None
        if prog.get("base"):
            from . import revise

            b = prog["base"]
            self.under = _Motion(b["program"])
            self.warp = revise.to_old(b.get("time"))
            self.w = revise.weights(b["change"], self.n, bool(prog.get("loop")))
            self.stay = revise.holds(old or build(b["program"], "old"), b) if b.get("hold") else {}
            for k in self.val:
                self.val[k] = [_mix(self.under.value(k, self.warp(f)), v, self.w[k][f], k in ROT) for f, v in enumerate(self.val[k])]

    def weight(self, part: str, f: float) -> float:
        i = min(int(f), self.n - 1)
        a, b = self.w[part][i], self.w[part][min(i + 1, self.n - 1)]
        return a + (b - a) * (f - i)

    def value(self, track: str, f: float) -> list[float]:
        i = max(0, min(int(f), self.n - 1))
        return _mix(self.val[track][i], self.val[track][min(i + 1, self.n - 1)], f - i, track in ROT)

    def _over(self, part: str, f: float, own: Any, old: Any) -> V3:
        """own、old 是取值的函数，权重 0 或 1 时只算一边。"""
        w = self.weight(part, f) if self.under else 1.0
        return own() if w >= 1 else old(self.warp(f)) if w <= 0 else _mix(old(self.warp(f)), own(), w)

    def hand(self, side: str, f: float, w: dict[str, Any], sh: V3) -> tuple[V3, V3]:
        """手的目标和肘尖方向，世界坐标。每个关键点按这一帧的身体位置 w 换到世界坐标，再插值。"""
        k = side[0].lower()
        if self.under and f"hand_{k}" in self.stay:  # 改身体时这只手留在原版的实际位置（相对骨盆、头或地面）
            ref, at = self.stay[f"hand_{k}"]
            q, b = _w(at(self.warp(f))), {"p": "LowerTorso", "h": "Head", "c": "UpperTorso"}.get(ref)
            return _add(w[b][1], mx.mv(w[b][0], q)) if b else q, self.under.hand(side, self.warp(f), w, sh)[1]
        both = self._over(f"hand_{k}", f, lambda: sum(self._own_hand(side, f, w, sh), []),
                          lambda g: sum(self.under.hand(side, g, w, sh), []))
        return both[:3], both[3:]

    def _own_hand(self, s: str, f: float, w: dict[str, Any], sh: V3) -> tuple[V3, V3]:
        k, tr, Rc = s[0].lower(), self.tr, w["UpperTorso"][0]
        pts = []
        for t, v, e in tr[f"hand_{k}"]:
            sp = v[3] if len(v) > 3 else "c"
            b = {"c": "UpperTorso", "h": "Head", "p": "LowerTorso"}.get(sp)
            q = _w(v[:3])
            pts.append((t, _add(w[b][1], mx.mv(w[b][0], q)) if b else q, e))
        if any(a <= f <= b for a, b in self.prog.get("line") or []):
            tgt = curve(pts, f)
        else:
            rel = [(t, [*(d := mx.sub(q, sh)), math.sqrt(mx.dot(d, d))], e) for t, q, e in pts]
            r = curve(rel, f)
            tgt = _add(sh, mx.norm(r[:3]), r[3])
        pole = _auto_pole(s, _w(mx.mv(mx.tr(Rc), mx.sub(tgt, sh))))
        if f"elbow_{k}" in tr:
            e = curve(tr[f"elbow_{k}"], f)
            m = min(1.0, math.sqrt(mx.dot(e, e)))
            pole = _add([x * (1 - m) for x in mx.norm(pole)], e)
        return tgt, mx.mv(Rc, _w(pole))

    def rides(self, k: str) -> bool:
        """这只脚（或原版的这只脚）有没有跟着骨盆走的关键帧。"""
        return k in self.body or bool(self.under and self.under.rides(k))

    def foot(self, k: str, f: float, Rh: mx.M3, ph: V3) -> tuple[mx.M3, V3, float]:
        """脚块的旋转、中心，和跟着骨盆走的程度（0 踩世界坐标，1 完全跟着）。Rh、ph 是这一帧骨盆的旋转和中心。"""
        w = self.weight(f"foot_{k}", f) if self.under else 1.0
        if w <= 0:
            return self._old_foot(k, f)
        now = self._own_foot(k, f, Rh, ph)
        return now if w >= 1 else _blend_foot(self._old_foot(k, f), now, w)

    def _old_foot(self, k: str, f: float) -> tuple[mx.M3, V3, float]:
        g = self.warp(f)
        Rh, ph, _ = _hip({"hips": [self.under.value("hips", g)], "pelvis": [self.under.value("pelvis", g)]}, 0, "Left")
        return self.under.foot(k, g, Rh, ph)

    def _own_foot(self, k: str, f: float, Rh: mx.M3, ph: V3) -> tuple[mx.M3, V3, float]:
        def at(run: tuple[bool, list], g: float) -> tuple[mx.M3, V3, float]:
            if not run[0]:
                return (*foot_part(self.own[f"foot_{k}"][max(0, min(self.n - 1, round(g)))]), 0.0)
            v = curve(run[1], g)
            return mx.mul(Rh, rot([v[3], v[4], 0])), _add(ph, mx.mv(Rh, [-v[0], v[2], -v[1]])), 1.0

        runs = self.body.get(k)
        if not runs:
            return at((False, []), f)
        i = max((i for i, (_, ks) in enumerate(runs) if ks[0][0] <= f), default=0)
        end = runs[i][1][-1][0]
        if f <= end or i == len(runs) - 1:
            return at(runs[i], f)
        nxt = runs[i + 1]
        start, ease = nxt[1][0][0], nxt[1][0][2] or "io"
        return _blend_foot(at(runs[i], end), at(nxt, start), EASE[ease]((f - end) / (start - end)))

    def knee(self, k: str, f: float, auto: V3, Rh: mx.M3) -> V3:
        def own() -> V3:
            tr = self.tr.get(f"knee_{k}")
            return curve([(t, mx.mv(Rh, _w(v[:3])) if _on_body(v) else _w(v[:3]), e) for t, v, e in tr], f) if tr else auto
        return self._over(f"foot_{k}", f, own, lambda g: self.under.knee(k, g, auto, Rh))

    def palm(self, k: str, f: float) -> V3:
        return self._over(f"hand_{k}", f, lambda: _w(curve(self.tr[f"palm_{k}"], f)) if f"palm_{k}" in self.tr else [0.0] * 3,
                          lambda g: self.under.palm(k, g))

    def number(self, name: str, default: float, k: str, f: float) -> float:
        """drag、elbow_smooth 这类整段一个数的参数，跟着手走。"""
        return self._over(f"hand_{k}", f, lambda: [float(self.prog.get(name, default))], lambda g: [self.under.number(name, default, k, g)])[0]


def _blend_foot(a: tuple[mx.M3, V3, float], b: tuple[mx.M3, V3, float], u: float) -> tuple[mx.M3, V3, float]:
    return _turn(a[0], b[0], u), _mix(a[1], b[1], u), a[2] + (b[2] - a[2]) * u


def _mix(a: list[float], b: list[float], u: float, angles: bool = False) -> list[float]:
    if u <= 0 or u >= 1:
        return list(a if u <= 0 else b)
    if angles:  # 后空翻落地时角度会从 −331 写回 25，走近的那边
        b = [y - 360 * round((y - x) / 360) for x, y in zip(a, b)]
    return [x + (y - x) * u for x, y in zip(a, b)]


def compile_program(prog: dict[str, Any], cid: str = "prog", old: Candidate | None = None) -> Candidate:
    fps, n = int(prog.get("fps", 30)), int(prog["frames"])
    loop = bool(prog.get("loop"))
    per = n - 1 if loop else 0
    mot = _Motion(prog, old)
    val = {k: [list(v) for v in vs] for k, vs in mot.val.items()}

    # 腿够不到就把骨盆放低；身体穿地就抬高
    flying = {f for a, b, *_ in prog.get("air") or [] for f in range(a + 1, b)}  # 这些帧的高度是草稿，之后由重力算

    def place(s: str, f: int) -> tuple[mx.M3, V3, float]:
        k = s[0].lower()
        if not mot.rides(k):
            return (*foot_part(val[f"foot_{k}"][f]), 0.0)
        R, c, on = mot.foot(k, f, *_hip(val, f, s)[:2])
        low = mo.part_lowest_y(R, c, r15.PART_SIZES["LeftFoot"])
        return R, _add(c, [0, -low, 0]) if low < 0 and f not in flying else c, on

    def refoot() -> None:  # 骨盆挪了，跟着它走的脚要重新算
        for s in pg.SIDES:
            if mot.rides(s[0].lower()):
                feet[s] = [place(s, f) for f in range(n)]

    feet = {s: [place(s, f) for f in range(n)] for s in pg.SIDES}
    need = [0.0] * n
    for f in range(n):
        for s in pg.SIDES:
            if val[f"foot_{s[0].lower()}"][f][2] > 0.15 or val["pelvis"][f][1] < -1.1:  # 脚在空中、人已经倒下：不靠降骨盆够
                continue
            while need[f] < 1.2 and _leg_short(val, feet, s, f, need[f]) > 0.004:
                need[f] += 0.01
    raw = list(need)
    if max(need) > 0:
        wide = [max(need[(f + k) % per] if loop else need[max(0, min(n - 1, f + k))] for k in range(-2, 3)) for f in range(n)]
        need = [max(a, b) for a, b in zip(_gauss(wide, 1.2, loop), raw)]
        for f in range(n):
            val["pelvis"][f][1] -= need[f]
        refoot()
    lift = [0.0] * n
    for _ in range(2):
        worlds = [_solve(mot, val, feet, f) for f in range(n)]
        low = [max(0.0, -min((mo._capsule_lowest_y if "Leg" in p else mo.part_lowest_y)(*w[p], r15.PART_SIZES[p]) for p in TORSO)) for w in worlds]
        if max(low) < 0.01:
            break
        wide = [max(low[max(0, min(n - 1, f + k))] for k in (-1, 0, 1)) for f in range(n)]
        low = [max(a, b) for a, b in zip(_gauss(wide, 1.0), low)]
        for f in range(n):
            val["pelvis"][f][1] += low[f]
            lift[f] += low[f]
        refoot()
    worlds = [_solve(mot, val, feet, f) for f in range(n)]
    _hands(mot, worlds, loop, n)

    g = mo.ground_y()
    rots: dict[str, list[V3]] = {j: [] for j in r15.JOINTS}
    root = []
    for w in worlds:
        W = {"HumanoidRootPart": mx.I3, **{k: v[0] for k, v in w.items() if not k.startswith("_")}}
        for j in r15.JOINTS:
            rots[j].append([round(x, 5) for x in mx.euler_xyz(mx.mul(mx.tr(W[r15.PARENT[j]]), W[j]))])
        R, p = w["LowerTorso"]
        a0, a1 = OFF["LowerTorso"]
        root.append([round(p[i] + mx.mv(R, a1)[i] - a0[i] + (g if i == 1 else 0.0), 5) for i in range(3)])
    if loop:
        for j in rots:
            rots[j][-1] = list(rots[j][0])
        root[-1] = list(root[0])
    c = Candidate(cid, "program", "R15", fps, n, rots, root)
    c.meta["program"] = {"dropped": round(max(need), 2), "dropped_at": need.index(max(need)), "lifted": round(max(lift), 2),
                         "arm_short": {s: [round(max(w["_miss"][s] for w in worlds), 2), max(range(n), key=lambda f: worlds[f]["_miss"][s])] for s in pg.SIDES},
                         "leg_short": {s: round(max(w["_legmiss"][s] for w in worlds), 2) for s in pg.SIDES}}
    if prog.get("pivot"):
        rows = {k: foot_rows(mot.tr[k], n) for k in ("foot_l", "foot_r")}
        c.meta["program"]["pivot"] = _pin_pivots(rows, prog["pivot"])
        c.meta["pivot"] = {p: [list(x["frames"]) for x in prog["pivot"] if x["part"] == k] for k, p in (("foot_l", "LeftFoot"), ("foot_r", "RightFoot"))}
    if prog.get("air"):
        _fly(c, prog["air"])
    c.foot_pos = mo.compute_feet(c)
    return c


def _fly(c: Candidate, air: list[list[float]]) -> None:
    """腾空段的高度改由重力算：姿势不变，整个人上下平移，让重心走抛物线。"""
    fk = [mo.fk_frame(c, f) for f in range(c.frames)]
    ys, total, rows = [airborne.com_y(p) for p in fk], [0.0] * c.frames, []
    for a, b, *g in air:
        dy = airborne.lift(ys, a, b, c.fps, *g)
        cut = 0.0
        for f in range(a + 1, b):
            room = min(0.0, -airborne.lowest(fk[f]))  # 放低时最多放到贴地
            cut = max(cut, room - dy[f])
            total[f] = max(dy[f], room)
            c.root[f][1] = round(c.root[f][1] + total[f], 5)
        rows.append({"frames": [a, b], "moved": round(max(dy, key=abs), 2), "blocked": round(cut, 2)})
    c.meta["air_lift"] = [round(x, 4) for x in total]
    c.meta["program"]["air"] = rows


def _hip(val, f: int, s: str, drop: float = 0.0) -> tuple[mx.M3, V3, V3]:
    R = rot(val["hips"][f])
    l, u, fw = val["pelvis"][f]
    p = [-l, STAND + u - drop, -fw]
    return R, p, _add(p, mx.mv(R, OFF[f"{s}UpperLeg"][0]))


def _ankle(foot) -> V3:
    return _add(foot[1], mx.mv(foot[0], OFF["LeftFoot"][1]))


def _leg_short(val, feet, s: str, f: int, drop: float) -> float:
    return math.dist(_hip(val, f, s, drop)[2], _ankle(feet[s][f])) - 0.9995 * (THIGH + SHIN)


def _solve(mot: _Motion, val, feet, f: int) -> dict[str, Any]:
    """躯干和腿（世界坐标，地面 y = 0），手臂先按目标解出位置。"""
    w: dict[str, Any] = {"_miss": {}, "_legmiss": {}}
    Rh, ph, _ = _hip(val, f, "Left")
    w["LowerTorso"] = (Rh, ph)
    Rc = rot(val["chest"][f])
    pc_ = _add(_add(ph, mx.mv(Rh, OFF["UpperTorso"][0])), mx.mv(Rc, OFF["UpperTorso"][1]), -1.0)
    w["UpperTorso"] = (Rc, pc_)
    Rd = rot(val["head"][f])
    w["Head"] = (Rd, _add(_add(pc_, mx.mv(Rc, OFF["Head"][0])), mx.mv(Rd, OFF["Head"][1]), -1.0))
    for s in pg.SIDES:
        k = s[0].lower()
        Rf, pf, on = feet[s][f]
        hip = _add(ph, mx.mv(Rh, OFF[f"{s}UpperLeg"][0]))
        # 脚离地、身体又倾过 60° 时，世界坐标的脚尖方向会把膝盖掰反：慢慢改成绕骨盆的左右轴弯，腿抬到哪都不会反
        tilt = 1.0 - max(0.0, min(1.0, 2.0 * Rh[1][1]))
        off = max(0.0, min(1.0, (mo.part_lowest_y(Rf, pf, r15.PART_SIZES["LeftFoot"]) - 0.05) / 0.3))
        m = max(on, tilt * off)
        auto = _add(mx.mv(Rh, [0, 0, -1.0]), mx.mv(rot([val[f"foot_{k}"][f][3], 0, 0]), [0, 0, -1.0]), 0.8)
        if m > 0:
            hinge = mx.cross(mx.mv(Rh, [1.0, 0, 0]), mx.norm(mx.sub(_ankle((Rf, pf)), hip)))
            hinge = _add(hinge, mx.mv(Rh, [0, 0, -1.0]), 0.3)  # 腿往侧面劈开、和左右轴平行时，膝盖朝身体前面
            auto = _add([(1.0 - m) * x for x in auto], hinge, m)
        pole = mot.knee(k, f, auto, Rh)
        Rt, Rs, miss = leg(hip, _ankle((Rf, pf)), pole)
        w["_legmiss"][s] = miss
        w[f"{s}UpperLeg"] = (Rt, _add(hip, mx.mv(Rt, OFF[f"{s}UpperLeg"][1]), -1.0))
        knee = _add(w[f"{s}UpperLeg"][1], mx.mv(Rt, OFF[f"{s}LowerLeg"][0]))
        w[f"{s}LowerLeg"] = (Rs, _add(knee, mx.mv(Rs, OFF[f"{s}LowerLeg"][1]), -1.0))
        w[f"{s}Foot"] = (Rf, _add(_add(w[f"{s}LowerLeg"][1], mx.mv(Rs, OFF[f"{s}Foot"][0])), mx.mv(Rf, OFF[f"{s}Foot"][1]), -1.0))
        sh = _add(pc_, mx.mv(Rc, OFF[f"{s}UpperArm"][0]))
        w[f"_t{s}"], w[f"_p{s}"] = mot.hand(s, f, w, sh)
        w[f"_s{s}"] = sh
    return w


def _hands(mot: _Motion, worlds, loop: bool, n: int) -> None:
    for s in pg.SIDES:
        k = s[0].lower()
        cs = [_gauss([mx.norm(w[f"_p{s}"])[i] for w in worlds], mot.number("elbow_smooth", 1.5, k, 0), loop) for i in range(3)]
        for w, q in zip(worlds, zip(*cs)):  # 肘的朝向慢慢变，手快速换方向时上臂不会突然拧一圈
            w[f"_p{s}"] = list(q)
        for w in worlds:
            for _ in range(3):  # 手穿地就抬
                Ru, Rl, miss = arm(s, w[f"_s{s}"], w[f"_t{s}"], w[f"_p{s}"])
                pu = _add(w[f"_s{s}"], mx.mv(Ru, OFF[f"{s}UpperArm"][1]), -1.0)
                pl = _add(_add(pu, mx.mv(Ru, OFF[f"{s}LowerArm"][0])), mx.mv(Rl, OFF[f"{s}LowerArm"][1]), -1.0)
                ph = _add(_add(pl, mx.mv(Rl, OFF[f"{s}Hand"][0])), mx.mv(Rl, OFF[f"{s}Hand"][1]), -1.0)
                low = min(mo.part_lowest_y(Rl, pl, r15.PART_SIZES[f"{s}LowerArm"]), mo.part_lowest_y(Rl, ph, r15.PART_SIZES[f"{s}Hand"]))
                if low >= -0.01:
                    break
                w[f"_t{s}"] = _add(w[f"_t{s}"], [0, -low + 0.01, 0])
            w[f"{s}UpperArm"], w[f"{s}LowerArm"], w["_miss"][s] = (Ru, pu), (Rl, pl), miss
        dirs = [mx.mv(w[f"{s}LowerArm"][0], [0, -1.0, 0]) for w in worlds]
        for f, w in enumerate(worlds):
            Rl, pl = w[f"{s}LowerArm"]
            Rh = Rl
            want = mot.palm(k, f)  # 绕前臂轴把手心转过去，前臂和手腕分担
            m = math.sqrt(mx.dot(want, want))
            if m > 0.05:
                sg = 1.0 if s == "Left" else -1.0
                ax = [-x for x in dirs[f]]
                a, trust = pg._twist(ax, [r[0] * sg for r in Rl], mx.norm(want))
                a = max(-150.0, min(150.0, a)) * trust * min(1.0, m)
                Rh = mx.mul(pg._about(ax, math.radians(a)), Rl)
                Rl = mx.mul(pg._about(ax, math.radians(a * pg.FOREARM_SHARE)), Rl)
                w[f"{s}LowerArm"] = (Rl, pl)
            drag = mot.number("drag", 0.5, k, f)
            if drag:  # 手腕拖在前臂后面
                g = [(f - i) % (n - 1) if loop else max(0, f - i) for i in range(1, 5)]
                old = mx.norm([sum(c * dirs[j][x] for c, j in zip((.4, .3, .2, .1), g)) for x in range(3)])
                ang = math.degrees(math.acos(max(-1.0, min(1.0, mx.dot(old, dirs[f])))))
                if ang > 0.5:
                    ax = mx.norm(mx.cross(dirs[f], old))
                    Rh = mx.mul(pg._about(ax, math.radians(28 * math.tanh(drag * ang / 28))), Rh)
            wr = _add(pl, mx.mv(Rl, OFF[f"{s}Hand"][0]))
            w[f"{s}Hand"] = (Rh, _add(wr, mx.mv(Rh, OFF[f"{s}Hand"][1]), -1.0))


# ---------------------------------------------------------------- 检查和收尾
SIZE = {"pelvis": 3, "hips": 3, "chest": 3, "head": 3, "foot": 5, "hand": 3, "elbow": 3, "knee": 3, "palm": 3}
FIELDS = {"name", "fps", "frames", "loop", "tracks", "line", "follow", "shake", "life", "drag", "smooth", "elbow_smooth", "speed", "allow", "air", "hit", "hit_part", "pivot", "keep", "note", "base"}
TRACKS = ("pelvis", *ROT, *(f"{limb}_{k}" for limb in ("foot", "hand", "elbow", "knee", "palm") for k in "lr"))
KEEP_PARTS = ("hand_l", "hand_r", "foot_l", "foot_r", "hands_cross")
REFS = {"hand": "cwhp", "foot": "wp", "knee": "wp"}  # 值的末尾可以写的参考系
MAX_FRAMES = 300
FPS = (10, 60)


def _int(x: Any) -> bool:
    return isinstance(x, int) and not isinstance(x, bool)


def _near(name: Any, options: Any) -> str:
    """写错的名字最像哪个。"""
    import difflib

    stem = str(name).rsplit("_", 1)[0]
    hit = [stem] if stem in options else difflib.get_close_matches(str(name), list(options), 1, 0.5)
    return f"，是不是 {hit[0]!r}？" if hit else ""


def _num(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _pivot_problems(prog: dict[str, Any], last: int) -> list[str]:
    out, ends = [], {}
    if prog.get("pivot") and prog.get("loop"):
        return ["循环动作不能写 pivot"]
    for x in prog.get("pivot") or []:
        fr = x.get("frames") if isinstance(x, dict) else None
        if (not isinstance(x, dict) or set(x) != {"part", "frames"} or x["part"] not in ("foot_l", "foot_r")
                or not isinstance(fr, list) or len(fr) != 2 or not all(map(_int, fr)) or not 0 <= fr[0] < fr[1] <= last):
            out.append(f"pivot 的 {x!r} 要写成 {{\"part\": \"foot_l\" 或 \"foot_r\", \"frames\": [起, 止]}}，在 0 到 {last} 里")
            continue
        if fr[0] <= ends.get(x["part"], -1):
            out.append(f"pivot 的 {x!r} 和前一段重叠，或没有按先后写")
        ends[x["part"]] = fr[1]
        keys = prog["tracks"].get(x["part"]) if isinstance(prog.get("tracks"), dict) else None
        try:
            rows = foot_rows(keys, last + 1)
            bad = [f for f in range(fr[0], fr[1] + 1) if rows[f][2] > 0.05 or rows[f][4] < -0.5]
        except (TypeError, IndexError, ValueError, KeyError):  # 轨道本身写错，上面已经报了
            bad = [] if keys else [fr[0]]
        if bad:
            out.append(f"pivot {x['part']} 第 {bad[0]} 帧：这只脚要踩着地（离地 0）、脚跟不低于脚尖（脚跟抬起不能是负数），而且 {x['part']} 轨道要写转向")
    return out


def validate(prog: dict[str, Any]) -> list[str]:
    """写法有没有问题，返回能直接照着改的句子。空列表 = 可以编译。"""
    out = [f"不认识的字段 {k!r}{_near(k, FIELDS)} 可用：{'、'.join(sorted(FIELDS))}" for k in prog if k not in FIELDS]
    n, tr, fps = prog.get("frames"), prog.get("tracks"), prog.get("fps", 30)
    if not _int(fps) or not FPS[0] <= fps <= FPS[1]:
        out.append(f"fps 要是 {FPS[0]} 到 {FPS[1]} 的整数，现在是 {fps!r}")
    if not isinstance(prog.get("loop", False), bool):
        out.append(f"loop 要是 true 或 false，现在是 {prog['loop']!r}")
    if not _int(n) or not 2 <= n <= MAX_FRAMES:
        return [*out, f"frames 要是 2 到 {MAX_FRAMES} 的整数，现在是 {n!r}"]
    if prog.get("base") is not None and not out:
        from . import revise

        out += revise.check_base(prog["base"], n)
    if not isinstance(tr, dict) or not tr:
        return [*out, "tracks 要是非空的 {轨道名: 关键帧列表}"]
    last = n - 2 if prog.get("loop") else n - 1
    for name, keys in tr.items():
        if name not in TRACKS:
            out.append(f"不认识的轨道 {name!r}{_near(name, TRACKS)} 可用：{'、'.join(TRACKS)}")
            continue
        size = SIZE[name.split("_")[0]]
        if not isinstance(keys, list) or not keys:
            out.append(f"{name} 要至少有一个关键帧")
            continue
        seen: set[float] = set()
        for k in keys:
            if not isinstance(k, list) or len(k) not in (2, 3) or not _num(k[0]) or not isinstance(k[1], list):
                out.append(f"{name} 的关键帧 {k!r} 要写成 [帧, [值…], 缓动?]")
                continue
            t, v = k[0], k[1]
            if not 0 <= t <= last:
                out.append(f"{name} 第 {t} 帧超出 0 到 {last}")
            if t in seen:
                out.append(f"{name} 第 {t} 帧写了两次")
            seen.add(t)
            refs = REFS.get(name.split("_")[0], "")
            ref = v[size] if refs and len(v) == size + 1 else None
            if ref is not None and ref not in tuple(refs):
                out.append(f"{name} 第 {t} 帧的参考系 {ref!r} 只能是 {'、'.join(refs)}")
            elif ref == "p" and name.startswith("foot") and prog.get("loop"):
                out.append(f"{name} 第 {t} 帧：循环动作的脚不能写 \"p\"")
            if len(v) - (ref is not None) != size or not all(_num(x) for x in v[:size]):
                out.append(f"{name} 第 {t} 帧要 {size} 个数，现在是 {v!r}")
            if len(k) == 3 and k[2] is not None and k[2] not in EASE:
                out.append(f"{name} 第 {t} 帧的缓动 {k[2]!r} 只能是 {'、'.join(EASE)}")
    for name, kind in (("follow", dict), ("shake", list), ("line", list), ("air", list), ("keep", list), ("pivot", list)):
        if prog.get(name) is not None and not isinstance(prog[name], kind):
            return [*out, f"{name} 要写成{'{...}' if kind is dict else '[...]'}，现在是 {prog[name]!r}"]
    for k, v in (prog.get("follow") or {}).items():
        if k not in ("pelvis", *ROT) or not isinstance(v, list) or len(v) != 2 or not all(_num(x) and x > 0 for x in v):
            out.append(f"follow 的 {k!r} 要写成 pelvis/hips/chest/head: [频率Hz, 阻尼]，都大于 0")
    for x in prog.get("shake") or []:
        if not isinstance(x, dict) or {"track", "axis", "at", "amp", "hz", "decay"} - set(x):
            out.append("shake 每项要有 track、axis、at、amp、hz、decay")
        elif not all(_num(x[k]) for k in ("axis", "at", "amp", "hz", "decay")):
            out.append(f"shake {x!r}：除了 track 都要是数")
        elif x["track"] not in ("pelvis", *ROT) or x["axis"] not in (0, 1, 2) or x["decay"] <= 0 or not 0 <= x["at"] < n:
            out.append(f"shake {x!r}：track 是 pelvis/hips/chest/head，axis 是 0/1/2，decay 大于 0，at 在动作里")
    for x in prog.get("line") or []:
        if not isinstance(x, list) or len(x) != 2 or not all(_num(y) for y in x) or not 0 <= x[0] <= x[1] <= n - 1:
            out.append(f"line 的 {x!r} 要写成 [起, 止]，在 0 到 {n - 1} 里")
    if prog.get("air") and prog.get("loop"):
        out.append("循环动作不能写 air")
    end = -1
    for x in prog.get("air") or []:
        if not isinstance(x, list) or len(x) not in (2, 3) or not all(map(_int, x[:2])) or not 0 <= x[0] <= x[1] - 4 or x[1] > n - 1:
            out.append(f"air 的 {x!r} 要写成 [起跳帧, 落地帧, 重力?]，帧号是 0 到 {n - 1} 的整数，至少隔 4 帧")
        elif len(x) == 3 and (not _num(x[2]) or not 10 <= x[2] <= 100):
            out.append(f"air 的重力要在 10 到 100 stud/s² 之间，现在是 {x[2]!r}")
        elif x[0] < end:
            out.append(f"air 的 {x!r} 和前一段重叠，或没有按先后写")
        else:
            end = x[1]
    life = prog.get("life", 1.0)
    if not _num(life) and not (isinstance(life, list) and life and all(isinstance(x, list) and len(x) == 2 and all(map(_num, x)) for x in life)):
        out.append("life 要是数字，或 [[帧, 强度], ...]")
    hit = prog.get("hit")
    if hit is not None and (not _int(hit) or not 0 < hit < n):
        out.append(f"hit 要是命中那一帧（1 到 {n - 1} 的整数），现在是 {hit!r}")
    if prog.get("hit_part") is not None:
        if prog["hit_part"] not in HIT_PARTS:
            out.append(f"hit_part 只能是 {'、'.join(HIT_PARTS)}，现在是 {prog['hit_part']!r}")
        elif hit is None:
            out.append("hit_part 要和 hit 一起写")
    out += _pivot_problems(prog, last)
    for x in prog.get("keep") or []:
        if not isinstance(x, dict) or x.get("part") not in KEEP_PARTS or set(x) - {"part", "frames", "tol", "why"}:
            out.append(f"keep 的 {x!r} 要写成 {{\"part\", \"frames\", \"tol\"?, \"why\"?}}，part 是 {'、'.join(KEEP_PARTS)}")
            continue
        fr = x.get("frames")
        ab = [fr, fr] if _int(fr) else fr
        if not isinstance(ab, list) or len(ab) != 2 or not all(map(_int, ab)) or not 0 <= ab[0] <= ab[1] <= last:
            out.append(f"keep {x['part']} 的 frames 要是帧号或 [起, 止]，在 0 到 {last} 里，现在是 {fr!r}")
        if "tol" in x and (not _num(x["tol"]) or not 0.02 <= x["tol"] <= 0.5):
            out.append(f"keep {x['part']} 的 tol 要在 0.02 到 0.5 stud 之间，现在是 {x['tol']!r}")
        if not isinstance(x.get("why", ""), str):
            out.append(f"keep {x['part']} 的 why 要是一句话")
    for k in ("drag", "smooth", "elbow_smooth", "speed", "allow"):
        if k in prog and (not _num(prog[k]) or prog[k] < 0):
            out.append(f"{k} 要是不小于 0 的数")
    return out


def _planted(prog: dict[str, Any], n: int) -> dict[str, str]:
    """每帧踩没踩住（"1"/"0"），直接从脚轨道读：离地 0，而且前后帧的位置和俯仰没怎么变（循环走跑按 speed 往后退的算没变）。"""
    loop = bool(prog.get("loop"))
    back = float(prog.get("speed", 0.0)) / int(prog.get("fps", 30)) if loop else 0.0
    out = {}
    for foot, k, x in (("LeftFoot", "foot_l", 0.55), ("RightFoot", "foot_r", -0.55)):
        v = foot_rows(prog["tracks"].get(k) or [[0, [x, 0, 0, 0, 0]]], n, loop)
        still = [abs(b[0] - a[0]) < 0.01 and abs(b[1] - a[1] + back) < 0.02 and max(a[2], b[2]) < 0.01
                 and abs(b[4] - a[4]) < 6 for a, b in zip(v, v[1:])]
        out[foot] = "".join("1" if (still[f] if f < n - 1 else False) or (f > 0 and still[f - 1]) else "0" for f in range(n))
    return out


def ref_at(prog: dict[str, Any], track: str, f: float) -> str:
    """这条轨道在第 f 帧用的参考系（上一个关键帧写的）。手默认 c，脚默认 w。"""
    rows = sorted(prog["tracks"].get(track) or [], key=lambda k: k[0])
    v = next((k[1] for k in reversed(rows) if k[0] <= f), rows[0][1] if rows else [])
    if track.startswith("foot"):
        return "p" if _on_body(v) else "w"
    return v[3] if len(v) > 3 else "c"


def lifted(c: Candidate, goal: V3, f: int, ref: str) -> V3:
    """air 把整个人抬高或放低了多少，世界坐标的目标就跟着挪多少，不算没做到。"""
    dy = c.meta.get("air_lift")
    return [goal[0], goal[1] + dy[f], goal[2]] if dy and ref == "w" else goal


def authored(prog: dict[str, Any], track: str) -> dict[int, list[float]]:
    """整数帧的关键帧 → 作者写的手或脚中心 [左, 上, 前]（各自的参考系）。写了 pivot 的脚按转过之后的位置算。"""
    turns = [x for x in prog.get("pivot") or [] if x["part"] == track]
    if turns:
        rows = foot_rows(prog["tracks"][track], int(prog["frames"]))
        _pin_pivots({track: rows}, turns)

    def at(t: int, v: list) -> list[float]:
        if not track.startswith("foot"):
            return [float(x) for x in v[:3]]
        if _on_body(v):
            return [float(v[0]), float(v[2]), float(v[1])]
        return _w(foot_part(rows[t] if turns else v[:5])[1])
    return {int(k[0]): at(int(k[0]), k[1]) for k in prog["tracks"].get(track) or [] if int(k[0]) == k[0]}


SHORT_OK = 0.3


def _keep_rows(prog: dict[str, Any], c: Candidate) -> list[dict[str, Any]]:
    """keep → meta["keep"]：带上逐帧目标。关键帧用作者写的位置，中间帧用初始编译的位置。"""
    from . import protect

    rows = []
    for k in prog.get("keep") or []:
        a, b = protect.frames_of(k["frames"])
        row = {"part": k["part"], "frames": [a, b], "why": k.get("why", ""), "ref": "c"}
        if k["part"] != "hands_cross":
            ref, at = ref_at(prog, k["part"], a), authored(prog, k["part"])
            same = all(ref_at(prog, k["part"], f) == ref for f in range(a, b + 1))
            ref = ref if same else "c"
            tol, goal, short = float(k.get("tol", 0.1)), [], (0.0, a)
            for f in range(a, b + 1):
                now = protect.where(mo.fk_frame(c, f), k["part"], ref)
                want = lifted(c, at[f], f, ref) if same and f in at else now
                miss = math.dist(want, now)
                if tol < miss <= SHORT_OK:  # 手臂伸直了还差一点（拳打直时常见）：保住能到的位置，只提醒；差得多才算没做到
                    short, want = max(short, (round(miss, 2), f)), now
                goal.append([round(x, 4) for x in want])
            row.update(ref=ref, tol=tol, goal=goal, **({"short": list(short)} if short[0] else {}))
        rows.append(row)
    return rows


CROSS_BOX = (0.15, 0.25, 0.25, 0.6)  # 双臂交叉时手能挪多少：横向、上下、往后、往前（前后挪不影响看得出交叉）


def _hand_boxes(c: Candidate) -> dict[str, dict[int, list[list[float]]]]:
    """meta["keep"] 里和手有关的 → arm_clear 要的 {手: {帧: 胸坐标里各轴能挪的 [最小, 最大]}}。"""
    from . import protect

    out: dict[str, dict[int, list[list[float]]]] = {}
    for k in sorted(c.meta.get("keep") or [], key=lambda k: k["part"] != "hands_cross"):  # 写了具体位置的更严，后写覆盖
        a, b = k["frames"]
        for f in range(a, b + 1):
            parts = mo.fk_frame(c, f)
            if k["part"] == "hands_cross":
                side_, up, back, fwd = CROSS_BOX
                for s, sg in (("Left", 1), ("Right", -1)):
                    x = protect.where(parts, f"hand_{s[0].lower()}", "c")[0] * sg  # 负的是越过中线
                    room = max(0.0, min(side_, -x - 0.06))
                    out.setdefault(s, {})[f] = [sorted([-side_ * sg, room * sg]), [-up, up], [-back, fwd]]
            elif k["part"].startswith("hand"):
                now, want = protect.where(parts, k["part"], k["ref"]), k["goal"][f - a]
                base = {"c": "UpperTorso", "h": "Head", "p": "LowerTorso"}.get(k["ref"])
                d = _w(mx.sub(want, now))
                d = _w(mx.mv(mx.tr(parts["UpperTorso"][0]), mx.mv(parts[base][0], d) if base else d))
                h = 0.55 * k["tol"]
                d = [max(-0.5, min(0.5, x)) for x in d]
                out.setdefault(protect.SIDE[k["part"][-1]], {})[f] = [[x - h, x + h] for x in d]
    return out


def arm_allow(prog: dict[str, Any]) -> dict[str, float]:
    from . import arm_clear

    return {**arm_clear.ALLOW, "UpperTorso": prog.get("allow", 0.12), "Head": 0.08}


def build(prog: dict[str, Any], cid: str, trace: list[tuple[str, Candidate]] | None = None) -> Candidate:
    """编译 + 收尾：手臂不压进身体，抹掉单帧跳变，循环补上周期信息。硬指标、截帧、返工都用这个结果。
    命中帧和 keep 的帧不许被收尾改掉。trace：给个空列表就依次放进 (阶段名, 当时的动作)，见 tools/stages.py。"""
    import copy

    from . import arm_clear, protect

    def mark(stage: str) -> None:
        if trace is not None:
            trace.append((stage, copy.deepcopy(c)))

    bad = validate(prog)
    if bad:
        raise ValueError(f"{cid} 的动作程序写法有问题：" + "；".join(bad))
    old = build(prog["base"]["program"], cid) if prog.get("base") else None  # 局部改稿的原版
    c = compile_program(prog, cid, old)
    loop = bool(prog.get("loop"))
    if prog.get("hit") is not None:
        c.meta["strike_at"] = prog["hit"]  # 评审的出手逐帧图、力度卡和特效都按它找命中的手或脚
        if prog.get("hit_part"):
            c.meta["strike_part"] = HIT_PARTS[prog["hit_part"]]
    if prog.get("keep"):
        c.meta["keep"] = _keep_rows(prog, c)
    if old and prog["base"].get("hold"):
        from . import revise

        held = prog["base"]["hold"]  # 留在原处的手，目标以原版实际位置为准
        c.meta["keep"] = [k for k in c.meta.get("keep") or [] if k["part"] not in held] + revise.hold_rows(old, prog["base"], c.frames)
    mark("编译")
    allow = arm_allow(prog)
    boxes = _hand_boxes(c)
    done = arm_clear.clear_arms(c, cyclic=loop, allow=allow, keep=boxes, legs=True)
    if done:
        c.meta["cleared_arms"] = done
    mark("避穿")
    flips = mo.smooth_flips(c, locked=protect.locked(c))
    if flips:
        c.meta["smoothed_flips"] = flips
    mark("平滑")
    if prog.get("base"):  # 局部改稿：范围外整帧用原版
        from . import revise

        revise.restore(c, old, prog["base"])
    left = {s: max(((round(arm_clear.excess(mo.fk_frame(c, f), s, None, allow), 2), f) for f in fs), default=(0, 0)) for s, fs in boxes.items()}
    left = {s: list(x) for s, x in left.items() if x[0] > 0.06}
    if left:
        c.meta["keep_depth"] = left  # 手保住了，但手臂还压进身体：{手: [多深, 最深在哪帧]}
    c.foot_pos = mo.compute_feet(c)
    on = _planted(prog, c.frames)
    if loop:
        from .loop import contact_steps, self_seam

        per, sp = c.frames - 1, float(prog.get("speed", 0.0))
        c.meta["loop"] = {"period_s": round(per / c.fps, 3), "period_frames": per, "speed": sp, "heading_deg": 0.0, "in_place": True,
                          "drift": [0.0, round(-sp * per / c.fps, 4)], "window": [0, per], "match_pose_rad": 0.0,
                          **self_seam(c)}
        if sp > 0.5:
            cs = {k: v[:per] for k, v in on.items()}
            c.meta["loop"].update(contacts=cs, footsteps=contact_steps(cs))
    else:
        c.meta["planted"] = {k: mo.true_spans([x == "1" for x in v]) for k, v in on.items()}
    c.meta["program_src"] = prog
    c.meta["conform"] = "动作程序，按写好的帧数直接算出"
    return c
