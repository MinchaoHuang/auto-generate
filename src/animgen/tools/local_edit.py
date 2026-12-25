"""在 R15 的 HumanoidRootPart 坐标系内改动单条肢体，保持根轨迹与端部方向。"""
from __future__ import annotations

import copy
import math
from dataclasses import asdict, dataclass
from pathlib import Path

from animgen import r15
from animgen.tools.timeline import contact_spans
from animgen.datatypes import Candidate, MotionSpec
from animgen.tools.hard_check import hard_check
from animgen.tools.mixamo import align, dot, euler_xyz, mul, mv, norm, sub, tr
from animgen.tools.motion_ops import angle_between, compute_feet, euler_m, fk_frame


@dataclass(frozen=True)
class Edit:
    op: str
    joint: str
    window: tuple[int, int]
    hold: tuple[int, int]
    target: tuple[float, float, float] | None = None

    offset: tuple[float, float, float] | None = None

    def goal(self, points):
        if self.op == "plant":
            return [sum(p[i] for p in points)/len(points) for i in range(3)]
        if self.offset is not None:
            return _add(points[0], self.offset)
        return list(self.target)

    def validate(self, c: Candidate):
        if self.op == "reach":
            if self.joint not in ("LeftHand", "RightHand"):
                raise ValueError("reach 需要 LeftHand 或 RightHand")
            if (self.target is None) == (self.offset is None):
                raise ValueError("reach 需要且只能给出 --target 或 --offset")
            vector = self.offset if self.offset is not None else self.target
            if len(vector) != 3 or not all(type(x) in (int, float) and math.isfinite(x) for x in vector):
                raise ValueError("reach 需要有限的三维目标")
        elif self.op == "plant":
            if self.joint not in r15.FEET or self.target is not None or self.offset is not None:
                raise ValueError("plant 只接受 LeftFoot 或 RightFoot，锚点由接触段确定")
        else:
            raise ValueError("操作需要 reach 或 plant")
        lo, hi = self.window
        a, b = self.hold
        if not all(type(x) is int for x in (lo, hi, a, b)) or not 0 <= lo < a <= b < hi < c.frames:
            raise ValueError("需要 0 ≤ 编辑起点 < 保持起点 ≤ 保持终点 < 编辑终点 < 总帧数")
        if a-lo < 2 or hi-b < 2 or (self.op == "plant" and a == b):
            raise ValueError("编辑窗两侧各留至少两帧，锁脚至少两帧")
        if not all(j in c.rotations and len(c.rotations[j]) == c.frames for j in self.chain):
            raise ValueError("候选缺少完整的肢体旋转轨迹")

    @property
    def chain(self):
        lower = r15.PARENT[self.joint]
        return r15.PARENT[lower], lower, self.joint

    def weight(self, f):
        lo, hi = self.window
        a, b = self.hold
        t = max(0., min(1., (f-lo)/(a-lo), (hi-f)/(hi-b)))
        return t*t*t*(10 + t*(-15 + 6*t))


def _add(a, b):
    return [x+y for x, y in zip(a, b)]


def _scale(v, s):
    return [x*s for x in v]


def _pivot(parts, joint, offsets):
    rot, pos = parts[joint]
    return _add(pos, mv(rot, offsets[joint][1]))


def _solve(parts, chain, center, offsets):
    """保留旧弯曲平面，按余弦定理解肘或膝。返回不可达距离，不拉伸骨骼。"""
    up, low, tip = chain
    base, middle, end = (_pivot(parts, j, offsets) for j in chain)
    target = _add(center, mv(parts[tip][0], offsets[tip][1]))
    a, b = math.dist(base, middle), math.dist(middle, end)
    distance = math.dist(base, target)
    gap = max(0., distance-a-b, abs(a-b)-distance)
    if gap > 1e-7 or distance < 1e-8:
        return None, gap
    axis = norm(sub(target, base))
    old = sub(middle, base)
    old_axis = norm(sub(end, base))
    bend = sub(old, _scale(old_axis, dot(old, old_axis)))
    if math.hypot(*bend) > 1e-5:
        pole = mv(align(old_axis, axis), norm(bend))
    else:
        # 完全伸直时，默认膝向前、肘向后。与目标共线则选最不平行的轴。
        direction = [0., 0., -1. if tip in r15.FEET else 1.]
        if abs(dot(axis, direction)) > .99:
            direction = [1., 0., 0.]
        pole = norm(sub(direction, _scale(axis, dot(axis, direction))))
    x = (a*a - b*b + distance*distance)/(2*distance)
    height = math.sqrt(max(0., a*a-x*x))
    pivot = _add(base, _add(_scale(axis, x), _scale(pole, height)))
    ru = mul(align(old, sub(pivot, base)), parts[up][0])
    rl = mul(align(sub(end, middle), sub(target, pivot)), parts[low][0])
    parent = parts[r15.PARENT[up]][0]
    return [euler_xyz(mul(tr(pr), rot)) for pr, rot in
            ((parent, ru), (ru, rl), (rl, parts[tip][0]))], 0.


