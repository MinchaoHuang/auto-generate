"""在本地 Studio 测试场景回读脚部包围盒与实际地面。仅测编辑轨道，不模拟运行时 IK。"""
from __future__ import annotations

import hashlib
import json
import math
import tempfile
import uuid
from copy import deepcopy
from pathlib import Path

from animgen.body_review import BODIES, _FixedStudio, _check_clock, _guard
from animgen.datatypes import Candidate
from animgen.r15 import FEET
from animgen.tools.dynamic import _validate
from animgen.tools.studio import LUAU_DIR

CONTACT = .08
DEPTH_LIMIT = .05


def _load(path):
    raw = Path(path).read_bytes()
    try:
        c = Candidate(**json.loads(raw))
    except (ValueError, TypeError) as exc:
        raise ValueError(f"无效的候选文件 {path}") from exc
    _validate(c)
    return c, hashlib.sha256(raw).hexdigest()


def _prepare(studio, c, session):
    zeros = [[0, 0, 0]] * c.frames
    data = dict(id="Ground_" + session, fps=c.fps, frames=c.frames, loop=False, priority="Action",
                rotations={"LowerTorso": zeros, **c.rotations}, root=c.root or zeros)
    payload = json.dumps(data, allow_nan=False, separators=(",", ":"))
    key = "AnimgenGround_" + session
    studio._scope = f"local _G = _G.{key} "
    return (f"_G.{key} = {{}}\n{studio._scope}\nlocal sessionId = '{session}'\n"
            f"local clip = game:GetService('HttpService'):JSONDecode([==[{payload}]==])\n"
            f"local __R15Hierarchy = {studio._module('R15Hierarchy')}\n"
            f"local build = {studio._module('BuildKeyframeSequence')}\n"
            f"local play = {studio._module('PlayAndCapture')}\n"
            + (LUAU_DIR / "GroundReadback.luau").read_text(encoding="utf-8"))


def _height(row):
    if not all(type(row[k]) in (int, float) and math.isfinite(row[k])
               for k in ("x", "z", "bottom", "ground")):
        raise ValueError("脚底位置或地面读数异常")
    row["height"] = row["bottom"] - row["ground"]
    row["depth"] = max(0, -row["height"])


def _samples(studio, targets):
    guard = studio._capture_guard()
    if len(targets) <= 9:
        for t in targets:
            pos = studio._seek(t)
            point = json.loads(studio.mcp.luau(guard + "return _G.sample()"))
            if abs(pos-point["time_s"]) > .0001:
                raise ValueError("定位后轨道时钟发生变化")
            yield point
        return
    # 长窗口每次往返最多读六帧。仍在每次定位后等待两个渲染步，逐点验时。
    for start in range(0, len(targets), 6):
        group = targets[start:start+6]
        sequence = ",".join(map(str, group))
        code = (f"local samples = {{}} for _,t in ipairs({{{sequence}}}) do "
                f"do {guard}_G.AnimgenP.seek(t) end task.wait() task.wait() "
                f"do {guard} table.insert(samples, _G.sample()) end end "
                "return game:GetService('HttpService'):JSONEncode(samples)")
        points = json.loads(studio.mcp.luau(code))
        if not isinstance(points, list) or len(points) != len(group):
            raise ValueError("Studio 批量回读帧数不符")
        # _G.sample() 返回单帧 JSON 字符串，外层数组只负责批量传输。
        for raw in points:
            if not isinstance(raw, str):
                raise ValueError("Studio 回读格式异常")
            yield json.loads(raw)


def _measure(studio, c, frames):
    session = uuid.uuid4().hex
    mcp = studio.mcp
    times = [f/c.fps for f in frames]
    result = {}
    try:
        if mcp.luau(_prepare(studio, c, session), timeout=180).strip() != "ok":
            raise RuntimeError("无法初始化脚底读数")
        for i, body in enumerate(BODIES):
            studio._session = session + body
            row = json.loads(mcp.luau(studio._scope + f"return _G.setup('{body}', {i})"))
            for foot in FEET:
                _height(row["rest"][foot])
            row.update(requested_s=times, track_s=[], samples=[])
            targets = [min(t, max(0, row["length_s"]-.001)) for t in times]
            for f, point in zip(frames, _samples(studio, targets), strict=True):
                row["track_s"].append(point["time_s"])
                point["frame"] = f
                for foot in FEET:
                    _height(point[foot])
                row["samples"].append(point)
            row["errors_ms"] = _check_clock(body, row, times, (c.frames-1)/c.fps)
            result[body] = row
    finally:
        key = "AnimgenGround_" + session
        mcp.luau(f"local s = _G.{key} if s and s.temps then s.temps:Destroy() end "
                 f"_G.{key} = nil return 'ok'")
    return result


