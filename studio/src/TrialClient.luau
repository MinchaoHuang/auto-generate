-- 玩家客户端只发意图。动作、镜头和界面不决定伤害。
local player = game.Players.LocalPlayer
local rs = game:GetService("ReplicatedStorage")
local run = game:GetService("RunService")
local input = rs:WaitForChild("TrialInput")
local event = rs:WaitForChild("TrialEvent")
local state = rs:WaitForChild("TrialState")
local config = require(rs:WaitForChild("TrialConfig"))
local build = require(rs:WaitForChild("BuildKeyframeSequence"))
local hud = require(rs:WaitForChild("TrialHud")).mount()
local fx = require(rs:WaitForChild("TrialFx"))
local ui = game:GetService("UserInputService")
local V, T = Vector3.new, CFrame.new
local gear = require(rs:WaitForChild("TrialGear"))
local style = require(rs:WaitForChild("FormStyle"))

local motions = {}
for key, skill in config.Skills do
    local data = require(rs:WaitForChild("Motion"..key))
    data.fps = data.markers[1].frame / skill.impact
    local sequence,id = build(data)
    local anim = Instance.new("Animation")
    anim.AnimationId,anim.Parent,sequence.Parent = id,script,script
    motions[key] = anim
end
local tracks, active = {}, nil
local function stop()
    if active then active:Stop(.12) end
    active = nil
end
local function equip(char)
    script:SetAttribute("Ready",false)
    stop()
    for _,track in tracks do track:Destroy() end
    table.clear(tracks)
    local body = char:WaitForChild("Humanoid")
    body.DisplayDistanceType = Enum.HumanoidDisplayDistanceType.None
    local animator = body:WaitForChild("Animator")
    if not gear.equip(char,style) or player.Character ~= char then return end
    for key,anim in motions do
        local track = animator:LoadAnimation(anim)
        track.Looped,track.Priority = false,Enum.AnimationPriority.Action
        tracks[key] = track
        track:GetMarkerReachedSignal("impact"):Connect(function()
            if active ~= track then return end
            script:SetAttribute("Marker"..key,track.TimePosition)
            script:SetAttribute("MarkerAt"..key,workspace:GetServerTimeNow())
        end)
    end
    script:SetAttribute("Ready",true)
end

local function reset()
    stop()
    fx.clear()
    for key in config.Skills do
        for _,prefix in {"Marker","MarkerAt","CastAt","HitAt"} do script:SetAttribute(prefix..key,nil) end
    end
end
event.OnClientEvent:Connect(function(e)
    if e.kind == "Reset" then reset() return end
    if not script:GetAttribute("Ready") then return end
    if e.round < (state:GetAttribute("Round") or 0) then return end
    local key = e.key
    if e.kind == "Cast" then
        stop()
        local track = tracks[key]
        if track then
            active = track
            script:SetAttribute("CastAt"..key,workspace:GetServerTimeNow())
            track:Play(.08)
            task.delay(config.Skills[key].duration-.08,function()
                if active == track then stop() end
            end)
        end
    elseif e.kind == "Hit" then
        script:SetAttribute("HitAt"..key,workspace:GetServerTimeNow())
    end
    fx.play(e)
    script:SetAttribute("Fx"..e.kind,(script:GetAttribute("Fx"..e.kind) or 0)+1)
end)

local keys = {Return="Start",KeypadEnter="Start",Q="Q",F="F",X="X",R="Reset",E="Pickup"}
ui.InputBegan:Connect(function(key,processed)
    if processed or ui:GetFocusedTextBox() then return end
    local action = keys[key.KeyCode.Name]
    if action and (script:GetAttribute("Ready") or action == "Reset") then input:FireServer(action) end
end)

local previous
run:BindToRenderStep("TrialView",Enum.RenderPriority.Camera.Value+1,function(dt)
    local camera = workspace.CurrentCamera
    local root = player.Character and player.Character:FindFirstChild("HumanoidRootPart")
    if not root or not camera then return end
    local enemy = workspace:FindFirstChild("Warden")
    local pos = root.Position
    local target = enemy or workspace:FindFirstChild("SunShard")
    local dest = if target then target:GetPivot().Position else pos - V(0,0,3)
    local range = (dest-pos).Magnitude
    local focus = pos:Lerp(dest,.47)
    local d = math.clamp(range,5,30)
    local near = 1-math.clamp((d-5)/12,0,1)
    focus = V(focus.X,2.4+.72*(1-near),focus.Z)
    local yaw = near*near*(3-2*near)*.86
    local distance = 12+d*.71
    local offset = V(math.sin(yaw)*distance,10+d*.30,math.cos(yaw)*distance)
    local view = CFrame.lookAt(focus+offset,focus)
    previous = if previous then previous:Lerp(view,1-math.exp(-5*dt)) else view
    camera.CameraType = Enum.CameraType.Scriptable
    camera.CFrame,camera.FieldOfView,camera.Focus = previous,56,T(focus)
    hud.update()
end)
pcall(function()
    local gui = game:GetService("StarterGui")
    gui:SetCoreGuiEnabled(Enum.CoreGuiType.Chat,false)
    gui:SetCoreGuiEnabled(Enum.CoreGuiType.Health,false)
    gui:SetCoreGuiEnabled(Enum.CoreGuiType.PlayerList,false)
end)
-- 老版空场景会单独创建 PlayerGui.Chat，可能晚于 CoreGui 开关。
local playerGui = player:WaitForChild("PlayerGui")
local function hideOverlay(node)
    if node.Name ~= "Chat" or not node:IsA("ScreenGui") then return end
    node.Enabled = false
    node:GetPropertyChangedSignal("Enabled"):Connect(function()
        if node.Enabled then node.Enabled = false end
    end)
end
playerGui.ChildAdded:Connect(hideOverlay)
for _,child in playerGui:GetChildren() do hideOverlay(child) end
player.CharacterAdded:Connect(equip)
if player.Character then task.spawn(equip,player.Character) end
