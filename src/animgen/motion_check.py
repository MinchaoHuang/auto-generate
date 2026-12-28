"""动作程序的播放核对：[pipeline] motion_review = false 时（默认），代替两位评审打分和自动返工。

截完帧写 out/<clip>/check_task.md，看图的 agent 写 check.json：选一个版本，或者改 spec 再 next 重新编译截帧。
不打分：小测试里评审分不清动作好坏，返工也没有加分（proposal.md“为什么工具在动作上帮得不多”）。只拦明显的坏。
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from animgen import dynamic_review
from animgen.config import Config
from animgen.tools.studio import client_kind

MAX_FIXES = 2  # 核对时发现明显的坏，最多改几次 spec


def enabled(cfg: Config) -> bool:
    return not cfg.pipeline.get("motion_review", True)


def sha(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def begin(cfg: Config, st: dict[str, Any], prev: dict[str, Any]) -> None:
    """截完帧（或全被硬指标挡下）后写核对任务。"""
    out = cfg.resolve("out_dir") / st["clip"]
    (out / "check.json").unlink(missing_ok=True)
    cands, rejected = prev.get("candidates", {}), prev.get("rejected_by_hard_check", {})
    st.update(check=True, spec_sha=sha(st["spec_path"]), pending=list(cands))
    raw = json.loads(Path(st["spec_path"]).read_text(encoding="utf-8"))
    how = "离线渲染，换到 Mac 后还要在 Studio 里再看一次" if client_kind(cfg.studio) == "offline" else "Studio 里逐帧播放的实拍"
    lines = [f"# 播放核对：{st['clip']}", "", f"原句：{raw.get('request') or raw.get('text')}", f"程序：`{st['spec_path']}`", f"截图来源：{how}", ""]
    for cid, c in cands.items():
        lines += [f"## {cid}", *(f"- `{p}`" for p in [c.get("sheet"), *(c.get("strike_sheets") or {}).values()] if p)]
        lines += [f"- 提醒：{i['check']}：{i['detail']}" for i in c.get("hard_check", [])]
        lines.append("")
    for cid, issues in rejected.items():
        lines += [f"## {cid}：硬指标没过，不能选", *(f"- {i['check']}：{i['detail']}" for i in issues if i.get("severity") == "error"), ""]
    if cands:
        lines += dynamic_review.task_section(out, cands)
    lines += ["", "## 怎么做", "打开上面的图，只找明显的坏：认不出是原句的动作、用错部位或方向、穿模、脚插地或悬空、突然翻转、和写的时候看到的不一样。不打分。",
              f"- 有能用的：选更贴原句的一版，写 `{out / 'check.json'}`：",
              '  `{"candidate": "<id>", "saw": "图上看到的动作，一两句", "why": "为什么选它"}`',
              f"- 都有明显的坏：直接改程序文件里对应的地方，`animgen program check` 自查，不写 check.json。最多改 {MAX_FIXES} 次。",
              f"之后 `animgen auto next {st['clip']}`。只是觉得还能更好就先选定，由用户决定要不要 `animgen revise`。", ""]
    p = out / "check_task.md"
    p.write_text("\n".join(lines), encoding="utf-8")
    st["check_task"] = str(p)


def advance(cfg: Config, st: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """返回 (动作, 信息)：restart（spec 改过，重新编译截帧）/ select / wait / fail。"""
    if sha(st["spec_path"]) != st["spec_sha"]:
        if st.get("fixes", 0) >= MAX_FIXES:
            return "fail", {"reason": f"播放核对改了 {MAX_FIXES} 次仍有明显问题"}
        return "restart", {}
    p = cfg.resolve("out_dir") / st["clip"] / "check.json"
    if not p.exists():
        return "wait", {"reason": "还没写 check.json，spec 也没改"}
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        return "wait", {"reason": f"check.json 不是合法 JSON：{e}"}
    if not isinstance(d, dict) or d.get("candidate") not in st["pending"]:
        return "wait", {"reason": f"check.json 的 candidate 要是 {st['pending']} 里的一个"}
    if not str(d.get("saw") or "").strip():
        return "wait", {"reason": "check.json 要写 saw：图上看到的动作"}
    return "select", d
