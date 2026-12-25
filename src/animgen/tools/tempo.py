"""按评审指定的帧段重排已有姿势，保持首尾、总时长和窗口边界速度。"""
from __future__ import annotations

from bisect import bisect_left
from collections import Counter
from copy import deepcopy
from math import hypot
from typing import Callable

from animgen.datatypes import Candidate, CheckResult, MotionSpec
from animgen.tools.timeline import retimed
from animgen.tools.evidence import planned
from animgen.tools.hard_check import auto_contacts
from animgen.tools.mixamo import euler_xyz
from animgen.tools.motion_ops import compute_feet, euler_m, fk_frame, m_to_q, q_to_m, slerp, remap_planted
from animgen.tools.timeline import candidate_segments, mapped_frame


def _lookup(n: int, lo: int, hi: int, event: int, target: int,
            delay: float, bias: float) -> list[float]:
    # 输出帧 → 源时间。保留边界相邻两帧，避免拼接处发生速度跳变。
    times = list(range(n))
    for i in range(lo + 2, hi - 1):
        if delay:
            if i >= event:
                break
            x = (i - lo - 1) / (event - lo - 1)
            times[i] = i - delay * 16 * x*x * (1-x)**2
        else:
            x = ((i - lo - 1) / (target - lo - 1) if i <= target
                 else (hi - 1 - i) / (hi - 1 - target))
            # 同一个目标时刻，允许把变速集中在更靠前或更靠后的帧。
            x += bias * x * (1-x)
            times[i] = i + (event - target) * x*x * (3 - 2*x)
    if any(not .4 <= b-a <= 1.8 for a, b in zip(times, times[1:])):
        raise ValueError("局部变速超出每帧 0.4–1.8 源帧的限制")
    return times


def _nearest(times: list[float], frame: int) -> int:
    i = bisect_left(times, frame)
    return i - 1 if i and frame - times[i-1] <= times[i] - frame else i


def _resample(parent: Candidate, spec: MotionSpec, times: list[float], name: str, event: int) -> Candidate:
    inverse = [_nearest(times, i) for i in range(parent.frames)]
    # 不允许两个原本不同的关键事件在取整后重合。
    anchors = {e["frame"] for e in planned(parent) if e["frame"] is not None}
    for seg in candidate_segments(parent) or []:
        anchors.update([seg["start"], seg["end"]])
    for spans in spec.contacts.values():
        for a, b in spans:
            if not (0 <= a <= b <= parent.frames):
                raise ValueError("接触帧号越界")
            anchors.update([a, b])
    anchors.add(event)
    anchors.discard(parent.frames)
    if len({inverse[i] for i in anchors}) != len(anchors):
        raise ValueError("变速后约束、分段或接触边界重叠")
    child = deepcopy(parent)
    child.id = parent.id + "_fix_" + name
    child.meta.update(repaired_from=parent.id, retime={"source_at": times, "old_to_new": inverse})
    for i, t in enumerate(times):
        if t == i:
            continue
        a = int(t)
        u = t - a
        for joint, track in parent.rotations.items():
            if not u:
                value = list(track[a])
            else:
                q = slerp(m_to_q(euler_m(track[a])), m_to_q(euler_m(track[a+1])), u)
                value = list(euler_xyz(q_to_m(q)))
            child.rotations[joint][i] = value
        if parent.root:
            child.root[i] = ([v + u*(w-v) for v, w in zip(parent.root[a], parent.root[a+1])]
                             if u else list(parent.root[a]))
    remap_planted(child.meta, lambda f: inverse[int(f)], child.frames)
    child.foot_pos = compute_feet(child)
    return child


def forward_peak(c: Candidate, joint: str, lo: int, event: int) -> dict:
    """相对骨盆沿 HRP 前方的速度，使用两帧差分抑制单帧噪声。"""
    z = [(c.root[i][2] if c.root else 0) - fk_frame(c, i)[joint][1][2]
         for i in range(lo, event+1)]
    speed, end = max(((z[i]-z[i-2])*c.fps/2, lo+i) for i in range(2, len(z)))
    return {"stud_s": round(speed, 4), "frame": end, "reach": round(z[-1], 4),
            "travel": round(z[-1] - min(z), 4)}


def _foot_regression(contacts: dict, feet: dict, child: Candidate) -> float:
    """原动作接触区间按同一时间映射配对，比较 XZ 累计行程，避免只看端点。"""
    def path(track, a, b):
        return sum(hypot(track[i][0]-track[i-1][0], track[i][2]-track[i-1][2])
                   for i in range(a+1, min(b+1, len(track))))

    worst = 0.
    for foot, track in feet.items():
        for a, b in contacts[foot]:
            after = path(child.foot_pos[foot], mapped_frame(child, a), mapped_frame(child, b))
            worst = max(worst, after - path(track, a, b))
    return round(worst, 5)


def _issues(chk: CheckResult) -> Counter:
    return Counter((i.check, i.detail.split(" ")[0] if i.check == "foot_slide" else "")
                   for i in chk.issues)


