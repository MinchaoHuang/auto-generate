"""自动返工：评审说出毛病 → 按标签挑修法重做 → 和原版放在同一轮里匿名复评 → 记下哪种修法管用。

配置 [pipeline] rework = true 时，auto.py 的评审阶段走这里，不走 Kimodo 局部修复（那会丢掉目标姿势，常常越修越差）。
全程不需要人，也不需要 agent 为某个动作改代码。agent 只扮演两种角色：两个互相独立的评审，和（必要时）改写 spec 的策划。

一个 clip 的流程：
  1. 第 1 轮：全部候选换成字母匿名，写 out/<clip>/rounds/r1/task_a.md、task_b.md，两个评审各写 reviews_a.json / reviews_b.json。
  2. 两份平均。最高分 ≥ MIN_SCORE 就选定。
  3. 没过：取最高的两个候选，按标签挑修法（library/rubric/error_tags.json 的 fixes，按账本里的实际成效排序），
     每个做一到两个修改版，截帧，和原版一起进下一轮（同一轮里比较，评审之间、轮次之间的漂移就抵消了）。最多 MAX_FIX_ROUNDS 轮。
  4. 还没过：状态 needs_rewrite，写 rewrite_task.md（哪里不行、试过什么），策划子代理改 spec，换 seed 重新生成。最多 MAX_REWRITES 次。
     动作程序（spec 写 program）不走第 3 步的修法：状态 needs_edit，把最高的两个候选的程序各复制一份到 out/<clip>/edits/rN/，
     写 edit_task.md，作者子代理按评审意见直接改程序；改完编译、过硬指标、截帧，再和原版同一轮匿名复评。
  5. 每个修改版相对原版的分数变化、标签消没消，记进账本 library/rework/ledger.jsonl，以后同样的毛病先试成效好的。
     改动作程序时，改法由作者用一句话写下，成效一起记账；以后遇到同样的毛病写进 edit_task.md（lessons.py）。
"""

from __future__ import annotations

import json
import random
import shutil
import time
from pathlib import Path
from typing import Any

from animgen import lessons, steps
from animgen.config import Config
from animgen.datatypes import Candidate, MotionSpec
from animgen.lessons import UNTAGGED, read_ledger

MAX_FIX_ROUNDS = 2
MAX_REWRITES = 1
PARENTS = 2  # 每轮修几个候选
JUDGES = ("a", "b")


def enabled(cfg: Config) -> bool:
    return bool(cfg.pipeline.get("rework", False))


# ------------------------------------------------------------------ 账本
def order_fixes(tag: str, fixes: list[str], ledger: list[dict[str, Any]]) -> list[str]:
    """同一个毛病的几种修法按成效排：平均分数变化向 0 收缩（当成另有两次没变化），表里靠前的略占先。
    试过 3 次以上、收缩后平均还是变差 0.02 以上的不再用。"""
    val = {}
    for i, op in enumerate(fixes):
        d = [float(r["delta"]) for r in ledger if r["tag"] == tag and r["op"] == op]
        mean = sum(d) / (len(d) + 2)
        if len(d) >= 3 and mean < -0.02:
            continue
        val[op] = mean - 0.01 * i
    return sorted(val, key=lambda o: -val[o])


