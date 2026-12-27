"""显式局部编辑。先验证再生成新候选，不覆盖母版、预览、排名或当前选定。"""
from __future__ import annotations

import hashlib
import json
import math
import re

from animgen import r15
from animgen.edit_report import write_review
from animgen.config import Config
from animgen.datatypes import Candidate, MotionSpec
from animgen.steps import _dump
from animgen.tools.local_edit import Edit, apply, change_deg, preserved, score, solve_chain
from animgen.tools.motion_ops import angle_between, euler_m
from animgen.tools.studio import LUAU_DIR, MCPStudio, client_kind


def _measure(mcp, c, edit, bodies):
    data = {"id": c.id, "fps": c.fps, "frames": c.frames, "rotations": c.rotations, "root": c.root, "loop": False}
    probe = dict(bodies=bodies, chain=edit.chain, parts=[r15.PARENT[edit.chain[0]], *edit.chain],
                 first=edit.window[0], last=edit.window[1])
    payload = json.dumps([data, probe], separators=(",", ":"), allow_nan=False)
    code = ("assert(game.PlaceId == 0 and not game:GetService('RunService'):IsRunning() "
            "and workspace:FindFirstChild('AnimgenTestRigs'))\n"
            f"local __R15Hierarchy = {MCPStudio._module('R15Hierarchy')}\n"
            f"local build = {MCPStudio._module('BuildKeyframeSequence')}\n"
            f"local clip, probe = table.unpack(game:GetService('HttpService'):JSONDecode([==[{payload}]==]))\n"
            + (LUAU_DIR/"MeasureEdit.luau").read_text())
    rows = json.loads(mcp.luau(code))
    for body in bodies:
        samples = rows[body]["samples"]
        if [p["frame"] for p in samples] != list(range(probe["first"], probe["last"]+1)):
            raise ValueError(f"{body} 实测帧不全")
    return rows


def _parts(data):
    return {s["frame"]: {part: ([v[3:6], v[6:9], v[9:12]], v[:3]) for part, v in s["parts"].items()}
            for s in data["samples"]}


def _adapt(mcp, parent, child, name, edit, first, shared, limits):
    """用该体型实测的局部关节枢轴解算，二次回读后再决定是否保留。"""
    joint = edit.joint
    plant = edit.op == "plant"
    hold = range(edit.hold[0], edit.hold[1]+1)

    def positions(parts):
        return [parts[f][joint][1] for f in hold]

    original = _parts(first)
    goal = edit.goal(positions(original))
    metric = "travel" if plant else "max_error"
    before = score(positions(original), goal, plant)
    after = score(positions(_parts(shared)), goal, plant)
    result = {"before":before, "shared":after, "metric":metric, "goal":goal, "verified":False,
              "track_s": {"before": [p["time"] for p in first["samples"]],
                          "shared": [p["time"] for p in shared["samples"]]},
              "shared_improved":after[metric] < before[metric]-1e-5, "offsets":first["offsets"],
              "points":{"before":positions(original), "shared":positions(_parts(shared))}}

    def reject(reason):
        result["reason"] = reason
        return result, None

    variant, gaps = solve_chain(parent, edit, f"{child.id}_{name}", original, goal, first["offsets"])
    if gaps:
        result["unreachable"] = gaps
        return reject("当前体型不可达")
    result["max_change_deg"] = change_deg(parent, variant, edit)
    if result["max_change_deg"] > 35 or not preserved(parent, variant, edit):
        return reject("改动超过范围")
    lo, hi = edit.window
    # 体型专用版本不沿用默认 FK 脚底缓存。这里保守使用统一的单帧上限。
    step = max(math.degrees(angle_between(euler_m(variant.rotations[j][f-1]), euler_m(variant.rotations[j][f])))
               for f in range(lo+1, hi+1) for j in edit.chain)
    result["max_step_deg"] = step
    if step > limits.get("joint_flip_deg", 45):
        return reject("体型专用版本单帧转角超限")
    observed = _measure(mcp, variant, edit, [name])[name]
    result["track_s"]["adapted"] = [p["time"] for p in observed["samples"]]
    actual = _parts(observed)
    result["points"]["adapted"] = positions(actual)
    result["adapted"] = score(positions(actual), goal, plant)
    angle = max(math.degrees(angle_between(original[f][joint][0], actual[f][joint][0])) for f in actual)
    height = max(abs(original[f][joint][1][1]-actual[f][joint][1][1]) for f in actual)
    result["orientation_deg"] = angle
    if plant:
        result["foot_center_height_delta"] = height
    if angle > .1 or (plant and height > .001):
        return reject("实测端部朝向或脚部高度改变")
    if result["adapted"][metric] >= before[metric] or result["adapted"]["max_error"] > .005:
        return reject("实测未改善或误差超过 0.005 stud")
    variant.meta["test_body"] = name
    result.update(verified=True, candidate=variant.id)
    return result, variant


