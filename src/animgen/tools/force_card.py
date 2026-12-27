"""力度卡：用 FK 算出手有没有劲，不靠看图。作者写了 hit_part 就量那个部位（脚、膝、肩、头……），没写按手找。

数字都取自出手窗口（strike_sheet.find_strike 找到的“送得最快”和“到头”两帧）：
  speed         手相对上身往前、往上的最高速度，stud/s
  extend_s      手走完出手行程 10%–90% 用的时间，秒
  stop          到头后 0.1 秒内手速掉到峰值的多少，0 是钉住，1 是没减速
  pullback      出手前 0.5 秒里手往回拉了多远（沿出手方向），stud
  elbow_bend    到头时肘弯多少度，0 是伸直
  torso_turn    从蓄力到到头，上身绕竖直轴转了多少度
  hip_turn      同上，骨盆
  weight_shift  同上，骨盆往前移了多少 stud；rise 是往上升了多少（上勾拳蹬地）
  straightness  手的直线位移 / 实际路程，1 是直线
量的不是手时：hand 是那个部件，位置相对谁见 strike_sheet.part_track；elbow_bend 换成 knee_bend（脚），另给 travel（沿出手方向送了多远）和 forward（其中往角色前方多远，负的是往后）；
没有 score，因为两端的参考值是拿出拳定的。
card() 还给 flags：明显没劲的地方，写成一句话。阈值只用来提醒，不自动淘汰候选。
"""

from __future__ import annotations

import math
from typing import Any

from ..datatypes import Candidate
from . import motion_ops as mo
from .beats import _norm, _smooth_v, _vel
from .strike_sheet import find_strike, hit_part, limb_bend, part_track

WINDUP_S, STOP_S = 0.5, 0.1
NAMES = {"Hand": "手", "LowerArm": "肘", "UpperArm": "肩", "Foot": "脚", "LowerLeg": "膝", "Head": "头", "UpperTorso": "胸", "LowerTorso": "胯"}
LIMBS = ("Hand", "LowerArm", "Foot", "LowerLeg")
# (指标, 没劲的一端, 有劲的一端)。score 在两端之间线性取 0–1 再取平均，只在同一个 clip 的候选之间比，不是及格线。
# 两端参考现有候选：第 1–4 版直拳（手速 4–10，看图没劲）和第 5–6 版（16–19，看图有劲）
RAMPS = (("speed", 5.0, 20.0), ("extend_s", 0.30, 0.10), ("stop", 0.6, 0.1), ("pullback", 0.0, 1.0),
         ("torso_turn", 5.0, 45.0), ("body_drive", 0.0, 0.6))


def part_name(j: str) -> str:
    side = "左" if j.startswith("Left") else "右" if j.startswith("Right") else ""
    return side + NAMES[j.removeprefix("Left").removeprefix("Right")]


def _yaw(rot) -> float:
    """部件朝向（-Z）在水平面上的角度，度；往角色左边转为正。"""
    return math.degrees(math.atan2(rot[0][2], rot[2][2]))


def _turn(yaws: list[float]) -> float:
    """一段朝向里首尾的净转角，跨 ±180° 时接上。"""
    total = sum((b - a + 180.0) % 360.0 - 180.0 for a, b in zip(yaws, yaws[1:]))
    return abs(total)


def card(cand: Candidate) -> dict[str, Any] | None:
    """这个候选的力度卡；没有出手（待机、走路）返回 None。"""
    st = find_strike(cand)
    if not st:
        return None
    fps, hand, peak, contact = float(cand.fps or 30), st["hand"], st["peak"], st["contact"]
    parts = [mo.fk_frame(cand, f) for f in range(cand.frames)]
    rel = _smooth_v(part_track(parts, hand))
    v = _vel(rel, fps)
    fwd, up = max(0.0, -v[peak][2]), max(0.0, v[peak][1])
    n = math.hypot(fwd, up) or 1.0
    along = [(-r[2] * fwd + r[1] * up) / n for r in rel]
    if st.get("dir"):  # 按命中帧找到的出手，方向不限
        along = [sum(r[i] * st["dir"][i] for i in range(3)) for r in rel]
    first = max(0, peak - round(WINDUP_S * fps))
    start = min(range(first, peak + 1), key=along.__getitem__)  # 拉得最靠后的一帧：出手从这里开始
    travel = max(1e-6, along[contact] - along[start])

    def crossing(level: float) -> float:
        """along 第一次超过行程的 level 时的帧号（帧间线性插值）。"""
        y = along[start] + level * travel
        for f in range(start, contact):
            if along[f] <= y <= along[f + 1]:
                return f + (y - along[f]) / max(1e-6, along[f + 1] - along[f])
        return float(contact)

    speed = [_norm(x) for x in v]
    after = speed[contact:contact + round(STOP_S * fps) + 1]
    base = part_track(parts[start:contact + 1], hand)
    world = [p[hand][1] for p in parts[start:contact + 1]] if hand.endswith("Hand") else base
    path = sum(math.dist(a, b) for a, b in zip(world, world[1:]))
    pelvis = [p["LowerTorso"][1] for p in parts]
    out = {
        "hand": hand, "start": start, "peak": peak, "contact": contact, "speed": st["speed"],
        "extend_s": round((crossing(0.9) - crossing(0.1)) / fps, 3),
        "stop": round(min(after) / max(1e-6, max(speed[start:contact + 1])), 2),
        "pullback": round(max(along[first:start + 1]) - along[start], 2),
        **({"elbow_bend": limb_bend(cand, hand, contact)} if hand.endswith("Hand") else
           {"knee_bend": limb_bend(cand, hand, contact)} if hand.endswith("Foot") else {}),
        "torso_turn": round(_turn([_yaw(p["UpperTorso"][0]) for p in parts[start:contact + 1]])),
        "hip_turn": round(_turn([_yaw(p["LowerTorso"][0]) for p in parts[start:contact + 1]])),
        "weight_shift": round(pelvis[start][2] - pelvis[contact][2], 2),
        "rise": round(pelvis[contact][1] - pelvis[start][1], 2),
        "straightness": round(math.dist(world[0], world[-1]) / path, 2) if path > 1e-6 else 0.0,
    }
    if not hand.endswith("Hand"):
        out.update(travel=round(along[contact] - along[start], 2), forward=round(rel[start][2] - rel[contact][2], 2))
        out["flags"] = _part_flags(out)
        return out
    out["score"] = _score(out)
    out["flags"] = _flags(out, upward=up > fwd)
    return out


