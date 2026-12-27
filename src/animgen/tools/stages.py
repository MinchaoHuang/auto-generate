"""动作程序编译到底改了什么：初始编译（IK）→ 避穿 → 平滑 → 换体型，逐阶段量作者写的手脚位置偏了多少、是哪一步改的。

给写程序的模型看，所以每条都写成“哪条轨道、哪几帧、写的在哪、实际在哪、为什么、怎么改”。只挑偏得多的几条，其余只给个数。
偏差只说明和写的不一样，不等于动作不好：避穿挪开手常常是对的。要紧的姿势用 keep 标出来，其余不用理会。
"""

from __future__ import annotations

import math
from typing import Any

from .. import r15
from ..datatypes import Candidate
from . import arm_clear, bodies, motion_ops as mo, program, protect, revise
from . import mixamo as mx

NOTE = 0.25   # 普通关键帧偏这么多 stud 才说
MAX_LINES = 6
BOX = {"Head": "头", "UpperTorso": "胸", "ground": "地面"}


def _fmt(v: list[float]) -> str:
    return "[" + ", ".join(f"{x:.2f}".rstrip("0").rstrip(".") if abs(x) >= 0.005 else "0" for x in v) + "]"


def key_errors(prog: dict[str, Any], trace: list[tuple[str, Candidate]]) -> list[dict[str, Any]]:
    """每个手、脚整数关键帧在各阶段离作者写的位置多远。"""
    out = []
    fk: dict[tuple[int, int], Any] = {}
    b = prog.get("base")  # 局部改稿：范围外和过渡帧用的是原版的值，不拿新写的关键帧去比
    free = revise.weights(b["change"], int(prog["frames"]), bool(prog.get("loop"))) if b else None
    for track in ("hand_l", "hand_r", "foot_l", "foot_r"):
        for f, goal in sorted(program.authored(prog, track).items()):
            if free and free[track][f] < 1:
                continue
            ref, at = program.ref_at(prog, track, f), []
            goal = program.lifted(trace[0][1], goal, f, ref)
            for i, (_, c) in enumerate(trace):
                if (i, f) not in fk:
                    fk[i, f] = mo.fk_frame(c, f)
                at.append(protect.where(fk[i, f], track, ref))
            err = [math.dist(goal, p) for p in at]
            step = [err[0], *(b - a for a, b in zip(err, err[1:]))]
            out.append({"track": track, "frame": f, "ref": ref, "goal": goal, "at": at[-1], "err": err,
                        "by": trace[max(range(len(step)), key=step.__getitem__)][0]})
    return out


