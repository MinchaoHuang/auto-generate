"""默认 R15 轨迹的局部根高度补偿。独立于整片验收，不改动输入或依赖脚底缓存。"""
from __future__ import annotations

import math
from copy import deepcopy
from dataclasses import replace

from animgen import r15
from animgen.datatypes import Candidate, MotionSpec
from animgen.tools.evidence import protected_poses
from animgen.tools.motion_ops import compute_feet
from animgen.tools.timeline import mapped_frame


def _locked(c, spec):
    """世界接触、标记、关键姿势。原始生成约束需经裁剪和变速两次换算。"""
    locked = set()
    if not c.meta.get("fade"):
        if spec.start_pose:
            locked.add(0)
        if spec.end_pose:
            locked.add(c.frames-1)
    for joint, spans in spec.contacts.items():
        if joint not in r15.FEET:
            for a, b in spans:
                if not 0 <= a <= b < c.frames:
                    raise ValueError("接触区间越界")
                locked.update(range(mapped_frame(c, a), mapped_frame(c, b)+1))
    edit = c.meta.get("local_edit") or {}
    if edit.get("op") == "reach":
        a, b = edit["hold"]
        locked.update(range(a, b+1))
    for mark in [*spec.keyframes, *spec.vfx, *(c.meta.get("markers") or [])]:
        f = mark["frame"]
        if type(f) is not int or not 0 <= f < c.frames:
            raise ValueError("关键帧越界")
        locked.update((f, mapped_frame(c, f)))
    locked.update(protected_poses(c, spec))
    return locked


def _profile(lows, bad, locked, radius):
    """只在穿地处及同一负高度区段的短过渡内求解。原来平地和腾空处固定为零。

    核心帧以下边界抬至地面。过渡段按距离平滑衰减，投影到 [0, -脚高]，
    让抬升不超过原下陷深度。相邻增量的拉普拉斯平滑用双缓冲，保证时间反转对称。
    """
    weight = [0.] * len(lows)
    for f in bad:
        weight[f] = 1.
        for sign in (-1, 1):
            for d in range(1, radius):
                i = f + sign*d
                if i < 0 or i >= len(lows) or lows[i] >= 0 or i in locked:
                    break
                t = 1 - d/radius
                weight[i] = max(weight[i], t*t*(3-2*t))
    target = [-y*w if w else 0. for w, y in zip(weight, lows)]
    lift = target.copy()
    for _ in range(6):
        prev = lift.copy()
        for i, w in enumerate(weight):
            if 0 < w < 1:
                mean = (prev[max(0, i-1)] + prev[min(len(lows)-1, i+1)]) * .5
                lift[i] = min(-lows[i], .5*(target[i]+mean))
    return [round(x, 5) for x in lift]


def _jumps(c, trial, changed, info):
    """凹陷本身可能是孤立跳变。比较修前修后的最终根轨迹，避免把消除尖峰误判为新增尖峰。"""
    a, b = ([xyz[1] for xyz in obj.root] for obj in (c, trial))
    local = set(changed)
    for key, limit in (("step_y", 3/c.fps), ("second_diff_y", 60/c.fps**2)):
        a, b = ([y-x for x, y in zip(series, series[1:])] for series in (a, b))
        local = {i for f in local for i in (f-1, f) if 0 <= i < len(a)}
        bad = [i for i in sorted(local) if abs(b[i]) > max(limit, abs(a[i])) + 1e-5]
        info[key] = {"limit": limit, "violations": bad,
                     "before": max((abs(a[i]) for i in local), default=0),
                     "after": max((abs(b[i]) for i in local), default=0)}
        if bad:
            info["reasons"].append(f"根高度变化过急，{key} 第 {bad[0]} 帧起")


def _constrained(c, feet, lows, profile, tol, contact, info):
    """下界保留穿地安全余量，上界同时保护两脚。只在首选方案的局部窗口内优化。

    最小化 Σ 抬升量² + Σ 最终根高度一阶差分²。用带区间投影的 Jacobi 迭代，
    固定零边界，不通过向原本离地的帧扩散来消除尖峰。最终仍逐帧复算验收。
    """
    # compute_feet 只留 4 位小数，预留一格以免真实高度超出界限。
    residual = max(0., min(.03, .6*tol) - .0001)
    info["residual_limit"] = residual
    lower = [0.] * c.frames
    upper = [0.] * c.frames
    active = [i for i, d in enumerate(profile) if d > 0]
    for i in active:
        lower[i] = max(0., -lows[i]-residual)
        upper[i] = -lows[i]
        for foot in r15.FEET:
            old = feet[foot][i][1]
            if old <= contact:
                upper[i] = min(upper[i], max(0., contact-old-.0001))
            if -.02 <= old <= .02:
                upper[i] = min(upper[i], .03-old-.0001)
        if lower[i] > upper[i]+1e-9:
            info["infeasible"] = {"frame": i, "min_lift": lower[i], "max_lift": upper[i]}
            return None
    lift = lower.copy()
    y = [xyz[1] for xyz in c.root]
    for _ in range(32):
        prev = lift.copy()
        for i in active:
            neighbors = [j for j in (i-1, i+1) if 0 <= j < c.frames]
            target = sum((y[j]+prev[j])-y[i] for j in neighbors)/(1+len(neighbors))
            lift[i] = max(lower[i], min(upper[i], target))
        if max(abs(a-b) for a, b in zip(prev, lift)) < 1e-7:
            break
    return [round(x, 6) for x in lift]


