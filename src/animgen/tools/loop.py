"""循环动作（走、跑、待机）：在生成的长动作里自动找最顺的一个周期，切出来做成无缝循环。

思路（参考 Altercode Text To Anim 的“自动检测循环周期”，以及 Motion Graphs 用一小段窗口比较姿势和速度找过渡点的做法，
Kovar et al. 2002）：
  1. 让生成模型出一段比一个周期长得多的动作（比如走路 6 秒），开头从站立起步的那一段跳过。
  2. 对所有长度在 [min_s, max_s] 之间的首尾帧对 (a, b)，比较 a 和 b 前后各 w 帧的关节旋转、根高度和根水平速度：
     窗口一起比，姿势和速度都对得上才算顺（只比单帧的话，抬腿和落腿可能姿势一样但方向相反）。
  3. 取代价最小的 (a, b)，切出 a..b，残差（第 b 帧和第 a 帧的差）按时间线性摊到整段上，
     最后补一帧和第 0 帧完全相同，Roblox 循环播放时首尾无跳变。
  4. in_place（默认）：去掉根的水平平移，变成原地循环，游戏里由 Humanoid 推着走；
     去掉的平均速度记成“自然速度”（stud/s），游戏按 当前速度 / 自然速度 调播放速度，脚就不会滑。

结果写进 cand.meta["loop"]，硬指标（hard_check 的循环部分）和导出都读它。
"""

from __future__ import annotations

import math
from typing import Any

from animgen import r15
from animgen.datatypes import Candidate, MotionSpec

DEFAULTS: dict[str, Any] = {
    "min_s": 0.8,        # 一个周期最短多少秒
    "max_s": 2.6,        # 最长多少秒
    "skip_s": 0.6,       # 开头跳过多少秒（模型从站立起步）
    "tail_s": 0.2,       # 结尾跳过多少秒（模型收步）
    "window": 3,         # 比较首尾时前后各看几帧
    "w_root_y": 2.0,     # 根高度差（stud）的权重，和关节角差（弧度）相加
    "w_root_v": 20.0,    # 根水平速度差（stud/帧）的权重
    "w_max_joint": 0.5,  # 差得最多的那个关节的权重：只看平均的话，一只脚对不上会被其它关节平均掉，接缝处脚会抽一下
    "steady_frac": 0.75,  # 走跑：周期的平均速度和首尾速度都要到巡航速度的这个比例，免得切到起步加速或最后停下来的那段
    "moving_speed": 0.5,  # 巡航速度（stud/s）超过这个才算在移动；待机不做速度筛选
    "in_place": True,
    "stretch": 1.0,       # 整段先放慢几倍再找周期：生成的待机起伏太急时用（1.5 = 慢一半），min_s / max_s 按放慢后算
    "pin_feet": False,    # 走跑：按触地标记把站立脚在世界里钉住（离线两段 IK，只改腿）。2026-12-22 实测走路的膝盖
                          # 单帧变化变大、2 个候选接缝变差，跑步本身的滑动又很小，默认关
}


# ---------------------------------------------------------------- 四元数小工具（只依赖 motion_ops）
def _quats(cand: Candidate) -> dict[str, list[tuple[float, float, float, float]]]:
    from animgen.tools.motion_ops import euler_m, m_to_q

    out = {}
    for j, tr in cand.rotations.items():
        qs = []
        for e in tr:
            q = m_to_q(euler_m(e))
            if qs and sum(a * b for a, b in zip(q, qs[-1])) < 0:  # 保持符号连续
                q = tuple(-x for x in q)
            qs.append(q)
        out[j] = qs
    return out


def _qmul(a, b):
    aw, ax, ay, az = a
    bw, bx, by, bz = b
    return (aw * bw - ax * bx - ay * by - az * bz,
            aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw)


def _qinv(q):
    return (q[0], -q[1], -q[2], -q[3])


def _qangle(a, b) -> float:
    d = abs(sum(x * y for x, y in zip(a, b)))
    return 2 * math.acos(min(1.0, d))