# ------------------------------------------------------------------ 评审合并
def merge_judges(reviews: list[dict[str, dict[str, Any]]], ids: list[str]) -> dict[str, dict[str, Any]]:
    """几位评审按候选平均。标签取并集：同名标签合并帧段，votes 记几个人提到。"""
    out = {}
    for cid in ids:
        rs = [r[cid] for r in reviews]
        tags: dict[str, dict[str, Any]] = {}
        for r in rs:
            for name in {t["tag"] for t in r.get("tags", [])}:
                own = [t for t in r["tags"] if t["tag"] == name]
                a, b = min(t["frames"][0] for t in own), max(t["frames"][1] for t in own)
                note = "；".join(t.get("note", "") for t in own if t.get("note"))
                if name in tags:
                    old = tags[name]
                    if max(a, old["frames"][0]) <= min(b, old["frames"][1]):  # 两人指的地方有交集就用交集，免得动到没问题的帧
                        old["frames"] = [max(a, old["frames"][0]), min(b, old["frames"][1])]
                    else:
                        old["frames"] = [min(a, old["frames"][0]), max(b, old["frames"][1])]
                    old["votes"] += 1
                    old["note"] += " | " + note
                else:
                    tags[name] = {"tag": name, "frames": [a, b], "votes": 1, "note": note}
        scores = [float(r["score"]) for r in rs]
        out[cid] = {"candidate_id": cid, "score": round(sum(scores) / len(scores), 4), "scores": scores,
                    "saw": [r["saw"] for r in rs if r.get("saw")],
                    "tags": sorted(tags.values(), key=lambda t: -t["votes"]), "notes": [n for r in rs for n in r.get("notes", [])]}
    return out


# ------------------------------------------------------------------ 选修法
def plans(review: dict[str, Any], table: dict[str, Any], ledger: list[dict[str, Any]], tried: set[tuple[str, str]],
          frames: int) -> list[list[tuple[str, str, list[int]]]]:
    """一个候选的修改方案，每个方案是 [(标签, 修法, 帧段)]。第一个方案把每个毛病的首选修法一起用上；
    第二个只修最主要的毛病（一起改有时互相拖累），只有一个毛病时换第二选择。"""
    todo = []
    for t in review.get("tags", []) or [{"tag": UNTAGGED, "frames": [0, frames - 1]}]:
        ops = [o for o in order_fixes(t["tag"], table["tags"].get(t["tag"], {}).get("fixes", []), ledger) if (t["tag"], o) not in tried]
        if ops:
            todo.append((t, ops))
    if not todo:
        return []
    used: dict[str, tuple[str, str, list[int]]] = {}
    clash = {"speed_up": "slow_down", "slow_down": "speed_up", "snap": "drive", "drive": "snap"}
    for t, ops in todo:
        op = ops[0]
        if clash.get(op) in used:
            continue
        if op in used:
            sp = used[op][2]
            sp[:] = [min(sp[0], t["frames"][0]), max(sp[1], t["frames"][1])]
        else:
            used[op] = (t["tag"], op, list(t["frames"]))
    res = [list(used.values())]
    t, ops = todo[0]
    second = (t["tag"], ops[0] if len(used) > 1 else ops[1] if len(ops) > 1 else None, list(t["frames"]))
    if second[1]:
        res.append([second])
    return res


# ------------------------------------------------------------------ 状态机
def _round_dir(out: Path, k: int) -> Path:
    return out / "rounds" / f"r{k}"


