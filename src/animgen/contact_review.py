"""先解脚底接触，再按需修手腕。只有两步一起通过才交付，原文件不变。"""
from __future__ import annotations

import hashlib
import html
import json
import tempfile
from dataclasses import asdict, replace
from pathlib import Path

from animgen import dynamic_fix
from animgen.config import load_config
from animgen.datatypes import Candidate, MotionSpec
from animgen.dynamic_review import inspect_motion
from animgen.dynamic_view import render
from animgen.tools import ground_repair, support
from animgen.tools.hard_check import hard_check
from animgen.tools.motion_ops import compute_feet


def _inspect(c, spec, cfg):
    hard = hard_check(replace(c, foot_pos={}), spec, cfg.hard_check, cfg.resolve("library_dir"))
    metrics = support.measure(c, spec, cfg.hard_check)
    replay = inspect_motion(c, spec.palm_holds)
    replay["contact"] = {k: metrics[k] for k in ("feet", "penetration_max", "penetrating_frames", "worst_frame")}
    replay["contact"]["tolerance"] = cfg.hard_check.get("ground_penetration_tol", .05)
    replay["contact"]["margin"] = metrics["balance"]["margin_stud"]
    return dict(hard=asdict(hard), support=metrics, replay=replay)


def _alerts(report):
    return sorted((e["kind"], e["joint"], e["frame"])
                  for e in report["replay"]["events"] if e["level"] == "review")


def assess(before, after):
    """各方案使用同一组验收条件。硬检查忽略的自动支撑段也要逐段检查。"""
    reasons = support.compare(before["support"], after["support"])
    if after["support"]["penetrating_frames"]:
        reasons.append("仍有脚底穿地")
    if not after["hard"]["ok"]:
        reasons.append("整片硬检查未通过")
    if _alerts(after):
        reasons.append("仍有待复核的动态事件")
    return reasons


def neutral(c):
    return MotionSpec(c.id, "review", "", fps=c.fps, frames=c.frames, start_pose=None, end_pose=None)


def plan(c: Candidate, spec: MotionSpec | None, cfg, wrist=False):
    """返回建议版或 None，以及包含失败步骤的证据。wrist 表示明确要求两步都完成。"""
    supplied = spec is not None
    spec = spec or neutral(c)
    if (spec.frames, spec.fps, spec.rig) != (c.frames, c.fps, c.rig):
        raise ValueError("动作与规格的帧数、帧率或骨架不同")
    before = _inspect(c, spec, cfg)
    audit = dict(accepted=False, spec_supplied=supplied, wrist_requested=wrist, before=before,
                 ground=None, wrist=None, after=None, reasons=[])
    reasons = audit["reasons"]
    if not before["support"]["penetrating_frames"]:
        reasons.append("没有超过阈值的穿地，保留原件")
        return None, audit
    if wrist:
        events = _alerts(before)
        if (len(events) != 1 or events[0][0] != "joint_reversal"
                or events[0][1] not in ("LeftHand", "RightHand")):
            reasons.append("两步修复只接受原片有且仅有一处腕部折返的情况")
            return None, audit

    trial, correction = ground_repair.solve(c, spec, cfg.hard_check)
    audit["ground"] = correction
    if trial is None:
        reasons.extend(correction["reasons"] or ["未找到安全的接触修复"])
        return None, audit
    original = c.root or [[0, 0, 0]] * c.frames
    changed = [i for i, (a,b) in enumerate(zip(original, trial.root)) if a[1] != b[1]]
    if (trial.rotations != c.rotations or len(trial.root) != c.frames or not changed
            or changed != correction["changed_frames"]
            or any(a[0] != b[0] or a[2] != b[2] or a[1] > b[1] for a,b in zip(original,trial.root))):
        reasons.append("贴地步骤改动超出记录的根节点垂直范围")
        return None, audit
    if wrist:
        stage = inspect_motion(trial, spec.palm_holds)
        if _alerts({"replay": stage}) != events:
            reasons.append("贴地后待复核事件已变化，停止连修")
            return None, audit
        fixed, detail = dynamic_fix.propose(trial, [], spec, cfg=cfg)
        audit["wrist"] = {k:v for k,v in detail.items() if k not in ("before","after")}
        if fixed is None:
            reasons.extend(detail["reasons"])
        else:
            trial = fixed
    trial.foot_pos = compute_feet(trial)
    after = audit["after"] = _inspect(trial, spec, cfg)
    reasons.extend(assess(before, after))
    audit["accepted"] = not reasons
    return (trial if not reasons else None), audit


