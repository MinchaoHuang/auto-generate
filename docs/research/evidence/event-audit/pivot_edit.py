"""Recompile after a bounded change to one existing track. Diagnostic only."""
from copy import deepcopy
import json
import math
from pathlib import Path

from animgen import r15, steps
from animgen.datatypes import MotionSpec
from animgen.tools import hard_check, motion_ops as mo, program
from animgen.tools.generators import ProgramGenerator
from probe import CFG, horizontal, peak, pivot


def anchored(src, start, end, gain):
    p = deepcopy(src)
    keys = {k[0]: k[1] for k in p["tracks"]["foot_l"]}
    size = r15.PART_SIZES["LeftFoot"]
    local = (0, -size[1]/2, -.4*size[2])
    origin = horizontal(program.foot_part(keys[start]), local)
    for f in range(start, end+1):
        v = keys[f]
        assert v[4] == 32
        d = horizontal(program.foot_part(v), local) - origin
        # Authoring axes are left, forward, hence POSITIVE offsets to cancel X,Z.
        v[0] += gain*d.real
        v[1] += gain*d.imag
    return p


def run():
    spec = MotionSpec.from_dict(json.loads(Path("library/specs/n3_water_sweep.json").read_text()))
    rows = []
    for i, src in enumerate(ProgramGenerator.programs(spec)):
        a, b = [18,20][i], 46
        for gain in (0, .5, 1):
            p = anchored(src, a,b,gain)
            c = mo.conform(program.build(p,"test"),spec,steps.load_spec_poses(CFG,spec))
            chk = hard_check.hard_check(c,spec,CFG.hard_check,CFG.resolve("library_dir"))
            if gain == 0:
                parent = c
            def deviation(j, f):
                return math.degrees(mo.angle_between(mo.euler_m(c.rotations[j][f]),mo.euler_m(parent.rotations[j][f])))
            def max_angle(fs):
                return round(max(deviation(j,f) for j in c.rotations for f in fs),3)
            root_delta = peak(math.dist(x,y) for x,y in zip(parent.root,c.root))
            sweep_delta = peak(math.dist(mo.fk_frame(parent,f)["RightFoot"][1],mo.fk_frame(c,f)["RightFoot"][1]) for f in range(c.frames))
            rows.append(dict(variant=i,gain=gain,ok=chk.ok,issues=[(x.severity,x.frames,x.detail) for x in chk.issues],
                            pivot=pivot(c,i)["bodies"], root_max_delta=root_delta, right_foot_max_delta=sweep_delta,
                            max_pose_delta_deg=max_angle(range(c.frames)),
                            outside_pose_delta_deg=max_angle([f for f in range(c.frames) if not a<=f<=b]),
                            leg_short=c.meta["program"]["leg_short"],max_joint_step_deg=chk.metrics["max_joint_step_deg"],
                            planted=c.meta["planted"]["LeftFoot"]))
    return rows


if __name__ == "__main__":
    print(json.dumps(run(),indent=2,ensure_ascii=False,allow_nan=False))
