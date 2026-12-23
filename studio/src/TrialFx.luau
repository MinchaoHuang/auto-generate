-- Visuals follow server events. All transient objects belong to one disposable local folder.
local Config = require(game:GetService("ReplicatedStorage"):WaitForChild("TrialConfig"))
local Tween = game:GetService("TweenService")
local Debris = game:GetService("Debris")
local V, T, A = Vector3.new, CFrame.new, CFrame.Angles
local rgb = Color3.fromRGB
local sun, flare, pale = rgb(255,193,87), rgb(255,78,44), rgb(255,250,213)
local fx = Instance.new("Folder")
fx.Name, fx.Parent = "TrialFx", workspace

local function tween(obj, time, props, style, delay)
    local info = TweenInfo.new(time, style or Enum.EasingStyle.Quad, Enum.EasingDirection.Out, 0, false, delay or 0)
    Tween:Create(obj,info,props):Play()
end

local function anchor(name, cf, lifetime)
    local p = Instance.new("Part")
    p.Name, p.Size, p.CFrame = name, V(.1,.1,.1), cf
    p.CanCollide, p.CanTouch, p.CanQuery, p.CastShadow, p.Anchored = false,false,false,false,true
    p.Transparency, p.Material, p.Parent = 1, Enum.Material.Neon, fx
    Debris:AddItem(p,lifetime)
    return p
end

local function flash(p, color, range)
    local lamp = Instance.new("PointLight")
    lamp.Color, lamp.Brightness, lamp.Range, lamp.Parent = color,1.85,range,p
    tween(lamp,.32,{Brightness=0})
end

local function sparks(p, color, count, speed)
    local burst = Instance.new("ParticleEmitter")
    burst.Texture = "rbxasset://textures/particles/fire_sparks_main.dds"
    burst.Color = ColorSequence.new(pale,color)
    burst.Rate, burst.LightEmission, burst.LightInfluence = 0,1,0
    burst.Size = NumberSequence.new(.65,0)
    burst.Lifetime = NumberRange.new(.26,.65)
    burst.Speed = NumberRange.new(.45*speed,speed)
    burst.Drag, burst.Acceleration = 2,V(0,-9,0)
    burst.Rotation, burst.RotSpeed = NumberRange.new(0,360),NumberRange.new(-120,120)
    burst.SpreadAngle, burst.Parent = Vector2.new(125,125),p
    burst:Emit(count)
end

-- A true-radius telegraph, rendered on the floor and occluded by the characters.
local function ring(position, radius, color, time, warn)
    local p = anchor(if warn then "Warning" else "Ripple", T(position.X,.15,position.Z), time+.07)
    p.Size = V(radius*2,.02,radius*2)
    local surface = Instance.new("SurfaceGui")
    surface.Face, surface.CanvasSize = Enum.NormalId.Top,Vector2.new(512,512)
    surface.LightInfluence, surface.Parent = 0,p
    local function circle(scale, width, transparency)
        local f = Instance.new("Frame")
        f.AnchorPoint, f.Position = Vector2.new(.5,.5),UDim2.fromScale(.5,.5)
        f.Size, f.BackgroundColor3 = UDim2.fromScale(scale,scale), color
        f.BackgroundTransparency, f.BorderSizePixel = transparency,0
        Instance.new("UICorner",f).CornerRadius = UDim.new(.5,0)
        local line = Instance.new("UIStroke")
        line.Color, line.Thickness, line.Parent = color,width,f
        f.Parent = surface
        return f,line
    end
    if warn then
        local f = circle(.985,7,.76)
        tween(f,time,{BackgroundTransparency=.52},Enum.EasingStyle.Linear)
        local contraction, outline = circle(.94,4,1)
        outline.Color = pale
        tween(contraction,time,{Size=UDim2.fromScale(.02,.02)},Enum.EasingStyle.Linear)
    else
        local f,line = circle(.15,11,.85)
        tween(f,time,{Size=UDim2.fromScale(.97,.97),BackgroundTransparency=1})
        tween(line,time,{Thickness=2,Transparency=1})
    end
    return p
end

local function number(pos, value, color)
    local p = anchor("Damage",T(pos),.95)
    local tag = Instance.new("BillboardGui")
    tag.Size, tag.StudsOffsetWorldSpace = UDim2.fromOffset(132,54),V(1.6,2.1,0)
    tag.AlwaysOnTop, tag.LightInfluence, tag.Parent = true,0,p
    local label = Instance.new("TextLabel")
    label.Size, label.BackgroundTransparency, label.Text = UDim2.fromScale(1,1),1,value
    label.Font, label.TextSize, label.TextColor3 = Enum.Font.GothamBlack,29,color
    label.TextStrokeTransparency, label.TextStrokeColor3, label.Parent = .16,rgb(22,21,21),tag
    tween(tag,.85,{StudsOffsetWorldSpace=V(2.1,4.2,0)})
    tween(label,.26,{TextTransparency=1,TextStrokeTransparency=1},nil,.56)
