"""先定关键姿势，再连成动作（试验功能，默认不开）。

动画师的做法：先摆几个关键姿势（blocking），逐个看过、确认摆得出来，再写中间怎么动。这里只做确定性的部分：
把每个姿势单独编译成静态站姿，量它在几何上成不成立，量相邻两个姿势来不来得及换，出大图给作者看；
作者写下在图上看到了什么（seen）之后才给轨道草稿；动作写完再量有没有真的经过这些姿势。

姿势写在动作程序的 poses 里，值的写法和轨道一样，只是没有时间：
  {"name": "蓄力", "frame": 14, "reads": "一眼要看出什么", "seen": "看图后写", "pose": {"pelvis": [...], "hips": [...], ...}}
pelvis、hips、chest、head、两只脚、两只手必须写全；肘、膝、手心可选。

  validate(prog)          写法
  check(prog, end_idle)   逐个姿势和相邻两个姿势之间的几何检查，外加 hold（每个姿势停 HOLD 帧的静态动作，出图用）
  ready(prog)             还差什么才能连
  connect(prog, ...)      把姿势写成轨道草稿
  drift(prog, cand)       成品在那一帧离定好的姿势差多少
"""

from __future__ import annotations

import hashlib
import json
import math
from typing import Any

from .. import r15
from ..datatypes import Candidate
from . import airborne, protect, stages
from . import mixamo as mx
from . import motion_ops as mo

NEED = ("pelvis", "hips", "chest", "head", "foot_l", "foot_r", "hand_l", "hand_r")
MORE = ("elbow_l", "elbow_r", "knee_l", "knee_r", "palm_l", "palm_r")
KEYS = {"name", "frame", "reads", "seen", "pose"}
MIN_POSES, MAX_POSES = 2, 8
HOLD = 14          # 每个姿势停几帧：腾空段要够长（airborne.MIN_FRAMES）换体型时才认得出，两头还各有过渡
CELL = 420         # 每个姿势在图上多宽（像素），比整段联系表大两倍多
REACH = 0.3        # 手够不到目标多少算错
OFF_BASE = 0.25    # 重心出支撑面多远提醒
RUSH = 22.0        # 两个姿势之间某个关节平均每帧要转这么多度：加上缓动，峰值会超过硬指标的 45
DRIFT = 0.35       # 成品离定好的姿势超过这么多 stud 算走样
IDLE = {"pelvis": [0, -0.08, 0], "hips": [0, 0, 0], "chest": [0, 2, 0], "head": [0, 2, 0], "foot_l": [0.7, 0.1, 0, 12, 0],
        "foot_r": [-0.7, -0.1, 0, -12, 0], "hand_l": [1.5, -1.02, 0.15], "hand_r": [-1.5, -1.02, 0.15]}
PART = {"head": "Head", "hand_l": "LeftHand", "hand_r": "RightHand", "foot_l": "LeftFoot", "foot_r": "RightFoot"}
LABEL = {"head": "头", "hand_l": "左手", "hand_r": "右手", "foot_l": "左脚", "foot_r": "右脚", "pelvis": "骨盆"}


def _still(prog: dict[str, Any], pose: dict[str, Any]) -> dict[str, Any]:
    keep = {k: prog[k] for k in ("allow",) if k in prog}
    return {"fps": 30, "frames": 2, "life": 0, "drag": 0, **keep, "tracks": {k: [[0, v]] for k, v in pose.items()}}


def validate(prog: dict[str, Any]) -> list[str]:
    from . import program

    ps, n = prog.get("poses"), prog.get("frames")
    if not isinstance(ps, list) or not MIN_POSES <= len(ps) <= MAX_POSES:
        return [f"poses 要写 {MIN_POSES} 到 {MAX_POSES} 个姿势"]
    if not isinstance(n, int) or isinstance(n, bool):
        return [f"frames 要是整数，现在是 {n!r}"]
    out, last = [], -1
    for i, p in enumerate(ps):
        if not isinstance(p, dict) or not isinstance(p.get("pose"), dict):
            out.append(f"poses 第 {i} 个要写成 {{\"name\", \"frame\", \"reads\", \"pose\": {{...}}}}")
            continue
        who = f"姿势 {i}「{p.get('name', '')}」"
        out += [f"{who} 不认识的字段 {k!r}" for k in p if k not in KEYS]
        if not str(p.get("name") or "").strip() or not str(p.get("reads") or "").strip():
            out.append(f"{who} 要写 name 和 reads（一眼要看出什么）")
        f = p.get("frame")
        if not isinstance(f, int) or isinstance(f, bool) or not 0 <= f < n:
            out.append(f"{who} 的 frame 要是 0 到 {n - 1} 的整数，现在是 {f!r}")
        elif f <= last:
            out.append(f"{who} 的 frame 要比前一个姿势晚")
        else:
            last = f
        out += [f"{who} 少了 {k}" for k in NEED if k not in p["pose"]]
        out += [f"{who} 不认识的轨道 {k!r}" for k in p["pose"] if k not in NEED + MORE]
        tracks = {k: v for k, v in p["pose"].items() if k in NEED + MORE}
        if tracks:
            out += [f"{who}：{x}" for x in program.validate(_still({}, tracks))]
    return out