def _summary(before, after, fps):
    if math.dist(before["root"], after["root"]) > .001:
        raise ValueError("前后克隆的根位置不一致")
    for foot in FEET:
        a, b = before["rest"][foot], after["rest"][foot]
        if (math.dist(a["size"], b["size"]) > .001 or abs(a["height"]-b["height"]) > .001
                or abs(a["ground"]-b["ground"]) > .001):
            raise ValueError("前后克隆的体型或地面不一致")
    # 同一只脚，前后两版相同的连续近地帧对。抬高脚不能靠减少分母把滑速变成零。
    common = []
    for foot in FEET:
        for i in range(1, len(before["samples"])):
            if all(v["samples"][j][foot]["height"] <= CONTACT
                   for v in (before, after) for j in (i-1, i)):
                common.append((foot, i))

    def metrics(row):
        samples = row["samples"]
        values = [p[foot]["height"] for p in samples for foot in FEET]
        speeds = []
        for foot, i in common:
            prev, cur = samples[i-1][foot], samples[i][foot]
            speed = math.hypot(cur["x"]-prev["x"], cur["z"]-prev["z"]) * fps
            cur["paired_slip"] = speed
            speeds.append(speed)
        return dict(min_height=min(values), max_depth=max(0, -min(values)),
                    max_slip=max(speeds, default=None), near_frames=sum(h <= CONTACT for h in values),
                    max_both_clearance=max(min(p[f]["height"] for f in FEET) for p in samples))

    a, b = metrics(before), metrics(after)
    delta = {k: b[k]-v if v is not None else None for k, v in a.items()}
    return dict(before=a, after=b, delta=delta, common_pairs=len(common))


def _lift_estimate(frames, heights):
    """按原片各体型最低脚估算统一上移的交集。这里不参与实测判定。"""
    rows = []
    for i, f in enumerate(frames):
        limits = {}
        for body in BODIES:
            h = heights[body][i]
            # 原有腾空没有近地要求。原先有支撑的体型至少留一只脚贴近地面。
            limits[body] = dict(min_lift=max(0, -DEPTH_LIMIT-h),
                                max_lift=CONTACT-h if h <= CONTACT else None)
        lo = max(v["min_lift"] for v in limits.values())
        hi = min((v["max_lift"] for v in limits.values() if v["max_lift"] is not None), default=None)
        rows.append(dict(frame=f, min_lift=lo, max_lift=hi, feasible=hi is None or lo <= hi+1e-9,
                         per_body=limits))
    return dict(assumption="从原片估算，假设各体型脚底与根部等量上移，忽略缩放、IK 和关节变化。"
                           "仅供诊断，不参与实测验收。", frames=rows,
                infeasible_frames=[row["frame"] for row in rows if not row["feasible"]])


def annotate(report: dict) -> dict:
    """按已保存的同帧读数重新验收，保留原始报告。仅判定此窗口的穿地与支撑。"""
    data = deepcopy(report)
    frames = data["frames"]
    fps = data["fps"]
    if (data.get("mode") != "edit" or len(frames) < 2
            or any(type(f) is not int or f < 0 for f in frames)
            or any(b != a+1 for a, b in zip(frames, frames[1:]))
            or type(fps) not in (int, float) or not math.isfinite(fps) or fps <= 0):
        raise ValueError("需要连续的编辑模式实测窗口")
    times = [f/fps for f in frames]
    reasons, results, heights, pairs = [], {}, {}, {}
    max_error = 0
    for body in BODIES:
        rows = [data[key][body] for key in ("before", "after")]
        levels = []
        for row in rows:
            points = row["samples"]
            if [p["frame"] for p in points] != frames:
                raise ValueError(f"{body} 实测帧号不匹配")
            measured = [p["time_s"] for p in points]
            if measured != row["track_s"] or not math.isfinite(row["length_s"]) or row["length_s"] < times[-1]-.002:
                raise ValueError(f"{body} 实测时钟与轨道不匹配")
            row["errors_ms"] = _check_clock(body, row, times, data["before"][BODIES[0]]["length_s"])
            max_error = max(max_error, *(abs(t) for t in row["errors_ms"]))
            for p in points:
                for foot in FEET:
                    _height(p[foot])
                    p[foot].pop("paired_slip", None)
            # 修正底面与地面相减时产生的末位浮点误差，等于阈值的读数算通过。
            levels.append([round(min(p[foot]["height"] for foot in FEET), 9) for p in points])
        pairs[body] = _summary(*rows, fps)
        before, after = levels
        heights[body] = before
        lost = [f for f, a, b in zip(frames, before, after) if a <= CONTACT < b]
        old = [f for f, h in zip(frames, before) if h < -DEPTH_LIMIT]
        residual = [f for f, h in zip(frames, after) if h < -DEPTH_LIMIT]
        errors = []
        if lost:
            errors.append(f"原有近地支撑丢失，帧 {', '.join(map(str, lost))}")
        if residual:
            errors.append(f"改版穿地超过 {DEPTH_LIMIT} stud，帧 {', '.join(map(str, residual))}")
        reasons.extend(f"{body} {msg}" for msg in errors)
        results[body] = dict(accepted=not errors, reasons=errors, lost_support_frames=lost,
                             original_depth_frames=old, residual_depth_frames=residual,
                             new_depth_frames=[f for f in residual if f not in old],
                             resolved_depth_frames=[f for f in old if f not in residual])
    data.update(summary=pairs, max_error_ms=max_error, near_threshold_stud=CONTACT,
                depth_limit_stud=DEPTH_LIMIT, lift_estimate=_lift_estimate(frames, heights),
                verdict=dict(accepted=not reasons, reasons=reasons, per_body=results))
    return data


