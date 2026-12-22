"""从选定的候选动作里找节奏点（beats），并生成交给特效步骤的 selected.json。

特效步骤（animgen-vfx，配方在 library/vfx_recipes/：windup / swing / impact / peak / aura_reveal）
按这里给出的帧号和关节放 KeyframeMarker。beats 只是建议：帧号和挂点由确定性的启发式给出，
最终放不放、放哪个配方由写特效的 agent 判断。

所有量都由 FK（motion_ops.fk_frame，HumanoidRootPart 坐标系）算出，纯 Python，不依赖 Studio。
手的位置和速度减掉了根位移（相对身体），脚、头、根保留。曲线先轻度平滑（3 帧滑动平均），速度用中心差分（stud/s）。

启发式（帧率无关，阈值都按秒或按本片最大手速的比例给）：
  release   手速的显著峰：峰值 ≥ 本片最大手速的 35%、突出度（prominence）≥ 25%，且 ≥ 3 stud/s；
            每只手最多 3 个（取最高的）。strength = 峰值 / max(本片最大手速, 12 stud/s)。
  windup    release 前 0.6 s 内最后一个手速谷（手拉到最后、准备发力的那一帧），谷值要 < 峰值 60%。
            strength = (1 - 谷值/峰值) × release 的 strength。
  impact    release 后 0.3 s 内手速第一次掉到峰值 35% 以下的帧（拳打到底、法术推到头、手停住），
            且这段里最大减速度 ≥ 峰值 × 4 /s（约 0.25 s 内停住）；慢慢停下的不给。strength 同 release。
  peak      双手中较高那只的高度到达局部最高点，取到达该段最高点 95% 的第一帧（快速上冲后手还在慢慢往上蹭时，
            取上冲结束的帧：上升速度 < 最快上升速度 25% 且已到 85% 高度，两者取早）；从到达到最高点之间
            手速要慢下来过（< 最大手速 40%），且最高点比站立时的手高出 ≥ 2.8 stud（大约举过肩）。
            joint 为举起的手，两手都举起则为 BothHands。strength = 举起高度 / 3 stud，另带 height 字段。
  hold_start / hold_end
            双手手速都低于 max(1.5 stud/s, 本片最大手速 15%) 且持续 ≥ 0.3 s 的一段，且之前有过明显动作
            （手速曾 ≥ 最大手速 35% 且 ≥ 3 stud/s）。碰到片尾 3 帧以内的静止段当作收势回 idle，不算定格。
  airborne / land
            双脚脚底都离地 ≥ 0.3 stud（或根高度比站立基线高 ≥ 0.6 stud）持续 ≥ 3 帧：起跳帧和落地帧。
            strength = 最大离地高度 / 2 stud（封顶 1）。
  slump     （只在最大手速 < 6 stud/s、且没找到定格和腾空时）头比第 0 帧低 ≥ 0.15 stud 时，
            头低到最深点 80% 以上的那一段当 hold_start / hold_end，joint 为 Head，note=slump。
  另外：
  - 往下、之后回到第 0 帧附近（1 stud 内）或在片尾 20% 里的出手当收势回 idle，不给 release；
    后 35% 里朝第 0 帧手位置回收的（推掌、出拳后收回）也算收势。
  - 出手前 0.5 s 内手还在第 0 帧附近（0.8 stud 内）的 release 是“从站立起手”（抬手护架、举手）：
    strength 打六折并带 note=from_rest；往上抬的起手不配 windup / impact。主要节奏一般在它后面。
  - 起跳前 0.6 s 内根最低的帧（比基线低 ≥ 0.2 stud）给一个 joint=Root 的 windup（note=crouch，蓄力下蹲）。
  - peak 前后 2 帧内的 impact（往上的出手放宽到 4 帧）去掉：举到顶的急停由 peak 表示。
最后按帧排序；同一 kind、同一关节 3 帧内的只留强的；左右手同一 kind 在 3 帧内合并成 BothHands。
"""

from __future__ import annotations

import math
from typing import Any

