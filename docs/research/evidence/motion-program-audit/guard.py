"""Probe a relational cue in the authored X-shaped guard. No image or collision verdict."""
import json
from copy import deepcopy

from audit import LIB, MotionSpec, ProgramGenerator, arm_clear, checks, mo, mx, program
from animgen.tools import bodies


def lateral(parts):
    R, origin = parts["UpperTorso"]
    return [-mx.mv(mx.tr(R), mx.sub(parts[s + "Hand"][1], origin))[0] for s in ("Left", "Right")]


def stats(poses):
    lr = [lateral(row) for row in poses]
    return {"both_cross_midline": sum(left < 0 < right for left, right in lr),
            "reversed_order": sum(left < right for left, right in lr),
            "left_right_stud": [[round(x, 4) for x in pair] for pair in lr]}


spec = MotionSpec.from_dict(json.loads((LIB / "specs/pt2_wind_blades.json").read_text()))
rows = []
for i, p in enumerate(ProgramGenerator.programs(spec)):
    # Common range between the first crossed keys and the last crossed keys on both tracks.
    frames = list(range(12, 22) if i == 0 else range(13, 23))
    for offset in (0, .35):
        v = deepcopy(p)
        # Move both hands forward by the same amount, preserving intended depth order.
        for tr in ("hand_l", "hand_r"):
            for t, xyz, *_ in v["tracks"][tr]:
                if 10 <= t <= frames[-1]:
                    xyz[2] += offset
        raw = program.compile_program(v)
        built = program.build(v, "guard")
        raw_fk, final_fk = [[mo.fk_frame(c, f) for f in frames] for c in (raw, built)]
        record = dict(variant=i, offset=offset, frames=frames, check=checks(built),
                      raw=stats(raw_fk), final=stats(final_fk))
        for label, poses in (("raw", raw_fk), ("final", final_fk)):
            record[label]["max_arm_excess"] = round(max(arm_clear.excess(parts, s, allow={
                **arm_clear.ALLOW, "UpperTorso": v.get("allow", .12), "Head": .08})
                for parts in poses for s in ("Left", "Right")), 4)
        for body in bodies.NAMES:
            record[body] = stats(bodies.fit(built, body, frames))
        rows.append(record)
print(json.dumps(rows, ensure_ascii=False, indent=2, allow_nan=False))