def _score(c: dict[str, Any]) -> float:
    vals = {**c, "body_drive": math.hypot(max(0.0, c["weight_shift"]), max(0.0, c["rise"]))}
    xs = [min(1.0, max(0.0, (vals[k] - lo) / (hi - lo))) for k, lo, hi in RAMPS]
    return round(sum(xs) / len(xs), 2)


def _flags(c: dict[str, Any], upward: bool) -> list[str]:
    out = []
    if c["speed"] < 10:
        out.append(f"出手慢：手速峰只有 {c['speed']} stud/s")
    if c["extend_s"] > 0.2:
        out.append(f"送出太久：{c['extend_s']} 秒")
    if c["stop"] > 0.5:
        out.append("到头后没有急停")
    if c["elbow_bend"] > 70 and not upward:
        out.append(f"手臂没打直：到头时肘弯 {c['elbow_bend']}°")
    if c["torso_turn"] < 15:
        out.append(f"上身几乎没转：{c['torso_turn']}°")
    if max(c["weight_shift"], c["rise"]) < 0.15:
        out.append(f"重心没动：骨盆前移 {c['weight_shift']}、上升 {c['rise']} stud")
    return out


def _part_flags(c: dict[str, Any]) -> list[str]:
    """不是手的部位：只提明显不对的，门槛比出拳松（还没有足够的样本定更细的）。"""
    name, limb, out = part_name(c["hand"]), c["hand"].endswith(LIMBS), []
    if c["speed"] < (8 if limb else 4):
        out.append(f"出手慢：{name}的速度峰只有 {c['speed']} stud/s")
    if c["travel"] < 0.5:
        out.append(f"{name}几乎没送出去：只走了 {c['travel']} stud")
    if c["hand"].endswith("Foot") and c["knee_bend"] > 70:
        out.append(f"腿没伸直：命中时膝弯 {c['knee_bend']}°")
    return out


def line(c: dict[str, Any]) -> str:
    """评审任务里的一行。不写命中是第几帧，评审知道了会带偏判断。"""
    if not c["hand"].endswith("Hand"):
        name = part_name(c["hand"])
        rel = {"LowerArm": "相对上身", "Foot": "相对骨盆", "LowerLeg": "相对骨盆"}.get(c["hand"].removeprefix("Left").removeprefix("Right"), "连同整个人")
        return (f"- 力度卡（FK 算，量的是{name}，{rel}）：速度峰 {c['speed']} stud/s，沿出手方向送出 {c['travel']} stud（其中往前 {c['forward']}），"
                f"送出 {c['extend_s']} 秒，出手前回拉 {c['pullback']} stud，" + (f"膝弯 {c['knee_bend']}°，" if "knee_bend" in c else "")
                + f"上身转 {c['torso_turn']}°，胯转 {c['hip_turn']}°，骨盆前移 {c['weight_shift']}、上升 {c['rise']} stud。"
                + "这个部位没有力度分，数字只作参考。" + ("没劲的地方：" + "；".join(c["flags"]) if c["flags"] else ""))
    return (f"- 力度卡（FK 算，力度以这里为准，不用从图上估）：手速峰 {c['speed']} stud/s，送出 {c['extend_s']} 秒，"
            f"到头后手速剩 {round(c['stop'] * 100)}%，出手前回拉 {c['pullback']} stud，肘弯 {c['elbow_bend']}°，"
            f"上身转 {c['torso_turn']}°，胯转 {c['hip_turn']}°，骨盆前移 {c['weight_shift']}、上升 {c['rise']} stud，"
            f"力度分 {c['score']}。" + ("没劲的地方：" + "；".join(c["flags"]) if c["flags"] else "没有明显没劲的地方"))
