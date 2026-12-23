"""对已在 Studio 中打开的 EmberfallLab.rbxlx 运行单人试玩，所有输入均来自按键。"""
import argparse
import time
from pathlib import Path

from animgen.playtest import require, session
from animgen.model_check import inspect
from animgen.trial import PLACE

PROBE = """
local p=game.Players.LocalPlayer
local rs=game:GetService("ReplicatedStorage")
local state=rs:FindFirstChild("TrialState")
if not p or not state then return "{}" end
local c=p:FindFirstChild("PlayerScripts") and p.PlayerScripts:FindFirstChild("TrialClient")
local char=p.Character
local root=char and char:FindFirstChild("HumanoidRootPart")
local row=state:GetAttributes()
row.client=if c then c:GetAttributes() else {}
row.now=workspace:GetServerTimeNow()
row.fx=workspace:FindFirstChild("TrialFx") and #workspace.TrialFx:GetChildren()
row.stage=workspace:FindFirstChild("SunkenOrrery") and workspace.SunkenOrrery:GetAttribute("Ready")
row.hud=p:FindFirstChild("PlayerGui") and p.PlayerGui:FindFirstChild("TrialHud") ~= nil
row.shard=workspace:FindFirstChild("SunShard") ~= nil
row.enemy=workspace:FindFirstChild("Warden") ~= nil
if root then
    row.x,row.z=root.Position.X,root.Position.Z
    local legacy=p.PlayerGui:FindFirstChild("Chat")
    row.chat=game:GetService("StarterGui"):GetCoreGuiEnabled(Enum.CoreGuiType.Chat)
        or (legacy ~= nil and legacy:IsA("ScreenGui") and legacy.Enabled)
    if row.hud then
        local layout=p.PlayerGui.TrialHud.Canvas.Layout
        row.vitals=layout.Player.Value.Text
        row.boss=layout.Warden.Value.Text
        row.heading=layout.Objective.Title.Text
        row.hint=layout.Objective.Control.Text
    end
    if row.enemy and workspace.CurrentCamera then
        local cam=workspace.CurrentCamera
        local a,ok1=cam:WorldToViewportPoint(root.Position)
        local b,ok2=cam:WorldToViewportPoint(workspace.Warden:GetPivot().Position)
        row.framed=ok1 and ok2
        row.separation=math.abs(a.X-b.X)/cam.ViewportSize.X
    end
    row.weapon=char:FindFirstChild("Sunforged",true) ~= nil
    row.health=char.Humanoid.Health
    row.move=char.Humanoid.MoveDirection.Magnitude
    row.velocity=root.AssemblyLinearVelocity.Magnitude
    row.y=root.Position.Y
    if row.enemy then row.enemyZ=workspace.Warden:GetPivot().Position.Z end
end
return game.HttpService:JSONEncode(row)
"""


def ready(p):
    p.wait("客户端初始化", lambda s: s.get("Phase") == "Ready" and s.get("stage") and s.get("hud")
           and s.get("weapon") and s.get("client", {}).get("Ready") and s.get("enemy"), 18)
    time.sleep(.7)
    # 若测试角色在输入开始前已移动，等待停止后用正常的重开键回到相同初始条件。
    initial = p.read()
    if initial["move"] > .01 or abs(initial["x"]) > .5 or abs(initial["z"]-10) > .5:
        p.log["unexpected_motion"] = initial
        p.wait("等待角色停止移动", lambda s: s.get("move", 1) < .01, 10)
        p.press("R")
        p.wait("重设初始状态", lambda s: s["Round"] > initial["Round"] and s["Phase"] == "Ready")
        time.sleep(.6)
    row = p.shot("ready")
    require(row["move"] < .01 and abs(row["x"]) < .5 and abs(row["z"]-10) < .5, "测试起点有额外移动输入")
    require(row.get("chat") is False, "聊天框遮挡试玩界面")
    return row


