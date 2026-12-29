"""对 R15 Candidate 的确定性处理：正向运动学、裁剪 / 变速到 spec 时长、起止接回指定姿势。

MVP 第 2 步加的。全部纯 Python，不依赖 Studio：FK 用 r15.JOINT_OFFSETS（从 Studio 默认 rig 读出）。
"""

from __future__ import annotations

import math
from typing import Any

from animgen import r15
from animgen.datatypes import Candidate, MotionSpec
from animgen.tools.mixamo import I3, M3, V3, angles_to_m, euler_xyz, mul, mv

Quat = tuple[float, float, float, float]  # (w, x, y, z)


# ---------------------------------------------------------------- 四元数
def m_to_q(m: M3) -> Quat:
    t = m[0][0] + m[1][1] + m[2][2]
    if t > 0:
        s = math.sqrt(t + 1.0) * 2
        return (0.25 * s, (m[2][1] - m[1][2]) / s, (m[0][2] - m[2][0]) / s, (m[1][0] - m[0][1]) / s)
    if m[0][0] > m[1][1] and m[0][0] > m[2][2]:
        s = math.sqrt(1.0 + m[0][0] - m[1][1] - m[2][2]) * 2
        return ((m[2][1] - m[1][2]) / s, 0.25 * s, (m[0][1] + m[1][0]) / s, (m[0][2] + m[2][0]) / s)
    if m[1][1] > m[2][2]:
        s = math.sqrt(1.0 + m[1][1] - m[0][0] - m[2][2]) * 2
        return ((m[0][2] - m[2][0]) / s, (m[0][1] + m[1][0]) / s, 0.25 * s, (m[1][2] + m[2][1]) / s)
    s = math.sqrt(1.0 + m[2][2] - m[0][0] - m[1][1]) * 2
    return ((m[1][0] - m[0][1]) / s, (m[0][2] + m[2][0]) / s, (m[1][2] + m[2][1]) / s, 0.25 * s)


def q_to_m(q: Quat) -> M3:
    w, x, y, z = q
    return [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]


def slerp(a: Quat, b: Quat, t: float) -> Quat:
    d = sum(x * y for x, y in zip(a, b))
    if d < 0:
        b, d = tuple(-x for x in b), -d  # type: ignore[assignment]
    if d > 0.9995:
        q = tuple(x + t * (y - x) for x, y in zip(a, b))
    else:
        th = math.acos(d)
        s = math.sin(th)
        q = tuple((math.sin((1 - t) * th) * x + math.sin(t * th) * y) / s for x, y in zip(a, b))
    n = math.sqrt(sum(x * x for x in q))
    return tuple(x / n for x in q)  # type: ignore[return-value]


def angle_between(a: M3, b: M3) -> float:
    """两个旋转之间的夹角（弧度）。"""
    tr = sum(a[k][i] * b[k][i] for i in range(3) for k in range(3))  # trace(a^T b)
    return math.acos(max(-1.0, min(1.0, (tr - 1) / 2)))


def euler_m(e: V3) -> M3:
    return angles_to_m(e[0], e[1], e[2])


# ---------------------------------------------------------------- FK
def fk_frame(cand: Candidate, f: int) -> dict[str, tuple[M3, V3]]:
    """第 f 帧每个部件在 HumanoidRootPart 坐标系里的 (旋转, 中心位置)。"""
    out: dict[str, tuple[M3, V3]] = {"HumanoidRootPart": (I3, [0.0, 0.0, 0.0])}
    for j in r15.JOINTS:
        pr, pp = out[r15.PARENT[j]]
        a0, a1 = r15.JOINT_OFFSETS[j]
        R = euler_m(cand.rotations[j][f]) if j in cand.rotations else I3
        t = cand.root[f] if j == "LowerTorso" and cand.root else [0.0, 0.0, 0.0]
        # 子 = 父 * CF(a0) * CF(t) * R * CF(-a1)
        joint = [pp[i] + mv(pr, [a0[k] + t[k] for k in range(3)])[i] for i in range(3)]
        rot = mul(pr, R)
        out[j] = (rot, [joint[i] - mv(rot, a1)[i] for i in range(3)])
    return out


def part_lowest_y(rot: M3, pos: V3, size: list[float]) -> float:
    hx, hy, hz = (s / 2 for s in size)
    return min(pos[1] + sum(rot[1][k] * c[k] for k in range(3))
               for c in ((sx * hx, sy * hy, sz * hz) for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)))


REST_GROUND_Y = None


