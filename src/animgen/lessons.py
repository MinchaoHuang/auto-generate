"""返工经验账本：每次改动作程序、改特效，记下针对哪个毛病、怎么改的、同一轮里比原版高了还是低了；下次遇到同样的毛病写进返工任务。

账本是 library/rework/ledger.jsonl，和 Kimodo 的自动修法共用一份：op = "edit" 的行归这里，其余归 rework.order_fixes。
作者改完在 how 文件里写 [{"tag": 毛病, "how": 一句话改法}]，`changed` 由代码比对前后两份程序得出。
只存改法的文字，不存动作和特效本身。分数只用同一轮匿名评出来的差，不跨轮比。"""
from __future__ import annotations

import json
import time
from collections import Counter
from pathlib import Path
from typing import Any

from animgen.config import Config

UNTAGGED = "no_tag"  # 不属于评审标签的改动
CLEAR = 0.03  # 平均至少差这么多、两位评审方向一致，才说改好了
SHOW = 3
MAX_HOW = 200
VFX_TAGS = {
    "unreadable": "认不出需求里说的东西",
    "off_motion": "出来的部位、方向或时刻和动作对不上",
    "hard_to_see": "太淡、太小，或溶进背景看不清",
    "covers_body": "糊住角色",
    "glitch": "硬边色块、穿帮、突然消失、零件漂在空中",
    "flat": "没层次、没主次、起落没力",
}


def ledger_paths(cfg: Config) -> tuple[Path, Path]:
    """(读, 写)。考试时读固定的账本、写到别处，考题之间不互相影响，下次重考条件也一样。"""
    read = cfg.resolve("library_dir") / "rework" / "ledger.jsonl"
    w = cfg.pipeline.get("rework_ledger_out")
    return read, Path(w) if w else read


def read_ledger(p: Path) -> list[dict[str, Any]]:
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()] if p.exists() else []


def append(path: Path, rows: list[dict[str, Any]]) -> None:
    if rows:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as f:
            f.writelines(json.dumps(x, ensure_ascii=False) + "\n" for x in rows)


# ------------------------------------------------------------------ 作者写的改法
def read_how(p: Path, tags: list[str]) -> list[dict[str, str]]:
    """读作者写的改法；没写或写得不对时抛 ValueError，附原因。"""
    if not p.exists():
        raise ValueError(f"还没写改法 {p}")
    try:
        rows = [{"tag": r["tag"], "how": r["how"].strip()} for r in json.loads(p.read_text(encoding="utf-8"))]
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise ValueError(f'{p} 格式不对（要 [{{"tag": "…", "how": "…"}}]）：{e!r}') from None
    names = [r["tag"] for r in rows]
    if not rows or len(set(names)) < len(names):
        raise ValueError(f"{p} 至少写一条，每个 tag 只写一条")
    bad = [t for t in names if t not in tags]
    if bad:
        raise ValueError(f"{p} 的 tag 只能用 {'、'.join(tags)}，不能用 {'、'.join(map(str, bad))}")
    if any(not 0 < len(r["how"]) <= MAX_HOW for r in rows):
        raise ValueError(f"{p} 的 how 要写 1 到 {MAX_HOW} 个字")
    return rows


def how_lines(p: Path, tags: list[str]) -> list[str]:
    """返工任务里交代怎么写 how 文件。"""
    return [f"改完把改法写进 `{p}`，每个 tag 只写一条（同一个 tag 的几处改法合在一起写），格式 `[{{\"tag\": \"{tags[0]}\", \"how\": \"……\"}}]`，tag 用 {'、'.join(tags)}。"
            f"how 用一句话说做了什么，带上关键的帧数或幅度，写到别的动作遇到同样的毛病也能照着做（最多 {MAX_HOW} 字）。只写做了什么，不评价效果。"]


