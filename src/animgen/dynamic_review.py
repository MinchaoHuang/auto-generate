"""把动态信号交给评审。自动任务只公开当前候选的匿名证据，不写分数或标签。"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from animgen.datatypes import Candidate
from animgen.dynamic_view import render
from animgen.tools.dynamic import analyze


def inspect_motion(c: Candidate, holds: list) -> dict:
    report = analyze(c)
    if not isinstance(holds, list):
        raise ValueError("palm_holds 应为列表")
    report["palm_holds"] = []
    for rule in holds:
        if not isinstance(rule, dict) or set(rule) != {"joint", "start", "end", "min_y"}:
            raise ValueError("palm_holds 各项需要 joint, start, end, min_y")
        hand, lo, hi, limit = (rule[k] for k in ("joint", "start", "end", "min_y"))
        if (hand not in ("LeftHand", "RightHand") or type(lo) is not int or type(hi) is not int
                or not 0 <= lo <= hi < c.frames or type(limit) not in (float, int)
                or not -1 <= limit <= 1):
            raise ValueError(f"掌向约束无效，要求 R15 手、闭区间 0..{c.frames-1} 和 [-1,1] 阈值")
        track = report["palms"][hand]
        missed = [i for i in range(lo, hi+1) if track[i][1] < limit - 1e-7]
        report["palm_holds"].append({**rule, "missed": len(missed), "first_miss": missed[0] if missed else None})
        # 把相邻失败帧合并，定位最严重的那帧。中间哪怕只恢复一帧也不合并。
        start = None
        for i, frame in enumerate(missed):
            if start is None:
                start = frame
            if i+1 < len(missed) and missed[i+1] == frame+1:
                continue
            worst = min(range(start, frame+1), key=lambda f: track[f][1])
            report["events"].append({
                "kind": "palm_hold", "level": "review", "joint": hand, "start": start, "end": frame,
                "frame": worst, "value": round(track[worst][1], 4), "unit": "Y",
                "note": f"要求第 {lo}–{hi} 帧掌心朝上分量 ≥ {limit:g}，从第 {start} 帧开始偏离",
            })
            start = None
    report["events"].sort(key=lambda e: e["frame"])
    return report


def _summary(r: dict) -> dict:
    return {k: r[k] for k in ("id", "fps", "frames", "events", "palm_holds")}


def review_motion(files: list[Path], out: Path, holds: list) -> dict:
    if len(files) not in (1, 2):
        raise ValueError("请选择一或两个候选 JSON 文件")
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise ValueError("请指定新的或空的评审目录")
    reports = []
    for path in files:
        raw = path.read_bytes()
        try:
            c = Candidate(**json.loads(raw))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"无效的候选文件 {path}，{exc}") from exc
        r = inspect_motion(c, holds)
        r["source_sha256"] = hashlib.sha256(raw).hexdigest()
        reports.append(r)
    html = render(reports)
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(json.dumps({"candidates": reports}, ensure_ascii=False,
                                                allow_nan=False), encoding="utf-8")
    (out / "index.html").write_text(html, encoding="utf-8")
    return {"index": str(out / "index.html"), "report": str(out / "report.json"),
            "candidates": [_summary(r) for r in reports]}


def capture(c: Candidate, folder: Path, holds: list) -> dict:
    """盲评材料不能包含原候选名、路径或制作元数据。"""
    r = inspect_motion(c, holds)
    r["id"] = "R15"
    page = render([r]).encode("utf-8")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "motion.html"
    path.write_bytes(page)
    return {**_summary(r), "page": str(path), "sha256": hashlib.sha256(page).hexdigest()}


def _task_lines(out: Path, ordinal: int, dynamic: dict) -> list[str]:
    # 返工、匿名轮和跨轮确认都会重写任务。只引用任务目录内的编号副本。
    try:
        page = Path(dynamic["page"]).read_bytes()
    except OSError:
        return ["动态回放缺失，需重新生成。"]
    if hashlib.sha256(page).hexdigest() != dynamic["sha256"]:
        return ["动态回放和截帧时的记录不符，需重新生成。"]
    dest = out / "dynamic" / f"{ordinal:02}.html"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(page)
    lines = [f"[逐帧回放](dynamic/{dest.name})"]
    for rule in dynamic["palm_holds"]:
        lines.append(f"  - {rule['joint']} 第 {rule['start']}–{rule['end']} 帧要求朝上分量 ≥ "
                     f"{rule['min_y']:g}，共 {rule['missed']} 帧偏离。")
    events = [e for e in dynamic["events"] if e["level"] == "review"]
    for e in events[:5]:
        lines.append(f"  - 第 {e['start']}–{e['end']} 帧 {e['joint']}，{e['value']} {e['unit']}。{e['note']}。")
    if len(events) > 5:
        lines.append(f"  - 另有 {len(events)-5} 处，请看回放。")
    return lines


def task_section(out: Path, candidates: dict) -> list[str]:
    rows = []
    for ordinal, (cid, cap) in enumerate(candidates.items(), 1):
        if dynamic := cap.get("evidence", {}).get("dynamic"):
            link, *notes = _task_lines(out, ordinal, dynamic)
            rows.extend([f"- {cid} · {link}", *notes])
    if not rows:
        return []
    return ["## 动态复核", "", "默认 R15 骨架。先看原速，再复核提示区间前后数帧，并与体型截图核对。"
            "动作刻意急停也可能触发提示，不能据此直接扣分。无法确认请在 notes 中标明。", "", *rows, ""]
