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


HINGE_JOINTS = ("LeftLowerArm", "RightLowerArm", "LeftLowerLeg", "RightLowerLeg")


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


def _loop_checks(cand: Candidate, spec: MotionSpec, th: dict[str, Any], metrics: dict[str, float]) -> list[Issue]:
    """循环动作（tools/loop.py 做过的）：周期找没找到、首尾对不对得上、接缝有没有额外的抖动、走没走歪。"""
    out: list[Issue] = []
    lp = cand.meta.get("loop")
    last = cand.frames - 1
    if not lp:
        # 不是 loop.py 做的（老候选）：只比首尾姿势
        d = _pose_dist(_pose_at(cand, 0), _pose_at(cand, last))
        metrics["loop_seam"] = round(d, 4)
        if d > th.get("loop_seam_tol", 0.1):
            out.append(Issue("loop_seam", [0, last], f"首尾姿势差 {d:.3f}"))
        return out
    if "error" in lp:
        return [Issue("loop_seam", [0, last], f"没找到循环周期：{lp['error']}")]
    metrics["loop_period_s"] = lp["period_s"]
    metrics["loop_speed"] = lp["speed"]
    metrics["loop_match_rad"] = lp["match_pose_rad"]
    metrics["loop_seam_extra_deg"] = lp.get("seam_extra_deg", lp.get("seam_deg", 0.0))
    # 待机这类原地循环，周期里几乎不动的话首尾当然对得上，但放进游戏就是一尊雕像
    from animgen.tools.loop import _qangle, _quats
    qs = _quats(cand)
    motion = max((math.degrees(_qangle(q[0], q[f])) for q in qs.values() for f in range(last)), default=0.0)
    metrics["loop_motion_deg"] = round(motion, 2)
    if motion < th.get("loop_min_motion_deg", 3.0):
        out.append(Issue("stiff", [0, last], f"整个周期里动得最多的关节也只转了 {motion:.1f}°，看起来像定住了", "warn"))
    # 首尾完全相同是构造出来的；真正要看的是切点处原动作首尾差多少（被线性摊开了，差得多会让整段看起来在漂）
    if lp["match_pose_rad"] > th.get("loop_seam_tol", 0.1):
        out.append(Issue("loop_seam", [0, last],
                         f"找到的周期首尾差 {math.degrees(lp['match_pose_rad']):.1f}°（源帧 {lp['window']}），摊开后整段会漂"))
    jt = th.get("loop_seam_jerk_deg", 6.0)
    if lp.get("seam_ref") == "self":  # 动作程序没有原动作可比，参照是循环自己的其余部分：左右不对称的步子能到 12，先提醒，明显急转才拦
        if metrics["loop_seam_extra_deg"] > jt:
            hard = metrics["loop_seam_extra_deg"] > th.get("loop_self_seam_deg", 18.0)
            out.append(Issue("loop_seam", [last - 1, last],
                             f"接缝处 {lp['seam_worst_joint']} 比这个循环其余部分多出 {metrics['loop_seam_extra_deg']:.1f}°/帧² 的角加速度，"
                             f"接回第 0 帧时会{'急转' if hard else '抽一下'}：让最后几帧的值慢慢走回第 0 帧", "error" if hard else "warn"))
    elif metrics["loop_seam_extra_deg"] > jt:
        out.append(Issue("loop_seam", [0, min(3, last)],
                         f"接缝处 {lp.get('seam_worst_joint', '')} 比原动作多出 {metrics['loop_seam_extra_deg']:.1f}°/帧² 的角加速度，"
                         f"循环时会抽一下"))
    if lp.get("in_place") and lp["speed"] > 0.5 and abs(lp.get("heading_deg", 0.0)) > th.get("loop_heading_deg", 20):
        out.append(Issue("loop_seam", [0, last], f"移动方向偏离正前方 {lp['heading_deg']:.0f}°（斜着走），"
                                                f"Humanoid 往前推时会像在侧滑", "warn"))
    return out