def _attempt(c, feet, lift, tol, contact, info):
    changed = [i for i, x in enumerate(lift) if x > 0]
    info.update(attempted_lift=max(lift), attempted_frames=changed)
    trial = deepcopy(c)
    trial.id += "_ground"
    trial.root = [[x, y+lift[i] if lift[i] else y, z] for i, (x, y, z) in enumerate(c.root)]
    trial.foot_pos = compute_feet(trial)
    info["lowest_after"] = min(p[1] for tr in trial.foot_pos.values() for p in tr)
    for i in changed:
        for j in r15.FEET:
            old, new = feet[j][i][1], trial.foot_pos[j][i][1]
            if new < old-1e-5 or new < -tol or ("residual_limit" in info and new < -.03):
                return None, info | {"reasons": [f"第 {i} 帧 {j} 仍有穿地"]}
            if old <= contact < new or (-.02 <= old <= .02 and new > .03):
                return None, info | {"reasons": [f"第 {i} 帧抬升会让 {j} 脱离原支撑"]}
    _jumps(c, trial, changed, info)
    if info["reasons"]:
        return None, info
    info.update(max_lift=max(lift), changed_frames=changed, increments=[lift[i] for i in changed])
    return trial, info


def solve(c: Candidate, spec: MotionSpec, limits: dict) -> tuple[Candidate | None, dict]:
    """返回待统一验收的建议版和诊断。changed_frames 和 max_lift 仅记录实际交付的修改。"""
    info = {"reasons": [], "max_lift": 0., "changed_frames": []}

    def reject(why):
        info["reasons"].append(why)
        return None, info

    if (c.rig != "R15" or c.rig != spec.rig or c.frames != spec.frames or c.fps != spec.fps
            or c.frames < 3 or not 0 < c.fps <= 240 or len(c.root) != c.frames):
        return reject("候选和 spec 需有一致的 R15 时间轴及完整根轨迹")
    if any(len(xyz) != 3 or not all(math.isfinite(x) for x in xyz) for xyz in c.root):
        return reject("根轨迹包含无效坐标")
    if spec.loop or c.meta.get("loop") or spec.category.lower() in {"flight", "fly", "flying", "airborne"}:
        return reject("不对循环或飞行动作做根高度修复")
    tol = limits.get("ground_penetration_tol", .05)
    contact = limits.get("contact_height", .08)
    cap = min(.3, limits.get("max_lift", .3))
    if not (0 <= tol < cap and 0 < contact < math.inf):
        return reject("地面阈值无效")
    feet = compute_feet(c)
    lows = [min(feet[j][i][1] for j in r15.FEET) for i in range(c.frames)]
    bad = [i for i, y in enumerate(lows) if y < -tol]
    info.update(lowest_before=min(lows), penetration_frames=bad, lift_limit=cap)
    if not bad:
        return reject("没有超过阈值的脚底穿地")
    if -min(lows) > cap:
        return reject("穿地深度超过局部抬升上限")
    try:
        locked = _locked(c, spec)
    except (KeyError, ValueError, TypeError, IndexError, AttributeError):
        return reject("无法安全映射接触区间或关键姿势")
    info["conflicts"] = sorted(locked.intersection(bad))
    if info["conflicts"]:
        return reject("穿地帧与固定姿势、标记或世界接触重合")
    lift = _profile(lows, bad, locked, max(2, round(c.fps * 0.133)))
    trial, first = _attempt(c, feet, lift, tol, contact, {**info, "method": "full", "reasons": []})
    if trial is not None:
        return trial, first
    fallback = {**info, "method": "constrained", "full_reasons": first["reasons"]}
    bounded = _constrained(c, feet, lows, lift, tol, contact, fallback)
    if bounded is None:
        return None, {**first, "infeasible": fallback["infeasible"],
                      "residual_limit": fallback["residual_limit"]}
    return _attempt(c, feet, bounded, tol, contact, fallback)


def refine(c, trial, ground, estimate, limits):
    """只改首轮已抬升且有实测的帧。把原建议投影到三体型与默认 FK 的共同可行区间。"""
    info = {"method": "feedback", "reasons": [], "max_lift": 0., "changed_frames": [],
            "adjusted": [], "lift_limit": ground["lift_limit"]}

    def refuse(why):
        info["reasons"].append(why)
        return None, info

    if estimate["infeasible_frames"]:
        return refuse("三体型的统一抬升区间没有交集")
    tol = limits.get("ground_penetration_tol", .05)
    feet = compute_feet(c)
    lift = [0.] * c.frames
    for i, value in zip(ground["changed_frames"], ground["increments"]):
        lift[i] = value
    for row in estimate["frames"]:
        i = row["frame"]
        if not lift[i]:
            if row["min_lift"] > 0:
                return refuse(f"第 {i} 帧超出首轮修改范围")
            continue
        depth = -min(feet[j][i][1] for j in r15.FEET)
        lower = max(row["min_lift"], depth-min(.03, .6*tol))
        upper = min(depth, info["lift_limit"])
        if row["max_lift"] is not None:
            upper = min(upper, row["max_lift"])
        if upper-lower < .0002:
            return refuse(f"第 {i} 帧实测与离线约束缺少共同余量")
        # 尽量保留原修改，只在超出交集时朝内收至多 0.002 stud。
        if lower <= lift[i] <= upper:
            continue
        margin = min(.002, (upper-lower)/2)
        lift[i] = round(min(upper-margin, max(lower+margin, lift[i])), 6)
        info["adjusted"].append(i)
    if not info["adjusted"]:
        return refuse("实测未指向可行的高度变更")
    # 以原件根轨迹为基准，保留已验收的手部旋转，重新检验双脚和根位移差分。
    base = replace(c, rotations=trial.rotations, id=trial.id+"_feedback")
    return _attempt(base, feet, lift, tol, limits.get("contact_height", .08), info)
