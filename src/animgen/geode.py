"""原生晶石台试验。默认只写本地文件，实拍仅在未发布的测试场景中短暂挂载。"""
from __future__ import annotations

import json
import math
import uuid
from pathlib import Path

from animgen.config import Config, REPO_ROOT
from animgen.geode_place import write_place
from animgen.steps import _to_luau
from animgen.tools.studio import MCPStudio, client_kind

ELEMENTS = ("neutral", "fire", "water", "earth", "air", "lightning", "ice")
EXAMPLE = REPO_ROOT / "library/props/geode.json"


def _keys(data, fields, path):
    if not isinstance(data, dict):
        raise ValueError(f"{path} 应为对象")
    for key in sorted(set(data) ^ set(fields)):
        raise ValueError(f"{path}.{key} " + ("未知字段" if key in data else "缺失字段"))


def _number(value, low, high, path):
    if type(value) not in (int, float) or not low <= value <= high:
        raise ValueError(f"{path} 需要 [{low}, {high}] 内的数值")
    return value


def solve(spec: dict) -> dict:
    """计算侧晶包围球与主晶保留柱的净距。只接受交替两层可闭合的偶数环。"""
    _keys(spec, ("element", "core_radius", "orbit"), "prop")
    if spec["element"] not in ELEMENTS:
        raise ValueError("prop.element 需要 " + "/".join(ELEMENTS))
    orbit = spec["orbit"]
    _keys(orbit, ("count", "bound_radius", "stagger"), "prop.orbit")
    n = orbit["count"]
    if type(n) is not int or n % 2 or not 6 <= n <= 16:
        raise ValueError("prop.orbit.count 需要 6 至 16 的偶数")
    c = _number(spec["core_radius"], .3, .6, "prop.core_radius")
    r = _number(orbit["bound_radius"], .12, .24, "prop.orbit.bound_radius")
    h = _number(orbit["stagger"], 0, .2, "prop.orbit.stagger")
    clearance = .04
    s = 2*r + clearance
    limits = {"core": c + r + clearance,
              "adjacent": math.sqrt(max(0, s*s - h*h)) / (2*math.sin(math.pi/n)),
              "same_level": s / (2*math.sin(2*math.pi/n))}
    low, high = max(limits.values()), 1.02-r
    if low > high + 1e-10:
        raise ValueError(f"prop.orbit 无解，{max(limits, key=limits.get)} 要求 R ≥ {low:.4f}，"
                         f"外沿要求 R ≤ {high:.4f}，空间差 {low-high:.4f} stud")
    radius = (low + high)/2
    return {**spec, "solve": {"min": low, "max": high, "radius": radius, "clearance": clearance},
            "centers": [[radius*math.sin(i*math.tau/n), 2.61 + (i%2)*h, radius*math.cos(i*math.tau/n)]
                        for i in range(n)]}


def _source(layout: dict) -> str:
    elements = MCPStudio._inline_file(REPO_ROOT / "library/vfx_templates/Elements.luau")
    return (f"local Geode = {MCPStudio._module('Geode')}\n"
            f"local elements = {elements}\nlocal spec = {_to_luau(layout)}\n")


def _capture(cfg: Config, layout: dict, out: Path) -> dict:
    if client_kind(cfg.studio) != "mcp" or not cfg.studio.get("studio_name"):
        raise ValueError("实拍需指定 studio.client = mcp 和测试副本 studio_name")
    mcp = MCPStudio({**cfg.studio, "allowed_place_ids": []}).mcp
    name = "Geode_" + uuid.uuid4().hex
    guard = ("assert(game.PlaceId == 0 and not game:GetService('RunService'):IsRunning())\n"
             "assert(workspace:FindFirstChild('AnimgenTestRigs'), 'use animgen_test.rbxl')\n")
    cleanup = guard + f"local old = workspace:FindFirstChild('{name}') if old then old:Destroy() end\n"
    try:
        src = guard + _source(layout)
        checks = (REPO_ROOT / "studio/src/GeodeCheck.luau").read_text()
        count = 8 if layout["orbit"]["count"] != 8 else 6
        revision = solve({"element": layout["element"], "core_radius": layout["core_radius"],
                          "orbit": {**layout["orbit"], "count": count}})
        result = json.loads(mcp.luau(src + f"local revision = {_to_luau(revision)}\n" + checks))
        for state, t in (("closed", 0), ("open", 1.55)):
            code = cleanup + _source(layout) + f"""
local hit = assert(workspace:Raycast(Vector3.new(60, 30, 50), Vector3.new(0, -100, 0)))
local demo = Geode.build(spec, elements, CFrame.new(hit.Position))
demo:begin()
demo:advance({t})
demo.model.Name = '{name}'
demo.model.Parent = workspace
task.wait(0.12)
return tostring(hit.Position.Y)
"""
            y = float(mcp.luau(code))
            mcp.screenshot(out / f"{state}.png", name + state, [62.2, y+3.85, 45.9], [60, y+1.95, 50])
        return result
    finally:
        try:
            mcp.luau(cleanup + "return 'ok'")
        finally:
            mcp.close()


def export(cfg: Config, path: Path, studio: bool = False, hand: str = "Right") -> dict:
    if hand not in ("Right", "Left"):
        raise ValueError("hand 需要 Right 或 Left")
    layout = solve(json.loads(path.read_text(encoding="utf-8")))
    out = cfg.resolve("out_dir") / "geode"
    out.mkdir(parents=True, exist_ok=True)
    server = """-- 在未发布的空 Baseplate 上作为 ServerScriptService 下的 Script 运行
assert(game.PlaceId == 0 and game:GetService('RunService'):IsStudio(), 'test place only')
""" + _source(layout) + f"""
local hit = assert(workspace:Raycast(Vector3.new(0, 30, -10), Vector3.new(0, -100, 0)))
-- 玩家从原点向 -Z 靠近，按钮朝向出生点。
local demo = Geode.build(spec, elements, CFrame.new(hit.Position + Vector3.new(0,1.1,0))*CFrame.Angles(0, math.pi, 0))
demo.model:SetAttribute("Hand", "{hand}")
demo.model.Parent = workspace
demo:bind()
"""
    (out / "demo.server.luau").write_text(server, encoding="utf-8")
    result = {"output": str(out), "layout": layout, "studio": None, "hand": hand,
              "playable": write_place(out, server, layout["element"])}
    report = out / "report.json"
    report.write_text(json.dumps(result, indent=2))
    if studio:
        result["studio"] = _capture(cfg, layout, out)
        report.write_text(json.dumps(result, indent=2))
    return result