# ---------------------------------------------------------------- 几何
def _hull(pts: list[tuple[float, float]]) -> list[tuple[float, float]]:
    pts = sorted(set(pts))
    if len(pts) < 3:
        return pts

    def half(ps):
        h: list[tuple[float, float]] = []
        for p in ps:
            while len(h) > 1 and (h[-1][0] - h[-2][0]) * (p[1] - h[-2][1]) - (h[-1][1] - h[-2][1]) * (p[0] - h[-2][0]) <= 0:
                h.pop()
            h.append(p)
        return h[:-1]
    return half(pts) + half(pts[::-1])


def off_base(parts: dict[str, Any]) -> tuple[float, list[float]] | None:
    """重心的地面投影离支撑面（所有贴地部件的外框）多远、往哪边 [左, 前]。在里面是 0；没有东西贴地返回 None。"""
    g, pts = mo.ground_y(), []
    for name in airborne.BODY:
        R, p = parts[name]
        h = [x / 2 for x in r15.PART_SIZES[name]]
        for a in (-1, 1):
            for b in (-1, 1):
                for c in (-1, 1):
                    q = [x + y for x, y in zip(p, mx.mv(R, [a * h[0], b * h[1], c * h[2]]))]
                    if q[1] - g < 0.08:
                        pts.append((round(q[0], 4), round(q[2], 4)))
    if not pts:
        return None
    m = sum(airborne.MASS.values())
    x, z = (sum(airborne.MASS[n] * parts[n][1][k] for n in airborne.BODY) / m for k in (0, 2))
    hull = _hull(pts)
    if len(hull) > 2 and all((b[0] - a[0]) * (z - a[1]) - (b[1] - a[1]) * (x - a[0]) >= 0 for a, b in zip(hull, hull[1:] + hull[:1])):
        return 0.0, [0.0, 0.0]
    best = (9e9, 0.0, 0.0)
    for a, b in zip(hull, hull[1:] + hull[:1]):
        dx, dz = b[0] - a[0], b[1] - a[1]
        n = dx * dx + dz * dz
        t = max(0.0, min(1.0, ((x - a[0]) * dx + (z - a[1]) * dz) / n)) if n else 0.0
        ex, ez = x - a[0] - t * dx, z - a[1] - t * dz
        best = min(best, (math.hypot(ex, ez), ex, ez))
    return best[0], [-best[1], -best[2]]


def _side(v: list[float]) -> str:
    left, fwd = v
    return (("左" if left > 0 else "右") if abs(left) > abs(fwd) else ("前" if fwd > 0 else "后"))


def _turn(a: Candidate, b: Candidate, j: str) -> float:
    R = mx.mul(mx.tr(mo.euler_m(a.rotations[j][0])), mo.euler_m(b.rotations[j][0]))
    return math.degrees(math.acos(max(-1.0, min(1.0, (R[0][0] + R[1][1] + R[2][2] - 1) / 2))))