def write_round(cfg: Config, st: dict[str, Any], ids: list[str], caps: dict[str, Any] | None = None, name: str = "") -> list[Path]:
    """把这一轮的候选打乱、换成字母，图片也复制成字母名，评审看不出谁是原版、谁是修改版。
    caps / name：确认轮用，候选来自不同版本时直接给截帧信息，并放进单独的目录。"""
    from animgen.tools.library import Library

    clip = st["clip"]
    out = cfg.resolve("out_dir") / clip
    k = name or st["round"]
    d = out / "rounds" / name if name else _round_dir(out, k)
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    state = json.loads((out / "preview.json").read_text(encoding="utf-8"))
    order = list(ids)
    random.Random(f"{clip}-{st['attempt']}-{k}").shuffle(order)
    key = {chr(65 + i): cid for i, cid in enumerate(order)}
    blind, cards = {}, []
    for letter, cid in key.items():
        c = dict((caps or state["candidates"])[cid])
        if c.get("sheet"):
            c["sheet"] = shutil.copy(c["sheet"], d / f"{letter}_sheet.png")
        (d / "frames").mkdir(exist_ok=True)  # 单帧原图，看不清时放大看
        c["frames"] = {b: [str(shutil.copy(p, d / "frames" / f"{letter}_{Path(p).name}")) for p in ps] for b, ps in c["frames"].items()}
        c["strike_sheets"] = {n: shutil.copy(p, d / f"{letter}_{n}.png") for n, p in (c.get("strike_sheets") or {}).items()
                              if n == "strike" and state["spec"].get("category") == "combat"}  # 其他类别看联系表就够，少一半图
        c.update(source="generated", source_file=None)
        if state["spec"].get("category") != "combat":  # 出手力度的数字对非攻击动作是噪音，会带偏打分
            c.update(power=None, force=None, reach=None)
        if c.get("force"):  # 力度卡写明了量的是哪个部位，放在原句那边，写完 saw 才看得到
            from animgen.tools import force_card

            cards.append(f"{letter}：{force_card.line(c['force'])[2:]}")
            if not c["force"]["hand"].endswith("Hand"):
                c["power"] = None
            c["force"] = None
        blind[letter] = c
    steps._dump(d / "key.json", key)
    spec = MotionSpec.from_dict(state["spec"])
    (d / "request.md").write_text((st.get("request") or spec.request or spec.text) + "\n"
                                  + ("\n力度参考（评的时候用，不是原句）：\n" + "\n".join(cards) + "\n" if cards else ""), encoding="utf-8")
    p = steps._write_critic_task(d, spec, {**state, "candidates": blind}, Library(cfg.resolve("library_dir")), blind=True)
    text = p.read_text(encoding="utf-8").split("## 输出")[0]
    p.unlink()
    tasks = []
    for j in JUDGES:
        t = d / f"task_{j}.md"
        t.write_text(text + f"""## 顺序

1. 先只看图，按上面的顺序，每个字母用一句话写下这个人在做什么、力气使在哪里，填进输出的 `saw`。这时不要打开需求。
2. `saw` 写完再打开 `{d / 'request.md'}`，里面是用户的原句；攻击动作后面还有每个字母的力度卡。
3. 对着原句打分：`saw` 和原句对不上、要看了原句才明白的，说明动作没演清楚，要扣分；原句点名的动作、部位、力度、先后少了哪样也要扣分。
   原句里的特效（火、冰、光、水花）是后面才加的，没有不扣分。

## 输出

只看上面列出的图，独立打分；联系表看不清时可以打开 `{d / 'frames'}` 里的单帧原图（<字母>_<体型>_<第几格>.png）。
不要看别的评审、`key.json` 和 `out` 里的其他文件，不要猜哪个是修改版。
这一轮的分数会互相比较，请用同一把尺子：0.7 = 可以直接放进游戏，0.5 = 看得懂但有明显毛病。
没到 0.7 的候选必须给出至少一个标签（最妨碍它过线的毛病放最前），帧段尽量准：系统会按标签自动挑修法。
有好几个毛病都写上，说不进标签的写在 notes。
把下面格式的 JSON 写进 `{d / f'reviews_{j}.json'}`（candidate_id 写字母），不用跑任何命令：

{steps.REVIEW_FORMAT.replace('"score"', '"saw": "看原句之前写的", "score"')}
""", encoding="utf-8")
        tasks.append(t)
    if not name:
        st["review_tasks"] = [str(t) for t in tasks]
    return tasks


def _read_round(cfg: Config, st: dict[str, Any], name: str = "") -> tuple[dict[str, dict[str, Any]] | None, str]:
    from animgen.tools.autofix import load_tag_table, validate_tags

    d = _round_dir(cfg.resolve("out_dir") / st["clip"], st["round"])
    if name:
        d = d.parent / name
    key = json.loads((d / "key.json").read_text(encoding="utf-8"))
    table = load_tag_table(cfg.resolve("library_dir"))
    res = []
    for j in JUDGES:
        p = d / f"reviews_{j}.json"
        if not p.exists():
            return None, f"还差评审 {j}：{d / f'task_{j}.md'}"
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            rs = {r["candidate_id"]: r for r in (data["reviews"] if isinstance(data, dict) else data)}
            miss = [x for x in key if x not in rs]
            bad = [e for x in key if x in rs for e in validate_tags(rs[x].get("tags", []), table)]
            if (d / "request.md").exists():  # 没有的是加这一步之前开的轮次
                bad += [f"{x} 没写 saw" for x in key if x in rs and not str(rs[x].get("saw") or "").strip()]
            bad += [f"{x} 的分数不在 0–1" for x in key if x in rs and not 0 <= float(rs[x]["score"]) <= 1]
        except (ValueError, KeyError, TypeError) as e:
            return None, f"{p} 格式不对：{e!r}"
        if miss or bad:
            return None, f"{p} 有问题：" + "；".join([*(f"漏了 {x}" for x in miss), *bad])
        res.append({key[x]: {**rs[x], "candidate_id": key[x]} for x in key})
    return merge_judges(res, list(key.values())), ""


