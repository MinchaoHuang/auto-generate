"""Local easing experiment. Keep the author's time, target and all other tracks."""
import json
import math
from copy import deepcopy

from audit import CFG, LIB, MotionSpec, ProgramGenerator, hard_check, measure, mo, program
from animgen import steps
from animgen.tools import bodies

spec = MotionSpec.from_dict(json.loads((LIB / "specs/pt1_push_kick.json").read_text()))
out = []
for index, source in enumerate(ProgramGenerator.programs(spec)):
    start = (33, 35)[index]
    for ease in ("in", "lin", "io", "out"):
        p = deepcopy(source)
        point = next(k for k in p["tracks"]["foot_r"] if k[0] == start)
        assert point[2] == "in"
        point[2] = ease
        c = mo.conform(program.build(p, "kick"), spec, steps.load_spec_poses(CFG, spec))
        check = hard_check.hard_check(c, spec, CFG.hard_check, LIB)
        target, actual = measure(c, "foot_r", start, point[1])
        feet = [mo.fk_frame(c, f) for f in range(c.frames)]
        z = [-parts["RightFoot"][1][2] for parts in feet]
        speeds = [(z[f]-z[f-1])*c.fps for f in range(start-3, start+1)]
        support = [parts["LeftFoot"][1] for parts in feet[start-4:44]]
        # One shared target in ground space, with aligned HRP x/z. Not a body-relative target.
        fits = {}
        for body in bodies.NAMES:
            parts = bodies.fit(c, body, [start])[0]
            x, y, z = parts["RightFoot"][1]
            fits[body] = round(math.dist(target, (x, y-bodies.ground(body), z)), 5)
        out.append(dict(variant=index, frame=start, ease=ease, ok=check.ok,
                        fixed_target_offline_stud=fits,
                        errors=[x.detail for x in check.issues if x.severity == "error"],
                        distance_stud=round(math.dist(actual, target), 5),
                        forward_speed_stud_s=[round(v, 3) for v in speeds],
                        peak_frame=start-3+speeds.index(max(speeds)),
                        left_foot_drift_3d=round(max(math.dist(support[0], x) for x in support), 5),
                        smoothed={k:v for k,v in c.meta.get("smoothed_flips", {}).items()
                                  if k.startswith("Right") and ("Leg" in k or "Foot" in k)}))
print(json.dumps(out, indent=2, ensure_ascii=False, allow_nan=False))