def ground_y() -> float:
    """静止姿势下脚底的高度（HumanoidRootPart 坐标系），当作地面。"""
    global REST_GROUND_Y
    if REST_GROUND_Y is None:
        zero = Candidate("rest", "rest", "R15", 30, 1, {j: [[0, 0, 0]] for j in r15.JOINTS}, [[0, 0, 0]])
        parts = fk_frame(zero, 0)
        REST_GROUND_Y = min(part_lowest_y(*parts[foot], r15.PART_SIZES[foot]) for foot in r15.FEET)
    return REST_GROUND_Y


def compute_feet(cand: Candidate) -> dict[str, list[V3]]:
    """每帧每只脚的 (x, 脚底离地高度, z)。"""
    g = ground_y()
    feet: dict[str, list[V3]] = {f: [] for f in r15.FEET}
    for f in range(cand.frames):
        parts = fk_frame(cand, f)
        for foot in r15.FEET:
            rot, pos = parts[foot]
            feet[foot].append([round(pos[0], 4), round(part_lowest_y(rot, pos, r15.PART_SIZES[foot]) - g, 4),
                               round(pos[2], 4)])
    return feet


# ---------------------------------------------------------------- 裁剪 / 变速 / 接姿势
BODY_PARTS = ("LowerTorso", "UpperTorso", "Head", "LeftUpperLeg", "LeftLowerLeg", "LeftFoot",
              "RightUpperLeg", "RightLowerLeg", "RightFoot")


def _capsule_lowest_y(rot: M3, pos: V3, size: list[float]) -> float:
    """腿按胶囊算：方块小腿一斜，盒子的角会比脚底还低。和 ProceduralLayers.luau 的 capsuleLowestY 一致。"""
    r = min(size) / 2
    return pos[1] - abs(rot[1][1]) * (size[1] / 2 - r) - r


def clearance(cand: Candidate) -> list[float]:
    """每帧身体（不算手臂）最低点离地多高，参考体型。运行时用它把任何体型放到地上（ProceduralLayers.rootFit）。"""
    g = ground_y()
    out = []
    for f in range(cand.frames):
        parts = fk_frame(cand, f)
        low = min((_capsule_lowest_y if "Leg" in p else part_lowest_y)(*parts[p], r15.PART_SIZES[p]) for p in BODY_PARTS) - g
        out.append(round(low, 3) if low > 0.03 else 0.0)
    return out


def planted_spans(cand: Candidate, height: float = 0.02, min_frames: int = 3) -> dict[str, list[list[int]]]:
    """每只脚在参考体型上踩着地的帧段（含两端）。换到腿长、胯宽不同的体型后，同样的关节角会让其中一只脚离地
    0.1–0.2 stud（2026-12-22 实测 Masculine），运行时的锁脚靠它知道这时脚本来是踩着的。"""
    out: dict[str, list[list[int]]] = {}
    for foot, track in compute_feet(cand).items():
        spans: list[list[int]] = []
        for f, (_, y, _) in enumerate(track):
            if y > height:
                continue
            if spans and spans[-1][1] == f - 1:
                spans[-1][1] = f
            else:
                spans.append([f, f])
        out[foot[:-4]] = [s for s in spans if s[1] - s[0] + 1 >= min_frames]
    return out


def _ramp(x: float, lo: float, hi: float) -> float:
    """x ≤ lo 为 1，≥ hi 为 0，中间平滑。"""
    t = max(0.0, min(1.0, (hi - x) / (hi - lo)))
    return t * t * (3 - 2 * t)


BALL = 0.4  # 前脚掌离脚块中心多远，占脚长的比例。和 ProceduralLayers.luau、program.foot_part 一致
PIVOT_RAMP = 8  # 拧脚前后各用这么多帧过渡：换体型后脚的落点和参考体型差一点


def ball(rot: M3, pos: V3, size: list[float]) -> V3:
    """前脚掌（脚底靠前那一点）的位置。"""
    return [pos[i] - rot[i][1] * size[1] / 2 - rot[i][2] * size[2] * BALL for i in range(3)]


def _pivot_tracks(cand: Candidate) -> dict[str, Any]:
    """以前脚掌为轴拧脚的那几帧，前脚掌在哪 [x, z, 权重]（参考体型）。同样的关节角换到别的体型上前脚掌会绕圈，运行时按它钉回去。"""
    out = {}
    for foot, spans in (cand.meta.get("pivot") or {}).items():
        want = {f: 1.0 for a, b in spans for f in range(a, b + 1)}
        for a, b in spans:
            for k in range(1, PIVOT_RAMP):
                for f in (a - k, b + k):
                    if 0 <= f < cand.frames:
                        want[f] = max(want.get(f, 0.0), _ramp(k / PIVOT_RAMP, 0.0, 1.0))
        if want:
            lo, rows = min(want), []
            for f in range(lo, max(want) + 1):
                p = ball(*fk_frame(cand, f)[foot], r15.PART_SIZES[foot])
                rows.append([round(p[0], 3), round(p[2], 3), round(want.get(f, 0.0), 3)])
            out[foot[:-4]] = {"start": lo, "rows": rows}
    return out