def compare(cfg, parent, child, edit, bodies, folder):
    if client_kind(cfg.studio) != "mcp" or not cfg.studio.get("studio_name"):
        raise ValueError("测量需指定 studio.client = mcp 和测试副本 studio_name")
    if not bodies or any(not re.fullmatch(r"[A-Za-z0-9_]+", b) for b in bodies):
        raise ValueError("需要有效的测试体型")
    mcp = MCPStudio({**cfg.studio, "allowed_place_ids": []}).mcp
    rows = {}
    try:
        first, shared = (_measure(mcp, c, edit, bodies) for c in (parent, child))
        for name in bodies:
            rows[name], variant = _adapt(mcp, parent, child, name, edit, first[name], shared[name], cfg.hard_check)
            if variant:
                key = hashlib.sha256(json.dumps(variant.rotations, sort_keys=True).encode()).hexdigest()[:10]
                variant.id += "_" + key
                rows[name]["candidate"] = variant.id
                path = folder/"bodies"/f"{variant.id}.json"
                _dump(path, variant.to_dict())
                rows[name]["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    finally:
        mcp.close()
    return rows


def run(cfg: Config, clip: str, cid: str, edit: Edit, studio: bool = False) -> dict:
    if not all(re.fullmatch(r"[a-zA-Z0-9_-]+", x) for x in (clip, cid)):
        raise ValueError("clip 与候选名称只能含字母、数字、下划线和短横线")
    folder = cfg.resolve("out_dir")/clip
    source = (folder/"candidates"/f"{cid}.json").read_bytes()
    parent = Candidate(**json.loads(source))
    spec = MotionSpec.from_dict(json.loads((folder/"preview.json").read_text())["spec"])
    if spec.clip != clip or parent.id != cid or parent.fps != spec.fps or parent.frames != spec.frames:
        raise ValueError("候选标识、帧率或长度与预览规格不一致")
    digest = hashlib.sha256(source).hexdigest()
    request = json.dumps([digest, spec.to_dict(), vars(edit), cfg.hard_check], sort_keys=True, allow_nan=False)
    key = hashlib.sha256(request.encode()).hexdigest()[:12]
    new_id = f"{cid}_{edit.op}_{key}"
    path = folder/"edits"/new_id
    child, report = apply(parent, edit, new_id, spec, cfg.hard_check, cfg.resolve("library_dir"))
    report.update(parent_sha256=digest, candidate=child.id if child else None, studio=None)
    if studio and child:
        report["studio"] = compare(cfg, parent, child, edit, spec.test_bodies, path)
        report["fk_accepted"] = report["accepted"]
        failed = [body for body, row in report["studio"].items() if not row["verified"]]
        if failed:
            report.update(accepted=False, reason="体型复测未通过 " + ", ".join(failed))
    # 未进行 Studio 测量的结果不得覆盖同一请求已记录的实测证据。
    file = path/("studio.json" if studio and child else "report.json")
    report["scope"] = "studio_variants" if report["studio"] else "default_fk"
    if child and not studio:
        child_file = folder/"candidates"/f"{child.id}.json"
        if child_file.exists() and json.loads(child_file.read_text()) != json.loads(json.dumps(child.to_dict())):
            raise ValueError(f"同名候选内容不同，拒绝覆盖 {child_file}")
        if not child_file.exists():
            _dump(child_file, child.to_dict())
        report["child_sha256"] = hashlib.sha256(child_file.read_bytes()).hexdigest()
    if studio or not report["accepted"]:
        report["candidate"] = None
    variants = {name: str(path/"bodies"/(row["candidate"]+".json"))
                for name, row in (report["studio"] or {}).items() if row["verified"]}
    _dump(file, report)
    write_review(file.with_suffix(".html"), report)
    return {"report": str(file), "review": str(file.with_suffix(".html")), "scope": report["scope"],
            "variants": variants, **{key: report[key] for key in ("accepted","fk_accepted","reason","candidate","before","after",
            "max_change_deg","preserved") if key in report},
            "studio_verified": {name: data["verified"] for name, data in (report["studio"] or {}).items()}}
