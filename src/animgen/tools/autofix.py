"""自动修复循环：错误标签 → 局部修复 → 硬指标复查，最多 max_rounds 轮，修不好就淘汰。

标签表在 library/rubric/error_tags.json（固定表，评审只能从里面选；参考 ArtiMo，arXiv 2608.20699）。
标签来源：硬指标（自动，每轮复查都会重新算）和评审（看图，只在第一轮用；修复后的画面要评审重新看）。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from animgen.datatypes import Candidate, CheckResult, MotionSpec
from animgen.tools.timeline import retimed


def load_tag_table(library_dir: Path) -> dict[str, Any]:
    return json.loads((library_dir / "rubric" / "error_tags.json").read_text(encoding="utf-8"))


def tags_from_check(chk: CheckResult, include_warn: bool = False) -> list[dict[str, Any]]:
    """硬指标问题 → 标签。warn 默认不算（自动识别的接触段、离 idle 远这类只是提醒）。"""
    out = []
    for i in chk.issues:
        if i.severity == "error" or include_warn:
            out.append({"tag": i.check, "frames": list(i.frames), "note": i.detail, "source": "auto"})
    return out


def validate_tags(tags: list[dict[str, Any]], table: dict[str, Any]) -> list[str]:
    known = table["tags"]
    return [f"未知标签 {t.get('tag')!r}（只能用 library/rubric/error_tags.json 里的）" for t in tags if t.get("tag") not in known]


def plan_repair(tags: list[dict[str, Any]], table: dict[str, Any], n_frames: int) -> dict[str, Any]:
    """按标签决定这一轮做什么：local / reject / repair（合并成一个帧段，补到至少 min_len 帧）/ ok。"""
    known = table["tags"]
    acts = [(t, known[t["tag"]]) for t in tags if t.get("tag") in known]
    active = [(t, k) for t, k in acts if k["action"] != "ignore"]
    if len(active) == 1:
        tag, rule = active[0]
        if rule.get("local_tool") and "event" in tag and tag.get("source") != "auto":
            return {"action": "local", "tool": rule["local_tool"], "tag": tag}
    rejects = [t for t, k in acts if k["action"] == "reject"]
    if rejects:
        return {"action": "reject", "because": [t["tag"] for t in rejects]}
    reps = [(t, k) for t, k in acts if k["action"] == "repair"]
    if not reps:
        return {"action": "ok"}
    lo, hi = n_frames - 1, 0
    for t, _ in reps:
        fr = t.get("frames") or [0, n_frames - 1]
        lo, hi = min(lo, min(fr)), max(hi, max(fr))
    need = min(int(table.get("min_len", 50)), n_frames)
    if hi - lo + 1 < need:  # 段太短模型会重出原样：以问题为中心补到 need 帧
        c = (lo + hi) // 2
        lo = max(0, min(c - need // 2, n_frames - need))
        hi = lo + need - 1
    hints = []
    for _, k in reps:
        h = k.get("prompt_hint")
        if h and h not in hints:
            hints.append(h)
    return {"action": "repair", "frames": [lo, hi], "tags": sorted({t["tag"] for t, _ in reps}), "hints": hints}


def to_source_frames(cand: Candidate, frames: list[int]) -> list[int]:
    """候选的帧号 → 生成器原样本的帧号。conform 会裁剪、变速，循环动作还会只取一个周期（meta["src_window"]），
    局部修复是在原样本上做的，帧段要换算回去。没有 src_window（老候选）时原样返回。"""
    w = cand.meta.get("src_window")
    if not w or cand.frames < 2:
        return list(frames)
    s0, s1 = float(w[0]), float(w[1])
    k = (s1 - s0) / (cand.frames - 1)
    lim = int(cand.meta.get("src_frames") or 10 ** 9) - 1
    return [max(0, min(lim, round(s0 + f * k))) for f in frames]


def autofix(cand: Candidate, spec: MotionSpec, gen, check_fn, conform_fn, table: dict[str, Any],
            critic_tags: list[dict[str, Any]] | None = None, include_warn: bool = False,
            max_rounds: int | None = None, say=print, contact_height: float = .08) -> tuple[Candidate | None, dict[str, Any]]:
    """对一个候选跑修复循环。check_fn(cand) -> CheckResult；conform_fn(cand) -> Candidate。
    返回 (最终候选或 None（淘汰）, 日志)。日志 status：passed（没问题）/ fixed / needs_review（修过，评审标签要重看）/
    rejected / gave_up（修满轮数还不过）/ error。"""
    max_rounds = int(max_rounds or table.get("max_rounds", 3))
    log: dict[str, Any] = {"candidate": cand.id, "rounds": []}
    cur = cand
    chk = check_fn(cur)
    tags = tags_from_check(chk, include_warn) + list(critic_tags or [])
    base_prompt = cand.meta.get("kimodo_prompt") or (spec.kimodo or {}).get("prompt", "")
    for rnd in range(max_rounds + 1):
        plan = plan_repair(tags, table, cur.frames)
        if plan["action"] == "ok":
            log["status"] = "passed" if rnd == 0 else ("needs_review" if critic_tags else "fixed")
            log["final"] = cur.id
            return cur, log
        if plan["action"] == "reject":
            log["status"] = "rejected"
            log["because"] = plan["because"]
            return None, log
        if rnd == max_rounds:
            break
        if plan["action"] == "local":
            from animgen.tools.tempo import repair

            fixed, report = repair(cur, spec, plan["tag"], plan["tool"], chk, check_fn, contact_height)
            log["rounds"].append({"round": rnd + 1, "tags": [plan["tag"]["tag"]], **report})
            if fixed is None:
                log.update(status="rejected", because=[report["reason"]])
                return None, log
            log.update(status="needs_review", final=fixed.id)
            return fixed, log
        if retimed(cur):
            log.update(status="rejected", because=["源动作与重排后的帧号不同，请从原候选重修"])
            return None, log
        prompt = (base_prompt.rstrip() + " " + " ".join(plan["hints"])).strip()
        say(f"{cur.id} 第 {rnd + 1} 轮：{plan['tags']} → 修复第 {plan['frames'][0]}–{plan['frames'][1]} 帧")
        rspec = MotionSpec.from_dict({**spec.to_dict(), "kimodo": {**(spec.kimodo or {}), "repair_prompt": prompt}})
        try:
            fixed = gen.repair(cur, to_source_frames(cur, plan["frames"]), rspec)
        except Exception as e:  # noqa: BLE001  生成失败也记进日志，不中断整批
            log["status"] = "error"
            log["error"] = str(e)
            return None, log
        fixed = conform_fn(fixed)
        chk = check_fn(fixed)
        new_tags = tags_from_check(chk, include_warn)
        log["rounds"].append({"round": rnd + 1, "tags": plan["tags"], "frames": plan["frames"], "prompt": prompt,
                              "result": fixed.id, "remaining": [t["tag"] for t in new_tags]})
        cur, tags = fixed, new_tags  # 评审标签只用一轮：修复后的画面要重新看
    log["status"] = "gave_up"
    log["remaining"] = [t["tag"] for t in tags]
    return None, log