end

-- Slender spear with a hot core and a short trailing shell.
local function lance(origin, target, data)
    local length = math.min((target-origin).Magnitude*.7,6)
    if length < .05 then return end
    local facing = CFrame.lookAt(origin,target)
    for i,width in {.44,.13} do
        local bolt = anchor("SunLance",facing,data.impact+.25)
        bolt.Size, bolt.Color = V(width,width,.1), if i==1 then data.color else pale
        bolt.Transparency = if i==1 then .42 else 0
        local finish = CFrame.lookAt(target, target+facing.LookVector)*T(0,0,length/2)
        tween(bolt,data.impact,{CFrame=finish,Size=V(width,width,length)},Enum.EasingStyle.Linear)
        tween(bolt,.16,{Transparency=1,Size=V(.03,.03,length)},nil,data.impact)
    end
end

-- One curved ribbon sweeps in a tilted, horizontal arc across the attack direction.
local function cleave(origin, target, data)
    local delta = target-origin
    local dir = V(delta.X,0,delta.Z)
    if dir.Magnitude < .05 then return end
    local radius = math.min(data.range,dir.Magnitude)
    local axis = CFrame.lookAt(origin,origin+dir)*A(0,0,-.21)
    local p = anchor("Cleave",axis*A(0,.85,0),data.impact+.35)
    local a,b = Instance.new("Attachment"),Instance.new("Attachment")
    a.CFrame, b.CFrame = T(-radius*.8,0,-radius*.6)*A(0,.925,0), T(radius*.8,0,-radius*.6)*A(0,-.925,0)
    a.Parent, b.Parent = p,p
    local beam = Instance.new("Beam")
    beam.Attachment0, beam.Attachment1, beam.FaceCamera = a,b,true
    beam.CurveSize0, beam.CurveSize1, beam.Segments = radius*.67,radius*.67,24
    beam.Width0, beam.Width1, beam.LightEmission = .01,.01,1
    beam.Color, beam.Parent = ColorSequence.new(data.color,pale),p
    tween(p,data.impact+.16,{CFrame=axis*A(0,-.85,0)},Enum.EasingStyle.Linear)
    tween(beam,data.impact,{Width0=.17,Width1=1.1},Enum.EasingStyle.Linear)
    tween(beam,.24,{Width0=0,Width1=0},nil,data.impact)
end

local function starfall(target,data)
    ring(target,4,data.color,data.impact)
    local p = anchor("Starfall",T(target+V(0,16,0)),data.impact+.36)
    p.Size,p.Color,p.Transparency = V(.5,3,.5),data.color,.12
    tween(p,data.impact,{CFrame=T(target+V(0,3,0)),Size=V(1.12,6,1.12)},Enum.EasingStyle.Linear)
    tween(p,.26,{Size=V(.04,8,.04),Transparency=1},nil,data.impact)
end

local function clear()
    fx:ClearAllChildren()
end

local function play(e)
    local kind, pos = e.kind,e.pos
    if kind == "Reset" then
        clear()
    elseif kind == "Warn" then
        ring(pos,Config.AttackRange,flare,Config.Windup,true)
    elseif kind == "Slam" then
        local warning = fx:FindFirstChild("Warning")
        if warning then warning:Destroy() end
        ring(pos,Config.AttackRange,flare,.38)
        local p = anchor("Slam",T(pos+V(0,.35,0)),.72)
        flash(p,flare,7)
        sparks(p,flare,38,15)
        if (e.damage or 0)>0 then number(pos+V(0,2,0),"-"..e.damage,rgb(255,119,102)) end
    elseif kind == "Cast" then
        local data = Config.Skills[e.key]
        local delta = e.target-pos
        local target = if delta.Magnitude>data.range then pos+delta.Unit*data.range else e.target
        if e.key=="Q" then lance(pos,target,data)
        elseif e.key=="F" then cleave(pos,target,data)
        elseif e.key=="X" then starfall(target,data) end
    elseif kind == "Hit" then
        local color = Config.Skills[e.key].color
        local p = anchor("Impact",T(pos),.72)
        flash(p,color,8)
        sparks(p,color,28,12)
        number(pos,tostring(e.damage),color)
        if e.key=="X" then ring(pos,6,color,.51) end
    elseif kind == "Drop" or kind == "Pickup" then
        local warning = fx:FindFirstChild("Warning")
        if warning then warning:Destroy() end
        local p = anchor(kind,T(pos),.75)
        flash(p,sun,6)
        sparks(p,sun,42,10)
        ring(pos,3.5,sun,.55)
    end
end

return {play=play,clear=clear}
