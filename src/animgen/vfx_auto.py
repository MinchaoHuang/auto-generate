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
        "hand_reach": {h: [round(_dist(pos[h][f], pos["UpperTorso"][f]), 3) for f in range(n)] for h in HANDS},
        "hand_above_head": {h: [round(pos[h][f][1] - pos["Head"][f][1], 3) for f in range(n)] for h in HANDS},
        "root_height": [round(pos["LowerTorso"][f][1] - pos["LowerTorso"][0][1], 3) for f in range(n)],
        "feet_height": [round(min(pos["LeftFoot"][f][1], pos["RightFoot"][f][1]) - foot0, 3) for f in range(n)],
        "torso_speed": [round(x, 3) for x in speed(pos["UpperTorso"])],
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


def classify(text: str, category: str) -> str:
    t = (text or "").lower()
    for name, words in KEYWORDS:
        if any(w in t for w in words):
            return name
    return {"combat": "strike", "reaction": "hit", "npc": "gesture"}.get(category or "", "cheer")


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
    """手势类：运动量最大的那只手，以及它速度超过 2 stud/s 的整段。"""
    h = max(HANDS, key=lambda x: sum(c["hand_speed"][x]))
    sp = c["hand_speed"][h]
    # 跳过开头淡入（前 5 帧），阈值用这只手峰值速度的 35%，避免把从 idle 抬手的那点速度当成手势
    thr = max(2.0, 0.35 * max(sp))
    act = [f for f, v in enumerate(sp) if v > thr and f >= 5] or [5]
    return h, act[0], act[-1]


def plan_from_beats(clip: str, cand_id: str, beats: list[dict[str, Any]], c: dict[str, Any] | None,
                    text: str, category: str, frames: int, fps: int) -> dict[str, Any]:
    kind = classify(text, category)
    picks: list[tuple[str, int, dict[str, Any], str]] = []  # (marker 名, 帧, 条目, 理由)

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
        if rel:
            att = _hands_attach(rel, beats)
            wu = [b for b in beats if b["kind"] == "windup" and b["frame"] < rel["frame"] - 4]
            if wu:
                w = max(wu, key=lambda b: b["frame"])
                want("windup", w["frame"], {"recipe": "windup", "intensity": 0.7}, f"出手前手收得最近（第 {w['frame']} 帧）")
            sw = max(0, rel["frame"] - 8)
            want("swing", sw, {"recipe": "swing", "attach": att,
                               "params": {"trail_layers": {"duration": round((rel["frame"] - sw + 4) / fps, 2)}}},
                 "出手前 8 帧挂拖尾")
            want("release", rel["frame"], {"recipe": "impact", "attach": att},
                 f"{rel['joint']} 速度峰后伸到最远（第 {rel['frame']} 帧），全片最重")
        else:
            kind = "cheer"
    if kind == "jump":
        wu = _pick(beats, "windup")
        land = _pick(beats, "land", best=False)
        air = _pick(beats, "airborne", best=False)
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
        f = im["frame"] if im else int(frames * 0.15)
        # 受击闪光要比身体后仰早一点：上身速度峰往前 3 帧
        want("impact", max(0, f - 3), {"recipe": "hit_react"}, f"上身速度峰（第 {f} 帧）前 3 帧，全片最重")
    if kind == "sad":
        # 低头叹气：上身速度峰（沉肩）或片中
        im = _pick(beats, "impact")
        f = im["frame"] if im else int(frames * 0.4)
        want("slump", f, {"recipe": "deflate"}, f"肩膀下沉最快（第 {f} 帧）")
    if kind == "gesture" and c is not None:
        h, a, b = _gesture_hand(c)
        want("gesture", a, {"recipe": "sparkle", "attach": h,
                            "params": {"trail_layers": {"duration": round(max(0.3, (b - a) / fps), 2)}}},
             f"{h} 运动量最大，第 {a}–{b} 帧在动")

    # marker 去重：拖尾（swing）只是铺垫，位置不受限；其余节点之间至少隔 MIN_GAP 帧，太近的后者往后挪，放不下就丢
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
        "procedural": [{"layer": "foot_plant"}],
        "auto": {"kind": kind, "beats": beats, "decisions": notes},
    }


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
    c = curves(cand)
    beats = sel.get("beats") or detect_beats(c)
    plan = plan_from_beats(clip, cid, beats, c, text, category, cand.frames, cand.fps)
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