def contact_track(cand: Candidate) -> dict[str, Any] | None:
    """参考体型上手和膝盖贴着什么：每帧手在胸 / 头坐标系里的位置和权重、手底和膝盖离地高度和权重，单膝跪地时另一只脚离地高度和权重。
    换体型时 ProceduralLayers.contactFit 按它把手和膝盖放回同样的接触关系（同样的关节角在肩窄、腿长的体型上会错位）。
    手只在胸前 / 背后、头附近、贴地时有权重；垂在身侧、伸向前方的手不管。没有任何接触就返回 None。"""
    g = ground_y()
    rows: dict[str, dict[str, list[list[float]]]] = {"hands": {"Left": [], "Right": []}, "knees": {"Left": [], "Right": []}, "feet": {"Left": [], "Right": []}}
    for f in range(cand.frames):
        parts = fk_frame(cand, f)
        for side in ("Left", "Right"):
            rot, pos = parts[side + "Hand"]
            size = r15.PART_SIZES[side + "Hand"]
            row: list[float] = []
            for anchor in ("UpperTorso", "Head"):
                ra, pa = parts[anchor]
                half = [v / 2 for v in r15.PART_SIZES[anchor]]
                d = [pos[i] - pa[i] for i in range(3)]
                c = [sum(ra[i][k] * d[i] for i in range(3)) for k in range(3)]
                # 手的包围盒在这个坐标系里的半宽，和两个盒子之间的空隙
                h = [sum(abs(sum(ra[i][k] * rot[i][m] for i in range(3))) * size[m] / 2 for m in range(3)) for k in range(3)]
                gap = math.sqrt(sum(max(0.0, abs(c[k]) - half[k] - h[k]) ** 2 for k in range(3)))
                if anchor == "UpperTorso":
                    w = _ramp(gap, 0.2, 0.9) * _ramp(abs(c[0]) / half[0], 1.0, 1.35) * _ramp(abs(c[1]) / half[1], 1.0, 1.5)
                else:
                    w = _ramp(gap, 0.4, 1.3) * _ramp(abs(c[1]) / half[1], 1.4, 2.2)
                row += [*(round(v, 3) for v in c), round(w, 3)]
            low = part_lowest_y(rot, pos, size) - g
            hip = parts["LowerTorso"][1]
            row += [round(low, 3), round(_ramp(low, 0.2, 0.8), 3), round(pos[0] - hip[0], 3), round(pos[2] - hip[2], 3)]
            rows["hands"][side].append(row)
            rot, pos = parts[side + "LowerLeg"]
            size = r15.PART_SIZES[side + "LowerLeg"]
            rad = min(size) / 2
            knee = pos[1] + rot[1][1] * (size[1] / 2 - rad) - rad - g
            rows["knees"][side].append([round(knee, 3), round(_ramp(knee, 0.15, 0.28), 3)])
        for side, other in (("Left", "Right"), ("Right", "Left")):
            # 一条腿跪着时，另一只踩地的脚：跪着的腿先碰地会把它带离地面，要单独放回去
            low = part_lowest_y(*parts[side + "Foot"], r15.PART_SIZES[side + "Foot"]) - g
            w = _ramp(low, 0.03, 0.15) * rows["knees"][other][-1][1] * (1 - rows["knees"][side][-1][1])
            rows["feet"][side].append([round(low, 3), round(w, 3)])
    out: dict[str, Any] = {"fps": cand.fps}
    for kind, idx in (("hands", (3, 7, 9)), ("knees", (1,)), ("feet", (1,))):
        for side, rs in rows[kind].items():
            on = [f for f, r in enumerate(rs) if any(r[i] > 0 for i in idx)]
            if on:
                a, b = max(0, on[0] - 1), min(cand.frames - 1, on[-1] + 1)
                out.setdefault(kind, {})[side] = {"start": a, "rows": rs[a:b + 1]}
    for key, tr in (("back", _back_track(cand)), ("strike", _strike_track(cand)), ("pivots", _pivot_tracks(cand))):
        if tr:
            out[key] = tr
    return out if len(out) > 1 else None