def _pivot_pos(cand: Candidate, foot: str, pos: list[list[float]]) -> list[list[float]]:
    """以前脚掌为轴拧脚的帧段里，脚中心本来就要绕圈，滑没滑看前脚掌：把这几帧的位移换成前脚掌的位移。"""
    spans = (cand.meta.get("pivot") or {}).get(foot)
    if not spans:
        return pos
    from animgen import r15
    from animgen.tools.motion_ops import ball, fk_frame

    out = [list(pos[0])]
    for f in range(1, len(pos)):
        a, b = pos[f - 1], pos[f]
        if any(s < f <= e for s, e in spans):
            a, b = (ball(*fk_frame(cand, k)[foot], r15.PART_SIZES[foot]) for k in (f - 1, f))
        out.append([out[-1][0] + b[0] - a[0], pos[f][1], out[-1][2] + b[2] - a[2]])
    return out


def hard_check(cand: Candidate, spec: MotionSpec, th: dict[str, Any], library_dir: Path) -> CheckResult:
    issues: list[Issue] = []
    metrics: dict[str, float] = {}

    bad = r15.validate_joint_names(cand.rotations)
    if bad:
        issues.append(Issue("rig", [], f"非 R15 关节：{bad}"))

    lp = cand.meta.get("loop") if spec.loop else None
    if lp is not None:
        pass  # 循环动作的长度由找到的周期决定，在下面的循环检查里看
    elif cand.frames != spec.frames:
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

    from animgen.tools.motion_ops import fk_frame, ground_y, part_lowest_y, true_spans

    frames_fk = [fk_frame(cand, f) for f in range(cand.frames)]
    pen_tol = th.get("ground_penetration_tol", 0.05)
    for foot, pos in cand.foot_pos.items():
        bad_f = [f for f, p in enumerate(pos) if p[1] < -pen_tol]
        lowest = min(p[1] for p in pos)
        metrics[f"lowest_{foot}"] = round(lowest, 4)
        if bad_f:
            issues.append(Issue("ground_penetration", [bad_f[0], bad_f[-1]],
                                f"{foot} 有 {len(bad_f)} 帧穿地，最深 {-lowest:.3f} stud"))

    # 手、头穿地（跪地撑手、倒地时容易发生）：只提醒。ground_fix 只看脚，抬根节点会让脚悬空
    limb_tol = th.get("limb_penetration_tol", 0.25)
    ground = ground_y()
    for part in ("LeftHand", "RightHand", "Head"):
        low = [part_lowest_y(*fr[part], r15.PART_SIZES[part]) - ground for fr in frames_fk]
        bad_f = [f for f, y in enumerate(low) if y < -limb_tol]
        if bad_f:
            issues.append(Issue("limb_penetration", [bad_f[0], bad_f[-1]],
                                f"{part} 有 {len(bad_f)} 帧穿地，最深 {-min(low):.2f} stud（定格段把同一 keypose 每 5 帧重复一次）", "warn"))

    from animgen.tools import airborne, bodies

    air_low = [airborne.lowest(p) for p in frames_fk]
    air_rows = airborne.check(frames_fk, cand.fps, air_low)
    for i, r in enumerate(air_rows):
        metrics.update({f"air{i}_{k}": r[k] for k in ("gravity", "off_arc", "stall")})
        if airborne.floaty(r):
            a, b = r["frames"]
            slow = f"，第 {r['stall_at']} 帧附近下落中途慢了 {r['stall']} stud/s" if r["stall"] > airborne.STALL else ""
            fix = f"：动作程序加 \"air\": [[{max(0, a - 1)}, {min(cand.frames - 1, b + 1)}]] 让高度按重力算" if cand.source == "program" else ""
            issues.append(Issue("air_arc", [a, b], f"腾空 {r['seconds']} 秒，重心没走抛物线（最多偏 {r['off_arc']} stud，在第 {r['off_at']} 帧{slow}），"
                                                   f"播放时会像被吊着{fix}。有意悬浮的不用管", "warn"))
    if air_rows and not any(airborne.floaty(r) for r in air_rows):  # 参考体型没事，换到真人体型上再看下落有没有被托一下
        for body in bodies.NAMES:
            for r in airborne.check(bodies.fit(cand, body), cand.fps, air_low, bodies.load(body)["sizes"]):
                if r["stall"] > airborne.STALL:
                    issues.append(Issue("air_arc", r["frames"], f"{body} 体型在第 {r['stall_at']} 帧附近下落中途慢了 {r['stall']} stud/s，"
                                                                "参考体型没有：按体型贴地或接触对齐把人抬了一下", "warn"))

    slide_tol = th.get("foot_slide_tol", 0.05)
    contact_h = th.get("contact_height", 0.08)
    feet_xyz = cand.foot_pos
    loop_contacts = None
    if lp and "error" not in lp:
        # 原地循环：把去掉的匀速平移加回来，等于游戏里按自然速度推着走时脚在世界里的位置，站立脚应该不动
        from animgen.tools.loop import contact_spans as loop_spans, world_feet

        feet_xyz = world_feet(cand)
        if lp.get("contacts"):
            loop_contacts = {k: loop_spans(v) for k, v in lp["contacts"].items()}
    # 目标点写法知道脚什么时候真的踩住（迈步、自由发挥的段不算）：spec 手写的接触段常把迈步也圈进去，
    # 只有两者重叠的部分按错误查，其余按自动识别的接触段提醒（考试的扫堂腿、落雷曾因此 12 个候选全被拦下）
    planted = cand.meta.get("planted") or {}
    for foot, pos in feet_xyz.items():
        pos = _pivot_pos(cand, foot, pos)
        spans = contact_spans(cand, spec, foot) or (loop_contacts or {}).get(foot)
        rows = [(a, b, spans is None) for a, b in (auto_contacts(pos, contact_h) if spans is None else spans)]
        if spans is not None and loop_contacts is None and foot in planted:
            rows = [(max(a, c), min(b, d), False) for a, b in spans for c, d in planted[foot] if min(b, d) > max(a, c)]
            free = [any(a <= f <= b for a, b in spans) and not any(c <= f <= d for c, d in planted[foot]) for f in range(len(pos))]
            on = [free[f] and pos[f][1] < contact_h for f in range(len(pos))]
            rows += [(a, b, True) for a, b in true_spans(on) if b - a >= 3]
        for a, b, auto in rows:
            b = min(b, len(pos) - 1)
            worst, worst_f = 0.0, a
            for f in range(a + 1, b + 1):
                dx = math.hypot(pos[f][0] - pos[f - 1][0], pos[f][2] - pos[f - 1][2])
                if dx > worst:
                    worst, worst_f = dx, f
            metrics[f"slide_{foot}_{a}_{b}"] = round(worst, 4)
            # 累计位移更能反映脚滑，单帧阈值乘以段长做近似
            total = math.hypot(pos[b][0] - pos[a][0], pos[b][2] - pos[a][2])
            # 循环走跑的站立段由生成模型的触地标记给出，整段 10–20 帧，脚跟到脚尖的滚动本身就有几厘米位移，按整段绝对量算
            lim = th.get("loop_foot_slide_tol", 0.2) if loop_contacts else slide_tol * max(1, (b - a) / 10)
            if total > lim:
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
            if j in HINGE_JOINTS and _twist_share(m0, m1) < 0.3:
                tol = hinge_tol
            if d > tol and (over is None or d / tol > over[0]):
                over = (d / tol, d, j, f)
    metrics["max_joint_step_deg"] = round(math.degrees(worst_flip[0]), 1)
    if over is not None:
        worst_flip = (over[1], over[2], over[3])
        issues.append(Issue("joint_flip", [worst_flip[2] - 1, worst_flip[2]],
                            f"{worst_flip[1]} 单帧转了 {math.degrees(worst_flip[0]):.0f}°"))

    from animgen.tools.protect import broken

    for k in broken(cand):
        fr = [k["frames"][0], k["frames"][-1]]
        what = "双臂没有交叉（手没越过身体中线）" if k["part"] == "hands_cross" else f"离写的位置最远 {k['off']} stud（第 {k['at']} 帧，容差 {k['tol']}）"
        issues.append(Issue("keep", fr, f"标了要保住的 {k['part']}{'（' + k['why'] + '）' if k['why'] else ''}有 {len(k['frames'])} 帧没保住：{what}"))
    for k in cand.meta.get("keep") or []:
        if k.get("short"):
            issues.append(Issue("keep", [k["short"][1]] * 2, f"标了要保住的 {k['part']} 写得比手脚能到的远 {k['short'][0]} stud，保住的是能到的最远处", "warn"))
    for s, (deep, f) in (cand.meta.get("keep_depth") or {}).items():
        issues.append(Issue("keep", [f, f], f"{s} 手的位置按 keep 保住了，但手臂还压进身体或地面 {deep} stud：把目标往外挪，或放宽 keep", "warn"))

    if spec.loop:
        issues += _loop_checks(cand, spec, th, metrics)

    ok = not any(i.severity == "error" for i in issues)
    return CheckResult(candidate_id=cand.id, ok=ok, issues=issues, metrics=metrics)
