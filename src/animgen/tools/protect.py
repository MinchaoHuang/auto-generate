"""保护区间：后处理和自动修法不许改的帧。命中、姿势标记、特效事件都在这里换算成同一种写法。

以前命中帧有几种记法（动作程序的 hit → meta["strike_at"]，力度层的 force_layer.keys.impact，spec.keyframes 里的 impact），
每个修复工具只认其中一两种，换个来源就会把命中那一帧改掉。凡是会改姿势的工具，动手前都问这里：

  spans(cand, spec)              全部保护区间 [{"frames": [起, 止], "joints": [...] | None, "why": ...}]，joints 是 None 表示全身
  locked(cand, spec)             {关节: 不许改的帧}
  allowed(cand, spec, 关节, 帧)   这一帧这个关节能不能改
  broken(cand)                   哪些 keep 没保住（硬指标用它，所以任何工具改坏了都会被拦下）

裁剪、变速后帧号要跟着换：用 remap()，strike_at 和 keep 一起换算。
"""

from __future__ import annotations

import math
from typing import Any, Callable

from .. import r15
from ..datatypes import Candidate, MotionSpec
from . import mixamo as mx

HIT_NAMES = ("impact", "hit", "strike", "contact")
SIDE = {"l": "Left", "r": "Right"}


def joints_of(part: str, ref: str = "c") -> list[str]:
    """keep 的部位 → 决定它位置的关节。手相对胸的只管手臂，其余参考系还要管躯干。"""
    if part == "hands_cross":
        return joints_of("hand_l") + joints_of("hand_r")
    limb, k = part.split("_")
    if limb == "foot":
        return ["LowerTorso", *(SIDE[k] + x for x in ("UpperLeg", "LowerLeg", "Foot"))]
    arm = [SIDE[k] + x for x in ("UpperArm", "LowerArm", "Hand")]
    return arm if ref == "c" else ["LowerTorso", *(["UpperTorso"] if ref != "p" else []), *(["Head"] if ref == "h" else []), "UpperTorso", *arm]


def frames_of(x: Any) -> list[int]:
    return [x, x] if isinstance(x, int) else [int(x[0]), int(x[1])]


def hit_frame(cand: Candidate) -> int | None:
    """候选自己记着的命中帧：套过力度层的看 force_layer.keys，作者写的看 strike_at。"""
    f = ((cand.meta.get("force_layer") or {}).get("keys") or {}).get("impact", cand.meta.get("strike_at"))
    return None if f is None else max(0, min(cand.frames - 1, int(round(f))))


def spans(cand: Candidate, spec: MotionSpec | None = None) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    m, n = cand.meta, cand.frames

    def add(a: float, b: float, joints: list[str] | None, why: str) -> None:
        a, b = max(0, round(a)), min(n - 1, round(b))
        row = {"frames": [a, b], "joints": joints, "why": why}
        if a <= b and not any(r["frames"] == row["frames"] and r["joints"] == joints for r in out):
            out.append(row)

    if m.get("strike_at") is not None:
        add(m["strike_at"], m["strike_at"], None, "命中帧")
    impact = ((m.get("force_layer") or {}).get("keys") or {}).get("impact")
    if impact is not None:
        add(impact, impact, None, "命中帧")
    for k in (spec.keyframes if spec else None) or []:
        if k.get("name") in HIT_NAMES and isinstance(k.get("frame"), (int, float)):
            add(k["frame"], k["frame"], None, "命中帧")
    for k in m.get("keep") or []:
        add(*frames_of(k["frames"]), joints_of(k["part"], k.get("ref", "c")), k.get("why") or f"要保住的 {k['part']}")
    return out


def locked(cand: Candidate, spec: MotionSpec | None = None) -> dict[str, set[int]]:
    out: dict[str, set[int]] = {}
    for s in spans(cand, spec):
        for j in s["joints"] or r15.JOINTS:
            out.setdefault(j, set()).update(range(s["frames"][0], s["frames"][1] + 1))
    return out


def allowed(cand: Candidate, spec: MotionSpec | None, joint: str, frame: int) -> bool:
    return frame not in locked(cand, spec).get(joint, ())


def remap(meta: dict[str, Any], to_new: Callable[[float], float], n: int) -> None:
    """裁剪、变速后把命中帧和 keep 换算到新帧号；整个落在外面的丢掉。原地修改。"""
    if meta.get("strike_at") is not None:
        f = round(to_new(meta["strike_at"]))
        if 0 <= f < n:
            meta["strike_at"] = int(f)
        else:
            meta.pop("strike_at")
    if "keep" in meta:
        rows = []
        for k in meta["keep"]:
            a0, b0 = frames_of(k["frames"])
            a, b = round(to_new(a0)), round(to_new(b0))
            if b < 0 or a >= n:
                continue
            row = {**k, "frames": [max(0, int(a)), min(n - 1, int(b))]}
            goal = k.get("goal")
            if goal:  # 逐帧目标跟着重采样
                row["goal"] = [_at(goal, (f - a) / max(1, b - a) * (len(goal) - 1)) for f in range(row["frames"][0], row["frames"][1] + 1)]
            rows.append(row)
        meta["keep"] = rows


def _at(rows: list[list[float]], x: float) -> list[float]:
    i = min(int(x), len(rows) - 1)
    j = min(i + 1, len(rows) - 1)
    return [round(a + (b - a) * (x - i), 4) for a, b in zip(rows[i], rows[j])]


def where(parts: dict[str, Any], part: str, ref: str) -> list[float]:
    """手（脚）中心在参考系里的 [左, 上, 前]，和动作程序的写法一致。"""
    from .motion_ops import ground_y

    limb, k = part.split("_")
    p = parts[SIDE[k] + limb.capitalize()][1]
    base = {"c": "UpperTorso", "h": "Head", "p": "LowerTorso"}.get(ref)
    if (limb == "foot" and ref != "p") or base is None:
        q = [p[0], p[1] - ground_y(), p[2]]
    else:
        q = mx.mv(mx.tr(parts[base][0]), mx.sub(p, parts[base][1]))
    return [-q[0], q[1], -q[2]]


def crossed(parts: dict[str, Any]) -> bool:
    """双臂还交叉着：两只手都越过身体中线。"""
    return where(parts, "hand_l", "c")[0] < 0 < where(parts, "hand_r", "c")[0]


def broken(cand: Candidate) -> list[dict[str, Any]]:
    """没保住的 keep：[{part, frames: 坏掉的帧, off: 最大偏差, at: 哪一帧, tol, why}]。"""
    from .motion_ops import fk_frame

    out = []
    for k in cand.meta.get("keep") or []:
        a, b = frames_of(k["frames"])
        bad, worst = [], (0.0, a)
        for i, f in enumerate(range(a, min(b, cand.frames - 1) + 1)):
            parts = fk_frame(cand, f)
            if k["part"] == "hands_cross":
                if not crossed(parts):
                    bad.append(f)
            elif k.get("goal"):
                d = math.dist(where(parts, k["part"], k.get("ref", "c")), k["goal"][i])
                worst = max(worst, (d, f))
                if d > k["tol"] + 0.005:
                    bad.append(f)
        if bad:
            out.append({"part": k["part"], "frames": bad, "off": round(worst[0], 2), "at": worst[1], "tol": k.get("tol"), "why": k.get("why", "")})
    return out
