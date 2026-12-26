"""Run from a clean export of fb1349a with PYTHONPATH=src. JSON to stdout."""
import json
import math
import statistics
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from animgen.config import load_config
from animgen.datatypes import MotionSpec
from animgen.tools import arm_clear, hard_check, loop, mixamo as mx, motion_ops as mo, program
from animgen.tools.generators import ProgramGenerator

LIB = Path("library")
CFG = load_config(Path("config/animgen.toml"))


def sources():
    for path in sorted((LIB / "programs").glob("*.json")):
        yield path.stem, json.loads(path.read_text())
    for path in sorted((LIB / "specs").glob("pt[1-5]_*.json")):
        spec = MotionSpec.from_dict(json.loads(path.read_text()))
        for index, variant in enumerate(ProgramGenerator.programs(spec)):
            yield f"{path.stem}/{index}", variant


def measure(c, track, f, v):
    parts = mo.fk_frame(c, f)
    side = "Right" if track.endswith("_r") else "Left"
    ground = [0, mo.ground_y(), 0]
    if track.startswith("hand"):
        base = {"h": "Head", "p": "LowerTorso", "c": "UpperTorso", "w": None}[v[3] if len(v) > 3 else "c"]
        rotation, origin = parts[base] if base else (mo.I3, ground)
        # Express the actual hand center back in the authored coordinate frame.
        xyz = mx.mv(mx.tr(rotation), mx.sub(parts[side + "Hand"][1], origin))
        return v[:3], [-xyz[0], xyz[1], -xyz[2]]
    # Compare centers, not the lowest corner to a center. Reuse the pitch pivot.
    return program.foot_part(v)[1], mx.sub(parts[side + "Foot"][1], ground)


def checks(c):
    spec = MotionSpec("audit", "idle", "", frames=c.frames, loop="loop" in c.meta,
                      start_pose=None, end_pose=None)
    check = hard_check.hard_check(c, spec, CFG.hard_check, LIB)
    row = dict(ok=check.ok, errors=[i.detail for i in check.issues if i.severity == "error"])
    if spec.loop:
        row.update(reported_extra=check.metrics["loop_seam_extra_deg"], **loop.seam_jerk(c))
    return row


def coords(v):
    return [round(x, 5) for x in v]


def inspect(name, p):
    stages = []
    original = arm_clear.clear_arms

    def capture(candidate, **kwargs):
        stages.append(deepcopy(candidate))
        result = original(candidate, **kwargs)
        stages.append(deepcopy(candidate))
        return result

    with patch.object(arm_clear, "clear_arms", capture):
        built = program.build(p, "audit")
    raw, cleared = stages
    keys, fractional = [], []
    for track, points in sorted(p["tracks"].items()):
        if not track.startswith(("hand_", "foot_")):
            continue
        for t, v, *_ in points:
            if int(t) != t:
                fractional.append([track, t])
                continue
            f = int(t)
            target, before = measure(raw, track, f, v)
            _, mid = measure(cleared, track, f, v)
            goal, after = measure(built, track, f, v)
            assert math.dist(target, goal) < 1e-6
            keys.append(dict(track=track, frame=f, target=coords(goal), actual=coords(after),
                             raw_error=round(math.dist(target, before), 5),
                             cleared_error=round(math.dist(goal, mid), 5),
                             clear_shift=round(math.dist(before, mid), 5),
                             smooth_shift=round(math.dist(mid, after), 5),
                             error=round(math.dist(goal, after), 5),
                             cleanup_shift=round(math.dist(before, after), 5)))
    return dict(name=name, hit=p.get("hit"), check=checks(built), fractional=fractional,
                smoothed=built.meta.get("smoothed_flips", {}), keys=keys)


def summarize(keys):
    values = sorted(k["error"] for k in keys)
    return dict(n=len(values), median=statistics.median(values), p95=values[math.ceil(.95*len(values))-1],
                maximum=values[-1], over_010=sum(x > .1 for x in values), over_025=sum(x > .25 for x in values),
                cleanup_over_010=sum(k["cleanup_shift"] > .1 for k in keys))


def probe():
    # Last unique sample is f29. f30 duplicates f0. Vary only head yaw.
    rows = []
    for angle in (0, 10, 20, 30):
        p = {"frames": 31, "loop": True, "life": 0, "tracks": {
            "head": [[0, [0, 0, 0]], [15, [10, 0, 0]], [28, [angle, 0, 0]], [29, [angle, 0, 0]]]}}
        rows.append(dict(yaw=angle, **checks(program.build(p, "probe"))))
    return rows


def validation():
    base = {"frames": 31, "tracks": {"head": [[0, [0, 0, 0]]]}}
    ref = program.build(base, "ref")
    rows = []
    for change in ({"tracks": {"head_r": [[0, [25, 0, 0]]]}}, {"fps": 0}, {"hit": True}):
        p = {**base, **change}
        row = dict(change=change, problems=program.validate(p))
        try:
            c = program.build(p, "probe")
            row.update(same_motion=(ref.rotations == c.rotations and ref.root == c.root),
                       fps=c.fps, strike_at=c.meta.get("strike_at"))
        except Exception as exc:
            row["exception"] = type(exc).__name__
        rows.append(row)
    return rows


if __name__ == "__main__":
    cases = [inspect(name, p) for name, p in sources()]
    assert len(cases) == 16
    stats = {limb: summarize([k for c in cases for k in c["keys"] if k["track"].startswith(limb)])
             for limb in ("hand", "foot")}
    print(json.dumps(dict(revision="fb1349a8987de38fca400ab39b0c427cb2717c06", summary=stats,
                          loop_probe=probe(), validator_probe=validation(), cases=cases),
                     ensure_ascii=False, indent=2, allow_nan=False))
