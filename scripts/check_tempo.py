"""在四组有关键姿势约束的缓存直拳上做配对实验，只读本地样本。"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from statistics import median

from animgen.config import REPO_ROOT, load_config
from animgen.datatypes import MotionSpec
from animgen.tools.autofix import autofix, load_tag_table
from animgen.tools.generators import KimodoGenerator
from animgen.tools.hard_check import hard_check, load_pose
from animgen.tools.motion_ops import conform, fk_frame


def reach(c):
    return [round(c.root[i][2] - fk_frame(c, i)["RightHand"][1][2], 4) for i in range(18, 43)]


def chart(example, path):
    """左右两幅图共用同一坐标范围，比较同一原版的两次独立改动。"""
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="390" viewBox="0 0 1024 390">',
           '<title>右手相对骨盆向前伸出的距离</title>',
           '<rect width="1024" height="390" fill="#f7fafc" rx="16"/>',
           '<g font-family="PingFang SC, sans-serif" fill="#162d47">',
           '<text x="34" y="39" font-size="22" font-weight="600">直拳 · 右手相对骨盆的前伸距离</text>',
           '<text x="990" y="38" text-anchor="end" fill="#45627b">seg11  /  seed 0  /  c0  ·  30 fps</text>']

    def y(v):
        return 300 - 76*v

    for x0, tag, title, color in [(74, "timing_off", "提前到位", "#1268ab"),
                                  (575, "weak_strike", "保留到位帧并加速", "#007664")]:
        def x(i):
            return x0 + 17*(i-18)

        svg.append(f'<text x="{x0}" y="82" fill="{color}" font-weight="600">{title}</text>')
        for v in (0, 1, 2):
            svg.append(f'<path d="M{x0} {y(v)}h408" stroke="#cedce7"/>')
            svg.append(f'<text x="{x0-12}" y="{y(v)+5}" text-anchor="end" font-size="13">{v}</text>')
        for f in (18, 24, 27, 30, 36, 42):
            svg.append(f'<text x="{x(f)}" y="324" font-size="13" text-anchor="middle">{f}</text>')
        for key, stroke, dash in [(tag, color, "none"), ("parent", "#778597", "5 4")]:
            values = example[key]
            points = " ".join(f"{x(i)},{y(z):.2f}" for i, z in enumerate(values, 18))
            svg.append(f'<polyline fill="none" stroke="{stroke}" stroke-width="2.6" '
                       f'stroke-dasharray="{dash}" points="{points}"/>')
        peak = max(example[tag])
        f = 18 + example[tag].index(peak)
        svg.append(f'<path d="M{x(f)} {y(peak)}V300" stroke="{color}" stroke-dasharray="3 4"/>')
        svg.append(f'<circle cx="{x(f)}" cy="{y(peak)}" r="5" fill="{color}"/>')
        svg.append(f'<text x="{x(f)+10}" y="{y(peak)-5}" fill="{color}" font-size="14">第 {f} 帧</text>')
    svg.append('<text x="34" y="366" font-size="15" fill="#45627b">灰色虚线为原版，彩色实线为调整版。横轴为帧号，纵轴单位为 stud。两幅图分别从同一原版调整。</text></g></svg>')
    path.write_text("\n".join(svg)+"\n", encoding="utf-8")


def run():
    lib = REPO_ROOT / "library"
    table = load_tag_table(lib)
    limits = load_config().hard_check
    rows = []
    example = {}
    for seg in (9, 10, 11, 12):
        spec = MotionSpec.from_dict(json.loads((lib / "specs" / f"ms_punch_straight_seg{seg}.json").read_text()))
        poses = {}
        for key, name in (("start", spec.start_pose), ("end", spec.end_pose)):
            if name:
                poses[key], poses[key+"_root"] = load_pose(lib, name, with_root=True)

        def check(c):
            return hard_check(c, spec, limits, lib)

        for seed in (0, 1):
            for raw in KimodoGenerator().generate(spec, 6, seed):
                c = conform(raw, spec, poses)
                baseline = check(c)
                row = {"id": c.id, "baseline_ok": baseline.ok,
                       "baseline_errors": [i.check for i in baseline.issues if i.severity == "error"]}
                rows.append(row)
                if not row["baseline_ok"]:
                    continue
                event = max(range(18, 39), key=lambda i: c.root[i][2] - fk_frame(c, i)["RightHand"][1][2])
                row["event"] = event
                show = c.id == "ms_punch_straight_seg11_r0_c0"
                if show:
                    example.update(id=c.id, frames=[18, 42], parent=reach(c))
                for tag in ({"tag": "timing_off", "to": event-3}, {"tag": "weak_strike", "joint": "RightHand"}):
                    tag.update(frames=[18, 42], event=event)
                    child, log = autofix(c, spec, None, check, None, table, [tag])
                    result = row[tag["tag"]] = {"status": log["status"]}
                    if child is None:
                        result["reason"] = log["because"]
                        result["trials"] = [t.get("issues") or t["reason"] for t in log["rounds"][0]["trials"]]
                        continue
                    t = child.meta["tempo"]
                    dst = t["to"]
                    assert check(child).ok and child.frames == c.frames and child.fps == c.fps
                    assert child.root[dst] == c.root[event]
                    assert all(child.rotations[j][dst] == tr[event] for j, tr in c.rotations.items())
                    assert all(tr[:20] == child.rotations[j][:20] and tr[41:] == child.rotations[j][41:]
                               for j, tr in c.rotations.items())
                    if show:
                        example[tag["tag"]] = reach(child)
                    result["to"] = dst
                    result["attempts"] = len(t["trials"])
                    result["extra_foot_travel"] = t["selected"]["max_extra_foot_travel"]
                    if "before" in t:
                        a, b = t["before"]["stud_s"], t["selected"]["after"]["stud_s"]
                        result.update(before=a, after=b, gain_pct=round((b/a - 1)*100, 2))
    gains = [r["weak_strike"]["gain_pct"] for r in rows if "gain_pct" in r.get("weak_strike", {})]
    return {"sample": len(rows), "baseline_ok": sum(r["baseline_ok"] for r in rows),
            "shift_ok": sum("to" in r.get("timing_off", {}) for r in rows),
            "strike_ok": len(gains), "median_gain_pct_accepted": median(gains) if gains else None, "example": example, "rows": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--svg", type=Path)
    args = parser.parse_args()
    report = run()
    if args.svg:
        chart(report["example"], args.svg)
    print(json.dumps(report, ensure_ascii=False, indent=2))
