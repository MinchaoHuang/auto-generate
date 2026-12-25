"""从已有动作候选和独立 Luau 源组装单人战斗测试，不连接生成队列。"""
from __future__ import annotations

import hashlib
import json
import re
import xml.etree.ElementTree as ET
from dataclasses import replace
from pathlib import Path

from animgen.config import REPO_ROOT
from animgen.datatypes import MotionSpec
from animgen.studio_place import empty_place, instance
from animgen.tools.generators import KimodoGenerator
from animgen.tools.hard_check import load_pose
from animgen.tools.motion_ops import conform
from animgen.tools.studio import LUAU_DIR

PLACE = "EmberfallLab.rbxlx"
LIB = REPO_ROOT / "library"
ACTIONS = {
    "Q": ("batch1_fireball_cast", "release", 10),
    "F": ("auto2_fire_uppercut", "release", 6),
    "X": ("mvp4_aura_power_showcase", "peak", 0),
}
GUARD = 'assert(game.PlaceId == 0 and game:GetService("RunService"):IsStudio(), "local trial only")\n'


def action(clip: str, marker: str, start: int) -> dict:
    spec = MotionSpec.from_dict(json.loads((LIB / f"specs/{clip}.json").read_text()))
    plan = json.loads((LIB / f"vfx_plans/{clip}.json").read_text())
    seed, index, forced = re.fullmatch(re.escape(clip) + r"_r(\d+)_c(\d+)(_force)?", plan["candidate"]).groups()
    seed, index = int(seed), int(index)
    raw = KimodoGenerator().generate(spec, index+1, seed)[index]
    if raw.id + (forced or "") != plan["candidate"]:
        raise ValueError(f"找不到已选定的动作 {plan['candidate']}")
    poses = {}
    for key, name in (("start", spec.start_pose), ("end", spec.end_pose)):
        if name:
            poses[key], poses[key+"_root"] = load_pose(LIB, name, with_root=True)
    if forced:  # 选定的是套过力度层的版本：按出候选时的同一套步骤重算
        from animgen.config import load_config
        from animgen.steps import force_version
        from animgen.tools.force_layer import auto_plan
        from animgen.tools.hard_check import hard_check

        power = auto_plan(spec)
        bare = replace(spec, conform={**spec.conform, "clear_arms": False})
        th = load_config().hard_check
        c, _, _ = force_version(conform(raw, bare, poses), power, power.pop("mode"), lambda x: hard_check(x, spec, th, LIB))
    else:
        c = conform(raw, spec, poses)
    hit, = [m["frame"] for m in plan["markers"] if m["name"] == marker]
    if not 0 <= start < hit < c.frames-1:
        raise ValueError(f"{clip} 的 {marker} 越界")
    return {"id": c.id, "frames": c.frames-start, "fps": c.fps,
            "markers": [{"name": "impact", "frame": hit-start}],
            "rotations": {j: track[start:] for j, track in c.rotations.items()}, "root": c.root[start:]}


def style_palette(style: str) -> dict[str, str]:
    styles = json.loads((LIB/"props/emberfall_styles.json").read_text())
    if style not in styles:
        raise ValueError(f"未知配色 {style}，可用 {', '.join(styles)}")
    palette = styles[style]
    if (set(palette) != {"metal", "trim", "glow", "ember"}
            or not all(re.fullmatch("#[0-9a-fA-F]{6}", v) for v in palette.values())):
        raise ValueError("需要四个 #RRGGBB 色值")
    return palette


def style_source(style: str) -> str:
    palette = style_palette(style)
    return "return table.freeze({\n" + "".join(
        f'    {k}=Color3.fromHex("{v[1:]}"),\n' for k, v in sorted(palette.items())) + "})"


def build(out: Path, style: str = "eclipse") -> dict:
    if (out/(PLACE+".lock")).exists():
        raise ValueError("目标正在 Studio 打开，请使用 --out 生成独立版本")
    palette = style_source(style)
    root = empty_place((36, 1, 36), (0, -.5, 0), (0, .05, 10))
    shared = instance(root, "ReplicatedStorage")
    server = instance(root, "ServerScriptService")
    player = instance(root, "StarterPlayer")
    local = instance(player, "StarterPlayerScripts")
    character = instance(player, "StarterCharacterScripts")
    instance(character, "Script", "Health", GUARD + "-- 单局内不自动回血")
    for name in ("TrialInput", "TrialEvent"):
        instance(shared, "RemoteEvent", name)
    instance(shared, "Folder", "TrialState")
    instance(shared, "ModuleScript", "FormStyle", palette)
    for parent, kind, names in (
        (shared, "ModuleScript", ["TrialConfig", "R15Hierarchy", "BuildKeyframeSequence", "TrialHud", "TrialFx",
                                  "FormKit", "TrialGear"]),
        (server, "ModuleScript", ["TrialArt"]),
        (server, "Script", ["TrialStage", "TrialServer"]),
        (local, "LocalScript", ["TrialClient"]),
    ):
        for name in names:
            source = (LUAU_DIR / f"{name}.luau").read_text()
            instance(parent, kind, name, (GUARD if kind != "ModuleScript" else "") + source)
    clips = {}
    for key, args in ACTIONS.items():
        data = action(*args)
        payload = json.dumps(data, separators=(",", ":"), allow_nan=False)
        instance(shared, "ModuleScript", "Motion"+key, 'return game:GetService("HttpService"):JSONDecode([==['
                 + payload + ']==])')
        clips[key] = {"candidate": data["id"], "start": args[2], "marker": args[1],
                      "frame": data["markers"][0]["frame"]+args[2]}
    build_id = hashlib.sha256(ET.tostring(root, encoding="utf-8")).hexdigest()[:16]
    instance(shared, "Folder", "Build_"+build_id)
    out.mkdir(exist_ok=True, parents=True)
    path = out / PLACE
    ET.ElementTree(root).write(path, encoding="utf-8")
    result = {"file": path.name, "build": build_id, "style": style, "clips": clips,
              "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    (out/"build.json").write_text(json.dumps(result, indent=2)+"\n", encoding="utf-8")
    return result