def begin(cfg: Config, st: dict[str, Any], ids: list[str]) -> None:
    """候选截完帧之后（auto.start 调）：开第 1 轮评审。"""
    st.update(round=1, fix_rounds=0, seen={}, tried={}, children={})
    write_round(cfg, st, ids)


def score_of(st: dict[str, Any], cid: str) -> float:
    """一个候选参加过几轮就取几轮的平均，免得挑中某一轮打高了的。"""
    xs = [r["score"] for r in st["seen"][cid]]
    return round(sum(xs) / len(xs), 4)


def advance(cfg: Config, st: dict[str, Any], min_score: float) -> tuple[str, dict[str, Any]]:
    """评审写好后推进一步。返回 (动作, 信息)：wait / review（新一轮）/ select / rewrite。st 原地更新，由 auto.py 存盘。"""
    from animgen.tools.autofix import load_tag_table

    merged, why = _read_round(cfg, st)
    if merged is None:
        return "wait", {"reason": why}
    ledger_read, ledger_write = lessons.ledger_paths(cfg)
    _record(st, merged, ledger_write)
    for cid, r in merged.items():
        st["seen"].setdefault(cid, []).append({"round": st["round"], **r})
    ranked = sorted(st["seen"], key=lambda c: -score_of(st, c))
    best = ranked[0]
    st["history"].append({"t": time.strftime("%Y-%m-%d %H:%M:%S"), "event": "round", "attempt": st["attempt"], "round": st["round"],
                          "scores": {c: merged[c]["scores"] for c in merged}, "best": [best, score_of(st, best)]})
    # 过线还要求没有哪位评审说“动作不对”：平均分高但有人看不懂的不算数
    ok = [c for c in ranked if score_of(st, c) >= min_score and not any(t["tag"] == "wrong_action" for t in st["seen"][c][-1]["tags"])]
    if ok:
        return "select", {"candidate": ok[0], "score": score_of(st, ok[0])}
    if st["fix_rounds"] < MAX_FIX_ROUNDS and st.get("generator") == "program":
        if write_edit_task(cfg, st, ranked):
            return "edit", {"candidates": list(st["edits"])}
    elif st["fix_rounds"] < MAX_FIX_ROUNDS:
        new = _make_children(cfg, st, ranked, load_tag_table(cfg.resolve("library_dir")), read_ledger(ledger_read))
        if new:
            st["fix_rounds"] += 1
            st["round"] += 1
            parents = list(dict.fromkeys(st["children"][c]["parent"] for c in new))
            write_round(cfg, st, parents + new)
            return "review", {"candidates": parents + new}
    return "rewrite", {"best": best, "score": score_of(st, best)}


