"""局部改稿：按一句话改已有的动作程序，只动该动的部位和帧，再逐帧核对别处有没有被带着变。

改稿范围（scope）由改动作的模型写：
  {"request": 用户的原句,
   "change": [{"parts": ["chest", "hand_r"], "frames": [0, 26]}, ...],   只有这些部位、这些帧可以变，帧号是新版的
   "time": [[旧帧, 新帧], ...],                                         加长、缩短或挪动某一段时写；不写就是时间不变
   "lock": ["hit", "feet", "length", 部位..., [起, 止]],                用户点名不许动的；[起, 止] 是原版的一段帧，整个人都不许动
   "hold": {"hand_r": "p"},                                            身体要动、手要留在原处：p 相对骨盆，h 相对头，w 相对地面
   "expect": {"windup_s": "+", "reach_up": [3.0, 3.4], "sway": {"want": "+", "frames": [20, 50]}}}
                                                                       用户要的变化里能量的那几项，名字见 measure()

保证靠两层：
  merge()    新程序带上 base（原版程序 + 范围）。编译时范围外直接取原版算出来的值，不是照着原来的数再算一遍（program._Motion）
  compare()  编译完再量一遍：手跟着胸走、骨盆被腿拉低、避穿这些连带变化仍然可能碰到没点名的部位
compare() 不看新版是怎么改出来的，所以也能用来量别的改法。
"""

from __future__ import annotations

import copy
import math
from typing import Any, Callable

from ..datatypes import Candidate
from . import mixamo as mx
from . import motion_ops as mo
from . import protect

PARTS = ("pelvis", "hips", "chest", "head", "foot_l", "foot_r", "hand_l", "hand_r")
GROUPS = {"all": PARTS, "torso": ("pelvis", "hips", "chest"), "feet": ("foot_l", "foot_r"), "hands": ("hand_l", "hand_r")}
LOCKS = ("hit", "length", *GROUPS, *PARTS)
SCOPE_FIELDS = {"request", "change", "time", "lock", "hold", "expect", "note"}
HOLD_TOL = 0.15
BIG = 0.25  # 没要求的量变了这么大一截就提醒
EDGE = 4  # 范围边上用几帧过渡到新写的轨道
JOINT = {"pelvis": "LowerTorso", "hips": "LowerTorso", "chest": "UpperTorso", "head": "Head", "foot_l": "LeftFoot", "foot_r": "RightFoot",
         "hand_l": "LeftHand", "hand_r": "RightHand"}
# 没点名的部位最多能差多少：位置 stud，朝向度。和 keep 的默认容差一个量级，看图分不出来
TOL = {"pelvis": (0.06, None), "hips": (None, 3.0), "chest": (None, 3.0), "head": (None, 3.0), "foot_l": (0.05, 4.0), "foot_r": (0.05, 4.0),
       "hand_l": (0.1, None), "hand_r": (0.1, None)}
OUTSIDE = 0.02  # 范围外的帧，任何部件最多差多少 stud
NAMES = {"pelvis": "骨盆位置", "hips": "胯", "chest": "胸", "head": "头", "foot_l": "左脚", "foot_r": "右脚", "hand_l": "左手", "hand_r": "右手"}


def expand(names: list[str]) -> list[str]:
    return list(dict.fromkeys(p for n in names for p in GROUPS.get(n, (n,)) if p in PARTS))


# ---------------------------------------------------------------- 时间对照
def _line(pairs: list[list[float]] | None) -> Callable[[float], float]:
    """过各对照点的折线，两头按 1:1 接着走。"""
    pts = sorted([float(a), float(b)] for a, b in pairs or [[0, 0]])

    def go(x: float) -> float:
        if x <= pts[0][0]:
            return pts[0][1] + x - pts[0][0]
        if x >= pts[-1][0]:
            return pts[-1][1] + x - pts[-1][0]
        (a, u), (b, v) = next((p, q) for p, q in zip(pts, pts[1:]) if p[0] <= x <= q[0])
        return u + (v - u) * (x - a) / (b - a)
    return go


def to_new(time: list[list[float]] | None) -> Callable[[float], float]:
    return _line(time)


def to_old(time: list[list[float]] | None) -> Callable[[float], float]:
    return _line([[b, a] for a, b in time] if time else None)


