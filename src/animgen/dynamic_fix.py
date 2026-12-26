"""只提议修正一次孤立手腕折返。无写回、无自动选定，阈值尚待独立样本标定。"""
from __future__ import annotations

import hashlib
import json
import math
from copy import deepcopy
from dataclasses import asdict, replace
from pathlib import Path

from animgen.config import Config, load_config
from animgen.datatypes import Candidate, MotionSpec
from animgen.dynamic_review import inspect_motion
from animgen.dynamic_view import render
from animgen.tools.evidence import protected_poses
from animgen.tools.hard_check import hard_check
from animgen.tools.mixamo import euler_xyz
from animgen.tools.motion_ops import angle_between, euler_m, m_to_q, q_to_m, slerp
from animgen.tools.timeline import mapped_frame


def _protected(c, spec, hand, frame, holds):
    """保护折返及两侧插值锚点。保持规则已在最终时间轴上，不能二次变速。"""
    for rule in holds:
        if rule["joint"] == hand and rule["start"] <= frame+1 and rule["end"] >= frame-1:
            return "靠近手掌朝向保持区间"
    for lo, hi in spec.contacts.get(hand, []):
        if mapped_frame(c, lo) <= frame+1 and mapped_frame(c, hi) >= frame-1:
            return "靠近手部接触区间"

    protected = set()
    for row in (*spec.keyframes, *spec.vfx, *c.meta.get("markers", [])):
        if not isinstance(row, dict) or type(row.get("frame")) is not int:
            return "无法确定关键帧或特效标记的时间"
        protected.update((row["frame"], mapped_frame(c, row["frame"])))
    try:
        protected.update(protected_poses(c, spec))
    except ValueError as exc:
        return str(exc)
    if any(abs(f-frame) <= 1 for f in protected):
        return "靠近关键姿势或特效标记"
    return None


def _degrees(track, i, j):
    return math.degrees(angle_between(euler_m(track[i]), euler_m(track[j])))


def _eligible(c, spec, report, event, checks):
    hand, f = event["joint"], event["frame"]
    if event["kind"] != "joint_reversal" or hand not in ("LeftHand", "RightHand"):
        return "只处理左右手腕的单帧折返"
    if (event.get("detector") not in (None, "so3_trend")
            or (event["start"], event["end"]) != (f-1, f+1)):
        return "折返检测方式或范围不受支持"
    if not 2 <= f < c.frames-2 or c.fps < 24:
        return "两侧各需两帧参照，采样率至少 24 fps"
    if spec.frames != c.frames or spec.fps != c.fps or spec.rig != c.rig:
        return "动作与 spec 的帧数、帧率或骨架不符"
    protected = _protected(c, spec, hand, f, report["palm_holds"])
    if protected:
        return protected

    # 急停、挥腕和击打有时同样折返。要求相邻四个姿势稳定，手臂及身体没有带动手腕快速运动。
    wrist = c.rotations[hand]
    steps = [_degrees(wrist, f, f+d) for d in (-1, 1)]
    neighbors = max(_degrees(wrist, f+a, f+b) for a, b in ((-2, -1), (-1, 1), (1, 2)))
    checks.update(wrist_steps_deg=steps, neighbor_max_deg=neighbors)
    if min(steps) < 20-1e-7 or max(steps) > 120+1e-7 or neighbors > min(8, min(steps)/4):
        return "折返幅度不在 20–120° 内，或周边手腕姿势不稳定"
    arm = hand.removesuffix("Hand")+"LowerArm"
    poses = report["poses"]
    speed = max(math.dist(poses[i-1][arm], poses[i][arm])*c.fps for i in range(f-1, f+3))
    moving = [arm, arm.replace("Lower", "Upper"), "UpperTorso", "LowerTorso"]
    rate = max((_degrees(c.rotations[j], i-1, i)*c.fps
                for j in moving if j in c.rotations for i in range(f-1, f+3)), default=0)
    checks.update(forearm_max_stud_s=speed, arm_or_torso_max_deg_s=rate)
    if speed > 8 or rate > 300:
        return "邻近手臂或躯干快速运动，需人工判断动作意图"
    return None