def _back_track(cand: Candidate) -> dict[str, Any] | None:
    """躺着（仰面、趴着、侧躺）的帧：躯干最低点离地高度、权重、左右脚和左右手的离地高度。贴地默认看全身最低的部件，躺下时脚跟、脚尖比背低，
    脚大的体型就会整个人架在脚上悬空（击倒动作 2026-12-22 盲评 0.57 的主因之一），所以躺着改按躯干贴地。"""
    g, rows = ground_y(), []
    for f in range(cand.frames):
        parts = fk_frame(cand, f)
        low = min(part_lowest_y(*parts[p], r15.PART_SIZES[p]) for p in ("UpperTorso", "LowerTorso")) - g
        flat = _ramp(abs(parts["UpperTorso"][0][1][1]), 0.35, 0.65)  # 躯干竖直轴和世界竖直轴的夹角余弦
        ends = [part_lowest_y(*parts[p], r15.PART_SIZES[p]) - g for p in ("LeftFoot", "RightFoot", "LeftHand", "RightHand")]
        rows.append([round(low, 3), round(flat * _ramp(low, 0.35, 0.8), 3), *(round(max(0.0, e), 3) for e in ends)])
    on = [f for f, r in enumerate(rows) if r[1] > 0]
    if not on:
        return None
    a, b = max(0, on[0] - 1), min(cand.frames - 1, on[-1] + 1)
    return {"start": a, "rows": rows[a:b + 1]}


def _strike_track(cand: Candidate) -> dict[str, Any] | None:
    """向前出手的那几帧，出手的手在角色正前方伸到多远（stud，参考体型）和权重。手臂短的体型同样角度够不到同样远
    （Feminine 直拳、上勾拳差 0.4–0.5 stud），运行时把骨盆往前送、上身前倾补上。"""
    if cand.meta.get("loop"):
        return None
    try:
        from animgen.tools.strike_sheet import find_strike, kick_foot

        from animgen.tools.fixes import strike_window

        s = find_strike(cand) if strike_window(cand) and not kick_foot(cand) else None
    except Exception:  # noqa: BLE001  找不到出手就不补
        s = None
    if not s or not str(s.get("hand", "")).endswith("Hand"):
        return None
    c0, hand, n = int(s["contact"]), s["hand"], cand.frames
    p0, p1 = (fk_frame(cand, f)[hand][1] for f in (max(0, int(s["peak"]) - 3), c0))
    fwd, up = p0[2] - p1[2], p1[1] - p0[1]
    if fwd <= 0 or fwd + max(up, 0.0) < abs(p1[0] - p0[0]) + max(-up, 0.0):  # 横扫、下砸不是往前够
        return None
    z = [-(fk_frame(cand, f)[hand][1][2]) for f in range(n)]
    top = max(z[max(0, c0 - 1):min(n, c0 + 5)])
    if top < 1.0:
        return None
    a, b = c0, c0
    while a > 0 and z[a - 1] > 0.85 * top and c0 - a < 6:
        a -= 1
    while b < n - 1 and z[b + 1] > 0.85 * top and b - c0 < 14:
        b += 1
    ramp_in, ramp_out = 4, 7
    rows, start = [], max(0, a - ramp_in)
    for f in range(start, min(n, b + ramp_out + 1)):
        w = min(1.0, 1 - (a - f) / (ramp_in + 1) if f < a else 1.0, 1 - (f - b) / (ramp_out + 1) if f > b else 1.0)
        rows.append([round(z[f], 3), round(w * w * (3 - 2 * w), 3)])
    return {"side": hand[:-4], "start": start, "rows": rows}


def _resample(cand: Candidate, start: float, length: float, n: int) -> tuple[dict[str, list[V3]], list[V3]]:
    """在源帧区间 [start, start+length] 上均匀取 n 帧（四元数插值）。"""
    rots: dict[str, list[V3]] = {j: [] for j in cand.rotations}
    root: list[V3] = []
    for i in range(n):
        x = start + (length * i / (n - 1) if n > 1 else 0)
        f0 = min(int(math.floor(x)), cand.frames - 1)
        f1 = min(f0 + 1, cand.frames - 1)
        t = x - f0
        for j, tr in cand.rotations.items():
            q = slerp(m_to_q(euler_m(tr[f0])), m_to_q(euler_m(tr[f1])), t)
            rots[j].append([round(v, 5) for v in euler_xyz(q_to_m(q))])
        r0, r1 = cand.root[f0], cand.root[f1]
        root.append([round(r0[k] + t * (r1[k] - r0[k]), 4) for k in range(3)])
    return rots, root


def motion_energy(cand: Candidate) -> list[float]:
    """每帧所有关节的角速度之和（rad/帧），用来找动作最集中的一段。"""
    e = [0.0]
    for f in range(1, cand.frames):
        e.append(sum(angle_between(euler_m(tr[f - 1]), euler_m(tr[f])) for tr in cand.rotations.values()))
    return e