from animgen import r15
from animgen.datatypes import Candidate, MotionSpec
from animgen.tools.motion_ops import compute_feet, fk_frame

HANDS = ("RightHand", "LeftHand")
FEET = ("RightFoot", "LeftFoot")

SMOOTH = 1  # 平滑半窗（帧）：3 帧滑动平均
REF_SPEED = 12.0  # stud/s，strength 归一化的下限，慢动作的峰不会被标成满强度
REL_PEAK = 0.35
REL_PROM = 0.25
MIN_PEAK_SPEED = 3.0
MAX_RELEASE_PER_HAND = 3
WINDUP_WINDOW_S = 0.6
IMPACT_WINDOW_S = 0.3
IMPACT_STOP_RATIO = 0.35
IMPACT_DECEL = 4.0  # 最大减速度 ≥ 峰值 × 4 /s
PEAK_RAISE = 2.8  # stud，比站立手高出这么多才算举起（约举过肩）
PEAK_SLOW = 0.4
HOLD_MIN_S = 0.3
HOLD_SPEED_ABS = 1.5
HOLD_SPEED_REL = 0.15
AIR_FOOT = 0.3  # stud
AIR_ROOT = 0.6  # stud
AIR_MIN_FRAMES = 3
DEDUP_FRAMES = 3
SUBTLE_SPEED = 6.0  # stud/s，最大手速低于这个算“手几乎不动”的动作，改看头的高度
SLUMP_DROP = 0.15  # stud，头比第 0 帧低这么多才算垂头


# ---------------------------------------------------------------- 曲线
def _smooth(xs: list[float], k: int = SMOOTH) -> list[float]:
    n = len(xs)
    out = []
    for i in range(n):
        a, b = max(0, i - k), min(n, i + k + 1)
        out.append(sum(xs[a:b]) / (b - a))
    return out


def _smooth_v(ps: list[list[float]], k: int = SMOOTH) -> list[list[float]]:
    cols = [_smooth([p[i] for p in ps], k) for i in range(3)]
    return [[cols[0][f], cols[1][f], cols[2][f]] for f in range(len(ps))]


def _vel(ps: list[list[float]], fps: float) -> list[list[float]]:
    """中心差分速度（stud/s），两端用单边差分。"""
    n = len(ps)
    if n < 2:
        return [[0.0, 0.0, 0.0] for _ in ps]
    out = []
    for f in range(n):
        a, b = max(0, f - 1), min(n - 1, f + 1)
        out.append([(ps[b][i] - ps[a][i]) * fps / (b - a) for i in range(3)])
    return out


def _norm(v: list[float]) -> float:
    return math.sqrt(sum(x * x for x in v))


def _tracks(cand: Candidate) -> dict[str, Any]:
    """FK 一遍，返回平滑后的手 / 脚 / 头位置、速度，脚离地高度和根高度。

    手的位置减掉了根位移（相对身体）：跳起、后退时整个人在动，不该算成手在“出手”。脚和头保留根位移。
    """
    fps = float(cand.fps or 30)
    names = HANDS + FEET + ("Head",)
    pos: dict[str, list[list[float]]] = {j: [] for j in names}
    for f in range(cand.frames):
        parts = fk_frame(cand, f)
        rt = cand.root[f] if cand.root else [0.0, 0.0, 0.0]
        for j in names:
            p = list(parts[j][1])
            pos[j].append([p[i] - rt[i] for i in range(3)] if j in HANDS else p)
    pos = {j: _smooth_v(p) for j, p in pos.items()}
    vel = {j: _vel(p, fps) for j, p in pos.items()}
    speed = {j: [_norm(v) for v in vel[j]] for j in names}
    root = [list(r) for r in (cand.root or [[0.0, 0.0, 0.0]] * cand.frames)]
    root_s = _smooth_v(root)
    root_speed = [_norm(v) for v in _vel(root_s, fps)]
    feet = cand.foot_pos if cand.foot_pos and all(len(cand.foot_pos.get(ft, [])) == cand.frames for ft in FEET) \
        else compute_feet(cand)
    foot_lift = [min(feet[ft][f][1] for ft in FEET) for f in range(cand.frames)]
    return {"fps": fps, "pos": pos, "vel": vel, "speed": speed, "root_h": [r[1] for r in root_s],
            "root_speed": root_speed, "foot_lift": foot_lift}


