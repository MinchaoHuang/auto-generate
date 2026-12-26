"""动作证据。选帧只读最终 R15 运动，事后才关联制作约束、截图和 marker。"""
from __future__ import annotations

import re
from dataclasses import replace
from typing import Any

from animgen.tools.timeline import mapped_frame
from animgen.datatypes import Candidate, MotionSpec
from animgen.tools.motion_ops import fk_frame


def uniform(frames: int, count: int) -> list[int]:
    """等时间隔对应的最近整数帧，供离线比较。"""
    if frames < 1 or count < 1:
        raise ValueError("动作帧数和截帧数必须为正")
    return [round((frames - 1) * i / max(1, count - 1)) for i in range(count)]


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
    start, length = c.meta.get("src_window", [0, c.frames - 1])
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
    grid = uniform(c.frames, count)
    indices = sample(c.frames, count, events) if policy == "events" else grid
    if policy == "events" and (tempo := c.meta.get("tempo")):
        focus = [{"frame": tempo["to"]}]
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
            "ok" if abs(delta) <= 1 + 1e-6 else "late" if delta > 0 else "early")
        rows.append({"marker": m["name"], "frame": m["frame"], "fired_at_s": hits[0] if hits else None,
                     "count": len(hits), "status": state, "times_s": hits,
                     "error_frames": round(abs(delta), 2) if hits else None,
                     "delta_ms": round(delta * 1000 / fps, 2) if hits else None})
    return rows



def protected_poses(c: Candidate, spec: MotionSpec) -> set[int]:
    """返工时同时保护两种历史裁剪区间格式下可能命中的关键姿势。"""
    protected = set()
    # 有变体时宁可多保护。将 spec 中的源帧和候选实际生成约束走同样的裁剪与变速映射。
    constraints = list(c.meta.get("kimodo_constraints") or [])
    for group in [spec.kimodo, *(spec.kimodo.get("variants") or [])]:
        for pose in group.get("keyposes") or []:
            if not isinstance(pose, dict) or type(pose.get("frame")) is not int:
                raise ValueError("无法确定关键姿势的时间")
            constraints.append(f"spec@{pose['frame']}")
    points = planned(replace(c, meta={**c.meta, "kimodo_constraints": constraints}))
    if len(points) != len(constraints):
        raise ValueError("存在无法映射的姿势约束")
    protected.update(p["frame"] for p in points if p["frame"] is not None)
    # 裁剪元数据曾用 [起点,长度] 和 [起点,终点] 两种格式，文件本身没有版本号。
    # 返工需兼容历史候选。保护两种解释的并集，不能因分支不同而漏改关键帧。
    if window := c.meta.get("src_window"):
        start, second = window
        if start:
            for span in (second, second-start):
                for point in points:
                    elapsed = point["source_frame"] - start
                    if 0 <= elapsed <= span:
                        protected.add(mapped_frame(c, round(elapsed*(c.frames-1)/(span or 1))))
    return protected