def _record(st: dict[str, Any], merged: dict[str, dict[str, Any]], path: Path) -> None:
    rows = []
    for cid, r in merged.items():
        ch = st["children"].get(cid)
        if not ch or ch["parent"] not in merged or ch.get("recorded"):
            continue
        ch["recorded"] = True
        par = merged[ch["parent"]]
        now = {t["tag"] for t in r["tags"]}
        if ch.get("how"):
            rows += lessons.rows("program", st["clip"], st.get("category"), ch["how"], ch["changed"], par["scores"], r["scores"],
                                 {h["tag"]: h["tag"] not in now if h["tag"] != UNTAGGED else None for h in ch["how"]},
                                 sorted(now - {t["tag"] for t in par["tags"]}))
        done = [p for p in ch["plan"] if p[1] in ch["worked"]]
        for tag, op, span in done:
            rows.append({"t": time.strftime("%Y-%m-%d"), "clip": st["clip"], "category": st.get("category"), "tag": tag, "op": op,
                         "frames": span, "delta": round(r["score"] - par["score"], 4), "resolved": tag not in now,
                         "with": [o for _, o, _ in done if o != op], "parent_score": par["score"], "child_score": r["score"]})
    lessons.append(path, rows)


def _make_children(cfg: Config, st: dict[str, Any], ranked: list[str], table: dict[str, Any], ledger: list[dict[str, Any]]) -> list[str]:
    from animgen.tools import fixes
    from animgen.tools.hard_check import hard_check
    from animgen.tools.studio import make_studio

    out = cfg.resolve("out_dir") / st["clip"]
    state = json.loads((out / "preview.json").read_text(encoding="utf-8"))
    spec = MotionSpec.from_dict(state["spec"])
    lib = cfg.resolve("library_dir")
    studio = None
    new: list[str] = []
    n_par = 0
    for cid in ranked:
        rev = st["seen"][cid][-1]
        # 两位评审都说动作不对的，修细节没用
        if any(t["tag"] == "wrong_action" and t["votes"] >= 2 for t in rev["tags"]):
            continue
        cand = Candidate(**json.loads((out / "candidates" / f"{cid}.json").read_text(encoding="utf-8")))
        tried = {tuple(x) for x in st["tried"].get(cid, [])}
        made = 0
        seen_ops: set[tuple[str, ...]] = set()
        for plan in plans(rev, table, ledger, tried, cand.frames):
            nid = f"{cid}_w{st['round']}{made + 1}"
            child, log = fixes.apply(cand, [(op, span) for _, op, span in plan], spec, nid)
            worked = tuple(x["op"] for x in log if x.get("note") and x["op"] in fixes.FIXES)
            for tag, op, _ in plan:
                st["tried"].setdefault(cid, []).append([tag, op])
            chk = hard_check(child, spec, cfg.hard_check, lib)
            st["history"].append({"event": "fix", "parent": cid, "child": nid, "plan": plan, "log": log, "ok": chk.ok})
            if not worked or worked in seen_ops or not chk.ok:
                continue
            seen_ops.add(worked)
            steps._dump(out / "candidates" / f"{nid}.json", child.to_dict())
            studio = studio or make_studio(cfg.studio)
            state["candidates"][nid] = steps._capture_one(studio, child, spec, out, int(cfg.pipeline.get("frames_per_body", 6)), chk)
            st["children"][nid] = {"parent": cid, "plan": [list(p) for p in plan], "worked": list(worked)}
            # 修过的版本再修时，不重复同样的修法
            st["tried"][nid] = [list(x) for x in tried] + [[t, o] for t, o, _ in plan]
            new.append(nid)
            made += 1
        n_par += made > 0
        if n_par >= PARENTS:
            break
    steps._dump(out / "preview.json", state)
    return new


# ------------------------------------------------------------------ 动作程序：直接改程序
def _notes(st: dict[str, Any], cid: str, out: Path) -> list[str]:
    r = st["seen"][cid][-1]
    ch = st["children"].get(cid)
    how = "、".join(ch["worked"]) or "改程序" if ch else ""
    return [f"## {cid}：{score_of(st, cid):.2f}" + (f"（由 {ch['parent']} 改来：{how}）" if ch else ""),
            *([f"- 没看原句时看到的：{'｜'.join(r['saw'])}"] if r.get("saw") else []),
            *[f"- [{t['tag']}] 第 {t['frames'][0]}–{t['frames'][1]} 帧（{t['votes']} 人提到）{t['note']}" for t in r["tags"]],
            *[f"- {n}" for n in r["notes"]], f"- 图：{out / 'captures' / cid / 'sheet.png'}", ""]