def repair(parent: Candidate, spec: MotionSpec, tag: dict, tool: str, before: CheckResult,
           check: Callable[[Candidate], CheckResult], contact_height: float = .08) -> tuple[Candidate | None, dict]:
    span, event = tag.get("frames"), tag.get("event")
    target = tag.get("to") if tool == "shift" else event
    report = {"tool": tool, "frames": span, "event": event, "to": target, "trials": []}

    def reject(reason):
        return None, {**report, "reason": reason}

    if not before.ok or parent.rig != "R15" or not parent.rotations:
        return reject("只处理已通过硬检查的 R15 动作")
    if retimed(parent):
        return reject("已经变速，请从原候选重新指定时间")
    if spec.vfx or spec.keyframes:
        return reject("spec 含固定特效或关键帧，请先核对时间轴")
    if (not isinstance(span, list) or len(span) != 2 or
            any(type(i) is not int for i in [*span, event, target])):
        return reject("需要整数帧段、事件帧和目标帧")
    lo, hi = span
    if not (0 <= lo and hi < parent.frames and
            lo + 2 <= min(event, target) <= max(event, target) <= hi - 2):
        return reject("事件和目标都须处在窗口内，距边界至少两帧")
    if tool == "shift":
        if target == event:
            return reject("事件已在目标帧")
        options = [(0, bias) for bias in (0, -.4, .4)]
    elif tool == "strike":
        joint = tag.get("joint")
        if joint not in ("LeftHand", "RightHand") or event-lo < 6:
            return reject("需要指定出拳手和至少六帧的出手过程")
        report["joint"] = joint
        base = report["before"] = forward_peak(parent, joint, lo, event)
        if base["travel"] < .25 or base["stud_s"] <= 0:
            return reject("指定手在事件前没有明显前送")
        options = [(delay, 0) for delay in (.5, 1, 1.5, 2)]
    else:
        return reject("未知局部工具")

    feet = compute_feet(parent)
    contacts = {foot: spec.contacts[foot] if foot in spec.contacts else auto_contacts(track, contact_height)
                for foot, track in feet.items()}
    best, score = None, 0
    for delay, bias in options:
        trial = {"delay": delay} if tool == "strike" else {"bias": bias}
        report["trials"].append(trial)
        try:
            times = _lookup(parent.frames, lo, hi, event, target, delay, bias)
            suffix = f"{tool}_{lo}_{hi}_{event}_{target}"
            if tool == "strike":
                suffix += "_" + joint
            child = _resample(parent, spec, times, suffix, event)
        except ValueError as exc:
            trial["reason"] = str(exc)
            continue
        gain = 1
        if tool == "strike":
            peak = trial["after"] = forward_peak(child, joint, lo, event)
            gain = peak["stud_s"] / base["stud_s"]
            if not 1.05 <= gain <= 1.5:
                trial["reason"] = "前送速度提升不在 5%–50% 范围内"
                continue
        after = check(child)
        if not after.ok or _issues(after) - _issues(before):
            trial["reason"] = "硬检查失败或新增警告"
            trial["issues"] = [i.check for i in after.issues if i.severity == "error"] or list(
                name for name, _ in (_issues(after) - _issues(before)))
            continue
        trial["max_extra_foot_travel"] = _foot_regression(contacts, feet, child)
        if trial["max_extra_foot_travel"] > .01:
            trial["reason"] = "接触段脚部行程增加超过 0.01 stud"
            continue
        if child.root == parent.root and child.rotations == parent.rotations:
            trial["reason"] = "帧段内姿势没有变化"
            continue
        if gain > score:
            best, score = child, gain
            report["selected"] = trial
            if tool == "shift":
                break
    if best is None:
        return reject("没有通过复查的变速方案")
    best.meta.update(repaired_frames=span, tempo=report)
    return best, report


def vfx_draft(plan: dict, child: Candidate) -> dict:
    """仅迁移明确绑定到父版的计划。以秒为单位的效果参数留给特效评审。"""
    if not plan.get("candidate") or plan["candidate"] != child.meta["repaired_from"]:
        raise ValueError("特效计划没有绑定到父候选")
    inverse = child.meta["retime"]["old_to_new"]
    draft = deepcopy(plan)
    draft["candidate"] = child.id
    anchors = set()

    def mapped(frame):
        if type(frame) is not int or not 0 <= frame < child.frames:
            raise ValueError("特效帧号无效")
        anchors.add(frame)
        return inverse[frame]

    for marker in draft.get("markers", []):
        marker["frame"] = mapped(marker.get("frame"))
    for layer in draft.get("procedural", []):
        win = (layer.get("params") or {}).get("window") or {}
        for key in ("start", "peak", "release", "finish"):
            if key in win and not isinstance(win[key], str):
                win[key] = mapped(win[key])
    if len(anchors) != len({inverse[f] for f in anchors}):
        raise ValueError("特效时间点重叠，请单独调整")
    return draft
