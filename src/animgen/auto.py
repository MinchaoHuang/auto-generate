"""全自动流程的状态机：一句话进、成品出，中间不用人跑命令、不用人挑。

agent 按 .agents/skills/animgen-auto/SKILL.md 循环：写 spec → `animgen auto start` → 派 critic 子代理写
reviews.json → `animgen auto next` → ……直到每个 clip 是 done 或 failed。这里只做确定性的状态推进，
不调用任何大模型；判断（spec、评审、特效计划）都由 agent 会话完成。

每个 clip 的状态写在 out/<clip>/auto.json：
  needs_check   （动作程序，[pipeline] motion_review = false，默认）过了硬指标、截好帧，按 check_task.md 看图核对并选一版；
                有明显的坏就改 spec，再 next 重新编译截帧，见 motion_check.py。下面几个评审、返工状态这时不会出现
  needs_review  候选已截帧，out/<clip>/critic_task.md 列出还要评审的候选（修复轮只列新候选）
  needs_pairs   攻击类动作有 2 个以上候选过线且分数接近，等两个评审匿名两两比较（out/<clip>/pairs/judge1、judge2）
  needs_vfx     第一名已自动选定（picked.json），交接文件 out/<clip>/selected.json 已写好，等配特效
  done          out/<clip>/export/<clip>.vfx.luau 已导出，特效计划的 candidate 就是选定的候选
  needs_rewrite （只在 [pipeline] rework = true 时）自动修法用完还没过线，等策划子代理按 rewrite_task.md 改 spec，
                改完再 next 就自动换 seed 重新生成
  needs_edit    （动作程序）没过线，等作者子代理按 edit_task.md 改程序副本，改完再 next 就编译、截帧、和原版同轮复评
  needs_vfx_review / needs_vfx_edit / vfx_failed
                （[pipeline] vfx_review = true 时）特效导出后两个独立评审打分，到 0.7 才 done；没过交给作者从最好的一版接着改，
                新旧两版同轮匿名评，最多评 3 轮，见 vfx_review.py
  failed        候选全被淘汰或最高分太低，reason 写原因；agent 改写 spec 换 seed 重来（最多 2 次）

评审合并：每次 advance 都把 reviews.json 和 auto.json 里存档的评审按 candidate_id 合并（新的覆盖旧的），
再写回 reviews.json，所以修复轮里 critic 只写新候选的评审也不会丢掉旧的。被 autofix 淘汰的候选的评审
留在 reviews.json 里，steps.rank 会跳过它们。

[pipeline] rework = true（自动返工，见 rework.py）：每轮两个评审、候选匿名；没过线就按标签自动修，和原版同一轮复评；
再不行自动转改写 spec。这个模式不用 reviews.json、不做 Kimodo 局部修复，也不做两两比较。
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from animgen import carry, motion_check, rework, steps, vfx_review
from animgen.config import Config
from animgen.datatypes import Candidate, MotionSpec
from animgen.tools.studio import client_kind

MAX_REVIEW_ROUNDS = 3  # 评审标签触发的修复最多几轮
MIN_SCORE = 0.7  # 自动选定线（Max 2026-12-22 定）：低于这个分数不自动选定，带标签的退路也用这条线
FIX_ACTIONS = ("repair", "reject")
AUTO_NOTE = "agent 自动选定"


def _now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _out(cfg: Config, clip: str) -> Path:
    return cfg.resolve("out_dir") / clip


def _load(p: Path, default: Any = None) -> Any:
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def _load_auto(cfg: Config, clip: str) -> dict[str, Any] | None:
    return _load(_out(cfg, clip) / "auto.json")


def _save_auto(cfg: Config, st: dict[str, Any]) -> None:
    steps._dump(_out(cfg, st["clip"]) / "auto.json", st)


def _set_state(st: dict[str, Any], state: str, **info: Any) -> None:
    st["state"] = state
    st["history"].append({"t": _now(), "state": state, "review_round": st.get("review_round", 0), **info})


def _reviews_of(data: Any) -> list[dict[str, Any]]:
    if data is None:
        return []
    return list(data["reviews"] if isinstance(data, dict) else data)


def _merge_reviews(cfg: Config, st: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """auto.json 存档 + 当前 reviews.json，按 candidate_id 合并（reviews.json 里的覆盖存档），写回两边。"""
    rp = _out(cfg, st["clip"]) / "reviews.json"
    data = _load(rp)
    merged = dict(st.get("reviews", {}))
    for r in _reviews_of(data):
        merged[r["candidate_id"]] = r
    st["reviews"] = merged
    if merged:
        reviewer = data.get("reviewer", "") if isinstance(data, dict) else ""
        steps._dump(rp, {"reviewer": reviewer, "reviews": list(merged.values())})
    return merged


def _bad_tags(review: dict[str, Any], table: dict[str, Any]) -> list[str]:
    known = table["tags"]
    return [t["tag"] for t in review.get("tags", []) if known.get(t.get("tag"), {}).get("action") in FIX_ACTIONS]


def _write_task(cfg: Config, clip: str, only: list[str] | None, round_no: int) -> Path | None:
    """写 critic_task.md。only 给出时只列这些候选（修复轮的新候选）。末尾加 auto 模式的说明。"""
    from animgen.tools.library import Library

    out = _out(cfg, clip)
    state = _load(out / "preview.json")
    cands = state["candidates"] if only is None else {k: v for k, v in state["candidates"].items() if k in only}
    if not cands:
        return None
    spec = MotionSpec.from_dict(state["spec"])
    p = steps._write_critic_task(out, spec, {**state, "candidates": cands}, Library(cfg.resolve("library_dir")))
    note = ["## auto 模式", "",
            f"这是 `animgen auto` 的第 {round_no} 轮评审。只写 reviews.json（可以跑 `animgen rank {clip}` 校验标签），"
            f"**不要**运行 `animgen autofix` 或 `animgen pick`：修复、选定由 `animgen auto next {clip}` 做。"]
    if only is not None:
        note += ["", f"只需要评审上面列出的 {len(cands)} 个新候选（自动修复的结果）。reviews.json 里已有的评审"
                     "**保留**，把新候选的评审按 candidate_id 追加进去；只写新候选也行，auto 会和之前的评审合并。"]
    p.write_text(p.read_text(encoding="utf-8") + "\n" + "\n".join(note) + "\n", encoding="utf-8")
    return p


# ---------------------------------------------------------------------------
def start(cfg: Config, spec_paths: list[Path], seed: int = 0, verbose: bool = True,
          only: list[int] | None = None) -> list[dict[str, Any]]:
    """每个 spec：出候选（硬指标不过的自动修复）→ 截帧 → 写评审任务，状态 needs_review。
    同一个 clip 再 start（换 seed 重来）时保留 history，attempt 加 1，旧的 reviews.json 改名存档。"""
    res = []
    for sp in spec_paths:
        sp = Path(sp)
        clip = MotionSpec.from_dict(json.loads(sp.read_text(encoding="utf-8"))).clip
        out = _out(cfg, clip)
        old = _load_auto(cfg, clip)
        st = {"clip": clip, "spec_path": str(sp), "state": "starting", "review_round": 0, "seed": seed,
              "attempt": (old.get("attempt", 0) + 1) if old else 0, "reviews": {}, "selected": None,
              "reason": None, "history": list(old.get("history", [])) if old else []}
        rw = rework.enabled(cfg)
        if rw:
            st.update(rework=True, best=old.get("best") if old else None)
        if rw or motion_check.enabled(cfg):
            if (out / "candidates").exists() and old:  # 上一版的候选和截图挪走，重名的不会混
                _archive(out, old.get("attempt", 0))
        for name in ("reviews.json", "selected.json"):  # 上一次的评审和交接不能混进新一批
            f = out / name
            if f.exists():
                f.replace(out / f"{f.stem}.seed{old.get('seed', 'x') if old else 'x'}.{int(time.time())}.json")
        try:
            steps.preview(cfg, sp, seed=seed, verbose=verbose, autofix=not rw, only=only)
        except StopIteration:
            pass  # 候选全被硬指标淘汰时 _write_critic_task 没有东西可写；下面按 preview.json 判断
        except Exception as e:  # noqa: BLE001  一个 clip 出错不影响整批
            _set_state(st, "failed", reason=f"出候选出错：{e}")
            st["reason"] = f"出候选出错：{e}"
            _save_auto(cfg, st)
            res.append({"clip": clip, "state": "failed", "critic_task": None, "reason": st["reason"]})
            continue
        prev = _load(out / "preview.json", {})
        if motion_check.enabled(cfg) and prev.get("generator") == "program":
            st.pop("rework", None)
            st.update(category=prev["spec"].get("category"), generator="program",
                      request=json.loads(sp.read_text(encoding="utf-8")).get("request"))
            motion_check.begin(cfg, st, prev)
            _set_state(st, "needs_check", seed=seed, candidates=st["pending"])
            _save_auto(cfg, st)
            res.append({"clip": clip, "state": "needs_check", "check_task": st["check_task"]})
            continue
        if not prev.get("candidates"):
            st["reason"] = "候选全部没过硬指标（自动修复也没修好）"
            if rw:
                bad = sorted({i["check"] + "：" + i["detail"] for v in prev.get("rejected_by_hard_check", {}).values() for i in v
                              if i.get("severity") == "error"})
                st.update(seen={}, tried={}, children={}, hard=bad[:8], generator=prev.get("generator"))
                _rewrite(cfg, st, {"best": None, "score": 0.0})
                _save_auto(cfg, st)
                res.append({"clip": clip, "state": st["state"], "critic_task": None, "reason": st["reason"]})
                continue
            _set_state(st, "failed", reason=st["reason"], seed=seed)
            _save_auto(cfg, st)
            res.append({"clip": clip, "state": "failed", "critic_task": None, "reason": st["reason"]})
            continue
        st["pending"] = list(prev["candidates"])
        if rw:
            st.update(category=prev["spec"].get("category"), generator=prev.get("generator"),
                      request=json.loads(sp.read_text(encoding="utf-8")).get("request"))
            rework.begin(cfg, st, st["pending"])
            _set_state(st, "needs_review", seed=seed, candidates=st["pending"])
            _save_auto(cfg, st)
            res.append({"clip": clip, "state": "needs_review", "critic_task": st["review_tasks"]})
            continue
        task = _write_task(cfg, clip, None, 1)
        _set_state(st, "needs_review", seed=seed, candidates=st["pending"])
        _save_auto(cfg, st)
        res.append({"clip": clip, "state": "needs_review", "critic_task": str(task)})
    return res


def _archive(out: Path, attempt: int) -> None:
    d = out / f"attempt{attempt}"
    d.mkdir(exist_ok=True)
    for name in ("check.json", "check_task.md", "candidates", "captures", "rounds", "edits", "preview.json", "rewrite_task.md", "edit_task.md"):
        if (out / name).exists() and not (d / name).exists():
            (out / name).replace(d / name)


def _rewrite(cfg: Config, st: dict[str, Any], info: dict[str, Any]) -> None:
    """自动修法用完了：还有改写次数就等策划改 spec，没有就算失败（记下全程最好的分数）。"""
    tags = sorted({t["tag"] for c in st["seen"] for t in st["seen"][c][-1]["tags"]})
    st["history"].append({"t": _now(), "event": "rewrite", "attempt": st["attempt"], "best": info["best"], "score": info["score"], "tags": tags})
    if info["best"] and info["score"] > ((st.get("best") or {}).get("score") or 0):
        st["best"] = {"candidate": info["best"], "score": info["score"], "attempt": st["attempt"]}
    if st["attempt"] >= rework.MAX_REWRITES:
        b = st.get("best") or {"score": 0.0, "candidate": None}
        st["reason"] = f"改写 {rework.MAX_REWRITES} 次仍没过线，最高 {b['score']:.2f}（{b['candidate']}）"
        return _set_state(st, "failed", reason=st["reason"])
    st["spec_sha"] = _sha(st["spec_path"])
    p = rework.write_rewrite_task(cfg, st)
    if st.get("hard"):
        p.write_text(p.read_text(encoding="utf-8") + "\n## 硬指标没过（这一版一个候选都没截帧）\n" + "\n".join(f"- {x}" for x in st["hard"]) + "\n",
                     encoding="utf-8")
    st["rewrite_task"] = str(p)
    _set_state(st, "needs_rewrite", best=info["best"], score=info["score"])


def _sha(path: str) -> str:
    import hashlib

    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _advance_rework(cfg: Config, st: dict[str, Any]) -> None:
    act, info = rework.advance(cfg, st, MIN_SCORE)
    st.pop("review_error", None)
    if act == "wait":
        st["review_error"] = info["reason"]
    elif act == "review":
        st["pending"] = info["candidates"]
        _set_state(st, "needs_review", candidates=info["candidates"])
    elif act == "edit":
        _set_state(st, "needs_edit", candidates=info["candidates"])
    elif act == "select":
        cid = info["candidate"]
        st["best"] = {"candidate": cid, "score": info["score"], "attempt": st["attempt"]}
        steps._dump(_out(cfg, st["clip"]) / "picked.json", {"clip": st["clip"], "picked": cid, "agent_rank": 1, "note": AUTO_NOTE, "t": _now()})
        _handoff(cfg, st, cid, {**st["seen"][cid][-1], "score": info["score"]})
    else:
        _rewrite(cfg, st, info)
    _save_auto(cfg, st)


def _advance_check(cfg: Config, st: dict[str, Any]) -> dict[str, Any]:
    act, info = motion_check.advance(cfg, st)
    st.pop("check_error", None)
    if act == "restart":
        fixes = st.get("fixes", 0) + 1
        start(cfg, [Path(st["spec_path"])], seed=int(st["seed"]), verbose=False)
        st = _load_auto(cfg, st["clip"])
        st["fixes"] = fixes
    elif act == "wait":
        st["check_error"] = info["reason"]
    elif act == "fail":
        _fail(cfg, st, info["reason"])
    else:
        cid = info["candidate"]
        steps._dump(_out(cfg, st["clip"]) / "picked.json", {"clip": st["clip"], "picked": cid, "agent_rank": None,
                                                            "note": "播放核对后选定，没有评审打分", "t": _now()})
        _handoff(cfg, st, cid, {"score": None, "tags": [], "notes": [x for x in (info["saw"], info.get("why")) if x]})
    _save_auto(cfg, st)
    return st


def _advance_edit(cfg: Config, st: dict[str, Any]) -> None:
    act, info = rework.apply_edits(cfg, st)
    st.pop("edit_error", None)
    if act == "wait":
        st["edit_error"] = info["reason"]
    else:
        st["pending"] = info["candidates"]
        _set_state(st, "needs_review", candidates=info["candidates"])
    _save_auto(cfg, st)


def _fail(cfg: Config, st: dict[str, Any], reason: str) -> None:
    st["reason"] = reason
    _set_state(st, "failed", reason=reason)
    _save_auto(cfg, st)


def _select(cfg: Config, st: dict[str, Any], ranking: list[dict[str, Any]], table: dict[str, Any]) -> None:
    """在没有 repair/reject 标签的候选里取第一名：分数够就 pick + 写 selected.json，否则 failed。"""
    clip = st["clip"]
    out = _out(cfg, clip)
    alive = [r for r in ranking if not _bad_tags(r, table)]
    best = alive[0] if alive else None
    if best is None or best["score"] < MIN_SCORE:
        fb = _fallback(st, table)
        if fb is None:
            if best is None:
                return _fail(cfg, st, "所有候选都被淘汰（评审标签修不好或是 reject）")
            return _fail(cfg, st, f"最高分太低（{best['candidate_id']} {best['score']:.2f} < {MIN_SCORE}）")
        best = {**fb, "notes": list(fb.get("notes", [])) + [FALLBACK_NOTE]}
        st["reviews"][best["candidate_id"]] = best
        cid = best["candidate_id"]
        steps._dump(out / "picked.json", {"clip": clip, "picked": cid, "agent_rank": None,
                                          "note": f"{AUTO_NOTE}；{FALLBACK_NOTE}", "t": _now()})
        st["history"].append({"t": _now(), "event": "fallback_select", "candidate": cid, "score": best["score"]})
    else:
        cid = best["candidate_id"]
        steps.pick(cfg, clip, cid, AUTO_NOTE)
    _handoff(cfg, st, cid, st["reviews"].get(cid, best))
    _save_auto(cfg, st)


def _handoff(cfg: Config, st: dict[str, Any], cid: str, review: dict[str, Any]) -> None:
    from animgen.tools.beats import handoff

    out = _out(cfg, st["clip"])
    state = _load(out / "preview.json")
    cf = out / "candidates" / f"{cid}.json"
    cand = Candidate(**_load(cf))
    sel = handoff(cand, MotionSpec.from_dict(state["spec"]), review, str(cf))
    steps._dump(out / "selected.json", sel)
    st["fallback"] = FALLBACK_NOTE in review.get("notes", [])
    st["selected"] = cid
    st["reason"] = None
    _set_state(st, "needs_vfx", selected=cid, score=review["score"])
    if client_kind(cfg.studio) == "offline":  # 特效要在装了 Studio 的机器上做，out/ 不进 git，另存一份能带走的
        st["carry"] = str(carry.pack(cfg, st, state["spec"], _load(cf), review))


FALLBACK_NOTE = "带标签选定，需近看"


def _fallback(st: dict[str, Any], table: dict[str, Any]) -> dict[str, Any] | None:
    """没有合格的无标签候选时的退路：在评过的所有候选（含已被修复版顶替的）里，找分数 ≥ MIN_SCORE、
    只带 repair 类标签（没有 reject）、而且它所有修复版（id 以 <它>_fix 开头）分数都比它低的，取分数最高的。
    修复越修越差时，原版往往才是最好的。"""
    known = table["tags"]
    revs = st.get("reviews", {})
    ok = []
    for cid, r in revs.items():
        acts = {known.get(t.get("tag"), {}).get("action") for t in r.get("tags", [])}
        if float(r.get("score", 0)) < MIN_SCORE or "reject" in acts:
            continue
        kids = [float(k["score"]) for k_id, k in revs.items() if k_id.startswith(cid + "_fix")]
        if all(x < float(r["score"]) for x in kids):
            ok.append(r)
    return max(ok, key=lambda r: float(r["score"])) if ok else None


def _has_goals(state: dict[str, Any]) -> bool:
    from animgen.tools.pose_goal import has_goals

    return has_goals((state.get("spec") or {}).get("kimodo") or {})


def _vfx_drafted(cfg: Config, st: dict[str, Any]) -> bool:
    """离线写好并完整导出过一次的特效。打分和 marker 实测要 Studio 截图，所以状态留在 needs_vfx，带到 Mac 上接着走。"""
    state = vfx_review.exported(_out(cfg, st["clip"]), st.get("selected"))
    return state is not None and state.get("sync_mode") == "offline"


def _vfx_done(cfg: Config, clip: str, cid: str | None) -> bool:
    out = _out(cfg, clip)
    if not cid or not (out / "export" / f"{clip}.vfx.luau").exists():
        return False
    for p in (cfg.resolve("library_dir") / "vfx_plans" / f"{clip}.json", out / "vfx.json"):
        plan = _load(p)
        if plan and plan.get("candidate") == cid:
            return True
    return False


def _advance_review(cfg: Config, st: dict[str, Any]) -> None:
    from animgen.tools.autofix import load_tag_table

    clip = st["clip"]
    out = _out(cfg, clip)
    state = _load(out / "preview.json", {})
    current = list(state.get("candidates", {}))
    if not current:
        return _fail(cfg, st, "没有剩下的候选")
    merged = _merge_reviews(cfg, st)
    missing = [c for c in current if c not in merged]
    if missing:
        st["waiting_for"] = missing
        _save_auto(cfg, st)
        return
    st.pop("waiting_for", None)
    try:
        ranked = steps.rank(cfg, clip, reviewer="animgen-auto")
    except SystemExit as e:
        st["review_error"] = str(e)
        _save_auto(cfg, st)
        return
    st.pop("review_error", None)
    table = load_tag_table(cfg.resolve("library_dir"))
    tagged = [r["candidate_id"] for r in ranked["ranking"] if _bad_tags(r, table)]
    # 已有不带问题标签、分数够且不低于任何带标签候选的，直接选它，不花时间去修分数更低的
    clean = [float(r["score"]) for r in ranked["ranking"] if r["candidate_id"] not in tagged]
    worth = max((float(r["score"]) for r in ranked["ranking"] if r["candidate_id"] in tagged), default=0.0)
    if tagged and clean and max(clean) >= MIN_SCORE and max(clean) >= worth:
        st["history"].append({"t": _now(), "event": "skip_autofix", "tagged": tagged,
                              "reason": f"已有更高分的无标签候选（{max(clean):.2f} ≥ {worth:.2f}）"})
        tagged = []
    # 目标点写法的动作：局部修复不带原来的关键姿势，修完常常更差（庆祝 0.70 → 0.57），已有过线的就不修
    if tagged and _has_goals(state) and _fallback(st, table):
        st["history"].append({"t": _now(), "event": "skip_autofix", "tagged": tagged, "reason": "目标点写法，已有过线候选，修复会丢掉关键姿势"})
        tagged = []
    if tagged and st["review_round"] < MAX_REVIEW_ROUNDS:
        res = steps.autofix(cfg, clip, verbose=False)
        new = [c for c in res["candidates"] if c not in current]
        st["history"].append({"t": _now(), "event": "autofix", "tagged": tagged, "results": res["results"]})
        if new:
            st["review_round"] += 1
            st["pending"] = new
            _write_task(cfg, clip, new, st["review_round"] + 1)
            _set_state(st, "needs_review", candidates=new)
            _save_auto(cfg, st)
            return
        if not res["candidates"]:
            return _fail(cfg, st, "所有候选都被淘汰（评审标签修不好或是 reject）")
        ranked = steps.rank(cfg, clip, reviewer="animgen-auto")  # 淘汰后重排
    # 及格线由评审分定；过线且分数接近的有两个以上时，谁排第一由匿名两两比较定
    ids = steps.pair_candidates(cfg, clip, MIN_SCORE)
    if ids:
        tasks = steps.make_pairs(cfg, clip, ids)
        st["pairs"] = {"candidates": ids, "tasks": [str(t) for t in tasks]}
        _set_state(st, "needs_pairs", candidates=ids)
        _save_auto(cfg, st)
        return
    _select(cfg, st, ranked["ranking"], table)


def _advance_pairs(cfg: Config, st: dict[str, Any]) -> None:
    from animgen.tools.autofix import load_tag_table

    try:
        ranked = steps.rank_pairs(cfg, st["clip"])
    except ValueError as e:
        st["pairs"]["waiting"] = str(e)
        _save_auto(cfg, st)
        return
    st["pairs"].pop("waiting", None)
    st["history"].append({"t": _now(), "event": "pairwise", **ranked["pairwise"]})
    _select(cfg, st, ranked["ranking"], load_tag_table(cfg.resolve("library_dir")))


def _advance_vfx(cfg: Config, st: dict[str, Any]) -> None:
    out = _out(cfg, st["clip"])
    cid = st["selected"]
    st.pop("vfx_error", None)
    if st["state"] == "needs_vfx_review":
        act, info = vfx_review.advance(cfg, st)
        if act == "wait":
            st["vfx_error"] = info["reason"]
        elif act == "pass":
            _set_state(st, "done", selected=cid, vfx_score=info["score"])
        elif act == "edit":
            _set_state(st, "needs_vfx_edit", vfx_score=info["score"])
        else:
            st["reason"] = f"特效评了 {vfx_review.MAX_ROUNDS} 轮没到 {vfx_review.PASS}，留下最好的第 {info['version']} 版（{info['score']:.2f}）"
            _set_state(st, "vfx_failed", vfx_score=info["score"])
    else:
        state = vfx_review.exported(out, cid)
        if state is None or not _vfx_done(cfg, st["clip"], cid):
            st["vfx_error"] = "vfx.json 还没导出，或改过之后没重新跑 animgen vfx"
        elif st["state"] == "needs_vfx_edit" and vfx_review.seen(out, st, state["plan"]):
            st["vfx_error"] = "vfx.json 和评过的某一版一样，还没改"
        elif st["state"] == "needs_vfx_edit" and vfx_review.how_missing(st):
            st["vfx_error"] = vfx_review.how_missing(st)
        elif not vfx_review.needed(out):
            _set_state(st, "done", selected=cid)
        else:
            vfx_review.begin(cfg, st, state)
            _set_state(st, "needs_vfx_review", round=st["vfx_round"])
    _save_auto(cfg, st)


def _report(cfg: Config, st: dict[str, Any]) -> dict[str, Any]:
    clip = st["clip"]
    out = _out(cfg, clip)
    s = st["state"]
    files: list[str] = []
    checks = None
    if s == "needs_check":
        files = [st["check_task"], st["spec_path"]]
        nxt = (f"按 {st['check_task']} 看图核对：选一版写 check.json，或改 {st['spec_path']}；之后 animgen auto next {clip}" if st["pending"]
               else f"没有版本过硬指标，按 {st['check_task']} 里的错误改 {st['spec_path']}，再 animgen auto next {clip}")
        if st.get("check_error"):
            nxt += f"。现在：{st['check_error']}"
    elif s == "needs_review" and st.get("rework"):
        files = st["review_tasks"]
        nxt = (f"第 {st['round']} 轮：派两个互相独立的评审子代理，各做一份 task（{'、'.join(files)}），"
               f"不要告诉它们哪个是修改版；都写完后 animgen auto next {clip}")
        if st.get("review_error"):
            nxt += f"。现在：{st['review_error']}"
    elif s == "needs_edit":
        files = [st["edit_task"], *(e["file"] for e in st["edits"].values())]
        nxt = f"派 animgen-program-author 子代理按 {st['edit_task']} 改动作程序，改完 animgen auto next {clip}"
        if st.get("edit_error"):
            nxt += f"。现在：{st['edit_error']}"
    elif s == "needs_rewrite":
        files = [st["rewrite_task"], st["spec_path"]]
        who = "animgen-program-author" if st.get("generator") == "program" else "animgen-rework-planner"
        nxt = f"派 {who} 子代理按 {st['rewrite_task']} 改 spec，改完 animgen auto next {clip}（自动换 seed 重新生成）"
    elif s == "needs_review":
        files = [str(out / "critic_task.md"), str(out / "reviews.json")]
        if st.get("review_error"):
            nxt = f"reviews.json 有问题，让 critic 按提示改：{st['review_error']}"
        elif st.get("waiting_for"):
            nxt = f"派 animgen-critic 子代理按 critic_task.md 评审 {len(st['waiting_for'])} 个候选，写完后 animgen auto next {clip}"
        else:
            nxt = f"派 animgen-critic 子代理按 critic_task.md 评审，写完后 animgen auto next {clip}"
    elif s == "needs_pairs":
        files = st["pairs"]["tasks"]
        nxt = (f"派两个没看过这批候选的子代理，各做一份 task.md（不要给它们看评审分和 key.json），"
               f"都写完 votes.json 后 animgen auto next {clip}")
        if st["pairs"].get("waiting"):
            nxt += f"。现在还差：{st['pairs']['waiting']}"
    elif s == "needs_vfx" and client_kind(cfg.studio) == "offline":
        files = [st.get("carry") or str(out / "selected.json")]
        plan = cfg.resolve("library_dir") / "vfx_plans" / f"{clip}.json"
        if _vfx_drafted(cfg, st):
            files.append(str(plan))
            nxt = (f"特效已离线写好，打分和 marker 实测要 Studio。把 {files[0]} 和 {plan} 提交进 git，在装了 Studio 的 Mac 上 "
                   f"animgen auto resume {Path(files[0]).name}，再 animgen vfx {clip}（自动用这份计划）、animgen auto next {clip}")
        else:
            nxt = (f"动作已选定（{st['selected']}）。animgen vfx-auto {clip} 出 marker 草稿，派 animgen-vfx-author 子代理用离线预览写特效"
                   f"（animgen vfx {clip} --draft，满意后不带 --draft 跑一次），之后 animgen auto status {clip}")
    elif s == "needs_vfx":
        files = [str(out / "selected.json"), str(out / "picked.json")]
        nxt = (f"配特效：animgen vfx-auto {clip}，按 animgen-vfx 审草稿（candidate={st['selected']}），"
               f"Mac 上再 animgen vfx {clip} 导出；之后 animgen auto next {clip}")
        if vfx_review.enabled(cfg):
            nxt = (f"配特效：animgen vfx-auto {clip} 出 marker 和程序化修饰草稿，派 animgen-vfx-author 子代理写特效程序并导出"
                   f"（candidate={st['selected']}），之后 animgen auto next {clip}")
            if st.get("vfx_error"):
                nxt += f"。现在：{st['vfx_error']}"
    elif s == "needs_vfx_review":
        files = st["vfx_tasks"]
        nxt = f"派两个互相独立的 animgen-vfx-judge 子代理，各做一份 task（{'、'.join(files)}），都写完后 animgen auto next {clip}"
        if st.get("vfx_error"):
            nxt += f"。现在：{st['vfx_error']}"
    elif s == "needs_vfx_edit":
        files = [st["vfx_edit_task"], str(out / "vfx.json")]
        nxt = f"派 animgen-vfx-author 子代理按 {st['vfx_edit_task']} 改特效并重新导出，之后 animgen auto next {clip}"
        if st.get("vfx_error"):
            nxt += f"。现在：{st['vfx_error']}"
    elif s == "vfx_failed":
        files = [str(out / "export" / f"{clip}.vfx.luau"), str(out / "vfx" / "sheet.png")]
        nxt = f"动作已选定、特效没过线（{st.get('reason')}），如实汇报，不算完成"
    elif s == "done":
        files = [str(out / "export" / f"{clip}.vfx.luau"), str(out / "selected.json")]
        from animgen.tools.delivery import inspect_export

        fallback = st.get("fallback", FALLBACK_NOTE in st.get("reviews", {}).get(st["selected"], {}).get("notes", []))
        checks = inspect_export(out, cfg.resolve("library_dir"), clip, st["selected"], fallback)
        if checks["files"] != "current":
            nxt = "旧导出或文件有变化，重新导出后复核"
        elif checks["marker_check"] in ("edit_passed", "edit_and_playtest_passed"):
            nxt = "按记录的测试范围汇报 marker 同步，画面需另行评审"
        else:
            nxt = "仅完成导出，请核查 marker_check 及实际播放"
        if fallback:
            nxt += "。选定的候选仍有缺陷标签，需人工近看"
    elif s == "failed":
        files = [st.get("spec_path") or ""]
        nxt = (f"失败（{st.get('reason')}）：改写 spec 的说法和 variants，换 seed 重新 animgen auto start"
               f"（已重来 {st.get('attempt', 0)} 次，最多 2 次）")
    else:
        nxt = f"状态 {s}：重新运行 animgen auto start {st.get('spec_path')}"
    return {"clip": clip, "state": s, "review_round": st.get("review_round", 0), "selected": st.get("selected"),
            "reason": st.get("reason"), "next_action": nxt, "files": files, "checks": checks}


def resume(cfg: Config, files: list[Path]) -> list[dict[str, Any]]:
    """接着做别的机器上选定的动作：用本机的 Studio 重新截帧，放好 out/<clip>/，状态回到 needs_vfx。"""
    res = []
    for f in files:
        st, review = carry.unpack(cfg, f)
        _handoff(cfg, st, st["selected"], review)
        _save_auto(cfg, st)
        rep = _report(cfg, st)
        sheet = _load(_out(cfg, st["clip"]) / "preview.json")["candidates"][st["selected"]]["sheet"]
        rep["files"].append(sheet)
        rep["next_action"] = f"先看本机截的联系表 {sheet}，和选定时的动作一致、没有明显的坏再往下。" + rep["next_action"]
        res.append(rep)
    return res


def advance(cfg: Config, clips: list[str]) -> list[dict[str, Any]]:
    """推进每个 clip 一步（可以反复运行，结果不变）：
    needs_review 且评审覆盖了全部当前候选 → rank → 有 repair/reject 标签且没满 3 轮就 autofix（有新候选回到
    needs_review，只评审新的）→ 否则攻击类有 2 个以上过线且分数接近就
    needs_pairs（等匿名两两比较）→ 取第一名（低于 MIN_SCORE 算失败）→ needs_vfx；needs_vfx 且特效已导出 → done。"""
    res = []
    for clip in clips:
        st = _load_auto(cfg, clip)
        if st is None:
            res.append({"clip": clip, "state": None, "next_action": f"没有 out/{clip}/auto.json，先 animgen auto start",
                        "files": []})
            continue
        if st["state"] == "needs_rewrite":
            if _sha(st["spec_path"]) != st["spec_sha"]:
                start(cfg, [Path(st["spec_path"])], seed=int(st["seed"]) + 1, verbose=False)
                st = _load_auto(cfg, clip)
        elif st["state"] == "needs_check":
            st = _advance_check(cfg, st)
        elif st["state"] == "needs_edit":
            _advance_edit(cfg, st)
        elif st["state"] == "needs_review" and st.get("rework"):
            _advance_rework(cfg, st)
        elif st["state"] == "needs_review":
            _advance_review(cfg, st)
        elif st["state"] == "needs_pairs":
            _advance_pairs(cfg, st)
        if st["state"] in ("needs_vfx", "needs_vfx_edit") and _vfx_drafted(cfg, st):  # 离线图只给作者看，不拿来过关
            st["vfx_error"] = f"这份导出来自离线预览，打分前要在装了 Studio 的机器上重新 animgen vfx {clip}"
            _save_auto(cfg, st)
        elif vfx_review.enabled(cfg) and st["state"] in ("needs_vfx", "needs_vfx_review", "needs_vfx_edit"):
            _advance_vfx(cfg, st)
        elif st["state"] == "needs_vfx" and _vfx_done(cfg, clip, st.get("selected")):
            _set_state(st, "done", selected=st["selected"])
            _save_auto(cfg, st)
        res.append(_report(cfg, st))
    return res


def status(cfg: Config, clips: list[str] | None = None) -> list[dict[str, Any]]:
    """列出 out/*/auto.json（或指定的 clip）的状态和下一步。"""
    root = cfg.resolve("out_dir")
    if clips is None:
        clips = sorted(p.parent.name for p in root.glob("*/auto.json"))
    out = []
    for clip in clips:
        st = _load_auto(cfg, clip)
        out.append(_report(cfg, st) if st else {"clip": clip, "state": None, "next_action": "没有 auto.json",
                                                 "files": []})
    return out
