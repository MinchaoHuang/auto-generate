"""把仓库已有动作和模板打包到一个不依赖已发布资源的本地测试场景。"""
from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from pathlib import Path

from animgen.config import REPO_ROOT
from animgen.datatypes import MotionSpec
from animgen.studio_place import empty_place, instance
from animgen.steps import _to_luau, validate_vfx_plan
from animgen.tools.generators import KimodoGenerator
from animgen.tools.hard_check import load_pose
from animgen.tools.motion_ops import conform
from animgen.tools.studio import LUAU_DIR, MCPStudio
from animgen.vfx_recipes import expand

LIB = REPO_ROOT / "library"
CHEER = "batch1_geode_rare_cheer"
TEMPLATES = ("highlight", "particle_burst")


def celebration() -> tuple[dict, dict]:
    """按已选定的 ID 读取版本库中的 run，绝不提交生成任务，也不读易过期的 out/。"""
    spec = MotionSpec.from_dict(json.loads((LIB / f"specs/{CHEER}.json").read_text()))
    plan, errors = expand(json.loads((LIB / f"vfx_plans/{CHEER}.json").read_text()), LIB / "vfx_recipes")
    plan["effects"] = [effect for effect in plan["effects"] if effect["template"] in TEMPLATES]
    errors += validate_vfx_plan(plan, spec.frames, list(TEMPLATES))
    if errors:
        raise ValueError(str(errors))
    raw = next((c for c in KimodoGenerator().generate(spec, spec.n_candidates, 0) if c.id == plan["candidate"]), None)
    if raw is None:
        raise ValueError(f"未找到庆祝动作 {plan['candidate']}")
    poses = {}
    for key, name in (("start", spec.start_pose), ("end", spec.end_pose)):
        if name:
            poses[key], poses[key+"_root"] = load_pose(LIB, name, with_root=True)
    c = conform(raw, spec, poses)
    clip = {"id": c.id, "frames": c.frames, "fps": c.fps, "loop": False, "priority": "Action",
            "markers": plan["markers"], "rotations": c.rotations, "root": c.root}
    return clip, {key: plan[key] for key in ("effects", "procedural")}


def client_source(element: str, clip: dict, plan: dict) -> str:
    def template(name):
        return MCPStudio._inline_file(LIB / f"vfx_templates/{name}.luau")

    payload = json.dumps(clip, separators=(",", ":"), allow_nan=False)
    return "\n".join([
        "assert(game.PlaceId == 0 and game:GetService('RunService'):IsStudio(), 'test place only')",
        f"local element = {_to_luau(element)}",
        f"local clip = game:GetService('HttpService'):JSONDecode([==[{payload}]==])",
        f"local plan = {_to_luau(plan)}",
        f"local __R15Hierarchy = {MCPStudio._module('R15Hierarchy')}",
        f"local buildSequence = {MCPStudio._module('BuildKeyframeSequence')}",
        f"local layers = {MCPStudio._module('ProceduralLayers')}",
        f"local vfx = {MCPStudio._module('VfxRuntime')}",
        f"local elements = {template('Elements')}",
        f"local fxKit = {template('FxKit')}",
        "local templates = {}",
        *(f"templates.{name} = {template(name)}" for name in TEMPLATES),
        (LUAU_DIR / "GeodeClient.luau").read_text(),
    ])


def write_place(out: Path, server: str, element: str) -> dict:
    clip, plan = celebration()
    client = client_source(element, clip, plan)
    stage = (LUAU_DIR / "GeodeStage.luau").read_text()
    root = empty_place((30, 1, 30), (0, -.5, -10), (-.8, .05, -4.9))
    service = instance(root, "ServerScriptService")
    instance(service, "Script", "GeodeDemo", server)
    instance(service, "Script", "GeodeStage", "assert(game.PlaceId == 0 and game:GetService('RunService'):IsStudio())\n" + stage)
    players = instance(instance(root, "StarterPlayer"), "StarterPlayerScripts")
    instance(players, "LocalScript", "GeodeClient", client)
    path = out / "GeodeLab.rbxlx"
    ET.ElementTree(root).write(path, encoding="utf-8")
    (out/"demo.client.luau").write_text(client, encoding="utf-8")
    return {"file": str(path), "candidate": clip["id"], "frames": clip["frames"], "fps": clip["fps"],
            "markers": clip["markers"], "effects": len(plan["effects"])}
