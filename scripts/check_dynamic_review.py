"""开发集回归。只在内存里改一帧，比较原片和注入片，不需要 Studio。"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
from collections import Counter
from dataclasses import replace
from pathlib import Path

from animgen.datatypes import Candidate
from animgen.tools.dynamic import analyze
from animgen.tools.evidence import uniform
from animgen.tools.motion_ops import angle_between, euler_m


def probe(c: Candidate) -> dict:
    """按候选 ID 选择一个未被均匀取样的中间帧，在右腕局部 Z 轴加 25°。"""
    grid = uniform(c.frames, 6)
    free = [i for i in range(1, c.frames - 1) if i not in grid]
    if not free or "RightHand" not in c.rotations:
        raise ValueError(f"{c.id} 需要完整右手轨迹及未取样的中间帧")
    at = free[int.from_bytes(hashlib.sha256(c.id.encode()).digest()[:4], "big") % len(free)]
    original = [e for e in analyze(c)["events"] if e["level"] == "review"]
    # 只复制要改的轨迹。无论检测成功与否，都不改变原动作。
    track = list(c.rotations["RightHand"])
    x, y, z = track[at]
    track[at] = [x, y, z + math.radians(25)]
    modified = replace(c, rotations={**c.rotations, "RightHand": track})
    span = math.degrees(angle_between(euler_m(track[at-1]), euler_m(track[at+1])))

    def localized(events):
        return any(e["joint"] == "RightHand" and e["kind"] == "joint_reversal"
                   and e["frame"] == at for e in events)

    return dict(candidate=c.id, sample=grid, injection=at, original=original, neighbor_span_deg=span,
                baseline_match=localized(original), detected=localized(analyze(modified)["events"]))


def run(folder: Path) -> dict:
    rows = []
    for path in sorted(folder.glob("*/candidates/*.json")):
        raw = path.read_bytes()
        obj = json.loads(raw)
        if obj.get("source") == "kimodo":
            rows.append({**probe(Candidate(**obj)), "sha256": hashlib.sha256(raw).hexdigest()})
    if not rows:
        raise ValueError("缺少 */candidates/*.json 下的 Kimodo R15 候选")
    usable = [r for r in rows if not r["baseline_match"]]
    spans = {}
    for detected, label in ((True, "detected"), (False, "missed")):
        values = [r["neighbor_span_deg"] for r in usable if r["detected"] == detected]
        spans[label] = round(statistics.median(values), 3) if values else None
    return {"summary": {"candidates": len(rows), "eligible": len(usable),
                        "localized": sum(r["detected"] for r in usable),
                        "median_neighbor_span_deg": spans,
                        "baseline_events": dict(Counter(e["kind"] for r in rows for e in r["original"]))},
            "cases": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?", default=Path("out"))
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    result = run(args.folder)
    if args.report:
        with args.report.open("x", encoding="utf-8") as stream:
            json.dump(result, stream, ensure_ascii=False, indent=2)
    print(json.dumps(result["summary"], indent=2))