def fight(p, models=False):
    p.press("Return")
    p.wait("追击", lambda s: s.get("EnemyMode") == "Chase")
    p.press("W", 280)
    p.wait("移动", lambda s: s["z"] < 9 and s["enemyZ"] > -8)
    p.shot("pursuit")
    p.wait("预警", lambda s: s["EnemyMode"] == "Windup")
    warning = p.shot("warning")
    require(warning["framed"] and warning["separation"] >= .06, "近战角色重叠或镜头出界")
    p.wait("受击", lambda s: s["Hurt"] == 1 and s["PlayerHP"] == 85)
    for key in "QFX":
        p.wait("恢复", lambda s: s["now"] >= s["BusyUntil"] + .04)
        p.press(key)
        p.wait("施放"+key, lambda s: s["Cast"+key] == 1)
        time.sleep({"Q": .11, "F": .14, "X": .29}[key])
        p.shot("cast-"+key)
        p.wait("命中"+key, lambda s: s["Hit"+key] == 1)
        if key == "Q":
            p.wait("技能后摇结束", lambda s: s["now"] >= s["BusyUntil"] + .04)
            p.press("Q")
            p.wait("冷却拒绝", lambda s: s["Rejected"] == 1 and s["CastQ"] == 1)
    p.wait("战利品", lambda s: s["Phase"] == "Loot" and s["shard"] and not s["enemy"])
    time.sleep(.55)
    loot = p.shot("loot")
    if models:
        inspect(p, "loot", "stage", "gear", "shard")
    p.press("E")
    p.wait("拾取", lambda s: s["Phase"] == "Won" and s["Reward"] == 1 and not s["shard"])
    p.press("E")
    p.wait("重复拾取", lambda s: s["Rejected"] == 2 and s["Reward"] == 1)
    time.sleep(.45)
    won = p.shot("won")
    require(won["heading"] == "+1 Sun Shard" and not won["chat"], "结算界面异常")
    verify(loot)
    require(abs(loot["x"]-warning["x"]) < .5 and abs(loot["z"]-warning["z"]) < .5, "施放技能时角色偏移")
    p.press("R")
    p.wait("重置", lambda s: s["Round"] == loot["Round"]+1 and s["Phase"] == "Ready"
           and s["Reward"] == 0 and s["enemy"] and not s["shard"] and s["fx"] == 0)
    time.sleep(.5)
    reset = p.shot("reset")
    require(abs(reset["x"]) < .5 and abs(reset["z"]-10) < .5 and reset["health"] == 100, "出生位置或血量未恢复")


def challenges(p):
    p.press("Return")
    p.wait("第二轮开始", lambda s: s["Phase"] == "Battle")
    p.press("F")
    miss = p.wait("近战挥空", lambda s: s["CastF"] == 1 and s["now"] > s["BusyUntil"])
    require(miss["EnemyHP"] == 100 and not miss["HitF"], "超出范围仍然命中")
    p.wait("躲避预警", lambda s: s["EnemyMode"] == "Windup")
    p.press("D", 790)
    avoided = p.wait("躲避落点", lambda s: s["Attacks"] == 1)
    require(not avoided["Hurt"] and avoided["PlayerHP"] == 100, "离开落点仍然受伤")
    p.shot("dodged")
    p.press("R")
    p.wait("重开", lambda s: s["Phase"] == "Ready")
    p.press("Return")
    p.wait("战败", lambda s: s["Phase"] == "Lost" and s["PlayerHP"] == 0, 32)
    lost = p.shot("lost")
    require(lost["Hurt"] == 7 and not lost["Reward"], "战败次数或奖励异常")
    p.press("R")
    p.wait("死亡后重生", lambda s: s["Phase"] == "Ready" and s["Round"] == lost["Round"]+1
           and s.get("weapon") and s.get("health") == 100 and s.get("client", {}).get("Ready"), 15)
    time.sleep(.9)
    p.shot("respawn")


def verify(row):
    require(row["EnemyHP"] == 0 and row["Reward"] == 0, "击杀和拾取阶段未分离")
    require(row["vitals"] == f'{row["PlayerHP"]} / 100' and row["boss"] == "0 / 100", "血条文本不同步")
    c = row["client"]
    for key, seconds in zip("QFX", (.42, .45, .65)):
        require(row["Cast"+key] == row["Hit"+key] == 1, "技能重复或未命中")
        require(abs(c["Marker"+key]-seconds) <= .10, "动画时间异常 "+key)
        require(abs(c["MarkerAt"+key]-c["HitAt"+key]) <= .15, "命中与画面不同步 "+key)
    require(c["FxCast"] == c["FxHit"] == 3, "技能特效次数异常")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=Path("out/emberfall"))
    ap.add_argument("--video", action="store_true")
    ap.add_argument("--extended", action="store_true", help="额外测试挥空、躲避和战败重生")
    ap.add_argument("--models", action="store_true", help="检查场景和角色装配、掉落与重生")
    args = ap.parse_args()
    with session(args.out, PLACE, PROBE) as p:
        ready(p)
        if args.models:
            inspect(p, "spawn", "stage", "gear", "warden")
        with p.record(args.video):
            fight(p, args.models)
        if args.extended:
            challenges(p)
        if args.models:
            inspect(p, "respawn" if args.extended else "reset", "stage", "gear", "warden")


if __name__ == "__main__":
    main()
