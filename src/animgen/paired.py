"""Aggregate a predeclared, fully paired tool study. No model or engine invocation."""
from __future__ import annotations

import json
import math
from pathlib import Path
from statistics import mean

ARMS = ("baseline", "tools")
STATUSES = ("pass", "fail", "timeout")
METRICS = ("success", "elapsed_s", "tokens", "human_s")


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _name(value):
    return isinstance(value, str) and value.strip() == value and bool(value)


def _unique_fields(pairs):
    result = dict(pairs)
    _require(len(result) == len(pairs), "实验 JSON 含重复字段")
    return result


def _number(value):
    return type(value) is int or (type(value) is float and math.isfinite(value))


def _arm(data, arm, planned):
    _require(isinstance(data, dict), f"缺少实验组 {arm}")
    settings = {k: data.get(k) for k in ("model", "conditions", "budget_s", "budget_tokens")}
    _require(_name(settings["model"]) and _name(settings["conditions"]), f"{arm} 缺少模型或实验条件")
    _require(_number(settings["budget_s"]) and settings["budget_s"] > 0, f"{arm} budget_s 无效")
    _require(type(settings["budget_tokens"]) is int and settings["budget_tokens"] > 0,
             f"{arm} budget_tokens 无效")
    _require(isinstance(data.get("runs"), list), f"{arm} 需要 runs 数组")
    records = {}
    for i, row in enumerate(data["runs"]):
        tag = f"{arm}.runs[{i}]"
        _require(isinstance(row, dict) and _name(row.get("task")) and type(row.get("seed")) is int,
                 f"{tag} 需要 task 和整数 seed")
        key = row["task"], row["seed"]
        _require(key in planned and key not in records, f"{tag} 未声明或重复的任务 {key}")
        _require(row.get("status") in STATUSES, f"{tag} 需要 pass / fail / timeout")
        _require(not (set(row) - {"task", "seed", "status", "elapsed_s", "tokens", "human_s", "evidence"}),
                 f"{tag} 含未知字段，模型和预算只在组级声明")
        for k in ("elapsed_s", "tokens", "human_s"):
            v = row.get(k)
            if v is not None:
                _require(_number(v) and v >= 0 and (k != "tokens" or type(v) is int), f"{tag} {k} 无效")
        if row["status"] == "pass":
            for k, limit in (("elapsed_s", "budget_s"), ("tokens", "budget_tokens")):
                _require(row.get(k) is None or row[k] <= settings[limit], f"{tag} {k} 超预算不能记为通过")
        records[key] = {**row, "success": int(row["status"] == "pass")}
    return settings, records


def _metrics(keys, records):
    """Report only fully observed paired means. Never silently drop a timed-out task."""
    result = {}
    for metric in METRICS:
        observed = [k for k in keys if all(records[a].get(k, {}).get(metric) is not None for a in ARMS)]
        values = {a: mean(records[a][k][metric] for k in keys) if len(observed) == len(keys) else None
                  for a in ARMS}
        result[metric] = {"observed_pairs": len(observed), **values,
                          "delta": values["tools"] - values["baseline"] if values["tools"] is not None else None}
    return result


def compare(path: Path, *, verify_pass=None) -> dict:
    study = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_fields)
    _require(isinstance(study, dict) and type(study.get("version")) is int and study["version"] == 1,
             "需要 version 1 的配对实验")
    tasks, seeds = study.get("tasks"), study.get("seeds")
    _require(isinstance(tasks, list) and tasks and all(map(_name, tasks)) and len(set(tasks)) == len(tasks),
             "tasks 应为非空、无重复的任务名数组")
    _require(isinstance(seeds, list) and seeds and all(type(s) is int for s in seeds)
             and len(set(seeds)) == len(seeds), "seeds 应为非空、无重复的整数数组")
    planned = [(task, seed) for task in tasks for seed in seeds]
    settings, records = {}, {}
    for arm in ARMS:
        settings[arm], records[arm] = _arm(study.get(arm), arm, set(planned))
    _require(settings["baseline"] == settings["tools"], "两组的模型、条件或预算不一致")
    # Re-score successful submissions only when a task-specific verifier is supplied.
    # Failed or timed-out runs may not have produced a usable artifact.
    evidence = []
    wins = losses = 0
    for key in planned:
        for arm in ARMS:
            row = records[arm].get(key)
            if verify_pass and row and row["success"]:
                if row.get("elapsed_s") is None or row.get("tokens") is None:
                    raise ValueError(f"{arm} {key} 缺少预算用量，无法验证通过记录")
                proof = verify_pass(key[0], row.get("evidence"))
                evidence.append({"arm": arm, "task": key[0], "seed": key[1], "sha256": proof})
        if all(key in records[a] for a in ARMS):
            delta = records["tools"][key]["success"] - records["baseline"][key]["success"]
            wins += delta > 0
            losses += delta < 0
    missing = [{"task": task, "seed": seed, "arm": arm}
               for task, seed in planned for arm in ARMS if (task, seed) not in records[arm]]
    counts = {a: {s: sum(r["status"] == s for r in records[a].values()) for s in STATUSES} for a in ARMS}
    return {"version": 1, "complete": not missing, "missing": missing, "settings": settings["baseline"],
            "verified_passes": evidence if verify_pass else None,
            "changed_outcomes": None if missing else {"gained": wins, "lost": losses,
                                                       "unchanged": len(planned)-wins-losses},
            "planned_pairs": len(planned), "counts": counts, "summary": _metrics(planned, records),
            "tasks": {t: _metrics([(t, s) for s in seeds], records) for t in tasks}}
