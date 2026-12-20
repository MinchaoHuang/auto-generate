"""候选之间差多少：同一个 spec 的几个候选两两比较，给编排判断“这一批是不是太像”。

两个量（都在 conform 之后、同样帧数上算）：
  joint_deg  逐帧逐关节旋转夹角的平均值（度）。姿势和节奏都会反映进来
  hand_stud  双手在根坐标系里的位置差，逐帧平均（stud）。最直观：手的轨迹差多远
summary 里 min 是最像的一对：min 很小说明有候选几乎重复，换说法或放松约束再出一批。
参考（光环展示动作，2026-12-20）：4 帧全身约束 + 同一句 prompt 的 4 个候选 hand_stud 平均 0.27、关节 6.9°，Max 觉得“都差不多”；
三种说法 × 三种约束松紧的 6 个候选 hand_stud 平均 0.82、关节 22.3°，草图上能看出是不同动作。
"""

from __future__ import annotations

import math
from itertools import combinations

from animgen.datatypes import Candidate
from animgen.tools.motion_ops import angle_between, euler_m, fk_frame

HANDS = ("LeftHand", "RightHand")


def _hands(c: Candidate) -> list[list[list[float]]]:
    return [[fk_frame(c, f)[h][1] for h in HANDS] for f in range(c.frames)]


def pair_distance(a: Candidate, b: Candidate, ha=None, hb=None) -> dict[str, float]:
    n = min(a.frames, b.frames)
    joints = [j for j in a.rotations if j in b.rotations]
    jd = sum(angle_between(euler_m(a.rotations[j][f]), euler_m(b.rotations[j][f]))
             for f in range(n) for j in joints) / max(1, n * len(joints))
    ha, hb = ha or _hands(a), hb or _hands(b)
    hd = sum(math.dist(ha[f][i], hb[f][i]) for f in range(n) for i in range(2)) / max(1, 2 * n)
    return {"joint_deg": round(math.degrees(jd), 2), "hand_stud": round(hd, 3)}


def diversity(cands: list[Candidate]) -> dict:
    hands = {c.id: _hands(c) for c in cands}
    pairs = {}
    for a, b in combinations(cands, 2):
        pairs[f"{a.id[-2:]}~{b.id[-2:]}"] = pair_distance(a, b, hands[a.id], hands[b.id])
    if not pairs:
        return {"pairs": {}, "summary": {}}
    summ = {}
    for k in ("joint_deg", "hand_stud"):
        vals = [p[k] for p in pairs.values()]
        summ[k] = {"mean": round(sum(vals) / len(vals), 3), "min": min(vals), "max": max(vals)}
    return {"pairs": pairs, "summary": summ}
