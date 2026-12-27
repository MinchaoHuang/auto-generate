"""特效的质量关：导出不算完成，两个独立评审看联系表平均到 0.7 才算。没过就把意见交给作者改特效程序，再评。

配置 [pipeline] vfx_review = true 时由 auto.py 调用。流程（都在 out/<clip>/ 下）：
  needs_vfx  作者写 vfx.json 的 layers，`animgen vfx <clip>` 导出
  needs_vfx_review  评审按 vfx_rounds/rN/task_a.md、task_b.md 写 reviews_a.json、reviews_b.json
  needs_vfx_edit    没过线：作者按 vfx_rounds/rN/edit_task.md 改 vfx.json，重新导出，再评（最多 MAX_ROUNDS 轮）
  vfx_failed        几轮都没过：恢复最好的那版导出，明说没过线，不算完成
从第 2 轮起，新改的一版和目前最好的一版放进同一轮匿名评：换一轮评审分数会漂约 0.1，不同轮的分数不能比谁好。
这一轮里分高的留下，下一次从它接着改；改差了就把原来那版换回 out/<clip>/。旧版参加过几轮就取几轮的平均来对 0.7 的线，免得多评几次碰巧过关。
第 k 轮新改的那版叫第 k 版，计划、导出和联系表存在 rk/，恢复时不用重跑 Studio。只做确定性的推进，不调用任何大模型。"""
from __future__ import annotations

import json
import random
import shutil
from pathlib import Path
from typing import Any

from animgen.config import Config
from animgen.fx_program import sheet_rows

PASS = 0.7
MAX_ROUNDS = 3
JUDGES = ("a", "b")
KEEP = ("vfx.json", "vfx_preview.json", "export", "vfx")


def enabled(cfg: Config) -> bool:
    return bool(cfg.pipeline.get("vfx_review", False))


def _load(p: Path) -> Any:
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def _dir(out: Path, k: int) -> Path:
    return out / "vfx_rounds" / f"r{k}"


def exported(out: Path, cid: str | None) -> dict[str, Any] | None:
    """当前计划已经导出时返回 vfx_preview.json；计划改过还没重跑、或候选对不上时返回 None。"""
    state, plan = _load(out / "vfx_preview.json"), _load(out / "vfx.json")
    if not state or not plan or state.get("candidate") != cid or state.get("plan") != plan:
        return None
    return state


def needed(out: Path) -> bool:
    """走跑、待机循环只有落脚声和一点尘土，不评；其余没画特效的也要评，免得空着过关。"""
    return not ((_load(out / "preview.json") or {}).get("spec") or {}).get("loop")


