"""Diagnostic controls. Mutations are in memory and never used for playback."""
from copy import deepcopy
import sys
import json
import math
from pathlib import Path

from animgen import r15
from animgen.datatypes import Candidate, MotionSpec
from animgen.tools import evidence, force_card, hard_check, motion_ops as mo, program
from probe import CFG, horizontal


def charge():
    raw = json.loads(Path("library/selected/c1_shoulder_charge.json").read_text())
    original = Candidate(**raw["candidate"])
    def track(c):
        a0 = r15.JOINT_OFFSETS["RightUpperArm"][0]
        return [horizontal(mo.fk_frame(c,f)["UpperTorso"],a0) for f in range(c.frames)]
    ref = track(original)
    rows = []
    for mode in ("original", "freeze_left_at_18", "remove_root_z", "reverse_root_z"):
        c = deepcopy(original)
        if mode == "freeze_left_at_18":
            for j in ("LeftUpperArm","LeftLowerArm","LeftHand"):
                c.rotations[j] = [c.rotations[j][18]]*c.frames
        if mode in ("remove_root_z","reverse_root_z"):
            for p in c.root:
                p[2] *= 0 if mode=="remove_root_z" else -1
        path = track(c)
        rows.append(dict(mode=mode,card=force_card.card(c),
                         shoulder_max_xz_change=round(max(abs(a-b) for a,b in zip(ref,path)),5),
                         shoulder_advance_18_28=round((path[18]-path[28]).imag,5)))
    return dict(id=original.id,hit=original.meta["strike_at"],review=raw["review"]["score"],
                root_net=round(math.dist(original.root[0][::2],original.root[-1][::2]),4),cases=rows)


def slide():
    spec = MotionSpec("diagnostic","idle","",frames=61,start_pose=None,end_pose=None)
    base = program.build({"frames":61,"tracks":{"pelvis":[[0,[0,-.08,0]]]},"life":0},"still")
    rows = []
    for amplitude in (0, .3, .6):
        c = deepcopy(base)
        for f, p in enumerate(c.root):
            p[0] += amplitude*math.sin(math.pi*f/(c.frames-1))**2
        c.foot_pos = mo.compute_feet(c)
        chk = hard_check.hard_check(c,spec,CFG.hard_check,CFG.resolve("library_dir"))
        points = [p[::2] for p in c.foot_pos["LeftFoot"]]
        rows.append(dict(amplitude=amplitude,ok=chk.ok,issues=[x.detail for x in chk.issues],
                         net=round(math.dist(points[0],points[-1]),5),
                         max_step=round(max(math.dist(a,b) for a,b in zip(points,points[1:])),5),
                         max_drift=round(max(math.dist(points[0],a) for a in points),5)))
    return rows


def samples(path):
    rows = json.loads(path.read_text())
    result = []
    for row in rows:
        if "hit" not in row:
            continue
        grid = row["uniform"]["frames"]
        h = row["hit"]
        # One event-aware slot. No extra frames.
        anchored = evidence.sample(grid[-1]+1,len(grid),[{"frame":h}])
        assert h in anchored and len(anchored)==len(grid)
        # Distribute the 11 gaps on either side of h. Minimize the longest gap,
        # then the sum of squared gaps. This is a one-event pilot only.
        last, n = grid[-1], len(grid)-1
        def split(k):
            left = [round(j*h/k) for j in range(k)]
            return left + [h+round(j*(last-h)/(n-k)) for j in range(n-k+1)]
        def cost(frames):
            gaps = [b-a for a,b in zip(frames,frames[1:])]
            return max(gaps),sum(g*g for g in gaps)
        balanced = min((split(k) for k in range(1,n) if h>=k and last-h>=n-k),key=cost)
        assert h in balanced and len(set(balanced)) == len(grid)
        item = dict(clip=row["clip"],variant=row["variant"],hit=h)
        for name, frames in [("uniform",grid),("events",row["events"]["frames"]),("anchor",anchored),("balanced",balanced)]:
            item[name] = dict(frames=frames,gap=min(abs(f-h) for f in frames),
                              max_interval=max(b-a for a,b in zip(frames,frames[1:])))
        result.append(item)
    return result


if __name__ == "__main__":
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("probe.json")
    report = dict(charge=charge(), slide=slide(), sampling=samples(path))
    print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))