def _sha(p: Path) -> str:
    import hashlib

    return hashlib.sha256(p.read_bytes()).hexdigest()


def _lessons(cfg: Config, st: dict[str, Any], tags: list[str]) -> list[str]:
    from animgen.tools.autofix import load_tag_table

    table = load_tag_table(cfg.resolve("library_dir"))["tags"]
    return lessons.section(read_ledger(lessons.ledger_paths(cfg)[0]), "program", {t: table[t]["label"] for t in tags}, st.get("category"))


def write_edit_task(cfg: Config, st: dict[str, Any], ranked: list[str]) -> Path | None:
    """最高的几个候选各复制一份程序给作者改。两位评审都说动作不对的不改，留给重写。"""
    out = cfg.resolve("out_dir") / st["clip"]
    spec = json.loads((out / "preview.json").read_text(encoding="utf-8"))["spec"]
    d = out / "edits" / f"r{st['round'] + 1}"
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    st["edits"] = {}
    found: list[str] = []
    lines = [f"# 改动作程序：{st['clip']}（第 {st['fix_rounds'] + 1} 轮，最多 {MAX_FIX_ROUNDS} 轮）", "",
             f"需求：{st.get('request') or spec['text']}", "",
             "这几个候选没到 0.7。下面每个候选有两位评审的意见和一份程序副本，**直接改副本**，写法见 `.agents/skills/animgen-program/SKILL.md`。",
             "先看图，弄清评审说的毛病出在哪条轨道、哪几帧，再动手；没被批评的部分保留。改完要能看出区别，只挪一两个数通常没用。",
             "改后的版本会和原版放在同一轮里匿名复评。不想改的副本可以删掉，至少留一个。不要改代码，不要看 `key.json` 和 `reviews_*.json`。",
             "帧号要是变了（加长、缩短），程序里的 `frames` 一起改。", ""]
    for cid in ranked:
        if len(st["edits"]) >= PARENTS:
            break
        if any(t["tag"] == "wrong_action" and t["votes"] >= 2 for t in st["seen"][cid][-1]["tags"]):
            continue
        prog = json.loads((out / "candidates" / f"{cid}.json").read_text(encoding="utf-8"))["meta"].get("program_src")
        if not prog:
            continue
        nid = f"{cid}_e{st['round']}"
        p = d / f"{nid}.json"
        steps._dump(p, prog)
        how = d / f"{nid}.how.json"
        tags = [t["tag"] for t in st["seen"][cid][-1]["tags"]]
        found += tags
        st["edits"][nid] = {"parent": cid, "file": str(p), "sha": _sha(p), "how": str(how), "tags": [*tags, UNTAGGED]}
        lines += [*_notes(st, cid, out), f"改这份：`{p}`", f"自查：`animgen program check {p}`（出图和实测数据，反复看到满意为止）",
                  *lessons.how_lines(how, st["edits"][nid]["tags"]), ""]
    if not st["edits"]:
        return None
    lines += _lessons(cfg, st, found)
    t = out / "edit_task.md"
    t.write_text("\n".join(lines), encoding="utf-8")
    st["edit_task"] = str(t)
    return t


