"""Evaluate state snapshots, without executing code from either the log or the spec."""
from __future__ import annotations

import math


def _number(v):
    return type(v) is int or (type(v) is float and math.isfinite(v))


def _matches(actual, expected):
    if isinstance(expected, dict):
        if (not expected or set(expected) - {"min", "max"} or not all(map(_number, expected.values()))
                or expected.get("min", -math.inf) > expected.get("max", math.inf)):
            raise ValueError(f"Invalid interval {expected}")
        return _number(actual) and expected.get("min", -math.inf) <= actual <= expected.get("max", math.inf)
    if _number(expected):
        return _number(actual) and expected == actual
    if type(expected) not in (bool, str):
        raise ValueError(f"Invalid comparison {expected}")
    return type(actual) is type(expected) and actual == expected


def evaluate_trace(task, log):
    if (not isinstance(task, dict) or set(task) - {"id", "checkpoints", "inputs", "format"}
            or not isinstance(task.get("id"), str) or task.get("format") not in ("steps", "named")
            or not isinstance(task.get("checkpoints"), list) or not task["checkpoints"]):
        raise ValueError("Invalid trace_v1 task")
    if not isinstance(log, dict):
        raise ValueError("Expected a JSON object for the trace")
    failures, checks = [], 0
    if log.get("pass") is not True or "error" in log or "stop_error" in log:
        failures.append("recording incomplete or failed")
    if "inputs" in task:
        if not isinstance(task["inputs"], list) or not all(isinstance(k, str) for k in task["inputs"]):
            raise ValueError("Expected a sequence of input keys")
        inputs = log.get("inputs", [])
        if (not isinstance(inputs, list) or not all(isinstance(row, dict) for row in inputs)
                or [r.get("key") for r in inputs] != task["inputs"]):
            failures.append("input sequence mismatch")
    named = task["format"] == "named"
    steps = log.get("steps", [])
    if not named:
        if not isinstance(steps, list) or not all(isinstance(s, dict) for s in steps):
            raise ValueError("Invalid steps")
        last = 0
        for row in steps:
            if not _number(row.get("t")) or row["t"] < last:
                failures.append("missing or out-of-order timestamp")
                break
            last = row["t"]
    cursor = 0
    for point in task["checkpoints"]:
        if (not isinstance(point, dict) or set(point) != {"name", "expect"}
                or not isinstance(point["name"], str) or not isinstance(point["expect"], dict)
                or not point["expect"]):
            raise ValueError(f"Invalid checkpoint {point}")
        name = point["name"]
        if named:
            state = log.get(name)
        else:
            index = next((i for i in range(cursor, len(steps)) if steps[i].get("name") == name), None)
            state = None
            if index is not None:
                cursor = index+1
                state = steps[index].get("state", steps[index])
        for path, expected in point["expect"].items():
            actual = state
            for key in path.split("."):
                actual = actual.get(key) if isinstance(actual, dict) else None
            checks += 1
            if not _matches(actual, expected):
                failures.append(f"{name}.{path}: expected {expected}, got {actual}")
    return {"task": task["id"], "pass": not failures, "checks": checks, "failures": failures}
