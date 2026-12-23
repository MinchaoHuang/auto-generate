-- 只读探针。由本地 Studio 试玩脚本临时执行，不打入正式模块。
local player = game.Players.LocalPlayer
local char = player and player.Character
local stage = workspace:FindFirstChild("SunkenOrrery")
local enemy = workspace:FindFirstChild("Warden")
local loot = workspace:FindFirstChild("SunShard")

local function measure(model, gear)
    if not model then return nil end
    local row = {parts=0, colliders=0, invalid=0, welds=0, mounts=0, bracers=0, wedges=0, lights=0}
    local mounts = {}
    for _,part in model:GetDescendants() do
        if gear and part:IsA("Model") and part:GetAttribute("TrialGear") then
            if part.Name == "Sunforged" then row.bracers += 1 end
            row.mounts += 1
            if mounts[part.Parent] then row.invalid += 1 end
            mounts[part.Parent] = true
        end
        if part:IsA("Light") and not gear then row.lights += 1 end
        if not part:IsA("BasePart") or (gear and not part.Parent:GetAttribute("TrialGear")) then continue end
        row.parts += 1
        if part:IsA("WedgePart") or part:IsA("CornerWedgePart") then row.wedges += 1 end
        if part.CanCollide then row.colliders += 1 end
        if gear then
            local w = part:FindFirstChildOfClass("WeldConstraint")
            local bone = part.Parent.Parent
            if part.Anchored or not part.Massless or part.CanTouch or part.CanQuery or part.CanCollide
                or not w or not w.Enabled or not w.Active or w.Part0 ~= bone or w.Part1 ~= part
                or bone.Name ~= part:GetAttribute("FormMount") then
                row.invalid += 1
            else
                row.welds += 1
            end
        else
            local walk = model == stage and (part.Name == "Dais" or part.Name == "Limit")
            if not part.Anchored or part.CanCollide ~= walk then row.invalid += 1 end
        end
    end
    if not gear then
        local cf,size = model:GetBoundingBox()
        row.size = {size.X,size.Y,size.Z}
        row.bottom = cf.Y-size.Y/2
    end
    return row
end
return game.HttpService:JSONEncode({
    gear=measure(char,true),stage=measure(stage,false),warden=measure(enemy,false),shard=measure(loot,false)
})
