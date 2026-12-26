"""逐帧复核默认 R15 骨架。帧号从零开始，区间包含两端。

速度取部件中心在固定 HumanoidRootPart 系里的相邻帧差分，含根位移。
刻意不做平滑，以免抹去一帧的异常。review 只标出值得回放的片段，
不作淘汰判断。阈值是调试起点，尚未经独立动作集标定。
"""
from __future__ import annotations

import math

from animgen import r15
from animgen.datatypes import Candidate
from animgen.tools.hard_check import _twist_share
from animgen.tools.mixamo import mul, tr
from animgen.tools.motion_ops import angle_between, euler_m, fk_frame, ground_y, m_to_q, q_to_m, slerp


def _validate(c: Candidate) -> None:
    if not isinstance(c.id, str) or not c.id.strip():
        raise ValueError("候选 id 必须是非空字符串")
    if c.rig != "R15" or type(c.frames) is not int or c.frames < 1:
        raise ValueError("需要至少一帧 R15 动作")
    if type(c.fps) not in (int, float) or not math.isfinite(c.fps) or c.fps <= 0:
        raise ValueError("fps 必须是正数")
    if not isinstance(c.rotations, dict) or set(c.rotations) - set(r15.JOINTS):
        raise ValueError("rotations 必须使用 R15 关节名")
    for name, track in [("root", c.root), *c.rotations.items()]:
        if name == "root" and track == []:
            continue  # fk_frame 将缺省根位移当作零。
        if not isinstance(track, (list, tuple)) or len(track) != c.frames:
            raise ValueError(f"{name} 轨迹长度应为 {c.frames}")
        for i, xyz in enumerate(track):
            if not (isinstance(xyz, (list, tuple)) and len(xyz) == 3
                    and all(type(x) in (int, float) and math.isfinite(x) for x in xyz)):
                raise ValueError(f"{name} 第 {i} 帧需包含三个有限数值")


def _thresholds(fps: float) -> dict:
    # 低帧率下允许每帧位移更大。高帧率仍保留幅度下限，避免放大微小抖动。
    scale = max(1.0, 30 / fps)
    return {
        "joint_reversal_deg": 15 * scale, "root_reversal_stud": 0.12 * scale,
        "joint_jump_deg": 30 * scale, "root_jump_stud": 0.3 * scale,
        "hinge_jump_deg": 75 * scale, "return_ratio": 0.5, "jump_ratio": 3,
        "hand_peak_stud_s": 1.0,
    }


def _angle_deg(a, b):
    # 直接比较旋转矩阵，欧拉角跨 ±π 或等价四元数换符号都不会造成尖峰。
    # 比较阈值前去掉反三角计算的尾差，例如 30° 会算成 29.99999999999998°。
    return round(math.degrees(angle_between(a, b)), 8)


def _trend_residual(track, i, limits):
    """跳过待检帧，用最短弧中点预测姿态。外侧趋势不一致时放弃判断。"""
    before, after = track[i - 1], track[i + 1]
    if _angle_deg(before, after) >= limits["trend_span_max_deg"]:
        return None  # 接近半周时转向不明确。
    mid = q_to_m(slerp(m_to_q(before), m_to_q(after), 0.5))
    residual = _angle_deg(mid, track[i])
    if residual < limits["joint_reversal_deg"]:
        return None
    # 对两侧各自的 A→B 恒角速外推一步 B·(A⁻¹·B)。急停、蓄力、连续
    # 加速等情况下，外推姿态通常和中点不符。首尾附近只用可见的一侧。
    for sign in (-1, 1):
        if 0 <= i + 2 * sign < len(track):
            a, b = track[i + 2 * sign], track[i + sign]
            prediction = mul(b, mul(tr(a), b))
            if _angle_deg(prediction, mid) > limits["trend_error_ratio"] * residual:
                return None
    return residual


