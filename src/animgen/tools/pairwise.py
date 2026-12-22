"""匿名两两比较：候选都过了及格线之后，决定谁排前面。

流程（animgen auto 里自动触发，也可以 `animgen pairs <clip>` 手动跑）：
  make()   给每一对候选拷两份出手逐帧图，文件名只有编号和 X/Y。第 1 份任务和第 2 份任务里 X/Y 互换、
           各对的先后顺序也不同，分别交给两个没看过这批候选的子代理。对应关系写在 key.json，任务里不提。
  tally()  读两份投票。两次都选同一个候选记 1 分；换了顺序就改口的，说明分不出高下，各记 0.5 分。
           总分相同时比力度卡的分数，再相同比评审分。

它只排先后，不给绝对分：评审分不到及格线的候选不参加比较，也不会因为赢了比较就过线。
"""

from __future__ import annotations

import json
import random
import shutil
from itertools import combinations
from pathlib import Path
from typing import Any

MAX_CANDIDATES = 4  # 4 个候选 6 对，两份任务一共看 24 张图；再多不划算
CLOSE = 0.1  # 只比评审分离第一名不到这么多的；差得更远的，单独打分已经分得清
JUDGES = ("1", "2")
TASK = """# 两两比较：{text}

你要比较同一个 Roblox R15 动作的几对候选，只看图。只打开本文件和下面列出的图，不看文件夹里别的东西，不看评审分，不用别的代理。

每对两张图：`编号_X.png` 和 `编号_Y.png`。每张是出手前后连续 8 帧（30 fps）：第 1、3 行是斜前方，第 2、4 行是同样几帧的侧面。
橙色是右手右脚，蓝色是左边。红线、蓝线、绿线是右手、左手、骨盆从第一格起走过的路。

每对先看 X 再看 Y，然后选出手更有劲、更可信、也更像“{text}”的那个：蓄力、加速、急停、手臂送到头、身体跟着转和往前送。
每对单独判断，必须选一个；分不太出来就把 margin 写小。

图在 `{folder}`，一共 {n} 对：{ids}

把结果写进 `{votes}`，每对都要有：
```json
{{"01": {{"winner": "X", "margin": 0.6, "why": "一句话理由"}}}}
```
"""


def make(images: dict[str, str], text: str, out: Path, seed: int = 0) -> list[Path]:
    """images：候选 id → 出手逐帧图。返回两份任务文件。"""
    out = Path(out).resolve()
    shutil.rmtree(out, ignore_errors=True)
    rng = random.Random(seed)
    pairs = [p if rng.random() < 0.5 else p[::-1] for p in combinations(sorted(images), 2)]
    key: dict[str, dict[str, list[str]]] = {}
    tasks = []
    for judge in JUDGES:
        folder = out / f"judge{judge}"
        folder.mkdir(parents=True)
        order = list(pairs)
        rng.shuffle(order)
        key[judge] = {}
        for i, pair in enumerate(order):
            x, y = pair if judge == JUDGES[0] else pair[::-1]
            n = f"{i + 1:02d}"
            key[judge][n] = [x, y]
            shutil.copy(images[x], folder / f"{n}_X.png")
            shutil.copy(images[y], folder / f"{n}_Y.png")
        task = folder / "task.md"
        task.write_text(TASK.format(text=text, folder=folder, n=len(order), ids="、".join(key[judge]),
                                    votes=folder / "votes.json"), encoding="utf-8")
        tasks.append(task)
    (out / "key.json").write_text(json.dumps(key, ensure_ascii=False, indent=2), encoding="utf-8")
    return tasks


def tally(out: Path, tiebreak: dict[str, tuple[float, ...]] | None = None) -> dict[str, Any]:
    """两份投票汇总成名次。投票没写完或格式不对时抛 ValueError，信息里说缺什么。"""
    out = Path(out)
    key = json.loads((out / "key.json").read_text(encoding="utf-8"))
    picks: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for judge, pairs in key.items():
        f = out / f"judge{judge}" / "votes.json"
        if not f.exists():
            raise ValueError(f"还没有 {f}")
        votes = json.loads(f.read_text(encoding="utf-8"))
        for n, (x, y) in pairs.items():
            v = votes.get(n) or {}
            if v.get("winner") not in ("X", "Y"):
                raise ValueError(f"{f} 第 {n} 对的 winner 要写 X 或 Y")
            picks.setdefault(tuple(sorted((x, y))), []).append(
                {"winner": x if v["winner"] == "X" else y, "first": x, "margin": v.get("margin"), "why": v.get("why", "")})
    points = {c: 0.0 for pair in picks for c in pair}
    detail = []
    for (a, b), vs in sorted(picks.items()):
        for v in vs:
            points[v["winner"]] += 1 / len(vs)
        detail.append({"pair": [a, b], "agree": len({v["winner"] for v in vs}) == 1, "votes": vs})
    tb = tiebreak or {}
    order = sorted(points, key=lambda c: (points[c], *tb.get(c, ())), reverse=True)
    votes = [v for d in detail for v in d["votes"]]
    return {"order": order, "points": points, "pairs": detail,
            "agreement": round(sum(d["agree"] for d in detail) / len(detail), 2),
            "first_shown_wins": round(sum(v["winner"] == v["first"] for v in votes) / len(votes), 2)}