def curves(cand: Candidate) -> dict:
    """每帧曲线：手速（相对身体，去掉根位移）、脚速（stud/s）、根高度（stud）、根速度（stud/s），轻度平滑过。"""
    t = _tracks(cand)
    return {
        "hand_speed": {h: t["speed"][h] for h in HANDS},
        "foot_speed": {ft: t["speed"][ft] for ft in FEET},
        "root_height": t["root_h"],
        "root_speed": t["root_speed"],
    }


# ---------------------------------------------------------------- 启发式
def _local_peaks(xs: list[float]) -> list[tuple[int, float]]:
    """局部极大值和它的突出度（prominence）。平顶取第一帧。"""
    n = len(xs)
    out = []
    for i in range(n):
        left = xs[i - 1] if i > 0 else -math.inf
        right_i = i + 1
        while right_i < n and xs[right_i] == xs[i]:
            right_i += 1
        right = xs[right_i] if right_i < n else -math.inf
        if xs[i] > left and xs[i] > right:
            lo_l = xs[i]
            j = i - 1
            while j >= 0 and xs[j] <= xs[i]:
                lo_l = min(lo_l, xs[j])
                j -= 1
            lo_r = xs[i]
            j = i + 1
            while j < n and xs[j] <= xs[i]:
                lo_r = min(lo_r, xs[j])
                j += 1
            out.append((i, xs[i] - max(lo_l, lo_r)))
    return out


def _beat(kind: str, f: int, fps: float, joint: str, strength: float, **extra: Any) -> dict:
    b = {"kind": kind, "frame": int(f), "t": round(f / fps, 3), "joint": joint,
         "strength": round(max(0.0, min(1.0, strength)), 3)}
    b.update(extra)
    return b


