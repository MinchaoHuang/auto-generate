"""在已打开的本地 GeodeLab.rbxlx 上运行单人 Play。会重生测试角色，结束时停止本次 Play。
用法：PYTHONPATH=src python3 scripts/check_geode_play.py --out out/geode/play
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from animgen.tools.evidence import marker_sync
from animgen.tools.studio import MCPStudio


READ = """
local p = game.Players.LocalPlayer
local client = p:FindFirstChild("PlayerScripts") and p.PlayerScripts:FindFirstChild("GeodeClient")
local model = workspace:FindFirstChild("Geode")
local char = p.Character
if not (model and client and char and char:FindFirstChild("HumanoidRootPart")) then return "{}" end
local state = model:GetAttributes()
state.Owner = nil
state.client = client:GetAttributes()
state.enabled = model.base.collider.touch.ProximityPrompt.Enabled
state.autoRotate = char.Humanoid.AutoRotate
state.busy = 0
for _, node in char:GetDescendants() do
	if node.Name:match("^AnimgenFx_") or node.Name:match("^Animgen_") then state.busy += 1 end
end
return game.HttpService:JSONEncode(state)
"""


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def verify_round(row, expected_hand, markers, fps):
    c = row["client"]
    require(row["Result"] == "complete" and row["enabled"] and row["autoRotate"] and not row["busy"],
            f"复位异常 {row}")
    require(c["Hand"] == expected_hand and c["Run"] == row["Run"] and not c["Playing"], f"角色异常 {row}")
    require(c.get("Samples", 0) >= 2 and c["MaxError"] <= .10 and c["Slip"] <= .06 and c["MaxAngle"] <= 15,
            f"接触超出试验阈值 {row}")
    fired = [{"marker": m["name"], "time": c[m["name"]]} for m in markers if m["name"] in c]
    checks = marker_sync(markers, fired, fps)
    require(all(r["status"] == "ok" for r in checks), f"回调时序 {checks}")
    return checks


def exercise(m, out: Path, info: dict, log: dict):
    def read():
        return json.loads(m.luau(READ, "Client"))

    def wait_for(condition, timeout=10):
        deadline = time.monotonic() + timeout
        while True:
            state = read()
            if condition(state):
                return state
            require(time.monotonic() < deadline, f"等待超时 {state}")
            time.sleep(.08)

    def press():
        m.call("user_keyboard_input", {"datamodel_type": "Client", "actions": [{"action": "keyPress", "key_code": "E"}]})

    def done(number):
        return wait_for(lambda s: s.get("Run") == number and s.get("Phase") == "idle"
                        and not s.get("client", {}).get("Playing"))

    initial = wait_for(lambda s: s.get("client", {}).get("Ready") and s.get("enabled"), 20)
    require(not initial.get("Run"), "请使用新启动的本地单人演示")
    first = initial["Hand"]
    time.sleep(.8)
    m.screenshot(out/"arrival.png", "arrival", datamodel="Client")
    press()
    wait_for(lambda s: s.get("Phase") in ("start", "touch", "opening"), 4)
    time.sleep(.21)
    sign = 1 if first == "Right" else -1
    m.screenshot(out/"touch.png", "contact", [4.6*sign,4.1,-7.85], [-.3*sign,3.1,-8.4], datamodel="Client")
    press()
    wait_for(lambda s: s.get("Reveals") == 1)
    time.sleep(1.45)
    m.screenshot(out/"peak.png", "celebrate", [6.6*sign,5.5,-3], [-.3*sign,3.7,-8], datamodel="Client")
    log["first"] = one = done(1)
    require(one["Reveals"] == 1, "重复触发")
    log["sync"] = verify_round(one, first, info["markers"], info["fps"])
    for marker in info["markers"]:
        require(one["client"][marker["name"]+"Count"] == 1, "marker 重播")
    require(one["client"]["Effects"] == info["effects"], "效果数异常")

    press()
    wait_for(lambda s: s.get("Run") == 2)
    m.luau("game.Players.LocalPlayer.Character:PivotTo(CFrame.new(0,3,0)) return true", "Client")
    log["leave"] = canceled = done(2)
    require(canceled["Reveals"] == 1 and canceled["Result"] == "canceled", "离开后仍揭示")
    press()
    time.sleep(.45)
    require(read()["Run"] == 2, "范围外触发")

    respawn = 'game.Players:GetPlayers()[1]:LoadCharacterAsync() return "ok"'
    m.luau(respawn, "Server")
    time.sleep(1)
    press()
    wait_for(lambda s: s.get("Reveals") == 2)
    m.luau(respawn, "Server")
    log["respawn"] = reset = done(3)
    require(reset["Reveals"] == 2 and reset["Result"] == "canceled", "重生时重复揭示")

    other = "Left" if first == "Right" else "Right"
    m.luau(f'workspace.Geode:SetAttribute("Hand","{other}") return true', "Server")
    time.sleep(1)
    press()
    log["other"] = last = done(4)
    require(last["Reveals"] == 3, "换手后揭示次数异常")
    log["other_sync"] = verify_round(last, other, info["markers"], info["fps"])
    for marker in info["markers"]:
        count = marker["name"]+"Count"
        require(last["client"][count] == reset["client"].get(count, 0)+1, "换手后 marker 数异常")
    require(last["client"]["Effects"] == info["effects"], "换手后效果数异常")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("out/geode/play"))
    out = parser.parse_args().out
    info = json.loads((out.parent / "report.json").read_text())["playable"]
    out.mkdir(exist_ok=True, parents=True)
    m = MCPStudio({"studio_name": "GeodeLab.rbxlx", "allowed_place_ids": []}).mcp
    log = {"pass": False}
    started = False
    try:
        studios = json.loads(m.call_text("list_roblox_studios", {}, with_studio=False))["studios"]
        target = next(s for s in studios if s["id"] == m.studio_id)
        require(target["mode"] == "Edit" and target["file"] == "GeodeLab.rbxlx"
                and target.get("persistedToCloud") is False, "仅限本地 GeodeLab 编辑模式")
        m.luau("""assert(game.PlaceId == 0 and game.ServerScriptService.GeodeStage
            and game.ServerScriptService.GeodeDemo and game.StarterPlayer.StarterPlayerScripts.GeodeClient
            and workspace.Baseplate and workspace.Arrival) return 'ok'""")
        m.call("start_stop_play", {"is_start": True})
        started = True
        exercise(m, out, info, log)
        log["pass"] = True
    finally:
        try:
            if started:
                m.call("start_stop_play", {"is_start": False})
        finally:
            m.close()
            (out/"play.json").write_text(json.dumps(log, indent=2))
    print(out/"play.json")


if __name__ == "__main__":
    main()
