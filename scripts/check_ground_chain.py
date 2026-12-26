"""复跑上一轮因硬检查失败的配对样本。仅在本地读取原始候选，不导出动作库。"""
import argparse
import hashlib
import json
from collections import Counter
from copy import deepcopy
from pathlib import Path

from animgen.config import load_config
from animgen.contact_review import _inspect, assess, neutral, plan
from animgen.datatypes import Candidate
from animgen.dynamic_fix import propose
from animgen.tools.motion_ops import ground_fix
from check_wrist_pairs import inject

MANIFEST = Path(__file__).resolve().parents[1] / "docs/research/evidence/dynamic/wrist-pairs.json"


def inputs(root):
    records = [r for r in json.loads(MANIFEST.read_bytes())["cases"] if r.get("hard_after")]
    if len(records) != 44 or len({r["id"] for r in records}) != 44:
        raise ValueError("上一轮清单与预期不符")
    for row in records:
        name = row["id"]
        folder = root / name[:-6]
        spec = json.loads((folder / "preview.json").read_bytes())["spec"]
        raw = (folder / "candidates" / (name + ".json")).read_bytes()
        if (hashlib.sha256(raw).hexdigest() != row["sha256"]
                or spec["conform"]["ground_fix"] is not False or row["proposed"]):
            raise ValueError(f"{name} 与关闭贴地对照组不符")
        c = Candidate(**json.loads(raw))
        yield inject(c, row["task"], int(name[-1]))[:3]


def metrics(report):
    return {k: report["support"][k] for k in
            ("penetration_max", "penetrating_frames", "worst_frame", "root_accel_peak")}


def measurement(folder, source_sha, fixed_sha):
    """重读实测原始脚高、时间及输入指纹。输入和之前建议版本对不上时拒绝复用。"""
    from animgen.ground_studio import annotate

    data = annotate(json.loads((folder/"report.json").read_bytes()))
    if data["source_sha256"] != source_sha or data["fixed_sha256"] != fixed_sha:
        raise ValueError(f"{folder} 实测与原件或建议版不匹配")
    result = {k: data[k] for k in ("frames", "max_error_ms", "verdict", "source_sha256", "fixed_sha256")}
    result["infeasible_frames"] = data["lift_estimate"]["infeasible_frames"]
    result["depth_stud"] = {body: [m["before"]["max_depth"], m["after"]["max_depth"]]
                            for body,m in data["summary"].items()}
    return result


def studio_results(root, c, fixed):
    sha = hashlib.sha256(json.dumps(c.to_dict()).encode()).hexdigest()
    trial = hashlib.sha256(json.dumps(fixed.to_dict(), ensure_ascii=False).encode()).hexdigest()
    result = {}
    for stage in ("checked", "retry", "all"):
        folder = root/stage/c.id
        if stage == "all" and not result["checked"]["accepted"]:
            continue
        if stage == "retry" and (result["checked"]["accepted"] or result["checked"]["infeasible_frames"]):
            continue
        audit = json.loads((folder/"report.json").read_bytes())
        final = audit["trial_sha256"]
        if (audit.get("first_trial_sha256", final) != trial or audit["spec_supplied"]
                or audit["source_sha256"] != sha or audit["accepted"] != (folder/"candidate.json").exists()):
            raise ValueError(f"{folder} 实测条件或交付文件不一致")
        if audit["accepted"] and hashlib.sha256((folder/"candidate.json").read_bytes()).hexdigest() != final:
            raise ValueError(f"{folder} 建议版已变化")
        item = measurement(folder/"studio", sha, final)
        if item["verdict"]["accepted"] != audit["accepted"]:
            raise ValueError(f"{folder} 重新复核与原结论不一致")
        if stage == "all":
            indices = audit["ground"]["changed_frames"]
            if not (item["frames"][0] <= max(min(indices)-1, 0)
                    and item["frames"][-1] >= min(max(indices)+1, c.frames-1)):
                raise ValueError("漏测修改边界")
        item.update(accepted=audit["accepted"], reasons=audit["reasons"])
        if "first_trial_sha256" in audit:
            item["first"] = measurement(folder/"studio-first", sha, trial)
        if "feedback" in audit:
            item["feedback"] = {k: audit["feedback"][k] for k in ("adjusted","reasons")}
        result[stage] = item
    return result


