"""特效配方：把“动作节点 → 一组分层特效”存成可复用的 JSON（library/vfx_recipes/<名字>.json），
vfx.json 里写 {"marker": "peak", "recipe": "peak", "attach": "$hands", "intensity": 1.2} 就能套用。
animgen vfx 读计划时先展开配方，导出和运行时只看到普通的模板条目。

配方格式：
  {"beat": "适用的动作节点", "note": "设计意图", "default_attach": "RightHand" | "$hands" | "$feet",
   "effects": [{"template": ..., "attach": "$attach" | 部件名（省略 = HumanoidRootPart）, "params": {...},
                "delay": 秒, "min_quality": 0..1}]}
套用时可覆盖：attach（替换 "$attach"）、intensity（乘到每个效果的 params.intensity）、
params（{模板名: {参数: 值}}，覆盖配方里同名模板的参数）、delay（整组往后错开）、skip（不要的模板名列表）。
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from animgen.fx_program import compile_layers

GROUPS = {"$hands": ["LeftHand", "RightHand"], "$feet": ["LeftFoot", "RightFoot"]}


def list_recipes(recipe_dir: Path) -> dict[str, dict[str, Any]]:
    if not recipe_dir.exists():
        return {}
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(recipe_dir.glob("*.json"))}


def _targets(attach: Any) -> list[str | None]:
    if attach is None:
        return [None]
    items = attach if isinstance(attach, list) else [attach]
    out: list[str | None] = []
    for a in items:
        out += GROUPS.get(a, [a])
    return out


def expand(plan: dict[str, Any], recipe_dir: Path) -> tuple[dict[str, Any], list[str]]:
    """返回 (展开后的计划, 错误)。没有 recipe 字段的条目原样保留，特效程序（layers）编译成模板条目。"""
    plan, layer_errs = compile_layers(plan)
    recipes = list_recipes(recipe_dir)
    errs: list[str] = [*layer_errs]
    effects: list[dict[str, Any]] = []
    for e in plan.get("effects", []):
        name = e.get("recipe")
        if not name:
            effects.append(e)
            continue
        r = recipes.get(name)
        if r is None:
            errs.append(f"没有特效配方 {name}（有：{sorted(recipes)}）")
            continue
        attach = e.get("attach", r.get("default_attach"))
        overrides = e.get("params", {})
        skip = set(e.get("skip", []))
        for item in r["effects"]:
            if item["template"] in skip:
                continue
            raw = item.get("attach")
            targets = _targets(attach) if raw == "$attach" else _targets(raw)
            for t in targets:
                x = copy.deepcopy(item)
                x["marker"] = e["marker"]
                x["recipe"] = name
                if t is None:
                    x.pop("attach", None)
                else:
                    x["attach"] = t
                params = {**x.get("params", {}), **overrides.get(item["template"], {})}
                if "intensity" in e:
                    params["intensity"] = round(params.get("intensity", 1) * float(e["intensity"]), 3)
                x["params"] = params
                d = float(x.get("delay", 0)) + float(e.get("delay", 0))
                if d:
                    x["delay"] = round(d, 3)
                effects.append(x)
    return {**plan, "effects": effects}, errs