def _pose_row(prog: dict[str, Any], i: int, p: dict[str, Any]) -> tuple[dict[str, Any], Candidate]:
    from . import program

    still, trace = _still(prog, p["pose"]), []
    c = program.build(still, f"p{i}", trace)
    m, errors, notes = c.meta["program"], [], []
    for side, (short, _) in m["arm_short"].items():
        if short > REACH:
            errors.append(f"{'左' if side == 'Left' else '右'}手离目标还差 {short:.2f} stud：目标拉近，或让胸和骨盆送过去")
    for side, short in m["leg_short"].items():
        if short > 0.15:
            errors.append(f"{'左' if side == 'Left' else '右'}腿短 {short:.2f} stud，脚到不了：步子写小或骨盆放低")
    if m["dropped"] > 0.3:
        errors.append(f"腿够不到，骨盆被自动放低了 {m['dropped']:.2f}：步子写小，或自己把骨盆写低，不然图和你写的不是一个姿势")
    if m["lifted"] > 0.1:
        errors.append(f"身体插进地面，被自动抬高了 {m['lifted']:.2f}：骨盆写高一点")
    if not errors:  # 图上画的是挪过之后的样子，看着没问题就不用改
        notes += [f"{r['track']} 写 {stages._fmt(r['goal'])}，实际在 {stages._fmt(r['at'])}（离身体太近，被挪开了）：图上满意就不用管"
                  for r in stages.key_errors(still, trace) if r["err"][-1] > stages.NOTE]
    parts = mo.fk_frame(c, 0)
    base = off_base(parts)
    if base is None:
        notes.append("全身离地：只有写了 air 的腾空段里才成立")
    elif base[0] > OFF_BASE:
        notes.append(f"重心在支撑面{_side(base[1])}边 {base[0]:.2f} stud 外，停在这里会倒。只有正在迈步、扑出去或被打飞时才成立")
    return {"pose": i, "name": p["name"], "frame": p["frame"], "reads": p["reads"], "errors": errors, "notes": notes}, c


def _between(prog: dict[str, Any], a: dict[str, Any], b: dict[str, Any], ca: Candidate, cb: Candidate, gap: int) -> list[str]:
    out = []
    turn = {j: _turn(ca, cb, j) for j in r15.JOINTS if j != "HumanoidRootPart"}
    fast = sorted(((d / gap, j) for j, d in turn.items() if d / gap > RUSH), reverse=True)[:3]
    if fast:
        out.append("太赶：" + "、".join(f"{j} 平均每帧 {d:.0f}°" for d, j in fast) + f"，{gap} 帧换不过来，要加帧或把前一个姿势摆得更接近")
    if max(turn.values()) < 12 and math.dist(ca.root[0], cb.root[0]) < 0.15:
        out.append("两个姿势几乎一样：要么把后一个做得更过头，要么删掉一个，停顿留给轨道去写")
    air = any(x[0] < b["frame"] and x[1] > a["frame"] for x in prog.get("air") or [])
    for k in ("foot_l", "foot_r"):
        u, v = a["pose"][k], b["pose"][k]
        move = math.dist(u[:2], v[:2])
        turned = any(x["part"] == k and x["frames"][0] <= a["frame"] and b["frame"] <= x["frames"][1] for x in prog.get("pivot") or [])
        if not air and not turned and not prog.get("speed") and move > 0.12 and u[2] < 0.1 and v[2] < 0.1:
            out.append(f"{LABEL[k]}两头都踩地但挪了 {move:.2f} stud：连的时候中间要写一帧离地，不然是滑过去的")
    return out


def check(prog: dict[str, Any], end_idle: bool = True) -> tuple[dict[str, Any], Candidate]:
    """prog 要先过 validate。返回 (报告, 每个姿势停 HOLD 帧的静态动作)。"""
    rows, cs = [], []
    for i, p in enumerate(prog["poses"]):
        r, c = _pose_row(prog, i, p)
        rows.append(r)
        cs.append(c)
    ps, links = prog["poses"], []
    pairs = [(i, i + 1, ps[i + 1]["frame"] - ps[i]["frame"]) for i in range(len(ps) - 1)]
    if prog.get("loop"):
        gap = ps[0]["frame"] + prog["frames"] - 1 - ps[-1]["frame"]
        pairs += [(len(ps) - 1, 0, gap)] if gap > 0 else []
    for i, j, gap in pairs:
        notes = _between(prog, ps[i], ps[j], cs[i], cs[j], gap)
        if notes:
            links.append({"from": ps[i]["name"], "to": ps[j]["name"], "frames": gap, "notes": notes})
    hold = Candidate("poses", "program", "R15", 30, HOLD * len(cs), {j: [list(c.rotations[j][0]) for c in cs for _ in range(HOLD)] for j in r15.JOINTS},
                     [list(c.root[0]) for c in cs for _ in range(HOLD)])
    hold.foot_pos = mo.compute_feet(hold)
    return {"poses": rows, "between": links}, hold