# ---------------------------------------------------------------- 找周期
def find_cycle(cand: Candidate, opts: dict[str, Any] | None = None) -> dict[str, Any]:
    """返回 {"a", "b", "cost", "pose_rad", "candidates": 前几名}；找不到合法区间时抛 ValueError。

    cost = 窗口内平均（关节平均夹角 + w_root_y·根高度差 + w_root_v·根水平速度差）。
    pose_rad 是第 a 帧和第 b 帧单帧的关节平均夹角，硬指标拿它和 loop_seam_tol 比。"""
    o = {**DEFAULTS, **(opts or {})}
    fps, n = cand.fps, cand.frames
    lo_len, hi_len = max(4, round(o["min_s"] * fps)), round(o["max_s"] * fps)
    w = int(o["window"])
    first = max(w, round(o["skip_s"] * fps))
    last = min(n - 1 - w - 1, n - 1 - round(o["tail_s"] * fps))  # 要算速度，b+w+1 也要在范围内
    if last - first < lo_len:
        raise ValueError(f"动作只有 {n} 帧，去掉开头 {o['skip_s']}s、结尾 {o['tail_s']}s 后放不下 {o['min_s']}s 的周期，"
                         f"把 kimodo.duration 调长")
    qs = _quats(cand)
    joints = list(qs)
    root = cand.root or [[0.0, 0.0, 0.0]] * n
    vel = [[root[min(f + 1, n - 1)][k] - root[f][k] for k in (0, 2)] for f in range(n)]
    # 根水平速度只比大小和相对朝向会更稳，但走跑都是直线，直接比向量就够了
    cruise, speed_ok = steady_filter(root, fps, o)

    # 帧对的单帧距离要用很多次，按需缓存
    cache: dict[tuple[int, int], float] = {}

    def frame_d(i: int, j: int) -> float:
        k = (i, j)
        if k not in cache:
            angs = [_qangle(qs[jt][i], qs[jt][j]) for jt in joints]
            pose = sum(angs) / len(angs)
            dy = abs(root[i][1] - root[j][1])
            dv = math.hypot(vel[i][0] - vel[j][0], vel[i][1] - vel[j][1])
            cache[k] = pose + o["w_max_joint"] * max(angs) + o["w_root_y"] * dy + o["w_root_v"] * dv
        return cache[k]

    scored = []
    for a in range(first, last - lo_len + 1):
        for b in range(a + lo_len, min(a + hi_len, last) + 1):
            # 先用单帧快速剪枝，单帧都差很多的不用算窗口
            if frame_d(a, b) > 1.0 or not speed_ok(a, b):
                continue
            c = sum(frame_d(a + k, b + k) for k in range(-w, w + 1)) / (2 * w + 1)
            scored.append((c, a, b))
    if not scored:
        raise ValueError("没有找到首尾对得上的周期（所有候选区间首尾都差太多），动作可能不是周期性的"
                         + (f"；或者没有一段稳定在巡航速度 {cruise:.1f} stud/s 附近" if cruise else ""))
    scored.sort()
    c, a, b = scored[0]
    pose = sum(_qangle(qs[jt][a], qs[jt][b]) for jt in joints) / len(joints)
    top = []
    for s in scored:
        if all(abs(s[1] - t["a"]) > 3 or abs(s[2] - t["b"]) > 3 for t in top):
            top.append({"a": s[1], "b": s[2], "cost": round(s[0], 4)})
        if len(top) == 5:
            break
    return {"a": a, "b": b, "cost": round(c, 4), "pose_rad": round(pose, 4), "candidates": top,
            "cruise_speed": round(cruise, 3)}


