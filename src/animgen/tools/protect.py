"""保护区间：后处理和自动修法不许改的帧。命中、姿势标记、特效事件都在这里换算成同一种写法。

以前命中帧有几种记法（动作程序的 hit → meta["strike_at"]，力度层的 force_layer.keys.impact，spec.keyframes 里的 impact），
每个修复工具只认其中一两种，换个来源就会把命中那一帧改掉。凡是会改姿势的工具，动手前都问这里：

  spans(cand, spec)              全部保护区间 [{"frames": [起, 止], "joints": [...] | None, "why": ...}]，joints 是 None 表示全身
  locked(cand, spec)             {关节: 不许改的帧}
  allowed(cand, spec, 关节, 帧)   这一帧这个关节能不能改

裁剪、变速后帧号要跟着换：用 remap()，strike_at 和 keep 一起换算。
"""

from __future__ import annotations

from typing import Any, Callable

from .. import r15
from ..datatypes import Candidate, MotionSpec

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
    """裁剪、变速后把命中帧和 keep 换算到新帧号；整个落在外面的 keep 丢掉。原地修改。"""
    if meta.get("strike_at") is not None:
        f = round(to_new(meta["strike_at"]))
        if 0 <= f < n:
            meta["strike_at"] = int(f)
        else:
            meta.pop("strike_at")
    if meta.get("keep"):
        rows = []
        for k in meta["keep"]:
            a, b = (round(to_new(x)) for x in frames_of(k["frames"]))
            if b >= 0 and a < n:
                rows.append({**k, "frames": [max(0, int(a)), min(n - 1, int(b))]})
        meta["keep"] = rows
