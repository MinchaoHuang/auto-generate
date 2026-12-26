"""默认 R15 骨架的支撑诊断。坐标相对固定 HRP，以静止脚底为地面。

用新算的 FK 判断实际着地，接触声明不能覆盖离地帧。支撑域和重心只供观察，
不参与回退判断。比较仅适用于保持时长、采样率和时间轴的局部修改。
"""
from __future__ import annotations

import math

from animgen import r15
from animgen.datatypes import Candidate, MotionSpec
from animgen.tools.dynamic import _validate
from animgen.tools.motion_ops import fk_frame, ground_y, part_lowest_y
from animgen.tools.timeline import contact_spans


def _runs(mask):
    """连续真值段，包含两端。"""
    start = None
    for i, on in enumerate([*mask, False]):
        if on and start is None:
            start = i
        if not on and start is not None:
            yield [start, i - 1]
            start = None


def _drift(xz, start, end):
    # 看段中最远点，避免滑出去又滑回来时只看首尾差。
    return max(math.dist(xz[start], xz[i]) for i in range(start, end + 1))


_VOLUME = {j: math.prod(r15.PART_SIZES[j]) for j in r15.JOINTS}
_RADIUS = min(r15.PART_SIZES[j][k] for j in r15.FEET for k in (0, 2)) / 2


def _balance(parts, supports):
    center = [sum(parts[j][1][k] * w for j, w in _VOLUME.items()) / sum(_VOLUME.values())
              for k in (0, 2)]
    if not supports:
        return center, None
    # 单脚用圆盘，双脚用两个圆盘的凸包。投影在线段上的最近点即胶囊轴上的最近点。
    a, b = supports[0], supports[-1]
    dx, dz = b[0] - a[0], b[1] - a[1]
    length2 = dx * dx + dz * dz
    t = ((center[0] - a[0]) * dx + (center[1] - a[1]) * dz) / length2 if length2 else 0
    t = max(0, min(1, t))
    return center, _RADIUS - math.dist(center, (a[0] + dx * t, a[1] + dz * t))


def measure(c: Candidate, spec: MotionSpec, limits: dict) -> dict:
    """离地高度以 stud 计，穿地帧按超出容差的并集计数。二阶差分为 stud/帧²。"""
    _validate(c)
    rules = {k: limits.get(k, default) for k, default in (
        ("ground_penetration_tol", .05), ("contact_height", .08), ("foot_slide_tol", .05),
        ("root_accel_tol", 60 / c.fps**2), ("root_step_tol", 3 / c.fps))}
    if any(type(v) not in (int, float) or not math.isfinite(v) or v < 0 for v in rules.values()):
        raise ValueError("支撑诊断阈值必须是非负有限数")
    feet = {j: [] for j in r15.FEET}
    xz = {j: [] for j in r15.FEET}
    centers, margins, depths = [], [], []
    ground = ground_y()
    for i in range(c.frames):
        parts = fk_frame(c, i)
        supports = []
        for j in r15.FEET:
            rotation, pos = parts[j]
            # 与 compute_feet / 硬检查采用相同精度，避免阈值边界给出矛盾的判断。
            height = round(part_lowest_y(rotation, pos, r15.PART_SIZES[j]) - ground, 4)
            feet[j].append(height)
            xz[j].append([pos[0], pos[2]])
            if height <= rules["contact_height"]:
                supports.append(xz[j][-1])
        depths.append(max(0., -min(feet[j][-1] for j in r15.FEET)))
        center, margin = _balance(parts, supports)
        centers.append(center)
        margins.append(margin)

    spans, declared = {}, {}
    slip = 0.
    for j in r15.FEET:
        plan = contact_spans(c, spec, j)
        mask = [h <= rules["contact_height"] for h in feet[j]]
        declared[j] = plan
        if plan is not None:
            mask = [on and any(a <= i <= b for a, b in plan) for i, on in enumerate(mask)]
        # 未声明接触时不把步态过渡中的短暂擦地当作连续支撑。
        spans[j] = [[a, b] for a, b in _runs(mask) if plan is not None or b - a >= 2]
        for a, b in spans[j]:
            slip = max(slip, _drift(xz[j], a, b))

    y = [p[1] for p in c.root] if c.root else [0.] * c.frames
    accel = [0.] * c.frames
    for i in range(1, c.frames - 1):
        accel[i] = abs(y[i - 1] - 2 * y[i] + y[i + 1])
    return {
        "frames": c.frames, "fps": c.fps, "limits": rules,
        "feet": feet, "foot_xz": xz, "contacts": spans, "declared": declared,
        "penetration_max": max(depths), "worst_frame": depths.index(max(depths)),
        "penetrating_frames": sum(d > rules["ground_penetration_tol"] for d in depths),
        "slip_max": slip, "root_accel_peak": max(accel), "root_accel": accel,
        "root_step": [0.] + [abs(b-a) for a, b in zip(y, y[1:])],
        "airborne_frames": margins.count(None),
        "balance": {
            "note": "以部件包围盒体积加权估计重心，支撑域为着地脚中心圆盘的凸包。"
                    "余量为正时投影在域内，离地时为空。仅作参考，未模拟实际质量、惯性或外力。",
            "center_xz": centers, "margin_stud": margins, "radius_stud": _RADIUS,
        },
    }


