"""硬指标：起止姿势、时长、脚穿地、脚滑（spec 指定接触段，或自动识别）、关节翻转、循环接缝、关节命名。

返回带帧号的诊断。脚的位置用 motion_ops 的 R15 FK 算（默认 rig 的尺寸）。
阈值在 config [hard_check]，要用前 50 个 clip 标定。
TODO：命中帧、身体自穿模（需要 Studio 碰撞体或网格）。
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from animgen import r15
from animgen.tools.timeline import contact_spans
from animgen.datatypes import Candidate, CheckResult, Issue, MotionSpec


def _twist_share(m0, m1) -> float:
    """m0 → m1 的相对旋转里，转轴沿骨骼方向（R15 肢体的局部 Y）的分量 |axis_y|，0 = 纯铰链，1 = 纯扭转。"""
    r = [[sum(m0[k][i] * m1[k][j] for k in range(3)) for j in range(3)] for i in range(3)]  # m0^T m1
    ax = (r[2][1] - r[1][2], r[0][2] - r[2][0], r[1][0] - r[0][1])
    n = math.sqrt(sum(x * x for x in ax))
    if n < 1e-9:
        return 1.0  # 0° 或接近 180°：当扭转处理，用严格阈值
    return abs(ax[1]) / n


def _pose_at(cand: Candidate, f: int) -> dict[str, list[float]]:
    return {j: cand.rotations[j][f] for j in cand.rotations}


def _pose_dist(a: dict[str, list[float]], b: dict[str, list[float]]) -> float:
    """平均关节旋转夹角（弧度）。"""
    from animgen.tools.motion_ops import angle_between, euler_m

    joints = [j for j in a if j in b]
    if not joints:
        return 0.0
    return sum(angle_between(euler_m(a[j]), euler_m(b[j])) for j in joints) / len(joints)


def auto_contacts(pos: list[list[float]], h_tol: float, min_len: int = 4) -> list[list[int]]:
    """脚底离地低于 h_tol 且持续 min_len 帧以上的段，当作接触段。"""
    spans, start = [], None
    for f, p in enumerate(pos + [[0, 1e9, 0]]):
        if p[1] <= h_tol and start is None:
            start = f
        elif p[1] > h_tol and start is not None:
            if f - start >= min_len:
                spans.append([start, f - 1])
            start = None
    return spans


def load_pose(library_dir: Path, name: str, with_root: bool = False):
    """姿势库里的姿势：关节旋转；with_root=True 时返回 (旋转, 根位移)。"""
    p = library_dir / "poses" / f"{name}.json"
    if not p.exists():
        return (None, None) if with_root else None
    d = json.loads(p.read_text(encoding="utf-8"))
    return (d["rotations"], d.get("root")) if with_root else d["rotations"]


def hard_check(cand: Candidate, spec: MotionSpec, th: dict[str, Any], library_dir: Path) -> CheckResult:
    issues: list[Issue] = []
    metrics: dict[str, float] = {}

    bad = r15.validate_joint_names(cand.rotations)
    if bad:
        issues.append(Issue("rig", [], f"非 R15 关节：{bad}"))

    if cand.frames != spec.frames:
        issues.append(Issue("duration", [], f"帧数 {cand.frames}，spec 要求 {spec.frames}", "warn"))

    tol = th.get("pose_match_tol", 0.15)
    for label, pose_name, f in (("start_pose", spec.start_pose, 0), ("end_pose", spec.end_pose, cand.frames - 1)):
        if not pose_name:
            continue
        ref = load_pose(library_dir, pose_name)
        if ref is None:
            issues.append(Issue(label, [f], f"姿势库里没有 {pose_name}", "warn"))
            continue
        d = _pose_dist(_pose_at(cand, f), ref)
        metrics[label] = round(d, 4)
        if d > tol:
            fade = cand.meta.get("fade")
            if fade is not None:
                # 过渡交给播放时淡入淡出，离 idle 远只是提醒，不算错
                secs = fade["in"] if label == "start_pose" else fade["out"]
                issues.append(Issue(label, [f], f"与 {pose_name} 平均差 {d:.3f} rad，播放时用 fadeTime {secs}s 混合", "warn"))
            else:
                issues.append(Issue(label, [f], f"与 {pose_name} 平均差 {d:.3f} rad > {tol}"))

    if not cand.foot_pos:
        from animgen.tools.motion_ops import compute_feet

        cand.foot_pos = compute_feet(cand)

    pen_tol = th.get("ground_penetration_tol", 0.05)
    for foot, pos in cand.foot_pos.items():
        bad_f = [f for f, p in enumerate(pos) if p[1] < -pen_tol]
        lowest = min(p[1] for p in pos)
        metrics[f"lowest_{foot}"] = round(lowest, 4)
        if bad_f:
            issues.append(Issue("ground_penetration", [bad_f[0], bad_f[-1]],
                                f"{foot} 有 {len(bad_f)} 帧穿地，最深 {-lowest:.3f} stud"))

    slide_tol = th.get("foot_slide_tol", 0.05)
    contact_h = th.get("contact_height", 0.08)
    for foot, pos in cand.foot_pos.items():
        spans = contact_spans(cand, spec, foot)
        auto = spans is None
        if auto:
            spans = auto_contacts(pos, contact_h)
        for a, b in spans:
            b = min(b, len(pos) - 1)
            worst, worst_f = 0.0, a
            for f in range(a + 1, b + 1):
                dx = math.hypot(pos[f][0] - pos[f - 1][0], pos[f][2] - pos[f - 1][2])
                if dx > worst:
                    worst, worst_f = dx, f
            metrics[f"slide_{foot}_{a}_{b}"] = round(worst, 4)
            # 累计位移更能反映脚滑，单帧阈值乘以段长做近似
            total = math.hypot(pos[b][0] - pos[a][0], pos[b][2] - pos[a][2])
            if total > slide_tol * max(1, (b - a) / 10):
                # 自动识别的接触段可能其实是有意的滑步，降为 warn
                bl = cand.meta.get("blend_frames", [0, 0])
                in_blend = worst_f <= bl[0] or worst_f >= cand.frames - bl[1]
                where = "（在接回 idle 的过渡段里）" if in_blend else ""
                issues.append(Issue("foot_slide", [a, b],
                                    f"{foot} 在{'自动识别的' if auto else ''}接触段 {a}–{b} 滑动 {total:.3f} stud（最大单帧在 {worst_f}）{where}",
                                    "warn" if auto else "error"))

    flip_tol = math.radians(th.get("joint_flip_deg", 45))
    from animgen.tools.motion_ops import angle_between, euler_m

    # 肘、膝绕铰链轴快速伸屈不是翻转：职业拳手直拳的肘伸展峰值约 1900°/s，30 fps 下约 63°/帧
    # （Peak joint angular velocities of the straight punch in professional boxers，
    #  https://repositorio.comillas.edu/xmlui/handle/11531/16610）。转轴和骨骼（R15 肢体沿局部 Y）基本垂直时
    # 用 joint_flip_hinge_deg（默认 75°）；绕骨骼自身的扭转仍按 joint_flip_deg。
    hinge_tol = math.radians(th.get("joint_flip_hinge_deg", 75))
    hinge_joints = ("LeftLowerArm", "RightLowerArm", "LeftLowerLeg", "RightLowerLeg")
    worst_flip = (0.0, "", 0)
    over = None  # 超出各自阈值、按超出比例最严重的一帧
    for j, tr in cand.rotations.items():
        for f in range(1, cand.frames):
            m0, m1 = euler_m(tr[f - 1]), euler_m(tr[f])
            d = angle_between(m0, m1)
            if d > worst_flip[0]:
                worst_flip = (d, j, f)
            if d <= flip_tol:
                continue
            tol = flip_tol
            if j in hinge_joints and _twist_share(m0, m1) < 0.3:
                tol = hinge_tol
            if d > tol and (over is None or d / tol > over[0]):
                over = (d / tol, d, j, f)
    metrics["max_joint_step_deg"] = round(math.degrees(worst_flip[0]), 1)
    if over is not None:
        worst_flip = (over[1], over[2], over[3])
        issues.append(Issue("joint_flip", [worst_flip[2] - 1, worst_flip[2]],
                            f"{worst_flip[1]} 单帧转了 {math.degrees(worst_flip[0]):.0f}°"))

    if spec.loop:
        d = _pose_dist(_pose_at(cand, 0), _pose_at(cand, cand.frames - 1))
        metrics["loop_seam"] = round(d, 4)
        if d > th.get("loop_seam_tol", 0.1):
            issues.append(Issue("loop_seam", [0, cand.frames - 1], f"首尾姿势差 {d:.3f}"))

    ok = not any(i.severity == "error" for i in issues)
    return CheckResult(candidate_id=cand.id, ok=ok, issues=issues, metrics=metrics)