def score(points, goal, plant):
    def distance(a, b):
        return math.hypot(a[0]-b[0], a[2]-b[2]) if plant else math.dist(a, b)

    errors = [distance(p, goal) for p in points]
    return {"max_error": max(errors), "mean_error": sum(errors)/len(errors),
            "travel": sum(distance(x, y) for x, y in zip(points, points[1:]))}


def preserved(before, after, edit):
    lo, hi = edit.window
    return (before.root == after.root and before.frames == after.frames and before.fps == after.fps
            and before.rotations.keys() == after.rotations.keys()
            and all(len(after.rotations[j]) == len(track) and
                    all(after.rotations[j][f] == v for f, v in enumerate(track)
                        if j not in edit.chain or not lo < f < hi)
                    for j, track in before.rotations.items()))


def solve_chain(parent, edit, new_id, original, goal, offsets=r15.JOINT_OFFSETS):
    lo, hi = edit.window
    a, b = edit.hold
    joint = edit.joint
    plant = edit.op == "plant"
    child = copy.deepcopy(parent)
    child.id = new_id
    child.foot_pos = {}
    child.meta.update(repaired_from=parent.id, repaired_frames=list(edit.window), local_edit=asdict(edit))
    gaps = []
    for f in range(lo+1, hi):
        parts = original[f]
        # 把保持段边缘的改变量向外渐隐，避免把准备动作也吸向目标。
        reference = original[min(b, max(a, f))][joint][1]
        delta = sub(goal, reference)
        if plant:
            delta[1] = 0.
        if math.hypot(*delta) < 1e-9:
            continue
        center = _add(parts[joint][1], _scale(delta, edit.weight(f)))
        angles, gap = _solve(parts, edit.chain, center, offsets)
        if angles is None:
            gaps.append({"frame": f, "shortfall": gap})
            continue
        for j, e in zip(edit.chain, angles):
            child.rotations[j][f] = e
    return child, gaps


def change_deg(parent, child, edit):
    return max(math.degrees(angle_between(euler_m(parent.rotations[j][f]), euler_m(child.rotations[j][f])))
               for j in edit.chain for f in range(edit.window[0], edit.window[1]+1))


def apply(c: Candidate, edit: Edit, new_id: str, spec: MotionSpec, limits: dict,
          library: Path) -> tuple[Candidate | None, dict]:
    """拒绝时只返回诊断，防止未达标的子版本混入候选池。"""
    edit.validate(c)
    parent = copy.deepcopy(c)
    parent.foot_pos = compute_feet(parent)
    before = hard_check(parent, spec, limits, library)
    lo, hi = edit.window
    a, b = edit.hold
    joint = edit.joint
    plant = edit.op == "plant"
    frames = range(lo, hi+1)
    hold = range(a, b+1)
    original = {f: fk_frame(parent, f) for f in frames}
    points = [original[f][joint][1] for f in hold]
    goal = edit.goal(points)
    report = {"parent": parent.id, "edit": asdict(edit), "chain": edit.chain,
              "space": "HumanoidRootPart", "goal": goal, "axes": "xz" if plant else "xyz",
              "before": score(points, goal, plant), "hard_before": asdict(before), "accepted": False}

    def reject(reason):
        report["reason"] = reason
        return None, report

    if plant:
        high = [f for f in hold if abs(parent.foot_pos[joint][f][1]) > limits.get("contact_height", .08)]
        if high:
            report["airborne"] = high
            return reject("保持窗包含离地或穿地的脚，未执行锁脚")
        spans = contact_spans(parent, spec, joint)
        if spans is not None and not any(s <= a <= b <= t for s, t in spans):
            return reject("保持窗不在规格声明的接触区间内")
    if report["before"]["max_error"] < .0001:
        return reject("已到位，不需要编辑")
    child, gaps = solve_chain(parent, edit, new_id, original, goal)
    if gaps:
        report["unreachable"] = gaps
        return reject("保持骨长和末端朝向时目标不可达")
    child.foot_pos = compute_feet(child)
    after = hard_check(child, spec, limits, library)
    actual = {f: fk_frame(child, f) for f in frames}
    report.update(after=score([actual[f][joint][1] for f in hold], goal, plant),
                  hard_after=asdict(after), preserved=preserved(parent, child, edit),
                  orientation_deg=max(math.degrees(angle_between(original[f][joint][0], actual[f][joint][0]))
                                      for f in frames),
                  max_change_deg=change_deg(parent, child, edit),
                  foot_height_delta=max(abs(parent.foot_pos[foot][f][1] - child.foot_pos[foot][f][1])
                                        for foot in r15.FEET for f in frames))
    report["trace"] = [{"frame": f, "before": original[f][joint][1], "after": actual[f][joint][1]}
                       for f in frames]
    if not report["preserved"] or report["orientation_deg"] > .05 or report["foot_height_delta"] > .0002:
        return reject("保留区域、末端朝向或脚底高度发生变化")
    if report["max_change_deg"] > 35:
        return reject("单个关节改变量超过 35° 的试验上限")
    if not after.ok:
        return reject("编辑后未通过硬指标")
    if report["after"]["max_error"] > min(.001, report["before"]["max_error"]*.5):
        return reject("默认骨架下目标误差未充分改善")
    report["accepted"] = True
    return child, report