def weights(change: list[dict[str, Any]], n: int, loop: bool = False) -> dict[str, list[float]]:
    """每个部位每一帧用多少新写的轨道：范围里 1，范围外 0，边上 EDGE 帧平滑过渡（贴着片头片尾的那边不用）。"""
    out = {p: [0.0] * n for p in PARTS}
    for c in change:
        a, b = c.get("frames") or [0, n - 1]
        full = a <= 0 and b >= n - 1
        edge = min(EDGE, (b - a) // 3 or 1)
        for f in range(max(0, a), min(n - 1, b) + 1):
            ins = [9e9] if full else [(f - a) if a > 0 or loop else 9e9, (b - f) if b < n - 1 or loop else 9e9]
            u = min(1.0, min(ins) / edge)
            for p in expand(c["parts"]):
                out[p][f] = max(out[p][f], u * u * (3 - 2 * u))
    return out


def inside(change: list[dict[str, Any]], n: int) -> dict[str, list[bool]]:
    """每个部位每一帧在不在范围里（边上的过渡帧也算在里面）。"""
    out = {p: [False] * n for p in PARTS}
    for c in change:
        a, b = c.get("frames") or [0, n - 1]
        for p in expand(c["parts"]):
            for f in range(max(0, a), min(n - 1, b) + 1):
                out[p][f] = True
    return out


# ---------------------------------------------------------------- 范围的写法
def _pair(x: Any) -> bool:
    return isinstance(x, list) and len(x) == 2 and all(isinstance(v, int) and not isinstance(v, bool) for v in x)


def check_scope(scope: dict[str, Any], old: dict[str, Any], frames: int) -> list[str]:
    """范围写得对不对，返回能照着改的句子。frames 是新版的帧数。"""
    out = [f"scope 里不认识的字段 {k!r}，可用：{'、'.join(sorted(SCOPE_FIELDS))}" for k in scope if k not in SCOPE_FIELDS]
    change, time, lock = scope.get("change"), scope.get("time"), scope.get("lock") or []
    if not isinstance(change, list):
        return [*out, 'change 要写成 [{"parts": [部位…], "frames": [起, 止]}, …]；只改时间就写 []']
    for c in change:
        if not isinstance(c, dict) or not isinstance(c.get("parts"), list) or not c["parts"] or set(c) - {"parts", "frames", "why"}:
            out.append(f'change 的 {c!r} 要写成 {{"parts": [部位…], "frames": [起, 止], "why"?}}')
            continue
        out += [f"change 里没有部位 {p!r}，可用：{'、'.join([*PARTS, *GROUPS])}" for p in c["parts"] if p not in PARTS and p not in GROUPS]
        fr = c.get("frames")
        if fr is not None and (not _pair(fr) or not 0 <= fr[0] < fr[1] <= frames - 1):
            out.append(f"change 的 frames {fr!r} 要是 [起, 止]，在新版的 0 到 {frames - 1} 里")
    n0 = int(old["frames"])
    if time is None:
        if frames != n0:
            out.append(f"新版 {frames} 帧，原版 {n0} 帧：长度变了要写 time，说明哪一段被拉长或缩短，比如 [[0, 0], [30, 30], [40, {40 + frames - n0}], [{n0 - 1}, {frames - 1}]]")
    elif not isinstance(time, list) or len(time) < 2 or not all(map(_pair, time)):
        out.append("time 要写成 [[旧帧, 新帧], …]，至少两对整数")
    elif any(b[0] <= a[0] or b[1] <= a[1] for a, b in zip(time, time[1:])):
        out.append("time 的旧帧和新帧都要越来越大")
    elif time[0] != [0, 0] or time[-1] != [n0 - 1, frames - 1]:
        out.append(f"time 要从 [0, 0] 写到 [{n0 - 1}, {frames - 1}]")
    elif old.get("loop") and time and any(a != b for a, b in time):
        out.append("循环动作不能只拉长一段：周期变了要整段重写")
    if not isinstance(lock, list) or any(not _pair(x) and (not isinstance(x, str) or x not in LOCKS) for x in lock):
        return [*out, f"lock 只能写 {'、'.join(LOCKS)}，或原版的帧段 [起, 止]，现在是 {lock!r}"]
    hold = scope.get("hold") or {}
    if not isinstance(hold, dict) or any(p not in ("hand_l", "hand_r") or v not in ("p", "h", "w") for p, v in hold.items()):
        return [*out, 'hold 要写成 {"hand_l" 或 "hand_r": "p"（骨盆）、"h"（头）或 "w"（地面）}']
    if hold and old.get("air"):
        out += [f"hold {p} 用了 w，但这个动作有腾空段：高度由重力算，改用 p 或 h" for p, v in hold.items() if v == "w" and time]
    if not out:
        opened = {p for c in change for p in expand(c["parts"])}
        both = [NAMES[p] for p in expand([x for x in lock if isinstance(x, str)]) if p in opened]
        if both:
            out.append(f"{'、'.join(both)} 又锁又改：用户说了不许动，就从 change 里拿掉")
        both = [NAMES[p] for p in hold if p in opened]
        if both:
            out.append(f"{'、'.join(both)} 写了 hold 就是不改它，从 change 里拿掉")
        go, hit = to_new(time), old.get("hit")
        ins = inside(change, frames)
        for x in lock:
            if _pair(x):
                a, b = x
                if any(abs(go(f) - f) > 1e-6 for f in range(a, min(b, n0 - 1) + 1)):
                    out.append(f"锁了第 {a}–{b} 帧，但 time 动了这一段")
                over = [f for f in range(max(0, a), min(b, frames - 1) + 1) if any(ins[p][f] for p in PARTS)]
                if over:
                    out.append(f"锁了第 {a}–{b} 帧，但 change 从第 {over[0]} 帧就开始改：把 change 的 frames 挪到这一段外面")
        if "hit" in lock and hit is None:
            out.append('锁了 hit，但原版程序没写命中帧：看图定下命中的那一帧，用 animgen revise open --hit 帧号 重开')
        if "hit" in lock and hit is not None and abs(go(hit) - hit) > 1e-6:
            out.append(f"锁了 hit，但 time 把命中从第 {hit} 帧挪到了第 {go(hit):g} 帧")
        if "length" in lock and frames != n0:
            out.append(f"锁了 length，但长度从 {n0} 帧变成了 {frames} 帧")
        for p in expand([x for x in lock if isinstance(x, str)]):
            if p.startswith("foot") and time and any(a != b for a, b in time) and _moves(old, p, time):
                out.append(f"锁了{NAMES[p]}，但 time 把它迈步的时间也挪了：不要动时间，直接改身体和手的关键帧")
    exp = scope.get("expect") or {}
    if not isinstance(exp, dict) or not all(_want(v) for v in exp.values()):
        out.append('expect 每项写 "+"、"-" 或目标区间 [最小, 最大]；只看一段时写 {"want": "+", "frames": [起, 止]}，帧号是新版的')
    return out


def _want(v: Any) -> tuple[Any, Any] | None:
    """expect 的一项 → (要求, 帧段)，写错了是 None。"""
    fr = None
    if isinstance(v, dict):
        if set(v) != {"want", "frames"} or not _pair(v["frames"]):
            return None
        v, fr = v["want"], v["frames"]
    num = isinstance(v, list) and len(v) == 2 and all(isinstance(x, (int, float)) for x in v) and v[0] < v[1]
    return (v, fr) if num or v in ("+", "-") else None


def holds(old: Candidate, base: dict[str, Any]) -> dict[str, tuple[str, Callable[[float], list[float]]]]:
    """hold → {手: (参考系, 原版第 g 帧手的实际位置)}。取编译和收尾之后的位置，不是作者写的数。"""
    fk = [mo.fk_frame(old, f) for f in range(old.frames)]

    def track(part: str, ref: str) -> Callable[[float], list[float]]:
        rows = [protect.where(p, part, ref) for p in fk]

        def at(g: float) -> list[float]:
            i = max(0, min(int(g), len(rows) - 1))
            j = min(i + 1, len(rows) - 1)
            return [a + (b - a) * max(0.0, min(1.0, g - i)) for a, b in zip(rows[i], rows[j])]
        return at
    return {p: (ref, track(p, ref)) for p, ref in base["hold"].items()}


def hold_rows(old: Candidate, base: dict[str, Any], n: int) -> list[dict[str, Any]]:
    """留在原处的手也写成 keep，避穿和平滑才会绕着它走，绕不开就报出来。"""
    ins, back = inside(base["change"], n), to_old(base.get("time"))
    on = [any(ins[p][f] for p in PARTS) for f in range(n)]
    return [{"part": p, "frames": [a, b], "why": "留在原处", "ref": ref, "tol": HOLD_TOL,
             "goal": [[round(x, 4) for x in at(back(f))] for f in range(a, b + 1)]}
            for p, (ref, at) in holds(old, base).items() for a, b in mo.true_spans(on)]


def _moves(old: dict[str, Any], foot: str, time: list[list[int]]) -> bool:
    """这只脚离地或挪动的那几段，时间有没有被挪。"""
    go = to_new(time)
    ks = sorted(old["tracks"].get(foot) or [], key=lambda k: k[0])
    return any(a[1] != b[1] and (abs(go(a[0]) - a[0]) > 0.5 or abs(go(b[0]) - b[0]) > 0.5) for a, b in zip(ks, ks[1:]))


# ---------------------------------------------------------------- 程序
def retime(old: dict[str, Any], time: list[list[int]] | None) -> dict[str, Any]:
    """原版程序的所有帧号按 time 换过去。"""
    p, go = copy.deepcopy(old), to_new(time)
    if not time:
        return p

    def at(f: float) -> float:
        x = go(f)
        return int(round(x)) if abs(x - round(x)) < 1e-6 or float(f).is_integer() else round(x, 2)

    p["frames"] = int(round(go(int(old["frames"]) - 1))) + 1
    for k, rows in p["tracks"].items():
        seen: dict[float, Any] = {}
        for r in rows:  # 缩短时两个关键帧挤到同一帧，留后一个
            seen[at(r[0])] = [at(r[0]), *r[1:]]
        p["tracks"][k] = list(seen.values())
    if p.get("hit") is not None:
        p["hit"] = at(p["hit"])
    for k in p.get("keep") or []:
        k["frames"] = [at(x) for x in k["frames"]] if isinstance(k["frames"], list) else at(k["frames"])
    for k in ("line", "air"):
        if p.get(k):
            p[k] = [[at(x[0]), at(x[1]), *x[2:]] for x in p[k]]
    for x in p.get("pivot") or []:
        x["frames"] = [at(f) for f in x["frames"]]
    for s in p.get("shake") or []:
        s["at"] = at(s["at"])
    if isinstance(p.get("life"), list):
        p["life"] = [[at(x[0]), x[1]] for x in p["life"]]
    return p


def tracks_of(part: str) -> list[str]:
    limb, _, side = part.partition("_")
    return {"foot": [part, f"knee_{side}"], "hand": [part, f"elbow_{side}", f"palm_{side}"]}.get(limb, [part])


def merge(old: dict[str, Any], new: dict[str, Any], scope: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """新程序 + 范围 → 自带原版的程序。没点名的轨道、点名了但在帧段外的关键帧都写回原版的，返回 (程序, 哪些被写回)。"""
    base = retime(old, scope.get("time"))
    opened = {t for c in scope["change"] for p in expand(c["parts"]) for t in tracks_of(p)}
    out, back = copy.deepcopy(new), []
    out.pop("base", None)
    for t in sorted({*base["tracks"], *out["tracks"]} - opened):
        if out["tracks"].get(t) != base["tracks"].get(t):
            back.append(t)
        if t in base["tracks"]:
            out["tracks"][t] = base["tracks"][t]
        else:
            out["tracks"].pop(t)
    ins = inside(scope["change"], int(out["frames"]))
    for part in PARTS:
        for t in tracks_of(part) if any(ins[part]) else []:
            was = base["tracks"].get(t) or []
            if t not in out["tracks"] or not was:
                continue
            here = lambda k, on=ins[part]: on[min(len(on) - 1, max(0, round(k[0])))]  # noqa: E731
            rows = sorted([k for k in out["tracks"][t] if here(k)] + [k for k in was if not here(k)], key=lambda k: k[0])
            stray = [k[0] for k in out["tracks"][t] if not here(k) and k not in was]
            if stray:
                back.append(f"{t} 第 {'、'.join(map(str, stray))} 帧")
            out["tracks"][t] = rows or was
    feet = [p for p in ("foot_l", "foot_r") if p not in opened]
    pivot = sorted([x for x in out.get("pivot") or [] if x["part"] not in feet] + [x for x in base.get("pivot") or [] if x["part"] in feet],
                   key=lambda x: x["frames"][0])
    out.pop("pivot", None)
    out.update({"pivot": pivot} if pivot else {})
    out["base"] = {"program": old, "change": [{k: c[k] for k in ("parts", "frames") if k in c} for c in scope["change"]],
                   **{k: scope[k] for k in ("time", "hold") if scope.get(k)}}
    return out, back


def check_base(b: Any, frames: int) -> list[str]:
    from . import program

    if not isinstance(b, dict) or set(b) - {"program", "change", "time", "hold"} or not isinstance(b.get("program"), dict):
        return ["base 由 animgen revise 生成，不要手写"]
    return [f"base 里的原版：{x}" for x in program.validate(b["program"])] or check_scope({k: b[k] for k in ("change", "time", "hold") if k in b}, b["program"], frames)


def restore(c: Candidate, old: Candidate, base: dict[str, Any]) -> None:
    """范围外的帧整帧换回原版编译好的姿势；范围里靠边的两帧平滑接上。收尾（避穿、平滑、骨盆自动放低）会往外带几帧，这里收回来。"""
    n, back = c.frames, to_old(base.get("time"))
    ins = inside(base["change"], n)
    on = [any(ins[p][f] for p in PARTS) for f in range(n)]
    loop = bool((c.meta.get("loop") or {}) or old.meta.get("loop"))
    for f in range(n):
        near = [abs(f - g) for g in range(f - 2, f + 3) if (0 <= g < n and not on[g]) or (loop and not on[g % (n - 1)])]
        u = 0.0 if not on[f] else min(near) / 3 if near else 1.0
        if u >= 1:
            continue
        g = max(0.0, min(old.frames - 1.0, back(f)))
        i = min(int(g), old.frames - 2)
        for j, tr in c.rotations.items():
            a = old.rotations[j][i] if g == i else _turn(old.rotations[j][i], old.rotations[j][i + 1], g - i)
            tr[f] = list(a) if u == 0 else _turn(a, tr[f], u)
        r = [x + (y - x) * (g - i) for x, y in zip(old.root[i], old.root[i + 1])]
        c.root[f] = [round(x + (y - x) * u, 5) for x, y in zip(r, c.root[f])]


def _turn(a: list[float], b: list[float], u: float) -> list[float]:
    q = mo.slerp(mo.m_to_q(mo.euler_m(a)), mo.m_to_q(mo.euler_m(b)), u)
    return [round(x, 5) for x in mx.euler_xyz(mo.q_to_m(q))]


# ---------------------------------------------------------------- 量
def strike_limb(c: Candidate) -> str | None:
    """出招的部件：作者写的 hit_part，没写就按手脚的速度找。"""
    from .strike_sheet import find_strike, hit_part, kick_foot

    if c.meta.get("strike_at") is None:
        return None
    return hit_part(c) or kick_foot(c) or (find_strike(c) or {}).get("hand")


def _span(xs: list[float]) -> float:
    return max(xs) - min(xs)


def measure(c: Candidate, limb: str | None = None, frames: list[int] | None = None) -> dict[str, float]:
    """能量的变化，改前改后各量一次：
      length_s 总长；pelvis_low 骨盆最低离地；lean 胸最大前倾；turn 胸转向的幅度；head_down 头最大低头角度；travel 骨盆水平走过的范围；
      sway 头左右晃的范围
    有命中帧时另有（limb 是出招的部件）：
      windup_s 从起势到出手的时间；cock_s 停在蓄力顶点附近的时间；back 蓄力时比站姿往后（逆出手方向）拉了多远
      strike_s 从蓄力顶点到命中；speed 出手最高速度；drive 出手时骨盆送出多远；twist 出手时胸转了多少度
      reach_up 命中时离地高度；hold_s 命中后停在原处的时间
    frames 给了就只看这几帧（只用于前一组）。"""
    fps = float(c.fps or 30)
    fk = [mo.fk_frame(c, f) for f in range(c.frames)]
    g = mo.ground_y()
    a, b = frames or [0, c.frames - 1]
    cut = fk[a:b + 1]
    pel = [p["LowerTorso"][1] for p in cut]
    yaw = _unwrap([_yaw(p["UpperTorso"][0]) for p in cut])
    out = {"length_s": (c.frames - 1) / fps, "pelvis_low": min(p[1] for p in pel) - g,
           "lean": max(_pitch(p["UpperTorso"][0]) for p in cut), "turn": _span(yaw), "head_down": max(_pitch(p["Head"][0]) for p in cut),
           "sway": _span([p["Head"][1][0] for p in cut]),
           "travel": math.hypot(_span([p[0] for p in pel]), _span([p[2] for p in pel]))}
    hit = c.meta.get("strike_at")
    if hit is not None and limb:
        j = limb
        rel = [mx.sub(p[j][1], p["LowerTorso"][1]) for p in fk]  # 相对骨盆：身体往前冲不算蓄力
        d = mx.norm(mx.sub(rel[hit], rel[max(0, hit - 5)]))
        along = [mx.dot(r, d) for r in rel]
        top = min(range(max(0, hit - 20), hit), key=along.__getitem__)  # 拉到最远的那一帧
        near = [math.dist(r, rel[top]) < 0.35 for r in rel]
        x = y = top
        while x > 0 and near[x - 1]:
            x -= 1
        while y < hit and near[y + 1]:
            y += 1
        onset = next((f for f in range(top) if any(math.dist(fk[f][k][1], fk[0][k][1]) > 0.12 for k in ("LowerTorso", "UpperTorso", j))), 0)
        step = [math.dist(p[j][1], q[j][1]) * fps for p, q in zip(fk, fk[1:])]
        z = hit
        while z < c.frames - 1 and math.dist(rel[z + 1], rel[hit]) < 0.35:
            z += 1
        yaws = _unwrap([_yaw(p["UpperTorso"][0]) for p in fk[top:hit + 1]])
        out.update(windup_s=(y - onset) / fps, cock_s=(y - x) / fps, back=along[0] - along[top], strike_s=(hit - y) / fps, speed=max(step[max(0, y - 1):hit + 2]),
                   drive=math.dist(fk[y]["LowerTorso"][1], fk[hit]["LowerTorso"][1]), twist=_span(yaws), reach_up=fk[hit][j][1][1] - g, hold_s=(z - hit) / fps)
    return {k: round(v, 2) for k, v in out.items()}


def _yaw(R: Any) -> float:
    return math.degrees(math.atan2(R[0][2], R[2][2]))


def _pitch(R: Any) -> float:
    """前倾多少度：0 是直立，90 是脸朝下。"""
    return math.degrees(math.atan2(R[1][2], R[1][1]))


def _unwrap(xs: list[float]) -> list[float]:
    out = xs[:1]
    for x in xs[1:]:
        out.append(out[-1] + (x - out[-1] + 180) % 360 - 180)
    return out


def _refs(prog: dict[str, Any], part: str, f: float) -> str:
    from . import program

    return program.ref_at(prog, part, f)


def _gap(part: str, a: Any, b: Any, ref: str) -> tuple[float, float]:
    """同一个部位在两版里差多少：(位置 stud, 朝向度)。手按它自己的参考系比，胸动了、手跟着胸走不算手变了。"""
    ja = JOINT[part]
    turn = math.degrees(mo.angle_between(a[ja][0], b[ja][0]))
    if part.startswith("hand"):
        return math.dist(protect.where(a, part, ref), protect.where(b, part, ref)), turn
    return math.dist(a[ja][1], b[ja][1]), turn


def _runs(fs: list[int]) -> str:
    out: list[list[int]] = []
    for f in fs:
        if out and f == out[-1][1] + 1:
            out[-1][1] = f
        else:
            out.append([f, f])
    return "、".join(str(a) if a == b else f"{a}–{b}" for a, b in out[:4]) + ("…" if len(out) > 4 else "")


def compare(old: Candidate, new: Candidate, scope: dict[str, Any], trace: list[tuple[str, Candidate]] | None = None) -> dict[str, Any]:
    """两版逐帧比。{"broken": [没点名却变了的], "changed": {部位: 变了多少}, "before"/"after": 量到的数, "expect": [...]}。"""
    n, back, go = new.frames, to_old(scope.get("time")), to_new(scope.get("time"))
    prog, lock = old.meta["program_src"], scope.get("lock") or []
    ins = inside(scope["change"], n)
    held = set(expand([x for x in lock if isinstance(x, str)]))
    fa = [mo.fk_frame(old, f) for f in range(old.frames)]
    fb = [mo.fk_frame(new, f) for f in range(n)]
    bad: list[dict[str, Any]] = []

    def add(what: str, frames: list[int], off: float, at: int, unit: str, tol: float, more: str = "") -> None:
        bad.append({"what": what, "frames": frames, "off": round(off, 2), "at": at, "unit": unit,
                    "text": f"{what}：第 {_runs(frames)} 帧变了，最多 {off:.2f} {unit}（第 {at} 帧，容许 {tol}）{more}"})

    twin = []  # 新版每一帧对应原版的哪一帧；对不上整数帧的（被拉长的那段）取两帧里近的，容差放宽到相邻两帧的差
    for f in range(n):
        g = max(0.0, min(old.frames - 1.0, back(f)))
        twin.append((round(g), abs(g - round(g)) > 1e-6))
    off_frames = [f for f in range(n) if not any(ins[p][f] for p in PARTS)]
    rows = []
    for f in off_frames:
        g, between = twin[f]
        d = max(math.dist(fa[g][j][1], fb[f][j][1]) for j in fb[f])
        slack = _step(fa, g) if between else 0.0
        if d > OUTSIDE + slack:
            rows.append((d, f))
    if rows:
        d, at = max(rows)
        add("改动范围外的帧", [f for _, f in rows], d, at, "stud", OUTSIDE)
    changed: dict[str, Any] = {}
    hold = scope.get("hold") or {}

    def gap(p: str, f: int, parts: Any) -> tuple[float, float]:
        """手正从一个参考系过渡到另一个时，按两头的参考系各比一次，取小的：跟着哪边走都不算手变了。"""
        g = back(f)
        refs = {hold[p]} if p in hold else {_refs(prog, p, g), _refs(prog, p, _next_key(prog, p, g))}
        return min(_gap(p, fa[twin[f][0]], parts, r) for r in refs)

    def why(p: str, f: int, turn: bool) -> str:
        """是哪一步带出来的；手另外给出原版的实际位置，照着写就能回去。"""
        text = ""
        if trace:
            at = [gap(p, f, mo.fk_frame(c, f))[1 if turn else 0] for _, c in trace]
            step = [at[0], *(b - a for a, b in zip(at, at[1:]))]
            by = max(range(len(step)), key=step.__getitem__)
            text = "，是" + ("身体的改动直接带出来的" if by == 0 else f"【{trace[by][0]}】带出来的")
        if p.startswith("hand"):
            text += "。原版这一帧手实际在 " + "，".join(f"{r} {[round(x, 2) for x in protect.where(fa[twin[f][0]], p, r)]}" for r in ("c", "p", "w"))
            text += ("；身体改成这样以后手够不到原处，或者前臂会穿地：身体少改一点，或把这只手写进 change 重新摆" if p in hold else
                     f"；要让它留在原处，写 hold {{\"{p}\": \"p\"}}（贴身）或 \"w\"（撑地、扶东西）")
        return text

    for p in PARTS:
        tol_d, tol_a = TOL[p]
        if p in hold:
            tol_d = HOLD_TOL
        far, turned, most = [], [], (0.0, 0.0, 0)
        for f in range(n):
            free = ins[p][f] and p not in held
            if not free and f in off_frames:
                continue
            g, between = twin[f]
            d, a = gap(p, f, fb[f])
            if free:
                most = max(most, (d if tol_d else a, a, f))
                continue
            sd, sa = _step(fa, g, p) if between else (0.0, 0.0)
            if tol_d and d > tol_d + sd:
                far.append((d, f))
            if tol_a and a > tol_a + sa:
                turned.append((a, f))
        if far:
            add(NAMES[p], [f for _, f in far], *max(far), "stud", tol_d, why(p, max(far)[1], False))
        if turned:
            add(NAMES[p] + "朝向", [f for _, f in turned], *max(turned), "度", tol_a, why(p, max(turned)[1], True))
        if any(ins[p]) and most[0]:
            changed[p] = {"most": round(most[0], 2), "unit": "stud" if tol_d else "度", "at": most[2]}
    ha, hb = old.meta.get("strike_at"), new.meta.get("strike_at")
    if ha is not None:
        want = ha if "hit" in lock else round(go(ha))
        limb = strike_limb(old)
        if hb != want:
            bad.append({"what": "命中帧", "frames": [want], "off": abs((hb if hb is not None else 0) - want), "at": want, "unit": "帧",
                        "text": f"命中帧：应该是第 {want} 帧，新版写的是 {hb}"})
        if limb:
            ta, tb = _arrive(fa, limb, ha), _arrive(fb, limb, want)
            if abs((tb - want) - (ta - ha)) > 1:
                bad.append({"what": "命中时刻", "frames": [want], "off": abs((tb - want) - (ta - ha)), "at": want, "unit": "帧",
                            "text": f"命中时刻：{limb} 原来在命中帧{_rel(ta - ha)}到位，新版{_rel(tb - want)}才到位"})
    for x in _twitches(fb, fa, twin):
        bad.append({"what": "单帧抽动", "frames": [x[1]], "off": round(x[0], 2), "at": x[1], "unit": "stud",
                    "text": f"单帧抽动：{x[2]} 第 {x[1]} 帧突然挪 {x[0]:.2f} stud 又弹回去，原版没有。多半是 keep 或 hold 的目标够不到，或避穿只推了这一帧"})
    pa, pb = old.meta.get("planted") or {}, new.meta.get("planted") or {}
    for p in ("foot_l", "foot_r"):
        if p in held or not any(ins[p]):
            a = [[round(go(x)), n - 1 if y == old.frames - 1 else round(go(y))] for x, y in pa.get(JOINT[p], [])]
            b = pb.get(JOINT[p], [])
            if len(a) != len(b) or any(abs(x - u) > 1 or abs(y - v) > 1 for (x, y), (u, v) in zip(a, b)):
                bad.append({"what": "脚步", "frames": [], "off": 0, "at": 0, "unit": "", "text": f"脚步：{NAMES[p]}踩地的帧段从 {a} 变成了 {b}"})
    limb = strike_limb(old)
    before, after = measure(old, limb), measure(new, limb)
    exp = []
    for k, v in (scope.get("expect") or {}).items():
        want, fr = _want(v)
        if fr:
            x, y = (measure(c, None, z) for c, z in ((old, [max(0, min(old.frames - 1, round(back(f)))) for f in fr]), (new, fr)))
        else:
            x, y = before, after
        if k not in x or k not in y:
            exp.append({"name": k, "ok": False, "text": f"没有 {k} 这个量{'（写了 frames 时只能用不看命中帧的那几个）' if fr else ''}，可用：{'、'.join(x)}"})
            continue
        line = f"{k}{f' 第 {fr[0]}–{fr[1]} 帧' if fr else ''} {x[k]} → {y[k]}"
        if isinstance(want, list):
            ok, need = want[0] <= y[k] <= want[1], f"要在 {want[0]} 到 {want[1]} 之间"
        else:
            least = max(0.03, 0.08 * abs(x[k]))
            ok, need = (y[k] - x[k] if want == "+" else x[k] - y[k]) >= least, f"要{'变大' if want == '+' else '变小'}至少 {least:.2f}"
        exp.append({"name": k, "ok": ok, "text": line + ("" if ok else f"，{need}")})
    also = [f"{k} {before[k]} → {v}" for k, v in after.items() if k in before and k not in (scope.get("expect") or {})
            and abs(v - before[k]) > max(0.1, BIG * abs(before[k]))]
    same = [f for f in range(n) if not twin[f][1] and _still(fa[twin[f][0]], fb[f])]
    for x in lock:
        if _pair(x):
            moved = [f for f in range(x[0], min(x[1], n - 1) + 1) if f not in same]
            if moved:
                bad.append({"what": "锁住的帧", "frames": moved, "off": 0, "at": moved[0], "unit": "", "text": f"锁住的第 {x[0]}–{x[1]} 帧里，第 {_runs(moved)} 帧变了"})
    return {"broken": bad, "changed": changed, "before": before, "after": after, "expect": exp, "also": also, "same": _runs(same)}


def _still(a: Any, b: Any) -> bool:
    """两帧完全一样：每个部位的位置和朝向都没变。"""
    return all(math.dist([*sum(a[j][0], []), *a[j][1]], [*sum(b[j][0], []), *b[j][1]]) < 0.003 for j in b)


def _next_key(prog: dict[str, Any], part: str, f: float) -> float:
    ks = sorted(k[0] for k in prog["tracks"].get(part) or [])
    return next((k for k in ks if k > f), f)


def _twitches(fk: list[Any], old: list[Any], twin: list[tuple[int, bool]], limit: float = 0.12) -> list[tuple[float, int, str]]:
    """只有一帧跳出去又回来的手脚和头，原版同一处没有的才算。每个部件只报最大的一处。"""
    def jump(p: list[Any], f: int, j: str) -> float:
        if not 0 < f < len(p) - 1:
            return 0.0
        a, b = mx.sub(p[f][j][1], p[f - 1][j][1]), mx.sub(p[f + 1][j][1], p[f][j][1])
        return min(math.hypot(*a), math.hypot(*b)) if mx.dot(a, b) < -0.5 * math.hypot(*a) * math.hypot(*b) else 0.0

    out = []
    for j in ("LeftHand", "RightHand", "LeftFoot", "RightFoot", "Head"):
        best = max(((jump(fk, f, j), f, j) for f in range(1, len(fk) - 1)), default=(0.0, 0, j))
        g = twin[best[1]][0]
        if best[0] > limit and max(jump(old, h, j) for h in (g - 1, g, g + 1)) < 0.6 * best[0]:
            out.append(best)
    return out


def _rel(d: int) -> str:
    return "" if d == 0 else f"前 {-d} 帧" if d < 0 else f"后 {d} 帧"


def _step(fk: list[Any], g: int, part: str | None = None) -> Any:
    """原版相邻两帧本来就差多少。"""
    near = [h for h in (g - 1, g + 1) if 0 <= h < len(fk)]
    if part is None:
        return max(math.dist(fk[g][j][1], fk[h][j][1]) for h in near for j in fk[g])
    return tuple(max(x) for x in zip(*(_gap(part, fk[g], fk[h], "w") for h in near)))


def _arrive(fk: list[Any], limb: str, hit: int) -> int:
    """出招的手或脚到位的那一帧：命中前后相对骨盆最快的一帧之后，第一次慢到三分之一左右。"""
    j = limb
    rel = [mx.sub(p[j][1], p["LowerTorso"][1]) for p in fk]
    v = [0.0, *(math.dist(a, b) for a, b in zip(rel, rel[1:]))]
    end = min(len(fk) - 1, hit + 6)
    fast = max(range(max(1, hit - 8), end + 1), key=v.__getitem__)
    return next((f for f in range(fast, end) if v[f + 1] < 0.35 * v[fast]), hit)
