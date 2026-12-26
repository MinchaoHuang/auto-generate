"""Synthetic interoperability check. Pipe make (program branch) into check (dynamic worktree)."""
import json
import math
import sys

if sys.argv[1] == "make":
    from animgen.tools.program import build

    p = {"frames": 31, "life": 0, "hit": 15, "tracks": {"head": [[0, [0, 0, 0]]]}}
    c = build(p, "synthetic")
    c.rotations["RightHand"][15][2] += math.radians(30)
    print(json.dumps(c.to_dict()))
elif sys.argv[1] == "check":
    from animgen.datatypes import Candidate, MotionSpec
    from animgen.dynamic_fix import propose

    c = Candidate(**json.load(sys.stdin))
    f = c.meta["strike_at"]
    result = []
    for marks in ([], [{"frame": f, "name": "impact"}]):
        spec = MotionSpec("synthetic", "combat", "", frames=c.frames, start_pose=None,
                          end_pose=None, keyframes=marks)
        proposal, record = propose(c, [], spec)
        result.append(dict(strike_at=f, keyframes=marks, proposed=proposal is not None,
                           edits=record["edits"], reasons=record["reasons"]))
    print(json.dumps(result, indent=2, ensure_ascii=False))
else:
    raise SystemExit("specify make or check")
