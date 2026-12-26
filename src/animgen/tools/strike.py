"""体型适配用的出手检测。"""
from __future__ import annotations
import math
from typing import Any
from ..datatypes import Candidate
from . import motion_ops as mo
from .beats import HANDS, _left_rest, _norm, _smooth_v, _vel
MIN_OUT_SPEED = 3.0  # stud/s，双手往外送的速度都低于这个就当没有出手
REST_WEIGHT = 0.5
SETTLE_DIST = 0.6  # stud
FAR_RATIO = 0.8
EXTEND_WINDOW_S = 0.35
def find_strike(cand: Candidate) -> dict[str, Any] | None:
    """出手瞬间：{"hand", "peak"（往外送最快的帧）, "contact"（送到头的帧）, "speed"}。

    只算手相对上身往前、往上的速度。不能直接用手速峰：收拳常常比出拳还快，会把窗口带到收招上。
    抬手护架和收回护架也有往前、往上的分量，下面几种打对折（REST_WEIGHT）：
      从站立姿势抬起来的，往上的分量；
      往前送却离整段最远的前伸还差很多的（护架在胸前，出拳才伸到头），往前的分量；
      送完就停在片尾姿势的（收招）。"""
    if cand.meta.get("strike_at") is not None:
        return _strike_near(cand, int(cand.meta["strike_at"]))
    parts = [mo.fk_frame(cand, f) for f in range(cand.frames)]
    fps, best = float(cand.fps or 30), None
    win = round(EXTEND_WINDOW_S * fps)
    rels = {h: _smooth_v([[p[h][1][i] - p["UpperTorso"][1][i] for i in range(3)] for p in parts]) for h in HANDS}
    far = max(-r[2] for rel in rels.values() for r in rel)
    for h, rel in rels.items():
        # (往前, 往上) 两个分量，往后、往下的不算
        out = [(max(0.0, -v[2]), max(0.0, v[1])) for v in _vel(rel, fps)]

        def weigh(f: int) -> float:
            fwd, up = out[f]
            if max(-r[2] for r in rel[f:f + win + 1]) < FAR_RATIO * far:
                fwd *= REST_WEIGHT
            if _left_rest(rel, f, fps):
                up *= REST_WEIGHT
            settled = math.dist(rel[min(f + win, len(rel) - 1)], rel[-1]) < SETTLE_DIST
            return math.hypot(fwd, up) * (REST_WEIGHT if settled else 1.0)

        score = [weigh(f) for f in range(len(out))]
        f = max(range(len(score)), key=score.__getitem__)
        if best is not None and score[f] <= best["score"]:
            continue
        speed = _norm(out[f])
        if speed < MIN_OUT_SPEED:
            continue
        fwd, up = out[f][0] / speed, out[f][1] / speed
        along = [-r[2] * fwd + r[1] * up for r in rel]  # 沿出手方向走了多远
        end = min(len(along) - 1, f + win)
        top = max(along[f:end + 1])
        # 走完九成就算到头：之后常常还会慢慢往前蹭几帧
        contact = next(i for i in range(f, end + 1) if along[i] >= top - 0.1 * (top - along[max(0, f - 5)]))
        best = {"hand": h, "peak": f, "contact": contact, "speed": round(speed, 1), "score": score[f]}
    if best:
        best.pop("score")
    return best


def _strike_near(cand: Candidate, at: int) -> dict[str, Any] | None:
    """spec 标了命中帧（keypose 的 "hit": true）：在它前后找手相对上身最快的一帧，方向不限（往下劈、往下砸也算）。"""
    fps = float(cand.fps or 30)
    a, b = max(1, at - round(0.27 * fps)), min(cand.frames - 1, at + round(0.1 * fps))
    best = None
    for h in HANDS:
        rel = _smooth_v([[p[h][1][i] - p["UpperTorso"][1][i] for i in range(3)] for p in (mo.fk_frame(cand, f) for f in range(cand.frames))])
        v = _vel(rel, fps)
        f = max(range(a, b + 1), key=lambda x: _norm(v[x]))
        speed = _norm(v[f])
        if speed >= MIN_OUT_SPEED and (best is None or speed > best["speed"]):
            d = [x / speed for x in v[f]]
            along = [sum(r[i] * d[i] for i in range(3)) for r in rel]
            end = min(len(along) - 1, f + round(EXTEND_WINDOW_S * fps))
            top = max(along[f:end + 1])
            contact = next(i for i in range(f, end + 1) if along[i] >= top - 0.1 * (top - along[max(0, f - 5)]))
            best = {"hand": h, "peak": f, "contact": contact, "speed": round(speed, 1), "dir": d}
    return best


def kick_foot(cand: Candidate) -> str | None:
    """命中帧附近出招的是哪只脚：脚抬到膝盖以上、比手快才算踢。不是踢腿就返回 None。"""
    at = cand.meta.get("strike_at")
    if at is None:
        return None
    parts = [mo.fk_frame(cand, f) for f in range(max(0, int(at) - 4), min(cand.frames, int(at) + 4))]

    def top(j: str) -> float:
        return max(math.dist(a[j][1], b[j][1]) for a, b in zip(parts, parts[1:]))

    foot = max(("LeftFoot", "RightFoot"), key=top)
    high = max(p[foot][1][1] for p in parts) - mo.ground_y()
    return foot if high > 1.2 and top(foot) > 0.7 * max(top("LeftHand"), top("RightHand")) else None