def apply_edits(cfg: Config, st: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """作者改完后：编译、过硬指标、截帧，和原版一起开新一轮。返回 wait（没改完或有错，附原因）或 review。"""
    from animgen.tools.hard_check import hard_check
    from animgen.tools.motion_ops import conform
    from animgen.tools.program import build
    from animgen.tools.studio import make_studio

    out = cfg.resolve("out_dir") / st["clip"]
    left = {n: e for n, e in st["edits"].items() if Path(e["file"]).exists()}
    if not left:
        return "wait", {"reason": "副本全删了，至少要留一个改好的"}
    same = [e["file"] for e in left.values() if _sha(Path(e["file"])) == e["sha"]]
    if same:
        return "wait", {"reason": "还没改：" + "、".join(same)}
    state = json.loads((out / "preview.json").read_text(encoding="utf-8"))
    spec = MotionSpec.from_dict(state["spec"])
    poses = steps.load_spec_poses(cfg, spec)
    ready, how, bad = {}, {}, []
    for nid, e in left.items():
        try:
            c = conform(build(json.loads(Path(e["file"]).read_text(encoding="utf-8")), nid), spec, poses)
        except ValueError as x:  # JSON 写坏了也是 ValueError
            bad.append(f"{e['file']}：{x}")
            continue
        chk = hard_check(c, spec, cfg.hard_check, cfg.resolve("library_dir"))
        if not chk.ok:
            bad.append(f"{e['file']} 硬指标没过：" + "；".join(i.detail for i in chk.issues if i.severity == "error"))
        try:
            how[nid] = lessons.read_how(Path(e["how"]), e["tags"]) if e.get("how") else []  # 没有 how 的是加这一步之前开的任务
        except ValueError as x:
            bad.append(str(x))
        ready[nid] = (c, chk)
    if bad:
        return "wait", {"reason": " | ".join(bad)}
    studio = make_studio(cfg.studio)
    for nid, (c, chk) in ready.items():
        steps._dump(out / "candidates" / f"{nid}.json", c.to_dict())
        state["candidates"][nid] = steps._capture_one(studio, c, spec, out, int(cfg.pipeline.get("frames_per_body", 6)), chk)
        st["children"][nid] = {"parent": left[nid]["parent"], "plan": [], "worked": [], "how": how[nid], "changed": lessons.changed(
            json.loads((out / "candidates" / f"{left[nid]['parent']}.json").read_text(encoding="utf-8"))["meta"]["program_src"],
            c.meta["program_src"])}
        st["history"].append({"event": "edit", "parent": left[nid]["parent"], "child": nid, "how": how[nid]})
    steps._dump(out / "preview.json", state)
    st["fix_rounds"] += 1
    st["round"] += 1
    ids = list(dict.fromkeys(left[n]["parent"] for n in ready)) + list(ready)
    st.pop("edits")
    write_round(cfg, st, ids)
    return "review", {"candidates": ids}


def write_rewrite_task(cfg: Config, st: dict[str, Any]) -> Path:
    """给策划子代理的改写任务：原句、现在的 spec、每个候选哪里不行、试过哪些修法。"""
    out = cfg.resolve("out_dir") / st["clip"]
    raw = json.loads(Path(st["spec_path"]).read_text(encoding="utf-8"))
    lines = [f"# 改写任务：{st['clip']}（第 {st['attempt'] + 1} 次改写，最多 {MAX_REWRITES} 次）", "",
             f"原句（不能改）：{raw.get('request') or raw.get('text')}", f"现在的 spec：`{st['spec_path']}`", "",
             "自动修法已经试过、没到 0.7，问题多半在生成的说法或关键姿势上。看下面的评审意见，**直接改这个 spec 文件**"
             "（写法照 `.agents/skills/animgen-produce-clip/SKILL.md` 第 1 步）：针对反复出现的毛病改 prompt、分段、关键姿势或时长，"
             "没问题的部分保留；clip 名不变。改完跑 `animgen pose check <spec>` 到没有问题为止。不要改代码，不要看别的动作的 spec。", ""]
    if st.get("generator") == "program":
        lines[5] = ("动作程序改了几轮还没到 0.7，小修小补不够，要换一种演法：重心路线、节奏、镜头里最清楚的那个姿势都重新想。看下面的意见，"
                    "**重写这个 spec 文件里的 `program.variants`**（写法照 `.agents/skills/animgen-program/SKILL.md`），clip 名和 `request` 不变。"
                    "改完跑 `animgen program check <spec>`，看图满意为止。不要改代码，不要看别的动作的 spec。")
    for cid in sorted(st["seen"], key=lambda c: -score_of(st, c)):
        lines += _notes(st, cid, out)
    if st.get("generator") == "program":
        lines += _lessons(cfg, st, [t["tag"] for rs in st["seen"].values() for t in rs[-1]["tags"]])
    old = [h for h in st["history"] if h.get("event") == "rewrite"]
    if old:
        lines += ["## 之前几版的最好成绩", *[f"- 第 {h['attempt'] + 1} 版：{h['score']:.2f}；毛病：{'、'.join(h['tags']) or '无标签'}" for h in old], ""]
    p = out / "rewrite_task.md"
    p.write_text("\n".join(lines), encoding="utf-8")
    return p


# ------------------------------------------------------------------ 成绩单和确认轮
def _first_and_final(st: dict[str, Any]) -> tuple[tuple[int, str, float] | None, tuple[int, str, float] | None]:
    """(第一版第一轮的最好候选, 全程最好 / 选定的候选)，各是 (第几版, id, 分数)。
    只做播放核对的动作没有评审分：两个都是选定的那版，分数是 None。"""
    if st.get("check"):
        x = (st["attempt"], st["selected"], None) if st.get("selected") else None
        return x, x
    r1 = next((h for h in st["history"] if h.get("event") == "round" and h["attempt"] == 0 and h["round"] == 1), None)
    first = (0, r1["best"][0], r1["best"][1]) if r1 else None
    b = st.get("best")
    return first, (b["attempt"], b["candidate"], b["score"]) if b else None


def confirm(cfg: Config, st: dict[str, Any]) -> list[Path]:
    """全程结束后的确认：第一版第一轮的最好候选和最终候选放在一起，给两个没评过这个动作的评审匿名打分。
    选定时的分数有“多次打分挑最高”的水分，这一轮没有。两者是同一个就只评它自己。"""
    out = cfg.resolve("out_dir") / st["clip"]
    caps = {}
    for x in _first_and_final(st):
        if not x:
            continue
        att, cid, _ = x
        base = out / f"attempt{att}" if att != st["attempt"] else out
        c = json.loads((base / "preview.json").read_text(encoding="utf-8"))["candidates"][cid]
        if base != out:  # 归档过的，路径要跟着换
            c = json.loads(json.dumps(c).replace(str(out / "captures"), str(base / "captures")))
        caps[f"v{att}:{cid}"] = c
    return write_round(cfg, st, list(caps), caps, "confirm") if caps else []


def report(cfg: Config, clips: list[str], min_score: float) -> dict[str, Any]:
    rows = []
    for clip in clips:
        p = cfg.resolve("out_dir") / clip / "auto.json"
        if not p.exists():
            rows.append({"clip": clip, "state": "没开始"})
            continue
        st = json.loads(p.read_text(encoding="utf-8"))
        first, final = _first_and_final(st)
        row = {"clip": clip, "category": st.get("category"), "state": st["state"], "first": first and first[2], "final": final and final[2],
               "passed": st["state"] in ("needs_vfx", "done") and not st.get("check"), "rewrites": st["attempt"],
               "fix_rounds": sum(1 for h in st["history"] if h.get("event") == "round" and h["round"] > 1),
               "how": ("首轮" if final and first and final[:2] == first[:2] else "自动修" if final and "_w" in final[1] else "改程序" if final and "_e" in final[1].rsplit("_c", 1)[-1] else "改写") if final else None}
        cdir = cfg.resolve("out_dir") / clip / "rounds" / "confirm"
        if cdir.exists():
            got, why = _read_round(cfg, st, "confirm")
            if got:
                row["confirm_first"] = got[f"v{first[0]}:{first[1]}"]["score"] if first else None
                row["confirm_final"] = got[f"v{final[0]}:{final[1]}"]["score"] if final else None
            else:
                row["confirm"] = why
        rows.append(row)
    n = len(rows)
    num = lambda k: sum(1 for r in rows if (r.get(k) or 0) >= min_score)  # noqa: E731
    return {"total": n, "first_round_pass": num("first"), "final_pass": sum(1 for r in rows if r.get("passed")),
            "confirm_first_pass": num("confirm_first"), "confirm_final_pass": num("confirm_final"), "rows": rows}