def steady_filter(root: list[list[float]], fps: float, o: dict[str, Any]):
    """Kimodo 的走跑常常是“起步加速 → 匀速 → 减速停下”。停下来那段首尾也对得上（都几乎不动），
    不筛的话会被选成周期，做出来是原地踏步。巡航速度取 1 秒平滑速度的 80 百分位。
    返回 (巡航速度，0 表示没在移动；speed_ok(a, b))。"""
    n = len(root)
    h = max(1, round(fps / 2))
    sm = []
    for f in range(n):
        i, j = max(0, f - h), min(n - 1, f + h)
        sm.append(math.hypot(root[j][0] - root[i][0], root[j][2] - root[i][2]) * fps / max(1, j - i))
    cruise = sorted(sm)[int(0.8 * (n - 1))] if n else 0.0
    if cruise < o["moving_speed"]:
        return 0.0, lambda a, b: True
    need = o["steady_frac"] * cruise

    def ok(a: int, b: int) -> bool:
        mean = math.hypot(root[b][0] - root[a][0], root[b][2] - root[a][2]) * fps / (b - a)
        return mean >= need and sm[a] >= need and sm[b] >= need
    return cruise, ok


# ---------------------------------------------------------------- 切出来做成无缝循环
def make_loop(cand: Candidate, a: int, b: int, in_place: bool = True) -> Candidate:
    """切出 a..b（L = b - a 帧），把第 b 帧相对第 a 帧的残差线性摊开，再补一帧等于第 0 帧，共 L + 1 帧。"""
    from animgen.tools.motion_ops import euler_m, m_to_q, q_to_m, slerp
    from animgen.tools.mixamo import euler_xyz

    L = b - a
    fps = cand.fps
    rots: dict[str, list[list[float]]] = {}
    ident = (1.0, 0.0, 0.0, 0.0)
    for j, tr in cand.rotations.items():
        qa, qb = m_to_q(euler_m(tr[a])), m_to_q(euler_m(tr[b]))
        delta = _qmul(qa, _qinv(qb))  # 左乘：delta * qb = qa
        track = []
        for i in range(L):
            q = _qmul(slerp(ident, delta, i / L), m_to_q(euler_m(tr[a + i])))
            track.append([round(v, 5) for v in euler_xyz(q_to_m(q))])
        track.append(list(track[0]))
        rots[j] = track
    root_src = cand.root or [[0.0, 0.0, 0.0]] * cand.frames
    ra, rb = root_src[a], root_src[b]
    drift = [rb[0] - ra[0], rb[1] - ra[1], rb[2] - ra[2]]
    root = []
    for i in range(L):
        r = root_src[a + i]
        t = i / L
        x = r[0] - ra[0] - (drift[0] * t if in_place else 0.0)
        z = r[2] - ra[2] - (drift[2] * t if in_place else 0.0)
        y = r[1] - drift[1] * t
        root.append([round(x, 4), round(y, 4), round(z, 4)])
    root.append(list(root[0]) if in_place else [round(root[0][0] + drift[0], 4), root[0][1], round(root[0][2] + drift[2], 4)])
    speed = math.hypot(drift[0], drift[2]) / (L / fps)
    heading = math.degrees(math.atan2(drift[0], -drift[2])) if speed > 0.05 else 0.0  # 0° = 角色正前方（-Z）
    out = Candidate(id=cand.id, source=cand.source, rig=cand.rig, fps=fps, frames=L + 1, rotations=rots, root=root,
                    meta={**cand.meta})
    out.meta["loop"] = {
        "window": [a, b], "period_frames": L, "period_s": round(L / fps, 3),
        "speed": round(speed, 3), "heading_deg": round(heading, 1), "in_place": in_place,
        "drift": [round(drift[0], 4), round(drift[2], 4)],
    }
    return out


def contact_steps(contacts: dict[str, str]) -> list[dict[str, Any]]:
    """触地串（循环里的 L 帧，"1" = 触地）→ 落脚帧：0 变 1 的那一帧，按首尾相接算。"""
    out = []
    for foot, c in contacts.items():
        L = len(c)
        out.extend({"foot": foot, "frame": f} for f in range(L) if c[f] == "1" and c[f - 1] == "0")
    return sorted(out, key=lambda s: s["frame"])