def _groups(rows: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """同一条轨道里相邻、同一步改的关键帧并成一条。"""
    out: list[list[dict[str, Any]]] = []
    for r in rows:
        if out and out[-1][-1]["track"] == r["track"] and out[-1][-1]["by"] == r["by"] and r["i"] == out[-1][-1]["i"] + 1:
            out[-1].append(r)
        else:
            out.append([r])
    return sorted(out, key=lambda g: -max(r["err"][-1] for r in g))


def _why_clear(prog: dict[str, Any], raw: Candidate, r: dict[str, Any]) -> str:
    """避穿挪走的：原来压进哪里，手不动（只转肘、稍微挪）能不能躲开。"""
    f, side = r["frame"], protect.SIDE[r["track"][-1]]
    parts, allow = mo.fk_frame(raw, f), program.arm_allow(prog)
    deep = {k: v for k, v in arm_clear.arm_depth(parts, side).items() if v > allow[k]}
    text = "写的位置手臂压进" + "、".join(f"{BOX[k]} {v:.2f}" for k, v in deep.items()) if deep else "这一帧本身没碰到，是旁边几帧要避开、过渡带到的"
    keep = f'{{"part": "{r["track"]}", "frames": {f}}}'
    if not deep:
        return f"{text}。要紧就加 keep {keep}"
    x = arm_clear.hold_box(parts, side, [[-0.4, 0.4]] * 3, [0.0] * 4, allow)
    arm = arm_clear.move_arm(parts, side, x[0], mx.mv(parts["UpperTorso"][0], [-x[1], x[2], -x[3]]))
    if arm_clear.excess({**parts, **arm}, side, None, allow) > 0.05:
        return f"{text}，手在附近 0.4 stud 内都躲不开：要保住这个姿势就把手明显移开身体，或放宽 allow"
    now = protect.where({**parts, **arm}, r["track"], r["ref"])
    if math.dist(now, r["goal"]) <= 0.1:
        return f"{text}，手不动、只转肘就能避开：加 keep {keep}"
    return f"{text}，手挪到 {_fmt(now)} 附近就不碰：改写目标再加 keep {keep}"


def _line(prog: dict[str, Any], trace: list[tuple[str, Candidate]], g: list[dict[str, Any]]) -> str:
    r = max(g, key=lambda x: x["err"][-1])
    a, b = g[0]["frame"], g[-1]["frame"]
    span = f"第 {a} 帧" if a == b else f"第 {a}–{b} 帧（{len(g)} 个关键帧）"
    head = f"{r['track']} {span}【{r['by']}】改了位置，最多 {r['err'][-1]:.2f} stud（第 {r['frame']} 帧：写 {_fmt(r['goal'])}，实际 {_fmt(r['at'])}）"
    f = r["frame"]
    if r["by"] == "编译":
        side = protect.SIDE[r["track"][-1]]
        kind = "arm_short" if r["track"].startswith("hand") else "leg_short"
        short = trace[-1][1].meta["program"][kind][side]
        short = short[0] if isinstance(short, list) else short
        return f"{head}。{'目标离肩太远，手臂伸直也够不到' if short > 0.1 else '手穿地被抬高、手腕拖后或骨盆放低带来的'}：目标拉近，让胸和骨盆送过去，贴地的手把高度写高一点"
    if r["by"] == "避穿":
        return f"{head}。{_why_clear(prog, trace[0][1], r)}"
    done = trace[-1][1].meta.get("smoothed_flips") or {}
    limb = protect.joints_of(r["track"], r["ref"])
    hit = [f"{j} {x}–{y}" for j, spans in done.items() if j in limb for x, y in spans if x <= f <= y]
    return (f"{head}。单帧转角超限，工具把 {'、'.join(hit) or '附近几帧'} 匀开了：命中帧写 hit，别的要紧帧写 keep，会改成在它之前提前转；"
            f"或自己把前一个关键帧提前 2–3 帧、缓动换 io")


def _body_lines(prog: dict[str, Any], c: Candidate) -> list[str]:
    """keep 在两种真人体型上还成不成立。"""
    out = []
    for k in c.meta.get("keep") or []:
        a, b = k["frames"]
        name = f"{k['part']} 第 {a}{f'–{b}' if b > a else ''} 帧"
        if k["part"] == "hands_cross":
            bad = {n: sum(not protect.crossed(p) for p in bodies.fit(c, n, list(range(a, b + 1)))) for n in bodies.NAMES}
            if any(bad.values()):
                out.append(f"换体型：{name}，" + "、".join(f"{n} 有 {x} 帧没交叉" for n, x in bad.items() if x) + "。把两只手的目标再往对侧送 0.1–0.2")
            continue
        base = mo.fk_frame(c, a)[protect.SIDE[k["part"][-1]] + k["part"].split("_")[0].capitalize()][1]
        rows = []
        for n in bodies.NAMES:
            p = bodies.fit(c, n, [a])[0][protect.SIDE[k["part"][-1]] + k["part"].split("_")[0].capitalize()][1]
            d = [-(p[0] - base[0]), (p[1] - bodies.ground(n)) - (base[1] - mo.ground_y()), -(p[2] - base[2])]
            if math.dist(d, [0, 0, 0]) > 0.3:
                rows.append(f"{n} {_fmt(d)}")
        if rows and k["ref"] == "w":
            out.append(f"换体型：{name}落点和默认骨架差 [左, 上, 前] " + "、".join(rows) + "。动作本身没问题；只有要打中场景里固定的东西时才需要调站位")
    return out


def report(prog: dict[str, Any], c: Candidate, trace: list[tuple[str, Candidate]]) -> dict[str, Any]:
    """{"summary": 一句话, "changes": [最多 MAX_LINES 条], "keep": [...]}。"""
    rows = key_errors(prog, trace)
    order: dict[str, int] = {}
    for r in rows:
        r["i"] = order[r["track"]] = order.get(r["track"], -1) + 1
    big = [r for r in rows if r["err"][-1] > NOTE]
    count = {s: sum(r["by"] == s for r in big) for s, _ in trace}
    groups = _groups(big)
    out: dict[str, Any] = {
        "summary": f"手脚关键帧 {len(rows)} 个，偏离写的位置超过 {NOTE} stud 的 {len(big)} 个"
                   + ("（" + "、".join(f"{s} {n}" for s, n in count.items() if n) + "）" if big else ""),
        "changes": [_line(prog, trace, g) for g in groups[:MAX_LINES]]}
    if len(groups) > MAX_LINES:
        out["changes"].append(f"另外 {len(groups) - MAX_LINES} 处偏得更少，没列")
    if c.meta.get("keep") or c.meta.get("strike_at") is not None:
        bad = {(k["part"], k["frames"][0]) for k in protect.broken(c)}
        kept = [f"{k['part']} 第 {'–'.join(map(str, dict.fromkeys(k['frames'])))} 帧" for k in c.meta.get("keep") or [] if not any(p == k["part"] and k["frames"][0] <= f <= k["frames"][1] for p, f in bad)]
        lines = [f"保住了：{'、'.join(kept)}"] if kept else []
        out["keep"] = lines + _body_lines(prog, c)  # 没保住的在 errors 里
    return out