def begin(cfg: Config, st: dict[str, Any], state: dict[str, Any]) -> None:
    out = cfg.resolve("out_dir") / st["clip"]
    k = st["vfx_round"] = st.get("vfx_round", 0) + 1
    if k == 1:
        shutil.rmtree(out / "vfx_rounds", ignore_errors=True)
    d = _dir(out, k)
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    for n in KEEP:
        src = out / n
        if src.is_dir():
            shutil.copytree(src, d / n)
        elif src.exists():
            shutil.copy(src, d / n)
    spec = (_load(out / "preview.json") or {}).get("spec", {})
    old = best(st)
    versions = [k] if old is None else [old, k]
    random.Random(f"{st['clip']}-vfx-{k}").shuffle(versions)
    key = {chr(65 + i): v for i, v in enumerate(versions)}
    (d / "key.json").write_text(json.dumps(key), encoding="utf-8")
    blocks = {}
    for x, v in key.items():
        if (_dir(out, v) / "vfx").exists():
            shutil.copytree(_dir(out, v) / "vfx", d / x)
        shots = (state if v == k else _load(_dir(out, v) / "vfx_preview.json"))["shots"]
        blocks[x] = "\n".join([f"### {x}", f"联系表 `{d / x / 'sheet.png'}`，单帧原图在 `{d / x}`。",
                               *(f"- {name.replace('/front', '')}：第 {'、'.join(Path(p).stem.rsplit('_', 1)[1].lstrip('0') or '0' for p in ps)} 帧"
                                 for name, ps in sheet_rows(shots).items())])
    fps = spec.get("fps", 30)
    two = "" if len(key) == 1 else ("\n这个动作有两版特效，字母是随机给的。两版会直接比分数，请用同一把尺子：哪版更好分就更高，看不出差别就给一样的分。"
                                    "各写各的 `saw`，不要写“和上一版一样”。\n")
    text = f"""# 特效评审：{st['clip']}（{{j}}）
{two}
1. 先只打开联系表，按下面的顺序一张一张看，把你看到了什么写进输出文件的 `saw`。这时还不要打开需求。
2. 写完 `saw` 再打开需求 `{d / 'request.md'}`，然后看细节、打分、补全输出文件。

## 联系表怎么读
{fps} 帧 = 1 秒。每组一种元素/体型/机位，按下面的顺序从上到下排，每行最多 6 格，满了换行。
`game` 是玩家在游戏里的视角（角色背后），其余是右前方。

{{blocks}}

## 打分（0 到 1，0.7 = 可以直接放进游戏）
依次想这几条，最弱的一条拖低总分：
1. **看得出是什么**：不看文字，能认出需求里说的东西吗（比如两道风刃、冰块碎开）？需求没提特效时，看它有没有加强这个动作。
2. **贴合动作**：从正确的部位、正确的时刻出来，方向对；动作没到就先出、动作完了还在的扣分。
3. **看得清**：两个机位都看得见，不溶进天空和地面；也没有长时间糊住角色（被冰封这种需求本来就要盖住的除外）。
4. **好看**：有层次、有主次、起得快收得慢；没有硬边色块、穿帮、突然消失、漂在空中的零件。
分数封顶：认不出需求里的主体 ≤ 0.4；有明显穿帮或挂错部位 ≤ 0.55；几乎看不见 ≤ 0.3。

## 输出
只看这份任务列出的文件，独立打分，不看 `key.json`、别的评审和 `out` 里的其他文件，不运行 animgen 命令，不动 Studio。
没到 0.7 必须写 `problems`，最妨碍过线的放最前，说清哪几帧、哪里、差在什么。写进 `{d}/reviews_{{j}}.json`，上面每个字母一条：
{{"reviews": [{{"id": "A", "saw": "打开需求前写的", "score": 0.0, "problems": [{{"frames": [20, 28], "note": "……"}}], "good": ["要保留的地方"]}}]}}
"""
    (d / "request.md").write_text((st.get("request") or spec.get("request") or spec.get("text") or "") + "\n", encoding="utf-8")
    tasks = []
    for j in JUDGES:
        t = d / f"task_{j}.md"
        order = list(key) if j == JUDGES[0] else list(key)[::-1]  # 两位评审看的先后相反，抵消先看哪版的影响
        t.write_text(text.replace("{j}", j).replace("{blocks}", "\n\n".join(blocks[x] for x in order)), encoding="utf-8")
        tasks.append(str(t))
    st["vfx_tasks"] = tasks


def _read(d: Path, k: int) -> tuple[dict[int, list[dict[str, Any]]] | None, str]:
    """这一轮每版的评审：{第几版: [评审 a, 评审 b]}。"""
    key = _load(d / "key.json") or {"A": k}  # 没有 key.json 的是改成同轮比较之前开的任务，只有一版，评审没写字母
    res: dict[int, list[dict[str, Any]]] = {v: [] for v in key.values()}
    for j in JUDGES:
        p = d / f"reviews_{j}.json"
        if not p.exists():
            return None, f"还差特效评审 {j}：{d / f'task_{j}.md'}"
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            got = {r["id"]: r for r in (data["reviews"] if "reviews" in data else [{**data, "id": "A"}])}
            if set(got) != set(key):
                raise ValueError(f"要正好写这几版：{'、'.join(key)}")
            for x, v in key.items():
                r = got[x]
                score = float(r["score"])
                if not 0 <= score <= 1:
                    raise ValueError(f"{x} 的分数不在 0–1")
                if score < PASS and not r.get("problems"):
                    raise ValueError(f"{x} 没过线要写 problems")
                res[v].append({**r, "score": score})
        except (ValueError, KeyError, TypeError) as e:
            return None, f"{p} 格式不对：{e}"
    return res, ""


def _mean(xs: list[float]) -> float:
    return round(sum(xs) / len(xs), 4)


def score_of(st: dict[str, Any], version: int) -> float:
    """一版的分数：参加过的各轮、所有评审的平均。"""
    return _mean([s for x in st["vfx_scores"] if x.get("version", x["round"]) == version for s in x["scores"]])