def contact_spans(c: str) -> list[list[int]]:
    """触地串 → 触地段 [起, 止]（不跨首尾；跨首尾的段拆成两段）。"""
    spans, start = [], None
    for f, ch in enumerate(c + "0"):
        if ch == "1" and start is None:
            start = f
        elif ch != "1" and start is not None:
            spans.append([start, f - 1])
            start = None
    return spans


def footsteps(cand: Candidate, contact_h: float = 0.08, lift_h: float = 0.2) -> list[dict[str, Any]]:
    """循环里每只脚的落地帧，给特效（脚步尘土、音效）用。带迟滞：脚先抬到 lift_h 以上、再落到 contact_h 以下才算一步，
    避免脚跟到脚尖滚动时在阈值附近来回抖出假的“落地”。按循环首尾相接算。"""
    from animgen.tools.motion_ops import compute_feet

    feet = cand.foot_pos or compute_feet(cand)
    L = cand.frames - 1  # 最后一帧等于第 0 帧
    out = []
    for foot in r15.FEET:
        ys = [p[1] for p in feet[foot][:L]]
        # 从循环里最后一次明确“在空中”或“踩地”的状态开始
        air = False
        for y in reversed(ys):
            if y > lift_h:
                air = True
                break
            if y <= contact_h:
                break
        for f in range(2 * L):  # 绕两圈，第二圈才记录，状态就和首尾相接时一致
            y = ys[f % L]
            if y > lift_h:
                air = True
            elif y <= contact_h and air:
                air = False
                if f >= L:
                    out.append({"foot": foot, "frame": f - L})
    return sorted(out, key=lambda s: s["frame"])


def world_feet(cand: Candidate) -> dict[str, list[list[float]]]:
    """原地循环的脚位置加回被去掉的匀速平移：等于游戏里 Humanoid 以自然速度推着走时脚在世界里的位置。
    站立脚在这个坐标下不动，才说明“按自然速度播放时不滑”。"""
    from animgen.tools.motion_ops import compute_feet

    lp = cand.meta.get("loop") or {}
    feet = cand.foot_pos or compute_feet(cand)
    if not lp.get("in_place"):
        return feet
    L = lp["period_frames"]
    dx, dz = lp["drift"]
    return {foot: [[p[0] + dx * f / L, p[1], p[2] + dz * f / L] for f, p in enumerate(pos)] for foot, pos in feet.items()}


def _acc(qj, f0: int, f1: int, f2: int) -> float:
    """f0 → f1 → f2 两步角速度之差（°/帧²）。"""
    return math.degrees(_qangle(_qmul(qj[f1], _qinv(qj[f0])), _qmul(qj[f2], _qinv(qj[f1]))))


def seam_jerk(cand: Candidate, src: Candidate | None = None, a: int | None = None, b: int | None = None) -> dict[str, Any]:
    """接缝处的角加速度（°/帧²），和动作自身在切点的角加速度比。

    只看接缝的绝对值会误判：走路常常正好在脚跟落地那一帧最顺（姿势和速度都对得上），而落地那一帧
    脚本来就有 10° 以上的角加速度。所以每个关节拿接缝值减去原动作在第 a、b 帧的较大值，
    多出来的部分（seam_extra_deg）才是接缝带来的。没给原动作时退回和循环内部的 95 分位比。"""
    qs = _quats(cand)
    sq = _quats(src) if src is not None and a is not None and b is not None else None
    L = cand.frames - 1
    seam, extra, worst, inner = 0.0, 0.0, "", []
    for j, qj in qs.items():
        s = _acc(qj, L - 1, 0, 1)
        seam = max(seam, s)
        inner.extend(_acc(qj, f - 1, f, f + 1) for f in range(1, L))
        if sq is not None and 0 < a and b + 1 < src.frames:
            nat = max(_acc(sq[j], a - 1, a, a + 1), _acc(sq[j], b - 1, b, b + 1))
            if s - nat > extra:
                extra, worst = s - nat, j
    inner.sort()
    p95 = inner[int(0.95 * (len(inner) - 1))] if inner else 0.0
    out = {"seam_deg": round(seam, 2), "inner_p95_deg": round(p95, 2)}
    if sq is not None:
        out.update({"seam_extra_deg": round(extra, 2), "seam_worst_joint": worst})
    return out


