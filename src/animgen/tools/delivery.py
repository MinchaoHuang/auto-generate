"""核对本次选定、导出和 marker 证据。只报告已检查的范围，画面仍需评审。"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

from animgen.vfx_recipes import expand


TRAVEL_MIN = 0.3  # stud：骨盆水平偏移一直小于它就当原地动作，不导出位移


def loop_info(meta: dict) -> dict | None:
    """给播放器的循环信息；不是循环动作（或没找到接缝）时返回 None。"""
    lp = meta.get("loop") or {}
    if not lp or "error" in lp:
        return None
    return {"period_s": lp["period_s"], "natural_speed": lp["speed"], "in_place": lp.get("in_place", True)}


def travel_path(cand: dict) -> list[list[float]] | None:
    """每帧骨盆的水平位移 [x, z]（HumanoidRootPart 坐标系，stud），AnimgenPlayer 用它在动作停下后把角色的根挪过去。
    原地动作和循环动作返回 None。"""
    root = cand.get("root") or []
    if loop_info(cand.get("meta") or {}) or not any(math.hypot(p[0], p[2]) >= TRAVEL_MIN for p in root):
        return None
    return [[round(p[0], 3), round(p[2], 3)] for p in root]


def signature(clip: str, out: Path, candidate: dict, plan: dict) -> dict:
    def digest(data):
        return hashlib.sha256(data).hexdigest()

    def canonical(data):
        return digest(json.dumps(data, sort_keys=True, ensure_ascii=False).encode())

    return {"candidate": canonical(candidate), "expanded_plan": canonical(plan),
            **{ext: digest((out/"export"/f"{clip}.{ext}").read_bytes())
               for ext in ("vfx.luau", "keyframes.json")}}


def check_markers(report: dict, plan: dict) -> str:
    if report.get("sync_mode") != "edit":
        return "unmeasured"
    expected = [(m["name"], m["frame"]) for m in plan.get("markers", [])]
    if not expected:
        return "no_markers"

    def passed(rows):
        return ([(r.get("marker"), r.get("frame")) for r in rows] == expected
                and all(r.get("count") == 1 and r.get("status") == "ok"
                        and 0 <= r.get("error_frames", 99) <= 1 for r in rows))

    keys = {f"{el}/{body}" for el in report.get("elements", []) for body in report.get("bodies", [])}
    sync = report.get("sync", {})
    if not keys or not all(passed(sync.get(k, [])) for k in keys):
        return "edit_failed"
    if not plan.get("procedural"):
        return "edit_passed"
    proc = report.get("procedural")
    if not proc:
        return "playtest_missing"
    if "cases" in proc:  # 循环动作的 playtest 测走路脚滑，不记 marker，只有编辑模式的结果
        return "edit_passed"
    if not all(passed(proc.get(side, {}).get("marker_sync", [])) for side in ("with", "without")):
        return "playtest_failed"
    return "edit_and_playtest_passed"


def inspect_export(out: Path, library: Path, clip: str, cid: str, fallback: bool) -> dict:
    """旧文件沿用 auto 的 done 语义，无收据时绝不推断同步正确。"""
    result = {"files": "unverified", "marker_check": "unmeasured", "fallback": fallback}
    path = out / "vfx_preview.json"
    if not path.exists():
        return result
    try:
        report = json.loads(path.read_text())
        if not report.get("signature"):
            return result
        result["files"] = "stale"
        if report.get("candidate") != cid or report.get("clip") != clip:
            return result
        plan, errors = expand(json.loads((out/"vfx.json").read_text()), library/"vfx_recipes", out/"brushes")
        candidate = json.loads((out/"candidates"/f"{cid}.json").read_text())
        if errors or signature(clip, out, candidate, plan) != report["signature"]:
            return result
        result["files"] = "current"
        result["marker_check"] = check_markers(report, plan)
    except (OSError, ValueError, KeyError, AttributeError, TypeError):
        result["files"] = "incomplete"
    return result