def hold_frames(prog: dict[str, Any]) -> list[int]:
    return [HOLD * i + HOLD // 2 for i in range(len(prog["poses"]))]


# ---------------------------------------------------------------- 看过没有、连成轨道、走样没有
def sha(prog: dict[str, Any], p: dict[str, Any]) -> str:
    """姿势本身的摘要：改了姿势就要重新出图、重新看；改名字、帧号、seen 不用。"""
    return hashlib.sha256(json.dumps([p["pose"], prog.get("allow")], sort_keys=True).encode()).hexdigest()[:16]


def ready(prog: dict[str, Any], shown: list[str]) -> list[str]:
    """还不能连成动作的原因。shown：出过图而且没有 errors 的姿势摘要（poses check 记下的）。"""
    bad = validate(prog)
    if bad:
        return bad
    out = []
    for i, p in enumerate(prog["poses"]):
        if sha(prog, p) not in shown:
            out.append(f"姿势 {i}「{p['name']}」现在的写法还没出过图，或还有 errors：先跑 animgen poses check 并打开图看")
        elif not str(p.get("seen") or "").strip():
            out.append(f"姿势 {i}「{p['name']}」还没写 seen：看图，写下不看文字时它像在做什么、和 reads 对不对得上")
    return out


def connect(prog: dict[str, Any], end_idle: bool = True) -> dict[str, Any]:
    """姿势 → 轨道草稿。只是把姿势钉在时间上，所有轨道同一帧到位，看起来一定机械；节奏、错开、弧线要作者写。"""
    n, loop = prog["frames"], bool(prog.get("loop"))
    rows = [(p["frame"], p["pose"]) for p in prog["poses"]]
    if not loop and rows[0][0] > 0:
        rows.insert(0, (0, IDLE))
    if not loop and end_idle and rows[-1][0] < n - 1:
        x, z = rows[-1][1]["pelvis"][0], rows[-1][1]["pelvis"][2]  # 收势在原地站直，不滑回原点
        end = {k: list(v) for k, v in IDLE.items()}
        end["pelvis"] = [x, IDLE["pelvis"][1], z]
        for k in ("foot_l", "foot_r"):
            end[k][0], end[k][1] = round(end[k][0] + x, 3), round(end[k][1] + z, 3)
        rows.append((n - 1, end))
    tracks = {k: [[f, list(p[k])] for f, p in rows if k in p] for k in NEED + MORE}
    return _hold_hands({**prog, "tracks": {k: v for k, v in tracks.items() if v}})


def _hold_hands(prog: dict[str, Any]) -> dict[str, Any]:
    """单看姿势时手没碰到身体，动起来却可能被旁边几帧的避穿带偏。这种手自动加 keep；保不住（会变成硬错误）就不加，留给自查点名。"""
    from . import program

    def cost(p: dict[str, Any]) -> tuple[int, int]:
        c = program.build(p, "draft")
        return len(protect.broken(c)), sum(not r["ok"] for r in drift(p, c))

    now = cost(prog)
    for r in drift(prog, program.build(prog, "draft")):
        if not r["ok"] and r["part"].startswith("hand"):
            new = {**prog, "keep": [*(prog.get("keep") or []), {"part": r["part"], "frames": r["frame"], "tol": 0.2, "why": f"关键姿势：{r['name']}"}]}
            if (got := cost(new)) < now:
                prog, now = new, got
    return prog


def drift(prog: dict[str, Any], c: Candidate) -> list[dict[str, Any]]:
    """成品在每个姿势那一帧，头和手脚相对骨盆、骨盆相对地面，离定好的姿势最多差多少。腾空段的高度由重力定，不算。"""
    out = []
    for i, p in enumerate(prog.get("poses") or []):
        f = p["frame"]
        if f >= c.frames:
            continue
        _, still = _pose_row(prog, i, p)
        want, got = mo.fk_frame(still, 0), mo.fk_frame(c, f)
        a, b = want["LowerTorso"][1], got["LowerTorso"][1]
        air = any(x[0] < f < x[1] for x in prog.get("air") or [])
        turned = {x["part"] for x in prog.get("pivot") or [] if x["frames"][0] < f <= x["frames"][1]}  # 绕前脚掌转的脚，落点由工具算
        off = {k: math.dist(mx.sub(want[q][1], a), mx.sub(got[q][1], b)) for k, q in PART.items() if k not in turned}
        off["pelvis"] = math.dist([a[0], 0 if air else a[1], a[2]], [b[0], 0 if air else b[1], b[2]])
        k = max(off, key=off.__getitem__)
        out.append({"pose": i, "name": p["name"], "frame": f, "off": round(off[k], 2), "part": k, "ok": off[k] <= DRIFT})
    return out


def drift_lines(rows: list[dict[str, Any]]) -> list[str]:
    return [f"第 {r['frame']} 帧没经过定好的姿势「{r['name']}」：{LABEL[r['part']]}差 {r['off']:.2f} stud。"
            "轨道写的已经是这个位置，说明是避穿带偏的，加 keep；不是就改回去。要是觉得新样子更好，就改 poses 里的姿势、重新 poses check 看图" for r in rows if not r["ok"]]