def _dot(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def _rest_hand_y() -> float:
    zero = Candidate("rest", "rest", "R15", 30, 1, {j: [[0, 0, 0]] for j in r15.JOINTS}, [[0, 0, 0]])
    parts = fk_frame(zero, 0)
    return max(parts[h][1][1] for h in HANDS)


def _returns_to_rest(pos: list[list[float]], r: int, n: int, fps: float) -> bool:
    """出手之后手是否回到第 0 帧附近（1 stud 内），即这一下是收势回 idle。"""
    return any(math.dist(pos[f], pos[0]) <= 1.0 for f in range(r, n))


def _toward_rest(pos: list[list[float]], d: list[float], r: int) -> bool:
    """这一下是否朝第 0 帧的手位置回收：速度方向和“指向起始位置”的方向夹角小于 60°，且离起始位置 ≥ 0.5 stud。"""
    to0 = [a - b for a, b in zip(pos[0], pos[r])]
    dist = _norm(to0)
    return dist >= 0.5 and sum(x * y for x, y in zip(d, to0)) / dist > 0.5


def _left_rest(pos: list[list[float]], r: int, fps: float) -> bool:
    """出手前 0.5 s 内手是否还在第 0 帧附近（0.8 stud 内），即刚从站立姿势起手。"""
    a = max(0, r - int(round(0.5 * fps)))
    return any(math.dist(pos[f], pos[0]) <= 0.8 for f in range(a, r + 1))


def _strokes(t: dict, vmax: float) -> list[dict]:
    """release + windup + impact。"""
    fps, n = t["fps"], len(t["speed"][HANDS[0]])
    out: list[dict] = []
    norm = max(vmax, REF_SPEED)
    for h in HANDS:
        sp, pos, vel = t["speed"][h], t["pos"][h], t["vel"][h]
        peaks = [(i, p) for i, p in _local_peaks(sp)
                 if sp[i] >= max(REL_PEAK * vmax, MIN_PEAK_SPEED) and p >= REL_PROM * vmax]
        peaks = sorted(peaks, key=lambda x: -sp[x[0]])[:MAX_RELEASE_PER_HAND]
        for r, _ in sorted(peaks):
            pk = sp[r]
            d = vel[r]
            dn = _norm(d) or 1.0
            d = [x / dn for x in d]
            if d[1] < -0.5 and (_returns_to_rest(pos, r, n, fps) or r >= 0.8 * n):
                continue  # 往下放回站立姿势：收势，不是出手
            if r >= 0.65 * n and _toward_rest(pos, d, r):
                continue  # 后段朝第 0 帧的位置收手（推掌、出拳后收回）：收势，不是出手
            lift = _left_rest(pos, r, fps)
            st = (0.6 if lift else 1.0) * pk / norm
            if lift:
                # 从站立姿势起手（抬手护架、举手）：照样给，但强度打六折并注明，主要节奏一般在后面
                out.append(_beat("release", r, fps, h, st, note="from_rest"))
                if d[1] > 0.4:
                    continue  # 往上抬手到位的急停不是命中，前面也没有蓄力
            else:
                out.append(_beat("release", r, fps, h, st))
            # windup：出手前窗口里最后一个速度谷（手拉到最后、准备发力的那一帧）
            a = max(1, r - int(round(WINDUP_WINDOW_S * fps)))
            vals = [f for f in range(a, r) if sp[f] <= sp[f - 1] and sp[f] <= sp[f + 1]]
            if vals and sp[vals[-1]] < 0.6 * pk:
                w = vals[-1]
                out.append(_beat("windup", w, fps, h, (1 - sp[w] / pk) * st))
            # impact：出手后窗口里手速第一次掉到峰值 35% 以下的帧（急停），且减速够猛
            b = min(n - 1, r + int(round(IMPACT_WINDOW_S * fps)))
            stop = next((f for f in range(r + 1, b + 1) if sp[f] <= IMPACT_STOP_RATIO * pk), None)
            if stop is not None:
                decel = max((sp[f - 1] - sp[f]) * fps for f in range(r + 1, stop + 1))
                if decel >= IMPACT_DECEL * pk:
                    out.append(_beat("impact", stop, fps, h, st, up=d[1] > 0.7))
    return out


def _peaks_holds(t: dict, vmax: float) -> list[dict]:
    fps = t["fps"]
    n = len(t["speed"][HANDS[0]])
    out: list[dict] = []
    rest_y = _rest_hand_y()
    hy = {h: [p[1] for p in t["pos"][h]] for h in HANDS}
    top = [max(hy[h][f] for h in HANDS) for f in range(n)]
    both_sp = [max(t["speed"][h][f] for h in HANDS) for f in range(n)]
    # peak：手高的局部最高点
    for i, prom in _local_peaks(top):
        if top[i] - rest_y < PEAK_RAISE or prom < 0.5:
            continue
        # 到达点：这一段上升里第一帧 ≥ 最高点 95%；如果快速上冲之后手只是慢慢往上蹭，
        # 取上冲结束（上升速度掉到这段最快上升速度 25% 以下、且已到 85% 高度）的那一帧，取两者中较早的
        thr = rest_y + 0.95 * (top[i] - rest_y)
        f = i
        while f > 0 and top[f - 1] >= thr:
            f -= 1
        a = i
        while a > 0 and top[a - 1] < top[a]:
            a -= 1
        rise = [top[k + 1] - top[k] for k in range(a, i)]
        if rise:
            k0 = a + max(range(len(rise)), key=lambda k: rise[k])
            thr85 = rest_y + 0.85 * (top[i] - rest_y)
            g = next((k for k in range(k0, i) if top[k + 1] - top[k] < 0.25 * rise[k0 - a] and top[k] >= thr85), f)
            f = min(f, g)
        if min(both_sp[f:i + 1]) > PEAK_SLOW * vmax:
            continue  # 从到达到最高点手一直在快速运动：路过，不是姿势顶点
        up = [h for h in HANDS if hy[h][f] - rest_y >= PEAK_RAISE]
        joint = "BothHands" if len(up) == 2 else (up[0] if up else max(HANDS, key=lambda h: hy[h][f]))
        out.append(_beat("peak", f, fps, joint, (top[i] - rest_y) / 3.0, height=round(top[i] - rest_y, 3)))
    # hold：双手都慢且持续够长，之前有过明显动作，不贴片尾
    slow = max(HOLD_SPEED_ABS, HOLD_SPEED_REL * vmax)
    min_len = max(2, int(math.ceil(HOLD_MIN_S * fps)))
    f = 0
    while f < n:
        if both_sp[f] < slow:
            g = f
            while g + 1 < n and both_sp[g + 1] < slow:
                g += 1
            moved = any(both_sp[k] >= max(0.35 * vmax, MIN_PEAK_SPEED) for k in range(0, f))
            if g - f + 1 >= min_len and moved and g < n - 1 - 3 and vmax >= MIN_PEAK_SPEED:
                s = min(1.0, (g - f + 1) / fps / 1.0)
                out.append(_beat("hold_start", f, fps, "BothHands", s))
                out.append(_beat("hold_end", g, fps, "BothHands", s))
            f = g + 1
        else:
            f += 1
    return out


def _slump(t: dict) -> list[dict]:
    """手几乎不动的动作（垂头、叹气）：头低下去最深的一段当定格，joint 为 Head。"""
    fps = t["fps"]
    hy = [p[1] for p in t["pos"]["Head"]]
    n = len(hy)
    drop = [hy[0] - y for y in hy]
    m = max(range(n), key=lambda f: drop[f])
    if drop[m] < SLUMP_DROP:
        return []
    a = b = m
    while a > 0 and drop[a - 1] >= 0.8 * drop[m]:
        a -= 1
    while b < n - 1 and drop[b + 1] >= 0.8 * drop[m]:
        b += 1
    if (b - a + 1) < HOLD_MIN_S * fps:
        return []
    s = min(1.0, drop[m] / 0.5)
    return [_beat("hold_start", a, fps, "Head", s, note="slump"), _beat("hold_end", b, fps, "Head", s, note="slump")]


def _air(t: dict) -> list[dict]:
    fps = t["fps"]
    lift, rh = t["foot_lift"], t["root_h"]
    n = len(lift)
    if n == 0:
        return []
    base = sorted(rh)[n // 2]  # 根高度中位数当站立基线
    up = [lift[f] >= AIR_FOOT or rh[f] - base >= AIR_ROOT for f in range(n)]
    out: list[dict] = []
    f = 0
    while f < n:
        if up[f]:
            g = f
            while g + 1 < n and up[g + 1]:
                g += 1
            if g - f + 1 >= AIR_MIN_FRAMES:
                hmax = max(max(lift[f:g + 1]), max(rh[k] - base for k in range(f, g + 1)))
                s = min(1.0, hmax / 2.0)
                # 起跳前 0.6 s 内根最低的帧当蓄力下蹲（windup），要明显蹲下才给
                a = max(0, f - int(round(WINDUP_WINDOW_S * fps)))
                if f > a:
                    low = min(range(a, f), key=lambda k: (rh[k], -k))
                    if base - rh[low] >= 0.2:
                        out.append(_beat("windup", low, fps, "Root", min(1.0, (base - rh[low]) / 1.0), note="crouch"))
                out.append(_beat("airborne", f, fps, "Root", s))
                if g < n - 1:
                    out.append(_beat("land", g + 1, fps, "Root", s))
            f = g + 1
        else:
            f += 1
    return out


def _merge(beats: list[dict]) -> list[dict]:
    """同 kind 同关节 3 帧内只留强的；左右手同 kind 3 帧内合并成 BothHands。"""
    beats = sorted(beats, key=lambda b: (-b["strength"], b["frame"]))
    kept: list[dict] = []
    for b in beats:
        dup = next((k for k in kept if k["kind"] == b["kind"] and abs(k["frame"] - b["frame"]) <= DEDUP_FRAMES
                    and (k["joint"] == b["joint"] or {k["joint"], b["joint"]} <= {*HANDS, "BothHands"})), None)
        if dup is None:
            kept.append(dict(b))
        elif dup["joint"] != b["joint"] and dup["joint"] in HANDS and b["joint"] in HANDS:
            dup["joint"] = "BothHands"
    return sorted(kept, key=lambda b: (b["frame"], b["kind"]))


def detect_beats(cand: Candidate, spec: MotionSpec | None = None, _tr: dict | None = None) -> list[dict]:
    """节奏点：[{kind, frame, t, joint, strength}]，按帧排序。spec 目前只用来取 fps（缺省用候选自己的）。"""
    if cand.frames < 3:
        return []
    t = _tr or _tracks(cand)
    if spec is not None and spec.fps and not cand.fps:
        t["fps"] = float(spec.fps)
    vmax = max(max(t["speed"][h]) for h in HANDS)
    beats = _strokes(t, vmax) + _peaks_holds(t, vmax) + _air(t)
    if vmax < SUBTLE_SPEED and not any(b["kind"] in ("hold_start", "airborne") for b in beats):
        beats += _slump(t)
    peaks = [b["frame"] for b in beats if b["kind"] == "peak"]
    # 举到顶的急停就是 peak，不再单独标 impact
    beats = [b for b in beats if not (b["kind"] == "impact" and any(abs(b["frame"] - p) <= (4 if b.get("up") else 2)
                                                                     for p in peaks))]
    for b in beats:
        b.pop("up", None)
    return _merge(beats)


# ---------------------------------------------------------------- 交接文件
def _r3(x: Any) -> Any:
    if isinstance(x, float):
        return round(x, 3)
    if isinstance(x, list):
        return [_r3(v) for v in x]
    if isinstance(x, dict):
        return {k: _r3(v) for k, v in x.items()}
    return x


def handoff(cand: Candidate, spec: MotionSpec, review: dict | None = None, candidate_file: str | None = None) -> dict:
    """out/<clip>/selected.json 的内容：选定的候选、评审结果、建议的淡入淡出、节奏点和曲线。"""
    review = review or {}
    fade = cand.meta.get("fade") if isinstance(cand.meta.get("fade"), dict) else None
    fps = cand.fps or spec.fps
    lp = cand.meta.get("loop") or {}
    if lp and "error" not in lp:
        # 循环动作：交给游戏的是周期、自然速度（按 当前速度 / 自然速度 调播放速度）和落脚帧；不找出招节拍
        loop = {k: lp.get(k) for k in ("period_s", "period_frames", "speed", "heading_deg", "in_place", "footsteps")}
        return {"version": 1, "clip": spec.clip, "text": spec.text, "category": spec.category, "candidate": cand.id,
                "candidate_file": candidate_file, "fps": fps, "frames": cand.frames,
                "duration_s": round(cand.frames / fps, 3) if fps else 0.0, "score": review.get("score"),
                "notes": list(review.get("notes") or []), "tags": list(review.get("tags") or []),
                "fade": {"in_s": float(fade.get("in", 0.0)), "out_s": float(fade.get("out", 0.0))} if fade else None,
                "loop": loop, "beats": [], "curves": _r3(curves(cand))}
    return {
        "version": 1,
        "clip": spec.clip,
        "text": spec.text,
        "category": spec.category,
        "candidate": cand.id,
        "candidate_file": candidate_file,
        "fps": fps,
        "frames": cand.frames,
        "duration_s": round(cand.frames / fps, 3) if fps else 0.0,
        "score": review.get("score"),
        "notes": list(review.get("notes") or []),
        "tags": list(review.get("tags") or []),
        "fade": {"in_s": float(fade.get("in", 0.0)), "out_s": float(fade.get("out", 0.0))} if fade else None,
        "beats": detect_beats(cand, spec),
        "curves": _r3(curves(cand)),
        "segments": _segments(cand),
    }


def _segments(cand: Candidate) -> list[dict] | None:
    """多段描述时间轴生成的候选：各段标签和帧段（conform 之后的帧号），特效可以按段界对齐。"""
    from animgen.tools.timeline import candidate_segments

    segs = candidate_segments(cand)
    return [{"label": s["label"], "start": s["start"], "end": s["end"]} for s in segs] if segs else None
