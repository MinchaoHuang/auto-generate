"""只读回归。PYTHONPATH=src python3 scripts/check_frontier.py [--ledger PATH --rules PATH]"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from animgen.config import REPO_ROOT, load_config
from animgen.datatypes import MotionSpec
from animgen.tools import evidence
from animgen.tools.generators import KimodoGenerator
from animgen.tools.hard_check import hard_check, load_pose
from animgen.tools.motion_ops import conform, fk_frame


def attribution(rows: list[dict], rules: dict) -> dict:
    """复算历史规则，组合行只用于敏感性分析，不给单个操作分摊功劳。"""
    def rank(tag, singles):
        scores = {}
        for i, op in enumerate(rules[tag]["fixes"]):
            group = [r for r in rows if r["tag"] == tag and r["op"] == op and (not singles or not r["with"])]
            mean = sum(r["delta"] for r in group) / (len(group) + 2)
            if len(group) >= 3 and mean < -.02:
                continue
            scores[op] = {"n": len(group), "clips": len({r["clip"] for r in group}), "value": mean - .01*i}
        return sorted(({"op": op, **row} for op, row in scores.items()), key=lambda x: -x["value"])

    tags = {}
    for tag in sorted({r["tag"] for r in rows}):
        all_rows, solo = rank(tag, False), rank(tag, True)
        tags[tag] = {"historical": all_rows, "single_only": solo,
                     "changed": [r["op"] for r in all_rows[:1]] != [r["op"] for r in solo[:1]]}
    return {"rows": len(rows), "combined_rows": sum(bool(r["with"]) for r in rows),
            "clips": len({r["clip"] for r in rows}), "tags": tags}


def check_punches() -> dict:
    """固定基线，不用 GPU、Studio、队列或考试样本。计划帧仅用于事后评估。"""
    lib = REPO_ROOT / "library"
    cfg = load_config()
    gen = KimodoGenerator()
    results = []
    for suffix in "single seg seg2 seg3 seg4 seg5 seg6 seg7b seg7c seg8 seg9 seg10 seg11 seg12".split():
        path = lib / "specs" / f"ms_punch_straight_{suffix}.json"
        spec = MotionSpec.from_dict(json.loads(path.read_text()))
        poses = {}
        for key, name in (("start", spec.start_pose), ("end", spec.end_pose)):
            if name:
                poses[key], poses[key+"_root"] = load_pose(lib, name, with_root=True)
        for seed in (0, 1):
            for raw in gen.generate(spec, 6, seed):
                c = conform(raw, spec, poses)
                ok = hard_check(c, spec, cfg.hard_check, lib).ok
                frames = evidence.plan(c, 6, "events")["frames"]
                baseline = evidence.uniform(c.frames, 6)
                targets = []
                for i in range(c.frames):
                    p = fk_frame(c, i)
                    h = p["RightHand"][1]
                    if .5 <= p["Head"][1][1]-h[1] <= 2.2 and p["UpperTorso"][1][2]-h[2] >= 1.5:
                        targets.append(i)
                key = None
                if suffix in ("seg9", "seg10", "seg11", "seg12"):
                    variant = next(x for x in spec.kimodo["variants"] if x["label"] == c.meta["kimodo_variant"])
                    key = min(k["frame"] for k in variant["keyposes"] if 28 <= k["frame"] <= 32)
                results.append((ok, targets, key, baseline, frames))

    def summarize(index):
        hits = 0
        gaps = []
        for row in results:
            ok, targets, key = row[:3]
            sampled = row[index]
            if ok and set(targets).intersection(sampled):
                hits += 1
            if key is not None:
                gaps.append(min(abs(i-key) for i in sampled))
        return {"height_band": hits, "within_one": sum(g <= 1 for g in gaps),
                "within_two": sum(g <= 2 for g in gaps)}

    return {"candidates": len(results), "hard_pass": sum(r[0] for r in results),
            "height_band_total": sum(r[0] and bool(r[1]) for r in results),
            "planned_total": sum(r[2] is not None for r in results), "uniform": summarize(3), "events": summarize(4)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", type=Path)
    parser.add_argument("--rules", type=Path)
    args = parser.parse_args()
    if bool(args.ledger) != bool(args.rules):
        parser.error("--ledger 和 --rules 需一起提供")
    if args.ledger:
        entries = [json.loads(line) for line in args.ledger.read_text().splitlines() if line.strip()]
        report = attribution(entries, json.loads(args.rules.read_text())["tags"])
    else:
        report = check_punches()
    print(json.dumps(report, ensure_ascii=False, indent=2))
