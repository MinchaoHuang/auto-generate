"""同一原片上配对检查两个检测器。按六个候选分配手腕、轴和角度，注入帧避开均匀六图。"""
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
from animgen.dynamic_fix import propose
from animgen.tools.dynamic import analyze
from animgen.tools.evidence import uniform
from animgen.tools.mixamo import euler_xyz, mul
from animgen.tools.motion_ops import angle_between, euler_m


def inject(c, task, slot):
    hand = ("LeftHand", "RightHand")[slot % 2]
    axis = (task + slot) % 3
    degrees = (20, 25, 35)[slot // 2] * (-1 if (task + slot) % 2 else 1)
    free = [i for i in range(1, c.frames-1) if i not in uniform(c.frames, 6)]
    seed = hashlib.sha256(("pair-v1/" + c.id).encode()).digest()
    f = free[int.from_bytes(seed[:4], "big") % len(free)]
    track = list(c.rotations[hand])
    delta = [math.radians(degrees) if k == axis else 0. for k in range(3)]
    track[f] = euler_xyz(mul(euler_m(track[f]), euler_m(delta)))
    child = replace(c, rotations={**c.rotations, hand: track})
    return child, hand, f, axis, degrees


def score(c: Candidate, task: int, slot: int):
    child, hand, f, axis, degrees = inject(c, task, slot)
    row = dict(id=c.id, task=task, joint=hand, frame=f, axis="XYZ"[axis], degrees=degrees)
    for name, legacy in (("old", True), ("new", False)):
        def events(clip):
            return [(e["kind"], e["joint"], e["frame"]) for e in
                    analyze(clip, legacy=legacy)["events"] if e["level"] == "review"]

        key = ("joint_reversal", hand, f)
        base, changed = events(c), events(child)
        row[name] = dict(base=base, localized=key in changed and key not in base,
                         extra=[e for e in changed if e != key and e not in base],
                         base_match=key in base)
    # 不把已知的注入位置交给返工工具。这里只评估候选本身，未额外传入 spec。
    restored, audit = propose(child, [])
    row["reasons"] = audit["reasons"]
    for key in ("hard_before", "hard_after"):
        if key in audit["checks"]:
            row[key] = [e for e in audit["checks"][key]["issues"] if e["severity"] == "error"]
    row["proposed"] = restored is not None
    if restored is not None:
        edit, = audit["edits"]
        row["correct_target"] = (edit["joint"], edit["frame"]) == (hand, f)
        row["residual_deg"] = math.degrees(angle_between(
            euler_m(restored.rotations[hand][f]), euler_m(c.rotations[hand][f])))
    return row


def summarize(rows):
    used = [r for r in rows if not (r["old"]["base_match"] or r["new"]["base_match"])]
    repaired = [r for r in rows if r["proposed"]]
    err = [r["residual_deg"] for r in repaired]
    withheld = [r for r in rows if r.get("hard_after")]
    return dict(n=len(rows), eligible=len(used),
                hard_withheld=len(withheld),
                unchanged_failures=sum(r["hard_before"] == r["hard_after"] for r in withheld),
                localized={k: sum(r[k]["localized"] for r in used) for k in ("old","new")},
                baseline_alerts={k: sum(len(r[k]["base"]) for r in rows) for k in ("old","new")},
                extra_alerts={k: sum(len(r[k]["extra"]) for r in rows) for k in ("old","new")},
                gained=sum(r["new"]["localized"] and not r["old"]["localized"] for r in used),
                lost=sum(r["old"]["localized"] and not r["new"]["localized"] for r in used),
                proposed=len(repaired), correct=sum(r["correct_target"] for r in repaired),
                median_deg=statistics.median(err) if err else None, max_deg=max(err, default=None),
                skipped=Counter(reason for r in rows for reason in r["reasons"]))


def run(folder):
    rows = []
    for task in range(1, 21):
        clip = f"examc_x{task:02}"
        for slot in range(6):
            cid = f"{clip}_r0_c{slot}"
            raw = (folder/clip/"candidates"/(cid+".json")).read_bytes()
            c = Candidate(**json.loads(raw))
            if c.id != cid or c.source != "kimodo":
                raise ValueError(f"样本与清单不符 {cid}")
            rows.append({**score(c, task, slot), "sha256": hashlib.sha256(raw).hexdigest()})
    return dict(summary=summarize(rows),
                by_angle={a: summarize([r for r in rows if abs(r["degrees"]) == a]) for a in (20,25,35)},
                cases=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    result = run(args.folder)
    with args.report.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
    print(json.dumps(result["summary"], ensure_ascii=False, indent=2))
