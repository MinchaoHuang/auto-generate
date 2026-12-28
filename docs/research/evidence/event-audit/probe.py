"""Offline measurements only. Run from the repository root with PYTHONPATH=src."""
import json
import math
from pathlib import Path

from animgen import steps, r15
from animgen.config import load_config
from animgen.datatypes import MotionSpec
from animgen.tools import bodies, evidence, hard_check, motion_ops as mo, program, strike_sheet
from animgen.tools.generators import ProgramGenerator

CFG = load_config()
BODIES = ["Block", "Masculine", "Feminine"]


def horizontal(cf, local=(0, 0, 0)):
    R, p = cf
    return complex(*(p[i] + sum(a*b for a,b in zip(R[i], local)) for i in (0,2)))


def peak(values):
    return round(max(map(abs, values)), 4)


def drift(points):
    return [p - points[0] for p in points]


def pivot(c, i):
    # Both notes designate the left forefoot. Use just the constant 32 degree phase.
    a, b = [18, 20][i], 46
    frames = list(range(a,b+1))
    displacements, summary = {}, {}
    for body in BODIES:
        if body == "Block":
            parts = [mo.fk_frame(c, f) for f in frames]
            size, g = r15.PART_SIZES["LeftFoot"], mo.ground_y()
        else:
            parts = bodies.fit(c,body,frames)
            size, g = bodies.load(body)["sizes"]["LeftFoot"], bodies.ground(body)
        foot = [p["LeftFoot"] for p in parts]
        def offsets(fraction):
            return drift([horizontal(x,(0,-size[1]/2,-size[2]*fraction)) for x in foot])
        # Nominal forefoot point at 80% of the half-length, near program.foot_part.
        displacements[body] = offsets(.4)
        summary[body] = dict(center=peak(drift([horizontal(x) for x in foot])),
                             forefoot=peak(displacements[body]),
                             toe_edge=peak(offsets(.5)),
                             lower_bound_height_range=[round(fn(mo.part_lowest_y(*x, size)-g for x in foot),4) for fn in [min,max]])
    # Counterfactual: horizontal rigid translation of the whole character AFTER fitting.
    # No rotation or height is changed. An unconstrained diagnostic, not a playable patch.
    block = displacements["Block"]
    mean = [sum(xs)/len(xs) for xs in zip(*displacements.values())]
    root = [complex(c.root[f][0],c.root[f][2]) for f in frames]
    def measure(delta):
        track = [x-y for x,y in zip(root,delta)]
        return dict(residual={body:peak(x-y for x,y in zip(ds,delta)) for body,ds in displacements.items()},
                    max_shift=peak(delta), last_shift=round(abs(delta[-1]),4),
                    peak_root_speed=peak((b-a)*c.fps for a,b in zip(track,track[1:])),
                    peak_root_accel=peak((a-2*b+d)*c.fps**2 for a,b,d in zip(track,track[1:],track[2:])))
    return dict(frames=[a,b], bodies=summary, raw=measure([0]*len(mean)), block=measure(block), shared=measure(mean))


def inspect(spec, prog, i):
    c = mo.conform(program.build(prog,"v"+str(i)),spec,steps.load_spec_poses(CFG,spec))
    chk = hard_check.hard_check(c,spec,CFG.hard_check,CFG.resolve("library_dir"))
    key = spec.clip.split("_")[0]
    row = dict(clip=spec.clip,variant=i,name=prog["name"],ok=chk.ok,
               issues=[(x.severity,x.frames,x.detail) for x in chk.issues],
               net_root_xz=round(abs(horizontal((mo.I3,c.root[-1]))-horizontal((mo.I3,c.root[0]))),4))
    if key == "n3":
        row["pivot"] = pivot(c,i)
    if key in ("n1","n5"):
        hand, f = ("RightHand",prog["hit"]) if key=="n1" else [("RightHand",42),("LeftHand",47)][i]
        gap = {}
        for body in BODIES:
            if body == "Block":
                part, size, ground = mo.fk_frame(c,f)[hand], r15.PART_SIZES[hand], mo.ground_y()
            else:
                part = bodies.fit(c,body,[f])[0][hand]
                size, ground = bodies.load(body)["sizes"][hand],bodies.ground(body)
            gap[body] = round(mo.part_lowest_y(*part,size)-ground,4)
        row["ground"] = dict(hand=hand,frame=f,gap=gap)
    if spec.category == "combat":
        card = steps._timeline_ref(c).get("force")
        row["hand_card"] = {k:card[k] for k in ("hand","peak","contact","flags")} if card else None
        row["kick_foot"] = strike_sheet.kick_foot(c)
    if prog.get("hit") is not None:
        hit = c.meta["strike_at"]
        row["hit"] = hit
        for mode in ("uniform","events"):
            frames = evidence.plan(c,CFG.pipeline["frames_per_body"],mode)["frames"]
            row[mode] = dict(frames=frames,gap=min(abs(f-hit) for f in frames))
        if spec.category=="combat":
            images = strike_sheet.sheets(c)
            row["strike_frames"] = sorted({int(x["label"].split()[0][1:]) for s in images if s["kind"]=="strike" for x in s["cells"]})
    return row


def main():
    rows = []
    for path in sorted(Path("library/specs").glob("*.json")):
        data = json.loads(path.read_text())
        if not isinstance(data,dict) or not data.get("program"):
            continue
        spec = MotionSpec.from_dict(data)
        rows.extend(inspect(spec,p,i) for i,p in enumerate(ProgramGenerator.programs(spec)))
    print(json.dumps(rows,ensure_ascii=False,indent=2,allow_nan=False))


if __name__ == "__main__":
    main()