def best_window(cand: Candidate, n: int) -> int:
    e = motion_energy(cand)
    best, best_s, s = -1.0, 0, sum(e[:n])
    for start in range(0, cand.frames - n + 1):
        if start:
            s += e[start + n - 1] - e[start - 1]
        if s > best:
            best, best_s = s, start
    return best_s


def blend_to_pose(cand: Candidate, pose: dict[str, V3] | None, at_start: bool, n_blend: int,
                  root: V3 | None = None) -> None:
    """把开头（或结尾）n_blend 帧平滑过渡到 pose，根位移过渡到 root（默认 0）。原地修改。"""
    if pose is None or n_blend <= 0:
        return
    n = min(n_blend, cand.frames)
    for i in range(n):
        f = i if at_start else cand.frames - 1 - i
        w = 1.0 - i / n  # 端点处完全是 pose
        w = w * w * (3 - 2 * w)  # smoothstep
        for j, tr in cand.rotations.items():
            target = pose.get(j, [0.0, 0.0, 0.0])
            q = slerp(m_to_q(euler_m(tr[f])), m_to_q(euler_m(target)), w)
            tr[f] = [round(v, 5) for v in euler_xyz(q_to_m(q))]
        tgt = root or [0.0, 0.0, 0.0]
        cand.root[f] = [round(v * (1 - w) + t * w, 4) for v, t in zip(cand.root[f], tgt)]


def smooth_flips(cand: Candidate, flip_deg: float = 45, hinge_deg: float = 75, step_deg: float = 32,
                 max_pad: int = 5, locked: dict[str, set[int]] | None = None) -> dict[str, list[list[int]]]:
    """单帧跳变（hard_check 的 joint_flip）就地抹平：跳变前后各让出几帧，用 slerp 匀速转过去。原地改 cand。
    只动出问题的那个关节，其他关节和姿势约束都不变；整段重新生成会把约束好的动作一起丢掉。
    前后各 max_pad 帧还匀不到每帧 step_deg 以内的不动，留给硬指标报。
    locked（见 protect.locked）里的帧不许改：窗口整个挪到它前面或后面，比如命中帧之前提前几帧开始转；挪不开就不动。返回 {关节: [[起, 止], ...]}。"""
    from animgen.tools.hard_check import HINGE_JOINTS, _twist_share

    done: dict[str, list[list[int]]] = {}
    for j, track in cand.rotations.items():
        ms = [euler_m(e) for e in track]
        bad = []
        for f in range(1, len(ms)):
            d = math.degrees(angle_between(ms[f - 1], ms[f]))
            if d > flip_deg and not (j in HINGE_JOINTS and d <= hinge_deg and _twist_share(ms[f - 1], ms[f]) < 0.3):
                bad.append(f)
        groups: list[list[int]] = []
        for f in bad:
            if groups and f - groups[-1][1] <= 3:
                groups[-1][1] = f
            else:
                groups.append([f, f])
        for g0, g1 in groups:
            keep = (locked or {}).get(j)
            tries = [(p, p) for p in range(1, max_pad + 1)]
            if keep:  # 对称的窗口都碰到不许改的帧时，再试两边不对称的，单边最多让出 2 * max_pad 帧
                tries += sorted(((p, q) for p in range(2 * max_pad + 1) for q in range(2 * max_pad + 1) if p + q),
                               key=lambda x: (x[0] + x[1], abs(x[0] - x[1])))
            for before, after in tries:
                a, b = max(0, g0 - 1 - before), min(len(ms) - 1, g1 + after)
                if keep and not keep.isdisjoint(range(a + 1, b)):
                    continue
                if math.degrees(angle_between(ms[a], ms[b])) / (b - a) <= step_deg:
                    qa, qb = m_to_q(ms[a]), m_to_q(ms[b])
                    for f in range(a + 1, b):
                        ms[f] = q_to_m(slerp(qa, qb, (f - a) / (b - a)))
                        track[f] = [round(x, 5) for x in euler_xyz(ms[f])]
                    done.setdefault(j, []).append([a, b])
                    break
    return done


def true_spans(flags: list[bool]) -> list[list[int]]:
    """连续为真的帧段 [起, 止]（含两端）。"""
    out: list[list[int]] = []
    for f, on in enumerate(flags):
        if on and out and out[-1][1] == f - 1:
            out[-1][1] = f
        elif on:
            out.append([f, f])
    return out