# ------------------------------------------------------------------ 前后比对
def _differs(a: list[Any], b: list[Any]) -> int:
    """两串条目里有几条对不上（改一条算一条）。"""
    x, y = Counter(json.dumps(i, sort_keys=True) for i in a), Counter(json.dumps(i, sort_keys=True) for i in b)
    return max((x - y).total(), (y - x).total())


def changed(old: dict[str, Any], new: dict[str, Any], skip: tuple[str, ...] = ("name", "note", "auto", "candidate")) -> list[str]:
    """两份动作程序或特效计划差在哪：轨道、层改了几条，其他字段列名字，单个数写前后值。"""
    res = []
    for k in dict.fromkeys([*old, *new]):
        a, b = old.get(k), new.get(k)
        if k in skip or a == b:
            continue
        if k == "tracks":
            for t in dict.fromkeys([*(a or {}), *(b or {})]):
                n = _differs((a or {}).get(t) or [], (b or {}).get(t) or [])
                if n:
                    res.append(f"{t} 改 {n} 帧")
        elif k == "layers":
            res.append(f"layers {len(a or [])}→{len(b or [])} 条，改 {_differs(a or [], b or [])} 条")
        elif all(isinstance(v, (int, float, str, type(None))) for v in (a, b)):
            res.append(f"{k} {a}→{b}")
        else:
            res.append(k)
    return res


# ------------------------------------------------------------------ 记和用
def rows(stage: str, clip: str, category: str | None, how: list[dict[str, str]], diff: list[str],
         parent: list[float], child: list[float], resolved: dict[str, bool | None], new: list[str]) -> list[dict[str, Any]]:
    """一次返工记几行。parent / child 是同一轮里两位评审各自的分，顺序对应；new 是原版没有、改完才被提到的毛病。"""
    mean = lambda xs: sum(xs) / len(xs)  # noqa: E731
    return [{"t": time.strftime("%Y-%m-%d"), "clip": clip, "category": category, "stage": stage, "tag": h["tag"], "op": "edit", "how": h["how"],
             "changed": diff, "delta": round(mean(child) - mean(parent), 4), "deltas": [round(c - p, 4) for p, c in zip(parent, child)],
             "resolved": resolved.get(h["tag"]), "new": new, "with": [o["tag"] for o in how if o is not h],
             "parent_score": round(mean(parent), 4), "child_score": round(mean(child), 4)} for h in how]


def verdict(r: dict[str, Any]) -> str:
    """一次改了几处时分数是一起涨的，所以除了分数清楚变高，还要看这个毛病有没有再被提到。"""
    if r["delta"] < CLEAR or min(r["deltas"]) < 0:
        return "没管用"
    return "涨了分但毛病还在" if r["resolved"] is False else "管用"


def section(ledger: list[dict[str, Any]], stage: str, tags: dict[str, str], category: str | None) -> list[str]:
    """返工任务里的“以前的经验”：只列这次出现的毛病，同类动作在前，每种结果最多 SHOW 条。没有就不写。"""
    lines = []
    for tag, label in tags.items():
        own = [r for r in ledger if r["op"] == "edit" and r["stage"] == stage and r["tag"] == tag]
        own.sort(key=lambda r: (r["category"] != category, -abs(r["delta"])))
        for word in ("管用", "涨了分但毛病还在", "没管用"):
            for r in [r for r in own if verdict(r) == word][:SHOW]:
                extra = [f"{r['delta']:+.2f}"]
                if r["with"]:
                    extra.append(f"同时还改了 {len(r['with'])} 处别的")
                if r["new"]:
                    extra.append(f"带出新毛病 {'、'.join(r['new'])}")
                lines.append(f"- [{tag}] {label}｜{word}（{r['clip']}，{'，'.join(extra)}）：{r['how']}")
    if not lines:
        return []
    return ["## 以前改同样毛病的经验", "分数是同一轮匿名评里比原版高多少。每条只试过一次，动作也不同，当参考，不合适就不用。", *lines, ""]