def compare(before: dict, after: dict) -> list[str]:
    """仅报告相对原件新增的风险。同一脚、同一时刻或同一连续着地区间逐一比较。"""
    if any(before[k] != after[k] for k in ("frames", "fps", "limits", "declared")):
        return ["帧数、帧率、接触声明或诊断阈值发生变化，无法对齐复核"]
    reasons = []
    th = before["limits"]
    contact = th["contact_height"]
    for j in r15.FEET:
        old, new = before["feet"][j], after["feet"][j]
        for i, (a, b) in enumerate(zip(old, new)):
            if b < min(a, -th["ground_penetration_tol"]) - 1e-6:
                reasons.append(f"{j} 第 {i} 帧新增或加深穿地，深度 {-b:.4f} stud")
                break
        for a, b in before["contacts"][j]:
            # 未声明接触的单脚移动可能是迈步。只保护明确指定的着地脚，
            # 以及原来连续着地且仅被竖直抬高的脚，避免抬根造成单脚悬空。
            lost = next((i for i in range(a, b + 1)
                         if (new[i] > contact or abs(old[i]) <= .02 and new[i] > .03)
                         and (before["declared"][j] is not None
                              or math.dist(before["foot_xz"][j][i], after["foot_xz"][j][i]) < 1e-6)), None)
            if lost is not None:
                reasons.append(f"{j} 第 {lost} 帧原支撑脚新增悬空")
                break
        # 两版的共同着地区间作同窗比较。不能越过腾空帧，也不能用其他脚
        # 原有的大幅滑动掩盖此次局部变化。
        common = [False] * before["frames"]
        for a, b in before["contacts"][j]:
            for i in range(a, b + 1):
                common[i] = new[i] <= contact
        for a, b in _runs(common):
            previous = _drift(before["foot_xz"][j], a, b)
            current = _drift(after["foot_xz"][j], a, b)
            if current > previous + th["foot_slide_tol"] + 1e-6:
                reasons.append(f"{j} 第 {a}–{b} 帧脚滑增加，{previous:.4f} → {current:.4f} stud")
                break
    for i in range(before["frames"]):
        if (min(before["feet"][j][i] for j in r15.FEET) <= contact
                and min(after["feet"][j][i] for j in r15.FEET) > contact):
            reasons.append(f"第 {i} 帧双脚新增悬空")
            break
    for key, label in (("root_step", "垂直步长"), ("root_accel", "垂直二阶差分")):
        excess = [b - max(a, th[key + "_tol"]) for a, b in zip(before[key], after[key])]
        if max(excess) > 1e-5:
            reasons.append(f"第 {excess.index(max(excess))} 帧根位移跳变，{label}超过原值及容差")
    return reasons