def best(st: dict[str, Any]) -> int | None:
    """目前最好的一版：上一轮里分高的那个（上一轮也有更早的最好版，所以一路比过来）。一样高时取新的。"""
    rows = st.get("vfx_scores") or []
    last = [x for x in rows if x["round"] == rows[-1]["round"]]
    return max((x["score"], x.get("version", x["round"])) for x in last)[1] if last else None


def seen(out: Path, st: dict[str, Any], plan: dict[str, Any]) -> bool:
    """这份计划是不是已经评过的某一版。"""
    return any(_load(_dir(out, k) / "vfx.json") == plan for k in range(1, st.get("vfx_round", 0) + 1))


def _notes(rs: list[dict[str, Any]]) -> list[str]:
    lines = []
    for j, r in zip(JUDGES, rs):
        lines += [f"### 评审 {j}：{r['score']:.2f}", f"没看需求时看到的：{r.get('saw', '')}"]
        lines += [f"- 第 {'–'.join(map(str, p.get('frames', [])))} 帧：{p.get('note', '')}" for p in r.get("problems", [])]
        lines += [f"- 保留：{g}" for g in r.get("good", [])] + [""]
    return lines


def advance(cfg: Config, st: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """评审写好后推进。返回 (wait / pass / edit / failed, 信息)。留下的那版已经放回 out/<clip>/。"""
    out = cfg.resolve("out_dir") / st["clip"]
    k = st["vfx_round"]
    rs, why = _read(_dir(out, k), k)
    if rs is None:
        return "wait", {"reason": why}
    now = {v: _mean([r["score"] for r in x]) for v, x in rs.items()}
    st.setdefault("vfx_scores", []).extend(
        {"round": k, "version": v, "score": now[v], "scores": [r["score"] for r in rs[v]]} for v in sorted(rs))
    top = best(st)
    passed = [v for v in rs if score_of(st, v) >= PASS]
    if passed:
        top = max(passed, key=lambda v: (now[v], v))
    if top != k:
        _put_back(cfg, st, top)
    info = {"score": score_of(st, top), "version": top}
    if passed:
        return "pass", info
    if k >= MAX_ROUNDS:
        return "failed", info
    lines = [f"# 改特效：{st['clip']}（第 {k} 轮，从第 {top} 版接着改，{info['score']:.2f}，要到 {PASS}）", "",
             f"按 `.agents/skills/animgen-vfx/SKILL.md` 改 `{out / 'vfx.json'}` 的 layers，`candidate` 不变。",
             f"评审看的图：`{_dir(out, top) / 'vfx' / 'sheet.png'}`", "",
             "两位评审是独立看的，都提到的先改；说好的地方不要动。改完用 --draft 看图，满意了再完整跑一次 animgen vfx 导出。", ""]
    if top != k:
        lines += [f"**第 {k} 版改差了**（同一轮里 {now[k]:.2f}，第 {top} 版 {now[top]:.2f}），`vfx.json` 已经换回第 {top} 版。"
                  f"第 {k} 版的计划在 `{_dir(out, k) / 'vfx.json'}`，图在 `{_dir(out, k) / 'vfx' / 'sheet.png'}`，换个改法，别重走这条路。", ""]
    lines += [f"## 第 {top} 版的意见（改这一版）", *_notes(rs[top])]
    for v in rs:
        if v != top:
            lines += [f"## 第 {v} 版的意见（没留下，只供参考）", *_notes(rs[v])]
    t = _dir(out, k) / "edit_task.md"
    t.write_text("\n".join(lines), encoding="utf-8")
    st["vfx_edit_task"] = str(t)
    return "edit", info


def _put_back(cfg: Config, st: dict[str, Any], version: int) -> None:
    """换回第几版，进 git 的那份计划也一起换。"""
    out = cfg.resolve("out_dir") / st["clip"]
    restore(out, version)
    shared = cfg.resolve("library_dir") / "vfx_plans" / f"{st['clip']}.json"
    if shared.exists():
        shutil.copy(out / "vfx.json", shared)


def restore(out: Path, k: int) -> None:
    """把第 k 版的计划和导出放回 out/<clip>/。"""
    for n in KEEP:
        src, dst = _dir(out, k) / n, out / n
        if src.is_dir():
            shutil.rmtree(dst, ignore_errors=True)
            shutil.copytree(src, dst)
        elif src.exists():
            shutil.copy(src, dst)
