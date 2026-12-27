"""特效自动配（确定性工具，不调用任何大模型）：从选定动作里找节拍，按规则选配方，写出特效计划草稿。

  animgen vfx-auto <clip>

输入：out/<clip>/selected.json（PC 端全流程写的，带 beats / curves / category / text）；没有它时按
picked.json → ranking.json 找选定候选，自己用 FK 算同样的节拍。
输出：library/vfx_plans/<clip>.json 和 out/<clip>/vfx.json（同一份），带 "candidate" 和 "auto" 说明块。
之后 agent 按 animgen-vfx skill 审草稿（可改），再在 Mac 上跑 animgen vfx <clip>。

节拍（和 selected.json 的 beats 同名）：windup 蓄力、release 出手、impact 受击、peak 高潮、
hold_start / hold_end 定格、airborne 离地、land 落地。
规则（对应 animgen-vfx/design.md）：全片只有一个最重的节点，其余降到 0.6–0.7 且不带镜头和后期；
marker 之间至少隔 9 帧（0.3 秒）；手势类动作只配轻量的光带和光点。
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from animgen.datatypes import Candidate

HANDS = ("RightHand", "LeftHand")
MIN_GAP = 9  # 帧


# ---------------------------------------------------------------- 曲线和节拍
def _dist(a, b) -> float:
    return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3)))


def _smooth(xs: list[float], k: int = 1) -> list[float]:
    n = len(xs)
    return [sum(xs[max(0, i - k):min(n, i + k + 1)]) / (min(n, i + k + 1) - max(0, i - k)) for i in range(n)]


def curves(cand: Candidate) -> dict[str, Any]:
    """逐帧曲线：手速度（stud/s）、手伸出距离、手高（相对头顶）、根高度、双脚离地高度、上身速度。"""
    from animgen.tools.motion_ops import fk_frame

    fps, n = cand.fps, cand.frames
    fk = [fk_frame(cand, f) for f in range(n)]
    pos = {p: [fk[f][p][1] for f in range(n)] for p in (*HANDS, "UpperTorso", "Head", "LowerTorso", "LeftFoot", "RightFoot")}

    def speed(series):
        out = []
        for f in range(n):
            a, b = series[max(0, f - 1)], series[min(n - 1, f + 1)]
            out.append(_dist(a, b) * fps / max(1, min(n - 1, f + 1) - max(0, f - 1)))
        return _smooth(out)

    foot0 = min(pos["LeftFoot"][0][1], pos["RightFoot"][0][1])
    return {
        "fps": fps, "frames": n,
        "hand_speed": {h: [round(x, 3) for x in speed(pos[h])] for h in HANDS},
        "foot_speed": {h: [round(x, 3) for x in speed(pos[h])] for h in ("LeftFoot", "RightFoot")},
        "hand_reach": {h: [round(_dist(pos[h][f], pos["UpperTorso"][f]), 3) for f in range(n)] for h in HANDS},
        "hand_above_head": {h: [round(pos[h][f][1] - pos["Head"][f][1], 3) for f in range(n)] for h in HANDS},
        "root_height": [round(pos["LowerTorso"][f][1] - pos["LowerTorso"][0][1], 3) for f in range(n)],
        "feet_height": [round(min(pos["LeftFoot"][f][1], pos["RightFoot"][f][1]) - foot0, 3) for f in range(n)],
        "torso_speed": [round(x, 3) for x in speed(pos["UpperTorso"])],
        # 以 HumanoidRootPart 为原点（-Z 前方）的手和头位置，程序化修饰草稿用来定 offset
        "hand_pos": {h: [[round(v, 3) for v in pos[h][f]] for f in range(n)] for h in HANDS},
        "head_pos": [[round(v, 3) for v in pos["Head"][f]] for f in range(n)],
    }


def _local_maxima(xs: list[float], floor: float) -> list[int]:
    return [i for i in range(1, len(xs) - 1) if xs[i] >= floor and xs[i] >= xs[i - 1] and xs[i] > xs[i + 1]]


def detect_beats(c: dict[str, Any]) -> list[dict[str, Any]]:
    fps, n = c["fps"], c["frames"]
    beats: list[dict[str, Any]] = []

    def add(kind, f, joint, strength):
        beats.append({"kind": kind, "frame": int(f), "t": round(f / fps, 3), "joint": joint,
                      "strength": round(max(0.0, min(1.0, strength)), 2)})

    # 离地 / 落地：双脚都高于起始 0.5 stud 连续 ≥ 4 帧
    fh = c["feet_height"]
    f = 0
    while f < n:
        if fh[f] > 0.5:
            g = f
            while g < n and fh[g] > 0.5:
                g += 1
            if g - f >= 4:
                add("airborne", f, "Root", min(1.0, max(fh[f:g]) / 2.5))
                if g < n:
                    add("land", g, "Root", min(1.0, max(fh[f:g]) / 2.5))
                # 蓄力：离地前 25 帧内根最低点
                lo = max(0, f - 25)
                if f - lo >= 3:
                    k = min(range(lo, f), key=lambda i: c["root_height"][i])
                    if c["root_height"][k] < -0.15:
                        add("windup", k, "Root", min(1.0, -c["root_height"][k] / 1.0))
            f = g
        f += 1

    # 出手：手速度峰（≥ 6 stud/s 且 ≥ 全片峰值的 55%），之后 8 帧内速度跌到 45% 以下；落在伸得最远的那帧
    top = max(max(c["hand_speed"][h]) for h in HANDS) or 1.0
    for h in HANDS:
        sp, reach = c["hand_speed"][h], c["hand_reach"][h]
        for p in _local_maxima(sp, max(6.0, 0.55 * top)):
            tail = sp[p:min(n, p + 9)]
            if min(tail) > 0.45 * sp[p]:
                continue  # 连续挥动（挥手这类），不是一次出手
            k = max(range(p, min(n, p + 7)), key=lambda i: reach[i])
            add("release", k, h, sp[p] / max(top, 12.0))
            lo = max(0, k - 25)
            if k - lo >= 4:
                w = min(range(lo, k - 2), key=lambda i: reach[i])
                if reach[k] - reach[w] > 0.6 and w >= 3:
                    add("windup", w, h, (reach[k] - reach[w]) / 2.5)

    # 高潮：双手（或一只）高过头顶，取达到最高点 95% 的第一帧；之后的低速段是定格
    above = [max(c["hand_above_head"][h][f] for h in HANDS) for f in range(n)]
    if max(above) > 0.3:
        m = max(above)
        k = next(f for f in range(n) if above[f] >= 0.9 * m)
        add("peak", k, "RightHand" if c["hand_above_head"]["RightHand"][k] >= c["hand_above_head"]["LeftHand"][k] else "LeftHand",
            min(1.0, m / 1.5))
        total = [sum(c["hand_speed"][h][f] for h in HANDS) for f in range(n)]
        s0 = next((f for f in range(k, min(n, k + 12)) if total[f] < 3.0), None)
        if s0 is not None:
            g = s0
            while g < n and total[g] < 3.0:
                g += 1
            if g - s0 >= 10:
                add("hold_start", s0, "Root", 0.5)
                add("hold_end", g - 1, "Root", 0.5)

    # 受击：前 60% 里上身速度峰
    ts = c["torso_speed"]
    lim = max(2, int(n * 0.6))
    k = max(range(lim), key=lambda i: ts[i])
    if ts[k] > 2.0:
        add("impact", k, "UpperTorso", min(1.0, ts[k] / 8.0))

    beats.sort(key=lambda b: b["frame"])
    return beats


# ---------------------------------------------------------------- 选配方
KEYWORDS = [
    ("aura", ("光环", "aura")),
    ("sad", ("失望", "叹气", "沮丧", "sad", "disappoint", "sigh")),
    ("hit", ("受击", "被击", "击中", "踉跄", "hit", "stagger")),
    ("gesture", ("挥手", "招手", "招呼", "打招呼", "wave", "beckon", "greet")),
    ("jump", ("跳", "jump", "leap")),
    ("cheer", ("欢呼", "庆祝", "胜利", "cheer", "celebrat", "victory")),
    ("strike", ("拳", "踢", "施法", "火球", "推出", "punch", "kick", "cast", "fireball", "strike", "slash")),
]


RAM_NOT = ("拳", "踢", "蹬", "踹", "掌", "肘", "膝", "punch", "kick")

# 类别已经说明谁打谁时，和它矛盾的关键词不算数：攻击动作写“撞完踉跄一步”不是挨打，“ice wave”不是挥手；
# 受击动作写“被一拳打倒”不是出拳
CONFLICTS = {"combat": ("sad", "hit", "gesture"), "reaction": ("strike",)}


def classify(text: str, category: str) -> str:
    t = (text or "").lower()
    skip = CONFLICTS.get(category or "", ())
    for name, words in KEYWORDS:
        if name not in skip and any(w in t for w in words):
            return name
    return {"combat": "strike", "reaction": "hit", "npc": "gesture"}.get(category or "", "cheer")


def _ram_part(text: str) -> str | None:
    """用身体撞人的攻击（肩撞、头撞）打中敌人的部位；出拳、踢腿或没写“撞”的返回 None。"""
    t = (text or "").lower()
    if not any(w in t for w in ("撞", "shoulder charge", "body slam", "headbutt")) or any(w in t for w in RAM_NOT):
        return None
    if any(w in t for w in ("头撞", "头槌", "headbutt")):
        return "Head"
    side = next((s for s, words in (("Right", ("右肩", "right shoulder")), ("Left", ("左肩", "left shoulder")))
                 if any(w in t for w in words)), None)
    return f"{side}UpperArm" if side else "UpperTorso"


def _pick(beats, kind, best=True):
    xs = [b for b in beats if b["kind"] == kind]
    if not xs:
        return None
    return max(xs, key=lambda b: b["strength"]) if best else xs[0]


def _hands_attach(beat, beats) -> str:
    """出手时两只手速度都高（≥ 70%）就挂双手，否则只挂出手的那只。"""
    other = [b for b in beats if b["kind"] == beat["kind"] and b["joint"] != beat["joint"]
             and abs(b["frame"] - beat["frame"]) <= 4 and b["strength"] >= 0.7 * beat["strength"]]
    return "$hands" if other else beat["joint"]


def _gesture_hand(c) -> tuple[str, int, int]:
    """手势类：运动量最大的那只手，以及手举起 / 伸出到位的那一段（抬手和放下是起势收势，不配特效）。
    手的抬高或伸出比开头多 0.3 stud 以上时，取它到达最大值 60% 的整段；否则退回手速度超过阈值的整段。"""
    h = max(HANDS, key=lambda x: sum(c["hand_speed"][x]))
    up, rc = c["hand_above_head"][h], c["hand_reach"][h]
    off = [max(up[f] - up[0], rc[f] - rc[0]) for f in range(len(up))]
    top = max(off)
    if top > 0.3:
        act = [f for f, v in enumerate(off) if v >= 0.6 * top]
        return h, act[0], act[-1]
    sp = c["hand_speed"][h]
    # 跳过开头淡入（前 5 帧），阈值用这只手峰值速度的 35%，避免把从 idle 抬手的那点速度当成手势
    thr = max(2.0, 0.35 * max(sp))
    act = [f for f, v in enumerate(sp) if v > thr and f >= 5] or [5]
    return h, act[0], act[-1]


def loop_plan(cand_id: str, loop: dict[str, Any], frames: int) -> dict[str, Any]:
    """循环动作（tools/loop.py 做的）：走跑在每个落脚帧放 step_L / step_R + 轻量 footstep 配方；待机不放特效。
    程序化只加 foot_plant（移动时锁站立脚，见 ProceduralLayers）。不套“全片一个最重节点”的规则：循环每圈都触发，不能有重的。"""
    moving = loop.get("speed", 0.0) > 0.5
    markers, effects, notes = [], [], []
    if moving:
        for s in loop.get("footsteps", []):
            if s["frame"] >= frames - 1:  # 最后一帧和第 0 帧相同，放在第 0 帧就够
                continue
            name = "step_" + s["foot"][0]
            if any(m["name"] == name for m in markers):
                name += str(sum(1 for m in markers if m["name"].startswith(name)) + 1)
            markers.append({"name": name, "frame": s["frame"]})
            effects.append({"marker": name, "recipe": "footstep", "attach": s["foot"]})
            notes.append(f"{name}@{s['frame']} → footstep：{s['foot']} 落地")
    kind = "locomotion" if moving else "idle_loop"
    if not markers:
        notes.append("循环待机：不放特效 marker" if not moving else "没测到落脚帧，没放脚步 marker")
    markers.sort(key=lambda m: m["frame"])
    return {
        "candidate": cand_id,
        "note": f"animgen vfx-auto 草稿（循环动作 {kind}，周期 {loop.get('period_s')}s，自然速度 {loop.get('speed')} stud/s）。"
                + "；".join(notes),
        "markers": markers,
        "effects": effects,
        "procedural": [{"layer": "foot_plant"}],
        "loop": {k: loop[k] for k in ("period_s", "speed", "heading_deg", "in_place") if k in loop},
        "auto": {"kind": kind, "beats": [], "decisions": notes},
    }


def plan_from_beats(clip: str, cand_id: str, beats: list[dict[str, Any]], c: dict[str, Any] | None,
                    text: str, category: str, frames: int, fps: int, strike_at: int | None = None,
                    strike_part: str | None = None) -> dict[str, Any]:
    """strike_at：生成或力度层已经知道的命中帧（strike_frame），离测到的节拍不远时以它为准。strike_part：作者写的出手部位（hit_part）。"""
    kind = classify(text, category)
    picks: list[tuple[str, int, dict[str, Any], str]] = []  # (marker 名, 帧, 条目, 理由)
    strike_rel: dict[str, Any] | None = None

    def want(name, frame, entry, why):
        picks.append((name, int(max(0, min(frames - 1, frame))), entry, why))

    if kind == "aura":
        pk = _pick(beats, "peak")
        hs, he = _pick(beats, "hold_start", best=False), _pick(beats, "hold_end", best=False)
        if pk:
            rel = [b for b in beats if b["kind"] == "release" and b["frame"] <= pk["frame"]]
            if rel:
                r0 = min(rel, key=lambda b: b["frame"])
                sw = max(0, r0["frame"] - 8)
                want("raise", sw, {"recipe": "swing", "attach": "$hands",
                                   "params": {"trail_layers": {"duration": round((pk["frame"] - sw) / fps, 2)}}},
                     f"举手加速段（第 {sw} 帧起）挂拖尾")
            want("peak", pk["frame"], {"recipe": "peak", "attach": "$hands", "intensity": 0.7}, f"双手到顶（第 {pk['frame']} 帧）")
            mid = (hs["frame"] + he["frame"]) // 2 if hs and he else pk["frame"] + 15
            want("aura", mid, {"recipe": "aura_reveal"}, f"定格中段（第 {mid} 帧）光环亮相，全片最重")
        else:
            kind = "strike"
    if kind == "strike":
        rel = _pick(beats, "release")
        if rel is None and c is not None:
            # 没有干脆的“速度峰 + 骤停”（比如推出去后停住不收），退回到全片手速最快、之后伸得最远的那帧
            h = max(HANDS, key=lambda x: max(c["hand_speed"][x]))
            sp, reach = c["hand_speed"][h], c["hand_reach"][h]
            p = max(range(len(sp)), key=lambda i: sp[i])
            k = max(range(p, min(len(sp), p + 7)), key=lambda i: reach[i])
            rel = {"kind": "release", "frame": k, "t": round(k / fps, 3), "joint": h, "strength": 0.6, "fallback": True}
            beats = beats + [rel]
        if rel and c is not None and rel.get("joint") in HANDS:
            # selected.json 的 release 是速度峰；命中要放在手打到底、速度掉到峰值 45% 以下的那一帧（最多往后 8 帧）
            sp = c["hand_speed"][rel["joint"]]
            f0 = rel["frame"]
            stop = next((i for i in range(f0, min(len(sp), f0 + 9)) if sp[i] < 0.45 * max(sp[max(0, f0 - 2):f0 + 3])), None)
            if stop is not None and stop != f0:
                rel = {**rel, "frame": stop, "t": round(stop / fps, 3), "from_peak": f0}
        solo = None
        if rel and strike_at is not None and c is not None:
            # 命中帧已知：不管离测到的节拍多远都以它为准（斜劈举手过头那一下也会被测成 release），手取命中前最快的那只
            top = {h: max(c["hand_speed"][h][max(0, strike_at - 6):strike_at + 1]) for h in HANDS}
            h = max(HANDS, key=lambda x: top[x])
            solo = h if min(top.values()) < 0.6 * top[h] else None
            if rel["frame"] != strike_at:
                rel = {**rel, "frame": strike_at, "t": round(strike_at / fps, 3), "joint": h, "from_beat": rel["frame"]}
        fs = (c or {}).get("foot_speed")
        if rel and fs and any(w in text.lower() for w in ("踢", "蹬", "踹", "kick")):
            # 踢腿：出招的是脚。命中取已知帧，没有就取脚最快那帧；特效挂脚上，手不去够目标
            k = strike_at if strike_at is not None else max(range(frames), key=lambda i: max(v[i] for v in fs.values()))
            solo = max(fs, key=lambda x: max(fs[x][max(0, k - 4):k + 3]))
            rel = {**rel, "frame": k, "t": round(k / fps, 3), "joint": solo}
        part = strike_part or _ram_part(text)
        if rel and part:
            # 撞人：打中敌人的是身体，不是手；挂在手上特效会偏，hand_reach 还会把手拉向敌人
            solo = part
            rel = {**rel, "joint": part}
        if rel:
            att = solo or _hands_attach(rel, beats)
            wu = [b for b in beats if b["kind"] == "windup" and b["frame"] < rel["frame"] - 4]
            if not wu and c is not None:
                # 没测到 windup：出手前 25 帧里根下沉最深 ≥ 0.15 stud 时，下沉开始（到最深 30%）那帧当蓄力
                rh = c["root_height"]
                lo = max(0, rel["frame"] - 25)
                m = min(range(lo, rel["frame"]), key=lambda i: rh[i], default=None)
                if m is not None and rh[m] < -0.15:
                    w0 = next(i for i in range(lo, m + 1) if rh[i] <= 0.3 * rh[m])
                    wu = [{"kind": "windup", "frame": w0, "joint": "Root", "strength": 0.5, "fallback": True}]
            if wu:
                w = max(wu, key=lambda b: b["frame"])
                want("windup", w["frame"], {"recipe": "windup", "intensity": 0.7},
                     f"开始下沉蓄力（第 {w['frame']} 帧）" if w.get("joint") == "Root" else f"出手前手收得最近（第 {w['frame']} 帧）")
            sw = max(0, rel["frame"] - 8)
            want("swing", sw, {"recipe": "swing", "attach": att,
                               "params": {"trail_layers": {"duration": round((rel["frame"] - sw + 4) / fps, 2)}}},
                 "出手前 8 帧挂拖尾")
            strike_rel = rel
            want("release", rel["frame"], {"recipe": "impact", "attach": att},
                 (f"{part} 打中" if part else f"{rel['joint']} 速度峰后伸到最远") + f"（第 {rel['frame']} 帧），全片最重")
        else:
            kind = "cheer"
    if kind == "jump":
        wu = _pick(beats, "windup")
        land = _pick(beats, "land", best=False)
        air = _pick(beats, "airborne", best=False)
        if land and strike_at is not None and 0 < strike_at - land["frame"] <= 8:
            land = {**land, "frame": strike_at}  # 跃起砸地：脚先落地，特效等拳头砸到地上那一帧
        if wu:
            want("windup", wu["frame"], {"recipe": "windup", "intensity": 0.8}, f"起跳前蹲到最低（第 {wu['frame']} 帧）")
        if air:
            want("takeoff", air["frame"], {"recipe": "swing", "attach": "$feet", "intensity": 0.7,
                                           "params": {"trail_layers": {"duration": 0.35, "width": 0.5}}},
                 f"双脚离地（第 {air['frame']} 帧）挂脚下拖尾")
        if land:
            want("land", land["frame"], {"recipe": "land"}, f"落地（第 {land['frame']} 帧），全片最重")
        if not land:
            kind = "cheer"
    if kind == "cheer":
        pk = _pick(beats, "peak")
        land = _pick(beats, "land", best=False)
        if pk:
            want("peak", pk["frame"], {"recipe": "peak", "attach": "$hands"}, f"双手到顶（第 {pk['frame']} 帧），全片最重")
            if land and land["frame"] > pk["frame"]:
                want("land", land["frame"], {"recipe": "land", "intensity": 0.6}, f"欢呼跳起后落地（第 {land['frame']} 帧）")
        elif land:
            want("land", land["frame"], {"recipe": "land"}, "没有高举，用落地当高潮")
    if kind == "hit":
        im = _pick(beats, "impact")
        hs = next((b for b in beats if b["kind"] == "hold_start" and b.get("joint") == "Head"), None)
        if im:
            # 受击闪光要比身体后仰早一点：上身速度峰往前 3 帧
            f, why = max(0, im["frame"] - 3), f"上身速度峰（第 {im['frame']} 帧）前 3 帧，全片最重"
        elif hs:
            # 后仰到底（头部定格开始）往前 0.25 秒，大约是刚开始被推开的那一帧
            f, why = max(0, hs["frame"] - round(0.25 * fps)), f"后仰到底（第 {hs['frame']} 帧）前 0.25 秒，全片最重"
        else:
            f, why = int(frames * 0.1), "没测到节拍，取片长 10%"
        want("impact", f, {"recipe": "hit_react"}, why)
    if kind == "sad":
        # 低头叹气：beats.py 给的头部定格（hold_start, joint=Head）往前 0.4 秒，让调色拉满时正好头垂到底；
        # 否则用上身速度峰（沉肩），再不行取片长 40%
        hs = next((b for b in beats if b["kind"] == "hold_start" and b.get("joint") == "Head"), None)
        im = _pick(beats, "impact")
        if hs:
            f = max(0, hs["frame"] - round(0.4 * fps))
            why = f"头垂到底前 0.4 秒（定格从第 {hs['frame']} 帧开始）"
        elif im:
            f, why = im["frame"], f"上身下沉最快（第 {im['frame']} 帧）"
        else:
            f, why = int(frames * 0.4), "没测到节拍，取片长 40%"
        want("slump", f, {"recipe": "deflate"}, why)
    if kind == "gesture" and c is not None:
        h, a, b = _gesture_hand(c)
        hs = _pick(beats, "hold_start", best=False)
        if hs and a < hs["frame"] < b:
            a = hs["frame"]  # 手到位、停住开始做手势的那一帧
        want("gesture", a, {"recipe": "sparkle", "attach": h,
                            "params": {"trail_layers": {"duration": round(max(0.3, (b - a) / fps), 2)}}},
             f"{h} 运动量最大，第 {a}–{b} 帧举起 / 伸出到位")

    # marker 去重：拖尾（swing）只是铺垫，位置不受限；其余节点之间至少隔 MIN_GAP 帧，太近的后者往后挪，放不下就丢
    # 命中、落地要卡准帧，不能挪：离它太近的蓄力提前，而不是把命中往后推（2026-12-22 上勾拳的命中特效曾因此晚 4 帧）
    hits = [f for _, f, e, _ in picks if e.get("recipe") in ("impact", "land", "hit_react")]
    picks = [(nm, max(0, min([f] + [h - MIN_GAP for h in hits if f < h < f + MIN_GAP])) if e.get("recipe") == "windup" else f, e, why)
             for nm, f, e, why in picks]
    picks.sort(key=lambda x: x[1])
    markers, effects, notes, last, used = [], [], [], -99, set()
    for name, frame, entry, why in picks:
        if entry.get("recipe") != "swing":
            if frame - last < MIN_GAP:
                frame = last + MIN_GAP
            if frame >= frames:
                notes.append(f"丢掉 {name}：离上一个节点太近，放不下")
                continue
            last = frame
        prev = markers[-1] if markers else None
        if entry.get("recipe") == "swing" and prev and 0 <= frame - prev["frame"] < MIN_GAP:
            # 拖尾离上一个节点太近：不单独放 marker，挂到上一个节点上，用 delay 对上开始挥动的那一帧
            d = round((frame - prev["frame"]) / fps, 2)
            effects.append({"marker": prev["name"], **entry, **({"delay": d} if d else {})})
            notes.append(f"{name} 并进 {prev['name']}（delay {d}s）→ swing：{why}")
            continue
        mname, i = name, 2
        while mname in used:
            mname, i = f"{name}{i}", i + 1
        used.add(mname)
        markers.append({"name": mname, "frame": frame})
        effects.append({"marker": mname, **entry})
        notes.append(f"{mname}@{frame} → {entry['recipe']}：{why}")
    markers.sort(key=lambda m: m["frame"])

    return {
        "candidate": cand_id,
        "note": f"animgen vfx-auto 草稿（动作类型 {kind}）。" + "；".join(notes),
        "markers": markers,
        "effects": effects,
        "procedural": procedural_draft(kind, strike_rel, c, frames, notes),
        "auto": {"kind": kind, "beats": beats, "decisions": notes},
    }


def procedural_draft(kind: str, rel: dict[str, Any] | None, c: dict[str, Any] | None, frames: int,
                     notes: list[str]) -> list[dict[str, Any]]:
    """程序化修饰草稿（运行时代码见 studio/src/ProceduralLayers.luau）：
    - foot_plant 都加；
    - 出招（strike）：出手那只手在命中帧前后用 hand_reach 拉到游戏传入的 "enemy"，头和上身 look_at "enemy"；
    - 手势（gesture，招手、打招呼）：look_at "focus"（游戏传对话对象或玩家）。
    target 名在游戏里没传时这一层自动跳过；offset 只给预览和 playtest 检查用（hand_reach 的 offset 就是动画里命中帧的手位置，
    检查时可以改成偏一点的位置看 IK 拉手的效果）。"""
    layers: list[dict[str, Any]] = [{"layer": "foot_plant"}]
    if c is None or "hand_pos" not in c:
        return layers
    def ahead(f: int) -> list[float]:
        return [0.0, round(c["head_pos"][f][1], 2), -6.0]
    if kind == "strike" and rel and rel.get("joint") in HANDS:
        f, side = int(rel["frame"]), rel["joint"].replace("Hand", "")
        win = {"start": max(0, f - 8), "peak": f, "release": min(frames - 1, f + 2), "finish": min(frames - 1, f + 8)}
        layers.append({"layer": "look_at", "params": {"target": "enemy", "offset": ahead(f), "weight": 0.5}})
        layers.append({"layer": "hand_reach", "params": {"side": side, "target": "enemy",
                                                         "offset": c["hand_pos"][rel["joint"]][f], "window": win}})
        notes.append(f"程序化：{side} 手第 {win['start']}–{win['finish']} 帧拉向 enemy（命中第 {f} 帧），看向 enemy")
    elif kind == "gesture":
        layers.append({"layer": "look_at", "params": {"target": "focus", "offset": ahead(0), "weight": 0.5}})
        notes.append("程序化：看向 focus（对话对象 / 玩家）")
    return layers


# ---------------------------------------------------------------- 入口
def _selected(out: Path) -> dict[str, Any]:
    sel = out / "selected.json"
    if sel.exists():
        return json.loads(sel.read_text(encoding="utf-8"))
    for name, key in (("picked.json", "picked"),):
        p = out / name
        if p.exists():
            return {"candidate": json.loads(p.read_text(encoding="utf-8"))[key]}
    p = out / "ranking.json"
    if p.exists():
        return {"candidate": json.loads(p.read_text(encoding="utf-8"))["ranking"][0]["candidate_id"]}
    raise SystemExit(f"{out} 里没有 selected.json / picked.json / ranking.json，先选定动作")


def _fk_beats(cand: Candidate, c: dict[str, Any]) -> list[dict[str, Any]]:
    """没有 selected.json 的 beats 时：本模块的 FK 节拍，再补上 tools/beats.py 测到的定格（头部定格管垂头、受击后仰，
    双手定格管手势），这两类本模块测不到。"""
    beats = detect_beats(c)
    try:
        from animgen.tools.beats import detect_beats as shared_beats
    except ImportError:
        return beats
    have = {b["kind"] for b in beats}
    extra = [b for b in shared_beats(cand) if b["kind"] in ("hold_start", "hold_end") and b["kind"] not in have]
    return sorted(beats + extra, key=lambda b: b["frame"])


def strike_frame(cand: Any) -> int | None:
    """候选自己记着的命中帧，见 protect.hit_frame。"""
    from animgen.tools.protect import hit_frame

    return hit_frame(cand)


def vfx_auto(out_dir: Path, library_dir: Path, clip: str, verbose: bool = True, force: bool = False) -> dict[str, Any]:
    out = out_dir / clip
    sel = _selected(out)
    cid = sel["candidate"]
    cfile = Path(sel["candidate_file"]) if sel.get("candidate_file") else out / "candidates" / f"{cid}.json"
    if not cfile.is_absolute():
        cfile = out_dir.parent / cfile if not cfile.exists() else cfile
    cand = Candidate(**json.loads(cfile.read_text(encoding="utf-8")))
    text, category = sel.get("text", ""), sel.get("category", "")
    if not text:
        prev = out / "preview.json"
        if prev.exists():
            spec = json.loads(prev.read_text(encoding="utf-8")).get("spec", {})
            text, category = spec.get("request") or spec.get("text", ""), spec.get("category", "")
    lp = cand.meta.get("loop") or {}
    if lp and "error" not in lp:
        plan = loop_plan(cid, lp, cand.frames)
        plan["auto"]["source"] = "loop"
    else:
        c = curves(cand)
        beats = sel.get("beats") or _fk_beats(cand, c)
        plan = plan_from_beats(clip, cid, beats, c, text, category, cand.frames, cand.fps, strike_frame(cand),
                               cand.meta.get("strike_part"))
        plan["auto"]["source"] = "selected.json" if sel.get("beats") else "fk"
    shared = library_dir / "vfx_plans" / f"{clip}.json"
    targets = [shared, out / "vfx.json"]
    if shared.exists() and "auto" not in json.loads(shared.read_text(encoding="utf-8")) and not force:
        # 已有人工 / agent 定稿的计划：不覆盖，草稿另存，交给 agent 对比
        targets = [out / "vfx.auto.json"]
        plan["auto"]["note"] = f"{shared} 是定稿计划，没有覆盖；要替换加 --force"
    for p in targets:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    if verbose:
        print("[animgen] 特效计划草稿：", targets[0], flush=True)
    return {"clip": clip, "candidate": cid, "kind": plan["auto"]["kind"],
            "markers": [(m["name"], m["frame"]) for m in plan["markers"]],
            "recipes": [(e["marker"], e["recipe"]) for e in plan["effects"]],
            "plan": str(targets[0]), "needs_review": True}
