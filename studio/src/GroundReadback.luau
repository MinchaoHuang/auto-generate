-- Edit 模式。调用方提供本次独享的 _G、clip、build、play、sessionId。
-- 动作和角色都在临时目录内，避免复用预览留下的 rig 或写入原模板。
local function check()
    assert(game.PlaceId == 0 and game:GetService("RunService"):IsStudio()
        and not game:GetService("RunService"):IsRunning(), "local Edit only")
end
check()
local http = game:GetService("HttpService")
local temps = Instance.new("Folder")
temps.Name = "GroundReadback_" .. sessionId
_G.temps = temps
temps.Parent = workspace
local sequence, id = build(clip)
sequence.Parent = temps
local templates = workspace.AnimgenTestRigs
local params = RaycastParams.new()
params.FilterType = Enum.RaycastFilterType.Exclude
local exclude = {temps, templates}
local stage = workspace:FindFirstChild("AnimgenStage")
if stage then table.insert(exclude, stage) end
for _, item in workspace:GetChildren() do
    if item:FindFirstChildOfClass("Humanoid") then table.insert(exclude, item) end
end
params.FilterDescendantsInstances = exclude
params.RespectCanCollide = true
local function ground(p)
    local hit = workspace:Raycast(p + Vector3.new(0, 10, 0), Vector3.new(0, -210, 0), params)
    assert(hit and hit.Normal.Y > .9999, "flat ground required")
    assert(hit.Instance:IsA("Terrain") or hit.Instance.Anchored, "ground must be static")
    return hit
end
local function vec(v)
    return {v.X, v.Y, v.Z}
end
local function sole(foot)
    local cf, size = foot.CFrame, foot.Size
    local h = (math.abs(cf.RightVector.Y)*size.X + math.abs(cf.UpVector.Y)*size.Y
        + math.abs(cf.LookVector.Y)*size.Z) / 2
    local g = ground(cf.Position)
    assert(math.abs(g.Position.Y - _G.floor) < .001, "foot and base on different levels")
    return {x=cf.X, z=cf.Z, bottom=cf.Y-h, ground=g.Position.Y, groundPart=g.Instance:GetFullName(),
        size=vec(size)}
end
function _G.setup(body, index)
    check()
    if _G.rig then
        _G.AnimgenPlayState.track:Stop(0)
        _G.rig:Destroy()
    end
    local template = assert(templates:FindFirstChild(body), body)
    local rig = template:Clone()
    _G.rig = rig
    rig.HumanoidRootPart.Anchored = true
    rig:PivotTo(CFrame.new(-200-40*index, template:GetPivot().Position.Y, -48*index))
    rig.Parent = temps
    local cf, size = rig:GetBoundingBox()
    _G.floor = ground(cf.Position).Position.Y
    rig:PivotTo(rig:GetPivot() + Vector3.new(0, _G.floor - (cf.Y-size.Y/2), 0))
    local rest = {LeftFoot=sole(rig.LeftFoot), RightFoot=sole(rig.RightFoot)}
    play.setup(id, rig)
    play.captureId = sessionId .. body
    _G.AnimgenP = play
    local st = _G.AnimgenPlayState
    local start = os.clock()
    while st.track.Length == 0 and os.clock()-start < 10 do task.wait() end
    assert(st.track.Length > 0, "animation load failed")
    st.animator:StepAnimations(0)
    return http:JSONEncode({length_s=st.track.Length, root=vec(rig.HumanoidRootPart.Position), rest=rest})
end
function _G.sample()
    check()
    local rig, track = _G.rig, _G.AnimgenPlayState.track
    assert(track.IsPlaying and rig.HumanoidRootPart.Anchored, "invalid track or root")
    return http:JSONEncode({time_s=track.TimePosition, LeftFoot=sole(rig.LeftFoot), RightFoot=sole(rig.RightFoot)})
end
return "ok"