def propose(c: Candidate, holds: list, spec: MotionSpec | None = None, *,
            cfg: Config | None = None) -> tuple[Candidate | None, dict]:
    """不修改输入。返回可选建议版和含前后证据、验收项与撤回原因的记录。"""
    if not isinstance(holds, list):
        raise ValueError("palm_holds 应为列表")
    checks = {"has_spec": spec is not None}
    if spec is None:
        spec = MotionSpec(c.id, "review", "", frames=c.frames, fps=c.fps, start_pose=None, end_pose=None)
    rules = [*holds, *[r for r in spec.palm_holds if r not in holds]]
    before = inspect_motion(c, rules)
    result = {"accepted": False, "reasons": [], "checks": checks, "edits": [], "before": before, "after": None}
    alerts = [e for e in before["events"] if e["level"] == "review"]
    checks["review_count_before"] = len(alerts)
    if len(alerts) != 1:
        result["reasons"].append("没有待复核事件" if not alerts else "多处或相邻事件需分开复核")
        return None, result
    event = alerts[0]
    reason = _eligible(c, spec, before, event, checks)
    if reason:
        result["reasons"].append(reason)
        return None, result

    hand, f = event["joint"], event["frame"]
    track = c.rotations[hand]
    left, right = (m_to_q(euler_m(track[i])) for i in (f-1, f+1))
    midpoint = euler_xyz(q_to_m(slerp(left, right, 0.5)))
    trial = deepcopy(c)
    trial.id += "_wrist"
    trial.rotations[hand][f] = midpoint
    result["edits"].append({"joint": hand, "frame": f, "from": track[f], "to": midpoint})
    after = result["after"] = inspect_motion(trial, rules)
    checks["review_count_after"] = sum(e["level"] == "review" for e in after["events"])
    if checks["review_count_after"]:
        result["reasons"].append("仍有动态提示或出现新提示")
    checks["palm_holds_ok"] = not any(rule["missed"] for rule in after["palm_holds"])
    if not checks["palm_holds_ok"]:
        result["reasons"].append("未满足掌心保持要求")
    restored = deepcopy(trial)
    restored.id = c.id
    restored.rotations[hand][f] = track[f]
    checks["only_target_changed"] = restored == c and track[f] != midpoint
    if not checks["only_target_changed"]:
        result["reasons"].append("修改未限定在目标手腕的单帧内")
    # hard_check 会补脚底缓存。对副本重新做 FK，不能信任旧缓存或把补算结果带入交付。
    cfg = cfg or load_config()
    for label, candidate in (("hard_before", c), ("hard_after", trial)):
        checks[label] = asdict(hard_check(replace(candidate, foot_pos={}), spec,
                                          cfg.hard_check, cfg.resolve("library_dir")))
    if not checks["hard_after"]["ok"]:
        def errors(key):
            return [e for e in checks[key]["issues"] if e["severity"] == "error"]

        checks["same_hard_errors"] = errors("hard_before") == errors("hard_after")
        result["reasons"].append("原有硬检查错误仍在，撤回建议" if checks["same_hard_errors"]
                                 else "修正后硬检查错误有变化，撤回建议")
    result["accepted"] = not result["reasons"]
    return (trial if result["accepted"] else None), result


def repair_motion(source: Path, out: Path, holds: list, spec_path: Path | None = None, *,
                  cfg: Config | None = None) -> dict:
    """在独立空目录写入证据。跳过时仅预览原件，撤回时可对照尝试版，只有通过才写候选。"""
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise ValueError("请指定新的或空的返工目录")
    cfg = cfg or load_config()
    if any(out.resolve().is_relative_to(conf.resolve("library_dir").resolve()) for conf in (cfg, load_config())):
        raise ValueError("返工建议应保存在制作库之外")
    raw = source.read_bytes()
    spec_raw = spec_path.read_bytes() if spec_path is not None else None
    try:
        c = Candidate(**json.loads(raw))
        spec = MotionSpec.from_dict(json.loads(spec_raw)) if spec_raw is not None else None
    except (TypeError, ValueError, AttributeError) as exc:
        raise ValueError(f"候选或 spec 文件无效，{exc}") from exc
    try:
        candidate, record = propose(c, holds, spec, cfg=cfg)
    except (TypeError, KeyError, IndexError, AttributeError, OverflowError) as exc:
        raise ValueError(f"候选或约束格式不受支持，{exc}") from exc
    record.update(source_sha256=hashlib.sha256(raw).hexdigest(),
                  spec_sha256=hashlib.sha256(spec_raw).hexdigest() if spec_raw is not None else None,
                  candidate=None, index=str(out/"index.html"), report=str(out/"report.json"))
    reports = [record["before"]]
    if record["after"] is not None:
        reports.append({**record["after"], "id": ("待复核 · " if candidate else "已撤回 · ")+record["after"]["id"]})
    html = render(reports)
    if candidate:
        data = json.dumps(candidate.to_dict(), ensure_ascii=False, allow_nan=False).encode("utf-8")
        record.update(candidate=str(out/"candidate.json"), candidate_sha256=hashlib.sha256(data).hexdigest())
    report = json.dumps(record, ensure_ascii=False, allow_nan=False)
    out.mkdir(parents=True, exist_ok=True)
    (out/"index.html").write_text(html, encoding="utf-8")
    (out/"report.json").write_text(report, encoding="utf-8")
    if candidate:
        (out/"candidate.json").write_bytes(data)
    return {k: v for k, v in record.items() if k not in ("before", "after")}