def _track_events(joint, track, limits, *, root=False):
    kind, unit, distance = ("root", "stud", math.dist) if root else ("joint", "deg", _angle_deg)
    steps = [0.0] + [distance(a, b) for a, b in zip(track, track[1:])]
    covered = set()
    for i in range(1, len(track) - 1):
        # 连续两步都足够大，且第三帧回到了第一帧附近。
        excursion = min(steps[i], steps[i + 1])
        if (excursion >= limits[f"{kind}_reversal_{unit}"]
                and distance(track[i - 1], track[i + 1]) <= limits["return_ratio"] * excursion):
            covered.update((i, i + 1))
            yield dict(kind=f"{kind}_reversal", joint=joint, frame=i, start=i-1, end=i+1,
                       value=round(excursion, 4), unit=unit, level="review",
                       note=("根位移" if root else "关节旋转") + "单帧折返，数值取往返两步中较小的幅度")

    if not root and "trend_error_ratio" in limits and len(track) >= 4:
        candidates = []
        for i in range(1, len(track) - 1):
            # 两步均小于阈值一半，按三角不等式不可能偏离中点达阈值。
            if max(steps[i], steps[i + 1]) < limits["joint_reversal_deg"] / 2:
                continue
            residual = _trend_residual(track, i, limits)
            if residual is not None:
                candidates.append((i, residual))
        # 同一突变有可能污染左右两个窗口。先保留旧折返，再按残差从大到小消重。
        for i, residual in sorted(candidates, key=lambda pair: -pair[1]):
            if i in covered or i + 1 in covered:
                continue
            covered.update((i, i + 1))
            yield dict(kind="joint_reversal", detector="so3_trend", joint=joint,
                       frame=i, start=i-1, end=i+1, value=round(residual, 4), unit=unit,
                       level="review", note="关节单帧偏离局部旋转趋势，数值为相对前后帧最短弧中点的夹角")

    for i in range(1, len(steps)):
        if i in covered or steps[i] < limits[f"{kind}_jump_{unit}"]:
            continue
        # 跳变要比两侧运动明显突兀。首尾只能与一侧比较，两帧短片无参照。
        neighbors = [steps[k] for k in (i - 1, i + 1) if 1 <= k < len(steps)]
        if not neighbors or steps[i] < limits["jump_ratio"] * max(neighbors):
            continue
        if (joint in ("LeftLowerArm", "RightLowerArm", "LeftLowerLeg", "RightLowerLeg")
                and _twist_share(track[i - 1], track[i]) < 0.3
                and steps[i] <= limits["hinge_jump_deg"]):
            continue  # 肘膝快速伸屈可能是有意发力，沿骨骼扭转不放宽。
        yield dict(kind=f"{kind}_jump", joint=joint, frame=i, start=i-1, end=i,
                   value=round(steps[i], 4), unit=unit, level="review",
                   note=("根位移" if root else "关节旋转") + "出现孤立跳变，请检查相邻帧过渡")


def analyze(c: Candidate, *, legacy=False) -> dict:
    """返回可直接导出 JSON 的位置、速率与复查区间。legacy=True 复跑加入局部趋势前的规则。"""
    _validate(c)
    limits = _thresholds(c.fps)
    if not legacy:
        limits.update(trend_error_ratio=0.5, trend_span_max_deg=170)
    poses = []
    palms = {"LeftHand": [], "RightHand": []}
    for i in range(c.frames):
        parts = fk_frame(c, i)
        poses.append({j: pos for j, (_, pos) in parts.items()})
        # 与 pose_goal.palm_now 一致。R15 自然垂臂时左掌朝 +X，右掌朝 -X。
        for hand, sign in (("LeftHand", 1), ("RightHand", -1)):
            palms[hand].append([sign * row[0] for row in parts[hand][0]])
    events = []
    if c.root:
        events.extend(_track_events("LowerTorso", c.root, limits, root=True))
    for joint, track in c.rotations.items():
        events.extend(_track_events(joint, [euler_m(x) for x in track], limits))
    speeds = {}
    for joint in ("LeftHand", "RightHand", *r15.FEET):
        values = [0.0] + [round(math.dist(a[joint], b[joint]) * c.fps, 5)
                          for a, b in zip(poses, poses[1:])]
        speeds[joint] = values
        if joint.endswith("Hand") and max(values) >= limits["hand_peak_stud_s"]:
            i = values.index(max(values))
            events.append(dict(kind="hand_peak", joint=joint, frame=i, start=i-1, end=i,
                               value=values[i], unit="stud/s", level="info",
                               note="手部中心速率峰值，包含根位移，命中时刻需另行核对"))
    events.sort(key=lambda row: (row["frame"], row["level"] != "review", row["joint"], row["kind"]))
    return {"id": c.id, "fps": c.fps, "frames": c.frames, "poses": poses, "speeds": speeds,
            "palms": palms, "events": events, "thresholds": limits, "ground_y": ground_y()}