def evaluate(c, hand, frame, cfg, measured=None):
    fixed, audit = plan(c, None, cfg, wrist=True)
    before = audit["before"]
    old = deepcopy(c)
    old.foot_pos = {}
    lift = ground_fix(old)
    restored, review = propose(old, [], cfg=cfg)
    legacy = _inspect(restored or old, neutral(c), cfg)
    reasons = review["reasons"] + assess(before, legacy)
    result = dict(id=c.id, before=metrics(before), joint=hand, frame=frame)

    for key, candidate, after, why, peak, method in [
        ("legacy", restored or old, legacy, reasons, lift, "ground_fix"),
        ("local", fixed, audit["after"], audit["reasons"], audit["ground"]["max_lift"],
         audit["ground"].get("method") if audit["after"] else None),
    ]:
        entry = result[key] = dict(accepted=not why, reasons=why, method=method)
        if after:
            entry.update(after=metrics(after), max_lift=peak)
        if candidate:
            changed = [i for i, (a,b) in enumerate(zip(c.root, candidate.root)) if a != b]
            feet = before["support"]["feet"]
            entry["changed_frames"] = len(changed)
            entry["lifted_nonnegative"] = sum(min(h[i] for h in feet.values()) >= 0 for i in changed)
            if not why:
                edits = [(j,i) for j, track in c.rotations.items() for i, v in enumerate(track)
                         if v != candidate.rotations[j][i]]
                entry["correct_target"] = (edits == [(hand, frame)]
                                           and all(a[::2] == b[::2] for a,b in zip(c.root, candidate.root)))
    if measured and fixed:
        result["studio"] = studio_results(measured, c, fixed)
    return result


def summarize(rows, key):
    entries = [r[key] for r in rows]
    return dict(evaluated=len(entries), proposed=sum("after" in e for e in entries),
                depth_ok=sum(e.get("after", {}).get("penetrating_frames") == 0 for e in entries),
                over_cap=sum(e.get("max_lift", 0) > .3 for e in entries),
                lifted_nonnegative=sum(e.get("lifted_nonnegative", 0) > 0 for e in entries),
                lost_support=sum(any("悬空" in x for x in e["reasons"]) for e in entries),
                accepted=sum(e["accepted"] for e in entries),
                methods=Counter(e["method"] for e in entries if e["accepted"]),
                wrong_target=sum(e.get("correct_target") is False for e in entries))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--export", type=Path, help="在新的本地目录保留通过的挑战输入")
    parser.add_argument("--measured", type=Path, help="读取 checked、retry、all 下的同输入 Studio 报告")
    args = parser.parse_args()
    cfg = load_config()
    if args.export:
        args.export.mkdir(parents=True)
    rows = []
    for c, hand, frame in inputs(args.root):
        row = evaluate(c, hand, frame, cfg, args.measured)
        if args.export and row["local"]["accepted"]:
            (args.export / (c.id + ".json")).write_text(json.dumps(c.to_dict()))
        rows.append(row)
    summary = {key: summarize(rows, key) for key in ("legacy", "local")}
    summary["wrist_only_accepted_from_manifest"] = 0
    if args.measured:
        summary["studio"] = {}
        for key in ("checked","retry","all"):
            outcomes = [r["studio"][key]["accepted"] for r in rows if key in r.get("studio", {})]
            summary["studio"][key] = dict(tested=len(outcomes), passed=sum(outcomes))
    report = dict(manifest_sha256=hashlib.sha256(MANIFEST.read_bytes()).hexdigest(),
                  summary=summary, cases=rows)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