def _markdown(summary):
    def number(x):
        return f"{x:.5f}" if x is not None else "无共同帧对"

    verdict = summary["verdict"]
    status = "通过" if verdict["accepted"] else "未通过"
    lines = ["# 三体型脚底回读", "", f"**窗口验收{status}**。改版穿地不得超过 {DEPTH_LIMIT} stud，"
             f"原片有脚近地的帧，改版须至少有一只脚底高度不超过 {CONTACT} stud。"
             "滑速和抬升估计仅供参考。", "",
             *["- " + reason for reason in verdict["reasons"]], "",
             f"编辑模式第 {summary['frames'][0]}–{summary['frames'][-1]} 帧，"
             f"最大时间误差 {summary['max_error_ms']:.4f} ms。表中数值按原版 → 改版排列。", "",
             "| 体型 | 最低高度 (stud) | 最大穿地深度 (stud) | 最大近地滑速 (stud/s) | 共同帧对 |",
             "| --- | ---: | ---: | ---: | ---: |"]
    for body, pair in summary["summary"].items():
        cols = [" → ".join(number(pair[k][metric]) for k in ("before", "after"))
                for metric in ("min_height", "max_depth", "max_slip")]
        lines.append(f"| {body} | " + " | ".join(cols) + f" | {pair['common_pairs']} |")
    lines.extend(["", "| 体型 | 原版超限帧 | 改版超限帧 | 丢失支撑帧 | 结果 |",
                  "| --- | --- | --- | --- | --- |"])
    for body, row in verdict["per_body"].items():
        fields = [", ".join(map(str, row[k])) or "无"
                  for k in ("original_depth_frames", "residual_depth_frames", "lost_support_frames")]
        lines.append(f"| {body} | " + " | ".join(fields) + (" | 通过 |" if row["accepted"] else " | 未通过 |"))
    estimate = summary["lift_estimate"]
    lines.extend(["", "## 三体型能否共用一次抬升", "", estimate["assumption"], "",
                  "| 帧 | 抬升下限 (stud) | 抬升上限 (stud) | 交集 |", "| --- | ---: | ---: | --- |"])
    for entry in estimate["frames"]:
        hi = number(entry["max_lift"]) if entry["max_lift"] is not None else "无上限"
        lines.append(f"| {entry['frame']} | {number(entry['min_lift'])} | {hi} | "
                     + ("有 |" if entry["feasible"] else "无 |"))
    lines.extend(["", "脚底取实际脚部件旋转包围盒最低点与射线地面的垂直差，负值表示穿地。"
                  f"近地滑速取两版同脚相邻两帧高度均不超过 {CONTACT} stud 时的中心水平速度，"
                  "按候选帧率计算。迈步和转脚也可能产生水平速度，不能据此直接判定脚滑。"
                  "未测网格表面、运行时 IK 或玩家移动。详见 [逐帧数据](report.json)。"])
    return "\n".join(lines) + "\n"


def compare_studio(settings: dict, name: str, source: Path, fixed: Path, out: Path,
                   frame: int, radius: int = 3) -> dict:
    out = Path(out).resolve()
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise ValueError("请指定新的或空的评审目录")
    name = name or settings.get("studio_name")
    if settings.get("client") != "mcp" or not name or Path(name).name != name:
        raise ValueError("需要指定未发布的本地测试副本，不支持模拟实测")
    name = name.removesuffix(".rbxl").removesuffix(".rbxlx")
    if not name.strip():
        raise ValueError("测试副本名称不能为空")
    a, sha_a = _load(source)
    b, sha_b = _load(fixed)
    if (a.frames != b.frames or a.fps != b.fps or a.frames < 2 or type(frame) is not int
            or not 0 <= frame < a.frames or type(radius) is not int or radius < 1):
        raise ValueError("前后帧率与帧数需要相同，窗口中心不可越界，半径为正整数")
    frames = list(range(max(0, frame-radius), min(a.frames, frame+radius+1)))
    studio = _FixedStudio({**settings, "studio_name": name, "allowed_place_ids": []})
    mcp = studio.mcp
    try:
        _guard(mcp, name)
        before = _measure(studio, a, frames)
        _guard(mcp, name)
        after = _measure(studio, b, frames)
    finally:
        mcp.close()
    report = annotate(dict(mode="edit", frame=frame, frames=frames, fps=a.fps, before=before, after=after,
                           source_sha256=sha_a, fixed_sha256=sha_b, source_id=a.id, fixed_id=b.id))
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        folder = Path(tmp)
        (folder / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2,
                                                        allow_nan=False), encoding="utf-8")
        (folder / "summary.md").write_text(_markdown(report), encoding="utf-8")
        folder.replace(out)
    summary = {k: report[k] for k in ("mode", "frame", "frames", "max_error_ms", "summary", "verdict")}
    return dict(**summary, report=str(out / "report.json"), markdown=str(out / "summary.md"))
