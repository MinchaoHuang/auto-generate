-- 只提取本关的造型零件，不采集角色身体、服饰资源或通用场景对象。
-- 通过临时装配读取未受物理运动影响的守卫和掉落件，装备按穿戴时的角色根姿势导出。
local result = {}
local function collect(model, root, gear)
    local rows = {}
    for _, p in model:GetDescendants() do
        if not p:IsA("BasePart") or p.Transparency >= 1 then continue end
        if gear and (not p.Parent:GetAttribute("TrialGear") or not p:GetAttribute("FormMount")) then continue end
        local shape = if p:IsA("Part") then p.Shape.Name else p.ClassName
        local size = p.Size
        local cf = root:ToObjectSpace(p.CFrame)
        table.insert(rows,{
            name=p.Name, shape=shape, size={size.X,size.Y,size.Z}, frame={cf:GetComponents()},
            color=p.Color:ToHex(), material=p.Material.Name, mount=p:GetAttribute("FormMount"),
        })
    end
    return rows
end

if game:GetService("RunService"):IsServer() then
    local art = require(game.ServerScriptService.TrialArt)
    for key, factory in {Warden=art.enemy, SunShard=art.loot} do
        local m = factory()
        result[key] = collect(m,m:GetPivot(),false)
        m:Destroy()
    end
else
    local char = game.Players.LocalPlayer.Character
    result.Armor = collect(char,char.HumanoidRootPart.CFrame,true)
end
return game.HttpService:JSONEncode(result)
