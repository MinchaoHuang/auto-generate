"""仅在已加载的未发布 Emberfall 中拍摄近景，单独测量角色、装备和舞台。"""
import argparse
import json
import time
from pathlib import Path

from animgen.playtest import require, session
from animgen.model_check import inspect
from animgen.trial import PLACE, LUAU_DIR
if __package__:
    from .check_trial_play import PROBE, ready
else:
    from check_trial_play import PROBE, ready

VIEWS = {
    "warden": ("Warden", [4.3, 1.9, 9.2], .6, 44),
    "visor": ("Warden", [-3.5, 2.4, 6.8], 1.3, 39),
    "bracers": ("Hero", [4.8, 2, -7.7], -.2, 45),
    "mantle": ("Hero", [-3.5, 1, 6.7], 0, 45),
    "temple": ("Center", [11, 13, 34], 3, 54),
}

CAMERA = """
local player=game.Players.LocalPlayer
local run=game:GetService("RunService")
local obj=%s
local offset=Vector3.new(%s)
local focus=obj+Vector3.new(0,%s,0)
player.PlayerGui.TrialHud.Enabled=false
run:UnbindFromRenderStep("StagePhoto")
run:BindToRenderStep("StagePhoto",Enum.RenderPriority.Last.Value,function()
    local camera=workspace.CurrentCamera
    camera.CFrame=CFrame.lookAt(focus+offset,focus)
    camera.FieldOfView=%s
end)
return "ok"
"""


def photograph(p):
    ready(p)
    data = inspect(p, "ready", "stage", "gear", "warden")
    print(data, flush=True)
    export = (LUAU_DIR/"TrialExport.luau").read_text()
    assets = {}
    for side in ("Server", "Client"):
        assets.update(json.loads(p.m.luau(export, side)))
    require(len(assets["Armor"]) == data["gear"]["parts"] and
            len(assets["Warden"])+1 == data["warden"]["parts"], "实际装配与导出零件数不一致")
    (p.folder/"models.json").write_text(json.dumps(assets, indent=2, allow_nan=False))
    points = {"Hero": "player.Character:GetPivot().Position", "Warden": "workspace.Warden:GetPivot().Position",
              "Center": "Vector3.zero"}
    for label, (obj, offset, height, fov) in VIEWS.items():
        p.m.luau(CAMERA % (points[obj], ",".join(map(str, offset)), height, fov), "Client")
        time.sleep(.25)
        p.shot(label)
    require(p.read()["Phase"] == "Ready", "拍摄过程中收到战斗输入")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=Path("out/emberfall"))
    with session(ap.parse_args().out, PLACE, PROBE) as playback:
        photograph(playback)
