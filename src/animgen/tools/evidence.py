"""动作证据。选帧读最终 R15 运动，外加作者写的命中帧（一定拍到）；事后才关联制作约束、截图和 marker。"""
from __future__ import annotations

import re
from typing import Any

from animgen.tools.timeline import mapped_frame
from animgen.datatypes import Candidate
from animgen.tools.motion_ops import fk_frame


def uniform(frames: int, count: int) -> list[int]:
    """等时间隔对应的最近整数帧，供离线比较。"""
    if frames < 1 or count < 1:
        raise ValueError("动作帧数和截帧数必须为正")
    return [round((frames - 1) * i / max(1, count - 1)) for i in range(count)]


def through(frames: int, count: int, hit: int) -> list[int]:
    """首尾和命中帧都取到，张数不变。命中帧前后两段各自等分，段数按两边间距最接近来分，
    看帧号猜不出哪一帧是命中（评审不能知道，知道了会带偏判断）。"""
    grid = uniform(frames, count)
    if hit in grid or count < 3 or frames <= count or not 0 < hit < frames - 1:
        return grid
    n, rest = count - 1, frames - 1 - hit
    k = min((k for k in range(1, n) if k <= hit and n - k <= rest),
            key=lambda k: max(hit / k, rest / (n - k)) / min(hit / k, rest / (n - k)))
    return [round(hit * i / k) for i in range(k)] + [hit + round(rest * i / (n - k)) for i in range(n - k + 1)]


def observe(c: Candidate) -> list[dict[str, Any]]:
    """前伸、上举和起跳按幅度与片内变化取样，不推断命中。"""
    poses = [fk_frame(c, i) for i in range(c.frames)]
    events = []

    def peak(kind, joint, values, minimum):
        i = max(range(c.frames), key=values.__getitem__)
        if values[i] < minimum or max(values) - min(values) < 0.25:
            return
        events.append({"kind": kind, "joint": joint, "frame": i,
                       "stud": round(values[i], 4)})

    for hand in ("RightHand", "LeftHand"):
        # 不限制高度。手相对骨盆的最远前伸和肩高前伸是两个不同的问题。
        peak("forward", hand, [(c.root[i][2] if c.root else 0) - p[hand][1][2]
                               for i, p in enumerate(poses)], 1.4)
        peak("above_head", hand, [p[hand][1][1] - p["Head"][1][1] for p in poses], 0.25)
    if c.root:
        peak("rise", "LowerTorso", [p[1] - c.root[0][1] for p in c.root], 0.45)
    events.sort(key=lambda e: -e["stud"])
    # 用主手同一次前送中最接近极值的肩高姿势补第二列，避免次手护架抢占预算。
    if events and events[0]["kind"] == "forward":
        hand, center = events[0]["joint"], events[0]["frame"]
        near = []
        for i, p in enumerate(poses):
            h = p[hand][1]
            distance = p["UpperTorso"][1][2] - h[2]
            if (abs(i-center) <= round(.2*c.fps) and distance >= 1.5
                    and .5 <= p["Head"][1][1]-h[1] <= 2.2):
                near.append((distance, i))
        if near:
            distance, f = max(near, key=lambda pair: (pair[0], -abs(pair[1]-center)))
            events.insert(1, {"kind": "shoulder", "joint": hand, "frame": f, "stud": round(distance, 4)})
    return events


def sample(frames: int, count: int, events: list[dict]) -> list[int]:
    """保留首尾，最多替换一半内列，替换离事件最近的均匀列。"""
    grid = uniform(frames, min(frames, count))
    if len(grid) < 3:
        return grid
    free = set(grid[1:-1])
    reserved = set()
    budget = max(1, len(free) // 2)
    for event in events:
        f = event["frame"]
        if f in (0, frames - 1) or f in reserved:
            continue
        nearest = min(free, key=lambda x: (abs(x - f), x))
        free.remove(nearest)
        reserved.add(f)
        if len(reserved) == budget:
            break
    return sorted({0, frames - 1} | free | reserved)


def side_plan(c: Candidate, events: list[dict]) -> dict:
    """侧视补拍独立计费。用时间轴同一条平滑曲线取相对身体的手速峰。"""
    from animgen.tools.beats import curves

    speeds = curves(c)["hand_speed"]
    hand, frame, speed = max(((h, i, v) for h, xs in speeds.items() for i, v in enumerate(xs)),
                             key=lambda item: item[2])
    frames = {frame, max(0, frame - 1), min(c.frames - 1, frame + 1)}
    frames.update(event["frame"] for event in events[:2])
    return {"frames": sorted(frames), "peak": {"joint": hand, "frame": frame, "stud_s": round(speed, 3)},
            "captured": {}}


def planned(c: Candidate) -> list[dict]:
    """按真实 run 元数据还原约束，避免猜 variant 或误用后来改过的 spec。"""
    start, end = c.meta.get("src_window", [0, c.frames - 1])  # [起始源帧, 结束源帧]
    length = end - start
    out = []
    for label in c.meta.get("kimodo_constraints") or []:
        match = re.search(r"@(\d+)(?:\+yaw)?$", str(label))
        if match:
            src = int(match[1])
            frame = None
            if start <= src <= start + length:
                frame = mapped_frame(c, round((src - start) * (c.frames - 1) / (length or 1)))
            out.append({"constraint": label, "source_frame": src, "frame": frame})
    return out


def plan(c: Candidate, count: int, policy: str) -> dict:
    if policy not in ("uniform", "events"):
        raise ValueError("sampling 只支持 uniform 或 events")
    events = observe(c)
    from animgen.tools.protect import hit_frame

    hit = hit_frame(c)
    grid = uniform(c.frames, count)
    focus = [] if hit is None else [{"frame": hit}]
    indices = sample(c.frames, count, focus + events) if policy == "events" else grid if hit is None else through(c.frames, count, hit)
    if policy == "events" and (tempo := c.meta.get("tempo")):
        focus.append({"frame": tempo["to"]})
        if tempo["tool"] == "strike":
            focus.append({"frame": tempo["selected"]["after"]["frame"]})
        indices = sample(c.frames, count, focus + events)
    for event in events:
        f = event["frame"]
        event["uniform_gap"] = min(abs(f - i) for i in grid)
        event["requested_gap"] = min(abs(f - i) for i in indices)
    return {"policy": policy, "fps": c.fps, "frames": indices, "observed": events,
            "planned": planned(c), "source_window": c.meta.get("src_window")}


def marker_sync(markers: list[dict], fired: list[dict], fps: int) -> list[dict]:
    """只汇报真实回调。重复触发即使首个时间正确也要显式失败。"""
    rows = []
    for m in markers:
        hits = [x["time"] for x in fired if x["marker"] == m["name"]]
        delta = hits[0] * fps - m["frame"] if hits else None
        state = "missing" if not hits else "duplicate" if len(hits) > 1 else (
            "ok" if abs(delta) <= 1 + 1e-3 else "late" if delta > 0 else "early")
        rows.append({"marker": m["name"], "frame": m["frame"], "fired_at_s": hits[0] if hits else None,
                     "count": len(hits), "status": state, "times_s": hits,
                     "error_frames": round(abs(delta), 2) if hits else None,
                     "delta_ms": round(delta * 1000 / fps, 2) if hits else None})
    return rows
