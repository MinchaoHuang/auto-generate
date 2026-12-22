"""出手评审图：不开 Studio，用 R15 方块人把出手前后逐帧画清楚，给评审看。

每个候选两张图，每格角上标帧号和秒数：
  <id>_overview.png  整段均匀取 12 帧，斜前方视角，不画轨迹。看整体节奏、起止姿势。
  <id>_strike.png    出手前后连续 8 帧，斜前方和正侧面各一行（4 帧一折），带双手和骨盆的轨迹线。
                     相机放在出手那只手的一侧，手臂不会被身体挡住。
均匀取帧会漏掉 0.1–0.2 秒的出手，所以第二张按 FK 找到的出手瞬间取连续帧。图上不标哪帧是出手，让评审自己判断。
"""

from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path
from typing import Any

from .. import r15
from ..datatypes import Candidate
from . import motion_ops as mo
from .beats import HANDS, _left_rest, _norm, _smooth_v, _vel
from .box_sheet import sample_frames
from .mixamo import REPO, find_blender

MIN_OUT_SPEED = 3.0  # stud/s，双手往外送的速度都低于这个就当没有出手
REST_WEIGHT = 0.5
SETTLE_DIST = 0.6  # stud
FAR_RATIO = 0.8
EXTEND_WINDOW_S = 0.35
BEFORE, AFTER = 3, 4  # 出手窗口：送得最快那帧之前 3 帧、之后 4 帧（30 fps 下刚好盖住拉满、送出、到头）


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


def elbow_bend(cand: Candidate, hand: str, f: int) -> int:
    """第 f 帧肘弯了多少度，0 是伸直。前臂横着折向身体内侧时，斜前方和侧面两个视角都看不出来，要靠这个数。"""
    p, side = mo.fk_frame(cand, f), hand[:-4]
    a, b = ([-row[1] for row in p[side + part][0]] for part in ("UpperArm", "LowerArm"))
    return round(math.degrees(math.acos(max(-1.0, min(1.0, sum(x * y for x, y in zip(a, b)))))))


def strike_frames(cand: Candidate, peak: int) -> list[int]:
    """出手窗口的 8 个连续帧（60 fps 的素材隔帧取），碰到片头片尾就整体平移。"""
    step = max(1, round((cand.fps or 30) / 30))
    count = BEFORE + AFTER + 1
    first = max(0, min(peak - BEFORE * step, cand.frames - 1 - (count - 1) * step))
    return [f for f in (first + i * step for i in range(count)) if f < cand.frames]


def _cell(cand: Candidate, f: int, yaw: float, trail: list[int] = (), foot: str | None = None) -> dict[str, Any]:
    parts = mo.fk_frame(cand, f)
    cell: dict[str, Any] = {"parts": parts, "yaw": yaw, "label": f"f{f}  {f / (cand.fps or 30):.2f}s"}
    if len(trail) > 1:
        tp = [mo.fk_frame(cand, t) for t in trail]
        cell["trails"] = {j: [p[j][1] for p in tp] for j in ("LeftHand", "RightHand", "LowerTorso", *([foot] if foot else []))}
    return cell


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


def sheets(cand: Candidate, at: int | None = None) -> list[dict[str, Any]]:
    """这个候选要画的图（没有出手就只有总览）。at：人工指定窗口中心帧（连击要看另一拳、或自动找错时用）。"""
    strike = find_strike(cand)
    foot = kick_foot(cand)
    if at is None and foot:  # 踢腿：窗口对着踢出去的脚，不对着手
        at = int(cand.meta["strike_at"])
    if at is not None:
        strike = {"hand": "RightHand", **(strike or {}), "peak": at}
    side = -1.0 if strike and strike["hand"] == "LeftHand" else 1.0
    out = [{"kind": "overview", "cols": 4, "cell": [560, 448],
            "cells": [_cell(cand, f, 28.0 * side) for f in sample_frames(cand.frames, 12)]}]
    if strike:
        fr = strike_frames(cand, strike["peak"])
        cells = []
        for a in range(0, len(fr), 4):
            for yaw in (35.0 * side, 90.0 * side):
                cells += [_cell(cand, f, yaw, fr[:a + k + 1], foot) for k, f in enumerate(fr[a:a + 4])]
        out.append({"kind": "strike", "cols": 4, "cell": [520, 440], "cells": cells})
    return out


def render(cands: list[Candidate], out_dir: Path, at: int | None = None,
           blender: str | None = None) -> dict[str, dict[str, Path]]:
    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    jobs, res = [], {}
    for c in cands:
        res[c.id] = {}
        for s in sheets(c, at):
            png = out_dir / f"{c.id}_{s['kind']}.png"
            png.unlink(missing_ok=True)
            jobs.append({**s, "out": str(png)})
            res[c.id][s["kind"]] = png
    job = out_dir / "strike_job.json"
    job.write_text(json.dumps({"sheets": jobs, "sizes": r15.PART_SIZES, "ground": mo.ground_y()}), encoding="utf-8")
    p = subprocess.run([find_blender(blender), "-b", "--factory-startup", "--python-exit-code", "1", "-P",
                        str(REPO / "scripts" / "strike_sheet.py"), "--", str(job)], capture_output=True, text=True)
    job.unlink()
    if p.returncode or not all(x.exists() for r in res.values() for x in r.values()):
        raise RuntimeError(f"出手评审图渲染失败：{(p.stderr or p.stdout)[-800:]}")
    return res