def self_seam(cand: Candidate) -> dict[str, Any]:
    """没有原动作可比（动作程序）时的接缝检查：接缝那三帧的角加速度，减去同一关节（左右算同一个）在循环其余部分的最大值。
    多出来的才算接缝带来的；落脚这类本来就有的急停，循环里别处也有，不会误报。按 30 fps 折算。"""
    qs, L = _quats(cand), cand.frames - 1
    if L < 6:
        return {"seam_extra_deg": 0.0, "seam_worst_joint": "", "seam_ref": "self"}
    k = (cand.fps / 30) ** 2
    acc = {j: [k * _acc(q, (f - 1) % L, f, f + 1 if f + 1 < L else 0) for f in range(L)] for j, q in qs.items()}
    extra, worst = 0.0, ""
    for j, a in acc.items():
        twin = j.replace("Left", "Right") if "Left" in j else j.replace("Right", "Left")
        rest = max(max(acc[x][2:L - 1]) for x in {j, twin} if x in acc)
        d = max(a[L - 1], a[0], a[1]) - rest
        if d > extra:
            extra, worst = d, j
    return {"seam_extra_deg": round(extra, 2), "seam_worst_joint": worst, "seam_ref": "self"}


def _plateau(ys: list[float], band: float = 0.04) -> float:
    """在较低的一半高度里，找落在 [h, h + band] 内的帧最多的 h（脚放平踩地时的高度）。"""
    lo = sorted(ys)[: max(1, len(ys) // 2)]
    best, best_h = -1, lo[0]
    for h in lo:
        c = sum(1 for y in ys if h <= y <= h + band)
        if c > best:
            best, best_h = c, h
    return best_h + band / 2


def conform_loop(cand: Candidate, spec: MotionSpec) -> Candidate:
    """motion_ops.conform 在 spec.loop 为真时调这个：找周期 → 做成无缝循环 → 脚穿地修正 → 脚步帧。"""
    from animgen.tools.motion_ops import _resample, compute_feet, foot_roll_clamp

    o = {**DEFAULTS, **((spec.conform or {}).get("loop") or {})}
    src = cand
    slow = float(o.get("stretch", 1.0))  # 放慢几倍：待机的呼吸太急时用，周期长度按放慢后算
    if cand.fps != spec.fps or slow != 1.0:  # 先统一帧率，周期按 spec.fps 算
        n = max(2, round((cand.frames - 1) * slow * spec.fps / cand.fps) + 1)
        rots, root = _resample(cand, 0.0, float(cand.frames - 1), n)
        src = Candidate(cand.id, cand.source, cand.rig, spec.fps, n, rots, root, meta=dict(cand.meta))
        fc = cand.meta.get("foot_contacts")
        if fc:  # 触地标记跟着重采样
            src.meta["foot_contacts"] = {k: "".join(v[min(len(v) - 1, round(i * (len(v) - 1) / (n - 1)))] for i in range(n))
                                         for k, v in fc.items()}
    try:
        cyc = find_cycle(src, o)
    except ValueError as e:
        # 找不到周期：原样返回整段，硬指标会报 loop_seam
        out = Candidate(src.id, src.source, src.rig, src.fps, src.frames, src.rotations, src.root, meta=dict(src.meta))
        out.meta["loop"] = {"error": str(e)}
        out.meta["conform"] = f"循环：{e}"
        out.foot_pos = compute_feet(out)
        return out
    out = make_loop(src, cyc["a"], cyc["b"], bool(o["in_place"]))
    lp = out.meta["loop"]
    lp.update({"match_cost": cyc["cost"], "match_pose_rad": cyc["pose_rad"], "alternatives": cyc["candidates"][1:],
               "src_frames": src.frames})
    out.meta["src_window"] = [cyc["a"], cyc["b"]]
    out.meta["src_frames"] = src.frames
    # 循环动作播放时一般跟 idle / 其它移动动作交叉淡化，Animate 脚本默认 0.1–0.2 秒
    out.meta["fade"] = {"in": 0.2, "out": 0.2}
    # 落地高度归零：生成的长动作常有整体上下漂（走 6 秒根高度漂了将近 1 stud），切出来的周期可能整段悬空或陷地。
    # 整段平移根高度（常数平移，不影响首尾相接），让站立脚放平时正好贴地。
    # 不能拿最低点当地面：R15 的脚是一整块没有脚趾关节，蹬地时整块脚往前倾，前角比放平时低 0.1–0.2 stud，
    # 拿它当地面的话，站立时脚会悬空。所以找每只脚“停留最久的低高度”（平台），取两只脚里较低的那个。
    out.foot_pos = compute_feet(out)
    low = min(_plateau([p[1] for p in pos[:-1]]) for pos in out.foot_pos.values())
    out.root = [[r[0], round(r[1] - low, 4), r[2]] for r in out.root]
    out.foot_pos = compute_feet(out)
    # 最后一帧和第 0 帧相同，按循环处理时只看前 L 帧，再把第 0 帧抄到最后
    body = Candidate(out.id, out.source, out.rig, out.fps, out.frames - 1,
                     {j: tr[:-1] for j, tr in out.rotations.items()}, out.root[:-1])
    fc0 = src.meta.get("foot_contacts")
    if (o.get("pin_feet") and fc0 and lp.get("in_place") and lp.get("speed", 0) > 0.5
            and all(len(v) >= cyc["b"] for v in fc0.values())):
        # 生成的跑步站立脚本身会滑（每次着地约 0.2 stud），游戏里的 foot_plant 着地太短来不及锁：这里先离线钉住
        lp["pin_feet"] = pin_feet(body, {k: v[cyc["a"]:cyc["b"]] for k, v in fc0.items()}, tuple(lp["drift"]))
    lp["foot_roll_fixed"] = foot_roll_clamp(body, cyclic=True)
    for j, tr in out.rotations.items():
        out.rotations[j] = body.rotations[j] + [list(body.rotations[j][0])]
    out.foot_pos = compute_feet(out)
    lp["ground_shift"] = round(-low, 4)
    # 不跑 ground_fix：蹬地时脚尖那一下的穿地是 R15 没有脚趾关节造成的，抬根节点会让整个人跟着一颠一颠。
    # 游戏里由 ProceduralLayers 的 foot_plant 处理（没锁的脚也不让踩进地里）。
    lifted = 0.0
    fc = src.meta.get("foot_contacts")
    if fc and all(len(v) >= cyc["b"] for v in fc.values()):
        # 生成模型自带的触地标记（Kimodo）比 R15 几何高度准：R15 脚是一整块，摆动时脚尖也几乎擦地
        lp["contacts"] = {k: v[cyc["a"]:cyc["b"]] for k, v in fc.items()}
        lp["footsteps"] = contact_steps(lp["contacts"])
    else:
        lp["footsteps"] = footsteps(out)
    out.meta.pop("planted", None)
    out.meta.pop("foot_contacts", None)  # 整段的标记对切出来的周期没用了
    lp.update(seam_jerk(out, src, cyc["a"], cyc["b"]))
    how = (f"循环：源 {cyc['a']}–{cyc['b']} 帧（{lp['period_s']}s），首尾差 {math.degrees(cyc['pose_rad']):.1f}°，"
           f"{'原地，' if lp['in_place'] else ''}自然速度 {lp['speed']} stud/s")
    if lifted > 0.005:
        how += f"，脚穿地处抬高根节点（最多 {lifted:.2f} stud）"
    out.meta["conform"] = how
    return out


# ---------------------------------------------------------------- 站立脚钉住（离线两段 IK）
def _cyc_spans(c: str) -> list[list[int]]:
    """循环触地串 → 触地段 [起, 止]（止可以 ≥ len(c)，表示跨过首尾接回来）。"""
    n = len(c)
    spans = contact_spans(c)
    if len(spans) > 1 and spans[0][0] == 0 and spans[-1][1] == n - 1:
        first = spans.pop(0)
        spans[-1][1] = n + first[1]
    elif len(spans) == 1 and spans[0] == [0, n - 1]:
        return []  # 整圈都触地（待机）：不钉
    return spans


def _arc(u: list[float], v: list[float]):
    """把方向 u 转到方向 v 的最短旋转（3×3）。"""
    from animgen.tools.motion_ops import q_to_m

    nu, nv = math.sqrt(sum(x * x for x in u)), math.sqrt(sum(x * x for x in v))
    u, v = [x / nu for x in u], [x / nv for x in v]
    c = sum(a * b for a, b in zip(u, v))
    ax = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
    w = 1.0 + c
    if w < 1e-8:
        return [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
    q = (w, ax[0], ax[1], ax[2])
    n = math.sqrt(sum(x * x for x in q))
    return q_to_m(tuple(x / n for x in q))


def pin_feet(cand: Candidate, contacts: dict[str, str], drift: tuple[float, float], blend: int = 2,
             reach: float = 0.995) -> dict[str, Any]:
    """原地循环（cand 是前 L 帧，不含补的最后一帧）：按生成模型的触地标记，把每个触地段里的脚踝在“世界”里钉在一点
    （世界 = 本地 + 匀速平移 drift·f/L，等于游戏里以自然速度推着走）。只改大腿、小腿的旋转（两段 IK，膝盖保持在原来的
    弯曲平面里），脚保持原来的世界朝向，根和上身不动；只钉水平方向，高度沿用原来的。段前段后各 blend 帧渐入渐出。
    腿够不着时按 reach 截到腿长以内。原地修改，返回每只脚改了几帧、最大挪动量和膝盖角度的最大单帧变化。"""
    from animgen.tools.mixamo import euler_xyz, mul, mv, tr
    from animgen.tools.motion_ops import compute_feet, euler_m, fk_frame

    L = cand.frames
    dx, dz = drift
    frames = [fk_frame(cand, f) for f in range(L)]

    def jpos(parts, j):
        rot, pos = parts[j]
        a1 = r15.JOINT_OFFSETS[j][1]
        return [pos[i] + mv(rot, a1)[i] for i in range(3)]

    report: dict[str, Any] = {}
    for foot in r15.FEET:
        side = foot[: -len("Foot")]
        up, low = side + "UpperLeg", side + "LowerLeg"
        c = contacts.get(foot)
        if not c or len(c) != L or not all(j in cand.rotations for j in (up, low, foot)):
            continue
        ankle = [jpos(frames[f], foot) for f in range(L)]
        delta: dict[int, list[float]] = {}
        for s, e in _cyc_spans(c):
            if e - s < 1:
                continue
            us = list(range(s, e + 1))
            world = [[ankle[u % L][0] + dx * u / L, ankle[u % L][2] + dz * u / L] for u in us]
            tx = sum(p[0] for p in world) / len(world)
            tz = sum(p[1] for p in world) / len(world)

            def off(u):
                return [tx - dx * u / L - ankle[u % L][0], tz - dz * u / L - ankle[u % L][2]]

            for u in us:
                delta[u % L] = off(u)
            for k in range(1, blend + 1):
                w = 1.0 - k / (blend + 1)
                for u, edge in ((s - k, s), (e + k, e)):
                    if u % L not in delta:
                        d = off(edge)
                        delta[u % L] = [d[0] * w, d[1] * w]
        moved, knee_before, knee_after = 0.0, [], []
        for f in range(L):
            parts = frames[f]
            H, K, A = jpos(parts, up), jpos(parts, low), ankle[f]
            l1 = math.dist(H, K)
            l2 = math.dist(K, A)
            knee_before.append(math.degrees(math.acos(max(-1.0, min(1.0, sum(
                (K[i] - H[i]) * (A[i] - K[i]) for i in range(3)) / (l1 * l2))))))
            d = delta.get(f)
            if not d or abs(d[0]) + abs(d[1]) < 1e-5:
                knee_after.append(knee_before[-1])
                continue
            T = [A[0] + d[0], A[1], A[2] + d[1]]
            ht = [T[i] - H[i] for i in range(3)]
            dist = math.sqrt(sum(x * x for x in ht))
            lim = reach * (l1 + l2)
            if dist > lim:
                T = [H[i] + ht[i] * lim / dist for i in range(3)]
                ht = [T[i] - H[i] for i in range(3)]
                dist = lim
            moved = max(moved, math.hypot(T[0] - A[0], T[2] - A[2]))
            # 膝盖：在 (髋, 目标, 原膝盖) 平面里，按余弦定理放
            dirv = [x / dist for x in ht]
            hk = [K[i] - H[i] for i in range(3)]
            proj = sum(hk[i] * dirv[i] for i in range(3))
            pole = [hk[i] - proj * dirv[i] for i in range(3)]
            pn = math.sqrt(sum(x * x for x in pole))
            if pn < 1e-6:  # 腿是直的：用大腿的“前”方向（R15 部件 -Z）当膝盖朝向
                rot_up = parts[up][0]
                pole = [-rot_up[i][2] for i in range(3)]
                pp = sum(pole[i] * dirv[i] for i in range(3))
                pole = [pole[i] - pp * dirv[i] for i in range(3)]
                pn = math.sqrt(sum(x * x for x in pole)) or 1.0
            pole = [x / pn for x in pole]
            a = (l1 * l1 - l2 * l2 + dist * dist) / (2 * dist)
            h = math.sqrt(max(0.0, l1 * l1 - a * a))
            K2 = [H[i] + dirv[i] * a + pole[i] * h for i in range(3)]
            r_lt = parts["LowerTorso"][0]
            r_up, r_low, r_foot = parts[up][0], parts[low][0], parts[foot][0]
            r_up2 = mul(_arc(hk, [K2[i] - H[i] for i in range(3)]), r_up)
            r_low_cur = mul(r_up2, mul(tr(r_up), r_low))  # 小腿跟着大腿转过来
            ka_true = [A[i] - K[i] for i in range(3)]
            ka_cur = mv(mul(r_up2, tr(r_up)), ka_true)
            r_low2 = mul(_arc(ka_cur, [T[i] - K2[i] for i in range(3)]), r_low_cur)
            cand.rotations[up][f] = [round(v, 5) for v in euler_xyz(mul(tr(r_lt), r_up2))]
            cand.rotations[low][f] = [round(v, 5) for v in euler_xyz(mul(tr(r_up2), r_low2))]
            cand.rotations[foot][f] = [round(v, 5) for v in euler_xyz(mul(tr(r_low2), r_foot))]
            kv = [K2[i] - H[i] for i in range(3)]
            av = [T[i] - K2[i] for i in range(3)]
            knee_after.append(math.degrees(math.acos(max(-1.0, min(1.0, sum(kv[i] * av[i] for i in range(3))
                                                                   / (l1 * l2))))))

        def jump(seq):
            return max(abs(seq[(f + 1) % L] - seq[f]) for f in range(L)) if seq else 0.0
        report[foot] = {"frames": sum(1 for v in delta.values() if abs(v[0]) + abs(v[1]) >= 1e-5),
                        "max_move": round(moved, 3), "knee_step_before": round(jump(knee_before), 2),
                        "knee_step_after": round(jump(knee_after), 2)}
        frames = [fk_frame(cand, f) for f in range(L)]
    cand.foot_pos = compute_feet(cand)
    return report