def remap_planted(meta: dict[str, Any], to_new: Any, n: int) -> None:
    """裁剪、变速后把 meta 里按帧号记的东西换算到新帧号：脚踩住和拧脚的帧段（两端往里取整）、命中帧、keep。原地修改。"""
    from animgen.tools.protect import remap

    remap(meta, to_new, n)
    for key in ("planted", "pivot"):
        if key not in meta:
            continue
        res = {}
        for foot, spans in meta[key].items():
            new = [[max(0, math.ceil(to_new(a) - 1e-6)), min(n - 1, math.floor(to_new(b) + 1e-6))] for a, b in spans]
            res[foot] = [x for x in new if x[1] > x[0]]
        meta[key] = res


def conform(cand: Candidate, spec: MotionSpec, poses: dict[str, Any]) -> Candidate:
    """裁剪或变速到 spec.frames；起止和 spec.start_pose / end_pose 的衔接默认交给播放时淡入淡出。

    默认不在 clip 里烘焙过渡（Max 2026-12-17 决定）：游戏里用 AnimationTrack:Play(fadeTime) /
    Stop(fadeTime) 和 idle 混合。这里只按“离 idle 多远”算出建议的 fadeTime，写进 meta["fade"]。

    spec.conform 可选字段：
      window: "auto"（默认，取动作最集中的一段）| [起始源帧, 结束源帧]
      max_speedup: 源动作比目标长多少倍以内用变速代替裁剪，默认 1.15
      bake_transitions: 是否把过渡烘焙进 clip，默认 false
      blend_frames: 过渡的最少帧数，默认 8（约 0.27 秒）；离 idle 越远自动越长，最多 frames/4
      blend_max_deg_per_frame: 过渡段每帧允许的最大关节转角，默认 5°（也用来算建议 fadeTime）
      ground_fix: 脚穿地时抬高根节点，默认 true
      soften_arms: [[起, 止], ...]，这些帧里两条手臂的关节做宽窗口平滑（收势时手突然挪一下），两端渐入渐出
      smooth_flips: 抹平单帧跳变，默认 true（考试的对照组关掉）
      clear_arms: 手臂压进头、胸口、地面时转开，生成的动作默认 true
      loop: spec.loop 为真时的周期查找参数（min_s、max_s、skip_s、in_place……），见 tools/loop.py
    """
    if cand.source == "program":  # 动作程序按写好的帧数直接算出来，不裁剪、不变速，只算建议的淡入淡出时长
        rate = math.radians(float((spec.conform or {}).get("blend_max_deg_per_frame", 5)))
        fade = {"in": 0.2, "out": 0.2}
        for key, name, f in (("in", "start", 0), ("out", "end", cand.frames - 1)):
            if not spec.loop and poses.get(name):
                far = max(angle_between(euler_m(cand.rotations[j][f]), euler_m(poses[name].get(j, [0, 0, 0]))) for j in cand.rotations)
                fade[key] = round(max(3, min(cand.frames // 4, math.ceil(far / rate))) / cand.fps, 2)
        cand.meta["fade"] = fade
        return cand
    if spec.loop:  # 走、跑、待机这类循环动作：自动找周期，见 tools/loop.py
        from animgen.tools.loop import conform_loop

        return _clear_arms(conform_loop(cand, spec), spec)
    opt: dict[str, Any] = {"window": "auto", "max_speedup": 1.15, "blend_frames": 8, **(spec.conform or {})}
    n = spec.frames
    src = cand.frames
    if isinstance(opt["window"], list):
        a, b = opt["window"]
        start, length, how = float(a), float(b - a), f"指定区间 {a}–{b}"
    elif src <= n * opt["max_speedup"]:
        start, length, how = 0.0, float(src - 1), f"整段变速 {src}→{n} 帧"
    else:
        s0 = best_window(cand, n)
        start, length, how = float(s0), float(n - 1), f"自动裁剪 {s0}–{s0 + n - 1}"
    rots, root = _resample(cand, start, length, n)
    out = Candidate(id=cand.id, source=cand.source, rig=cand.rig, fps=spec.fps, frames=n, rotations=rots,
                    root=root, meta={**cand.meta, "conform": how, "src_frames": src,
                                     "src_window": [round(start, 3), round(start + length, 3)]})
    remap_planted(out.meta, lambda f: (f - start) * (n - 1) / max(1e-6, length), n)
    from animgen.tools.protect import locked

    flips = smooth_flips(out, locked=locked(out)) if opt.get("smooth_flips", True) else {}
    if flips:
        out.meta["smoothed_flips"] = flips
        out.meta["conform"] += f"，抹平单帧跳变 {sum(len(v) for v in flips.values())} 处（{'、'.join(flips)}）"
    # 裁剪后根位移的水平分量从 0 开始
    x0, z0 = out.root[0][0], out.root[0][2]
    out.root = [[r[0] - x0, r[1], r[2] - z0] for r in out.root]
    bf = int(opt["blend_frames"])
    max_speed = math.radians(float(opt.get("blend_max_deg_per_frame", 5)))

    def blend_len(f: int, pose: dict[str, V3] | None) -> int:
        """离目标姿势越远，过渡越长：最大关节差 / 每帧允许的角速度，夹在 [blend_frames, n/4]。"""
        if not pose:
            return bf
        far = max(angle_between(euler_m(out.rotations[j][f]), euler_m(pose.get(j, [0, 0, 0]))) for j in out.rotations)
        return max(bf, min(n // 4, math.ceil(far / max_speed)))

    b0 = blend_len(0, poses.get("start"))
    b1 = blend_len(n - 1, poses.get("end"))
    if opt.get("bake_transitions", False):
        # poses["start"/"end"] 是关节旋转；poses["start_root"/"end_root"] 是可选的根位移
        blend_to_pose(out, poses.get("start"), True, b0, poses.get("start_root"))
        blend_to_pose(out, poses.get("end"), False, b1, poses.get("end_root"))
        if poses.get("start") or poses.get("end"):
            out.meta["conform"] += f"，起止过渡 {b0}/{b1} 帧"
            out.meta["blend_frames"] = [b0 if poses.get("start") else 0, b1 if poses.get("end") else 0]
    elif poses.get("start") or poses.get("end"):
        fade = {"in": round(b0 / spec.fps, 2) if poses.get("start") else 0.0,
                "out": round(b1 / spec.fps, 2) if poses.get("end") else 0.0}
        out.meta["fade"] = fade
        out.meta["conform"] += f"，不烘焙过渡，建议 fadeTime 进 {fade['in']}s / 出 {fade['out']}s"
    for f0, f1 in opt.get("soften_arms") or []:
        soften(out, [f"{s}{x}" for s in ("Left", "Right") for x in ("UpperArm", "LowerArm", "Hand")], int(f0), int(f1))
    out.foot_pos = compute_feet(out)
    if opt.get("ground_fix", True):
        if out.meta.get("anchored"):  # 目标点写法：支撑脚已经钉在地上，另一只脚戳进地里就弯那条腿
            from animgen.tools.pose_goal import late_landing, tuck_feet

            landed = late_landing(out)
            if landed:
                out.meta["late_landing"] = landed
            tucked = tuck_feet(out)
            if tucked:
                out.meta["feet_tucked"] = tucked
        lifted = ground_fix(out)
        if lifted > 0.005:
            out.meta["conform"] += f"，脚穿地处抬高根节点（最多 {lifted:.2f} stud）"
    return _clear_arms(out, spec)


def _clear_arms(cand: Candidate, spec: MotionSpec) -> Candidate:
    """手臂压进头、胸口、地面的帧转开，见 tools/arm_clear.py。默认只对生成的动作做。"""
    if (spec.conform or {}).get("clear_arms", cand.source == "kimodo"):
        from animgen.tools.arm_clear import clear_arms

        done = clear_arms(cand, cyclic=bool(spec.loop) and "error" not in cand.meta.get("loop", {}))
        if done:
            cand.meta["cleared_arms"] = done
    return cand


def soften(cand: Candidate, joints: list[str], f0: int, f1: int, half: int = 6) -> None:
    """把 joints 在 f0–f1 帧里的转动做宽窗口（前后 half 帧）平均；窗口往两端逐渐收窄到 0，和区间外接得上。"""
    from animgen.tools import mixamo as mx

    f1 = min(f1, cand.frames - 1)
    for j in joints:
        qs = [m_to_q(euler_m(e)) for e in cand.rotations[j]]
        for f in range(f0 + 1, f1):
            w = min(half, f - f0, f1 - f)
            ref, acc = qs[f], [0.0] * 4
            for i in range(f - w, f + w + 1):
                q = qs[i]
                k = (w + 1 - abs(i - f)) * (1 if sum(a * b for a, b in zip(ref, q)) >= 0 else -1)
                acc = [a + k * b for a, b in zip(acc, q)]
            n = math.sqrt(sum(a * a for a in acc))
            cand.rotations[j][f] = [round(v, 5) for v in mx.euler_xyz(q_to_m(tuple(a / n for a in acc)))]


def ground_fix(cand: Candidate, smooth: int = 2) -> float:
    """脚底低于地面的帧把根节点往上抬，抬高量做小窗口平滑。返回最大抬高量。只抬不压，所以跳跃不受影响。"""
    if not cand.foot_pos:
        cand.foot_pos = compute_feet(cand)
    lows = [min(cand.foot_pos[f][i][1] for f in r15.FEET) for i in range(cand.frames)]
    need = [max(0.0, -y) for y in lows]
    # 平滑用滑动最大值再滑动平均，保证平滑后仍不低于需要的量
    mx = [max(need[max(0, i - smooth):i + smooth + 1]) for i in range(cand.frames)]
    lift = [sum(mx[max(0, i - smooth):i + smooth + 1]) / len(mx[max(0, i - smooth):i + smooth + 1])
            for i in range(cand.frames)]
    lift = [max(a, b) for a, b in zip(lift, need)]
    for i, d in enumerate(lift):
        if d:
            cand.root[i][1] = round(cand.root[i][1] + d, 4)
            for f in r15.FEET:
                cand.foot_pos[f][i][1] = round(cand.foot_pos[f][i][1] + d, 4)
    return max(lift) if lift else 0.0


def foot_roll_clamp(cand: Candidate, margin: float = 0.0, smooth: int = 2, cyclic: bool = False) -> dict[str, int]:
    """补 R15 没有脚趾关节的缺口：脚跟着地（脚尖翘起）或蹬地（脚跟抬起）时，源骨架是绕脚跟或脚趾转的，
    R15 的脚是一整块，照搬旋转的话脚跟角或脚尖角会插进地里 0.1–0.2 stud。

    逐帧检查每只脚：最低角低于地面、但脚放平时不穿地，就算出要把这只脚的世界旋转往“放平”（只保留朝向）
    插值多少（t，二分 12 次）才正好贴地。t 先做滑动最大值再做滑动平均（各 ±smooth 帧，cyclic 时按循环首尾相接），
    所以平滑后仍然不穿地、也不会在着地那一帧突然一折。只改 Foot 关节，腿和根不动；脚放平也穿地（整条腿太低）
    的帧不处理，留给硬指标报 ground_penetration。原地修改，返回每只脚改了几帧。"""
    from animgen.tools.mixamo import euler_xyz, mul, mv, tr

    g = ground_y()
    n = cand.frames
    fixed = {f: 0 for f in r15.FEET}
    frames = [fk_frame(cand, f) for f in range(n)]
    for foot in r15.FEET:
        if foot not in cand.rotations:
            continue
        size = r15.PART_SIZES[foot]
        a1 = r15.JOINT_OFFSETS[foot][1]
        need = [0.0] * n
        for f in range(n):
            rot, pos = frames[f][foot]
            if part_lowest_y(rot, pos, size) - g >= -margin:
                continue
            joint = [pos[i] + mv(rot, a1)[i] for i in range(3)]
            flat = m_to_q(_level(rot))
            q0 = m_to_q(rot)

            def low(t: float) -> float:
                m = q_to_m(slerp(q0, flat, t))
                return part_lowest_y(m, [joint[i] - mv(m, a1)[i] for i in range(3)], size) - g

            if low(1.0) < -margin:
                continue
            lo, hi = 0.0, 1.0
            for _ in range(12):
                mid = (lo + hi) / 2
                lo, hi = (mid, hi) if low(mid) < -margin else (lo, mid)
            need[f] = hi
        if not any(need):
            continue

        def win(arr, f):
            idx = range(f - smooth, f + smooth + 1)
            return [arr[i % n] for i in idx] if cyclic else [arr[i] for i in idx if 0 <= i < n]

        mx = [max(win(need, f)) for f in range(n)]
        sm = [max(sum(w) / len(w), need[f]) for f, w in ((f, win(mx, f)) for f in range(n))]
        for f in range(n):
            if sm[f] <= 0:
                continue
            rot, _ = frames[f][foot]
            pr, _ = frames[f][r15.PARENT[foot]]
            m = q_to_m(slerp(m_to_q(rot), m_to_q(_level(rot)), min(1.0, sm[f])))
            cand.rotations[foot][f] = [round(v, 5) for v in euler_xyz(mul(tr(pr), m))]
            fixed[foot] += 1
    if any(fixed.values()):
        cand.foot_pos = compute_feet(cand)
    return fixed


def _level(rot):
    """只保留绕竖直轴的朝向、脚底放平的旋转（R15 部件的 -Z 是脚尖方向）。"""
    # 朝向取“脚尖方向的水平投影”和“由右轴推出的前方”之和：跑步摆腿时脚尖几乎朝下，单看脚尖投影
    # 朝向会乱跳，放平目标跟着跳，哪怕插值比例很小也会让脚一抽
    fx, fz = -rot[0][2] + rot[2][0], -rot[2][2] - rot[0][0]
    n = math.hypot(fx, fz)
    if n < 1e-6:
        return [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
    fx, fz = fx / n, fz / n
    # 列向量：x = 右，y = 上，z = 后（= -前）
    right = [-fz, 0.0, fx]
    return [[right[0], 0.0, -fx], [0.0, 1.0, 0.0], [right[2], 0.0, -fz]]