def run(cfg, source: Path, out: Path, spec_path: Path | None = None, wrist=False,
        studio_name=None, retry=False, all_edits=False):
    if (retry or all_edits) and not studio_name:
        raise ValueError("实测选项需要指定 Studio 测试副本")
    if studio_name is not None and not studio_name.strip():
        raise ValueError("测试副本名称不能为空")
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise ValueError("请用新的或空的输出目录")
    if any(out.resolve().is_relative_to(conf.resolve("library_dir").resolve()) for conf in (cfg, load_config())):
        raise ValueError("建议版应放在制作库以外")
    raw = source.read_bytes()
    spec_raw = spec_path.read_bytes() if spec_path else None
    try:
        c = Candidate(**json.loads(raw))
        spec = MotionSpec.from_dict(json.loads(spec_raw)) if spec_raw is not None else None
        candidate, audit = plan(c, spec, cfg, wrist)
    except (TypeError, KeyError, IndexError, AttributeError, OverflowError) as exc:
        raise ValueError(f"无效的动作或规格数据，{exc}") from exc
    audit.update(studio=None, all_edits=all_edits, studio_requested=studio_name is not None,
                 source_sha256=hashlib.sha256(raw).hexdigest(),
                 spec_sha256=hashlib.sha256(spec_raw).hexdigest() if spec_raw is not None else None,
                 candidate=None, index=str(out/"index.html"), report=str(out/"report.json"))
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        folder = Path(tmp)
        for attempt in range(2 if retry else 1):
            if not candidate:
                break
            data = json.dumps(candidate.to_dict(), allow_nan=False, ensure_ascii=False).encode()
            path = folder / "candidate.json"
            path.write_bytes(data)
            digest = hashlib.sha256(data).hexdigest()
            audit["trial_sha256"] = digest
            if studio_name:
                from animgen.ground_studio import compare_studio
                frame = audit["before"]["support"]["worst_frame"]
                radius = 3 + attempt
                if all_edits:
                    changed = audit["ground"]["changed_frames"]
                    frame = (min(changed) + max(changed)) // 2
                    radius = max(radius, max(changed)-frame+1+attempt)
                compare_studio(cfg.studio, studio_name, source, path, folder/"studio", frame, radius)
                measured = json.loads((folder/"studio/report.json").read_bytes())
                expected = list(range(max(0, frame-radius), min(c.frames, frame+radius+1)))
                if (measured["source_sha256"] != audit["source_sha256"]
                        or measured["fixed_sha256"] != digest or measured["frame"] != frame
                        or measured["frames"] != expected):
                    raise ValueError("Studio 实测输入或窗口与本次修复不一致")
                audit["studio"] = {k: measured[k] for k in ("frames", "verdict")}
                if not measured["verdict"]["accepted"]:
                    path.unlink()
                    if retry and not attempt:
                        adjusted, info = ground_repair.refine(c, candidate, audit["ground"],
                                                             measured["lift_estimate"], cfg.hard_check)
                        audit["feedback"] = info
                        if adjusted:
                            after = _inspect(adjusted, spec or neutral(c), cfg)
                            info["reasons"].extend(assess(audit["before"], after))
                            if not info["reasons"]:
                                (folder/"studio").rename(folder/"studio-first")
                                audit["first_trial_sha256"] = digest
                                audit["first_studio"] = audit["studio"]
                                audit["after"] = after
                                candidate = adjusted
                                continue
                        audit["reasons"].extend(info["reasons"])
                    audit["accepted"] = False
                    audit["reasons"].extend(measured["verdict"]["reasons"])
                    candidate = None
                    break
            audit.update(candidate=str(out/"candidate.json"), candidate_sha256=digest)
            break
        pages = [audit["before"]["replay"]]
        if audit["after"]:
            replay = audit["after"]["replay"]
            pages.append({**replay, "id": ("建议版 · " if candidate else "已撤回 · ")+replay["id"]})
        status = "保留建议版" if candidate else "未导出建议版"
        note = " · ".join([status, *audit["reasons"]])
        evidence = ('<a style="color:#85edcc" href="studio/summary.md">查看三体型实测窗口</a>'
                    if audit["studio"] else "仅离线检查")
        banner = f'<p><strong>{html.escape(note)}</strong>　{evidence}</p>'
        (folder/"index.html").write_text(render(pages).replace("<main>", "<main>"+banner, 1), encoding="utf-8")
        (folder/"report.json").write_text(json.dumps(audit, ensure_ascii=False, allow_nan=False), encoding="utf-8")
        folder.replace(out)
    result = {k:audit[k] for k in ("accepted","reasons","candidate","index","report","spec_supplied","studio")}
    for k in ("before","after"):
        if audit[k]:
            result[k] = {m:audit[k]["support"][m] for m in
                         ("penetration_max","penetrating_frames","worst_frame","slip_max","root_accel_peak")}
    return result
