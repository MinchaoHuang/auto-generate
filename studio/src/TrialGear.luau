-- 日蚀战装。每块甲片只跟随一根 R15 骨骼，不跨关节焊接。
local Kit = require(game.ReplicatedStorage:WaitForChild("FormKit"))
local V, T, A = Vector3.new, CFrame.new, CFrame.Angles
local pi = math.pi
local alloy, enamel, neon = Enum.Material.Metal, Enum.Material.SmoothPlastic, Enum.Material.Neon
local peacock = Color3.fromRGB(21,123,132)
local silk = Color3.fromRGB(18,78,101)

-- Wedge 的高端在 +Z。将两条斜面以长边相接，形成有金色刃口的羽形刃。
local function feather(b, start, tip, normal, width, thick, color, edge)
    local axis = CFrame.lookAt(start,tip,normal)
    local depth = (tip-start).Magnitude
    for _,sign in {-1,1} do
        local h = if sign>0 then width*.68 else width*.32
        local cf = axis*A(0,0,if sign>0 then 0 else pi)*T(0,h/2,-depth/2)
        b:part("Feather",V(thick,h,depth),cf,if sign>0 then color else edge,alloy,"Wedge")
    end
    return start + axis.UpVector * (width*.68)
end

-- 两支护臂。宝石置于前臂外后侧，既能从背后看到，也不遮手心。
local function bracer(b, size, side, s)
    local r,h = math.max(size.X,size.Z)*.60,size.Y
    local cuff = T(0,-.06*h,0)
    b:disc("Vambrace",cuff,r,.74*h,s.metal,alloy)
    for _,sign in {-1,1} do
        b:disc("Lip",cuff*T(0,sign*.34*h,0),1.06*r,.082*h,s.trim,alloy)
        b:disc("Channel",cuff*T(0,sign*.266*h,0),1.014*r,.046*h,s.glow,neon)
    end
    local face = cuff*A(0,side*.99,0)
    b:part("Socket",V(.82*r,.82*r,.24*r),face*T(0,0,r)*A(0,0,pi/4),s.trim,alloy)
    b:gem("Prism",face*T(0,0,1.10*r),V(.76*r,.57*h,.54*r),s.glow,enamel)
    b:part("Flare",V(.24*r,.24*r,.08*r),face*T(0,0,1.36*r)*A(0,0,pi/4),s.glow,neon)
    for _,sign in {-1,1} do
        local blade = face*A(0,sign*.65,0)
        local start = blade*V(0,-.20*h,.95*r)
        local tip = blade*V(0,.60*h,1.58*r)
        local ridge = feather(b,start,tip,blade.ZVector,.48*r,.20*r,peacock,s.trim)
        b:bar("Edge",ridge,tip,.069*r,s.glow,neon)
    end
end

local function shoulder(b, size, side, s)
    local x,y,z = size.X,size.Y,size.Z
    local shell = T(side*.08*x,.325*y,0)*A(0,0,-side*.18)
    b:plate("Mantle",shell*A(pi/2,0,0),V(1.05*x,1.13*z,.38*y),.18*math.min(x,z),s.metal,alloy)
    b:part("Yoke",V(.71*x,.074*y,1.15*z),shell*T(.005*side*x,.156*y,0),s.trim,alloy)
    local start = shell*V(.10*side*x,.202*y,.04*z)
    local tip = shell*V(.71*side*x,.53*y,.46*z)
    feather(b,start,tip,V(0,1,0),.27*y,.40*z,peacock,s.trim)
    b:part("Pin",V(.22*z,.22*z,.074*x),shell*T(0,.035*y,.57*z)*A(0,0,pi/4),s.glow,neon)
end

local function cuirass(b, size, _, s)
    local x,y,z = size.X,size.Y,size.Z
    local r = math.min(x*.31,y*.36)
    b:plate("Breastplate",T(0,.015*y,-.51*z),V(.94*x,.90*y,.14*z),.14*r,s.metal,alloy)
    for _,side in {-1,1} do
        local neck, brooch = V(side*.39*x,.39*y,-.59*z),V(0,-.025*y,-.59*z)
        b:bar("Stole",neck,brooch,.25*r,peacock,enamel)
        b:bar("Braid",neck+V(0,.07*y,0),brooch+V(0,.07*y,0),.07*r,s.trim,alloy)
    end
    local heart = T(0,.035*y,-.64*z)*A(0,0,pi/4)
    b:part("Pectoral",V(.57*r,.57*r,.11*z),heart,s.trim,alloy)
    b:part("Jewel",V(.34*r,.34*r,.13*z),heart*T(0,0,-.035*z),s.glow,neon)

    -- 披巾覆背，日盘和偏心遮片从背后构成一弯青色月牙。
    b:plate("Cape",T(0,-.025*y,.54*z),V(.95*x,.98*y,.14*z),.32*r,silk,enamel)
    local orbit = T(0,-.045*y,.64*z)*A(pi/2,0,0)
    b:disc("Corona",orbit,r,.12*z,s.trim,alloy)
    b:disc("Tide",orbit*T(0,.074*z,0),.88*r,.06*z,s.glow,neon)
    b:disc("Umbra",orbit*T(.115*r,.113*z,-.055*r),.77*r,.055*z,s.metal,alloy)
    local star = T(0,-.045*y,.79*z)*A(0,0,pi/4)
    b:part("Signet",V(.55*r,.55*r,.05*z),star,s.trim,alloy)
    b:part("Flame",V(.32*r,.32*r,.07*z),star*T(0,0,.02*z),s.glow,neon)
    for i=0,3 do
        local ray = star*A(0,0,i*pi/2)*T(0,1.11*r,-.14*z)
        b:part("Ray",V(.092*r,.46*r,.07*z),ray,s.trim,alloy)
    end
end

local function belt(b,size,_,s)
    local x,y,z = size.X,size.Y,size.Z
    b:part("Sash",V(1.02*x,.95*y,1.11*z),T(),peacock,enamel)
    for _,sign in {-1,1} do
        b:part("Belt",V(1.03*x,.13*y,1.13*z),T(0,sign*.40*y,0),s.trim,alloy)
    end
    local buckle = T(0,0,-.655*z)*A(0,0,pi/4)
    b:part("Clasp",V(.84*y,.84*y,.11*z),buckle,s.trim,alloy)
    b:part("ClaspStone",V(.46*y,.46*y,.14*z),buckle,s.metal,enamel)
end

local function hip(b,size,side,s)
    local x,y,z = size.X,size.Y,size.Z
    local front = T(.018*side*x,.04*y,-.508*z)*A(.045,0,side*.045)
    b:part("Cuisses",V(.955*x,.81*y,.152*z),front,s.metal,alloy)
    b:part("Binding",V(.965*x,.055*y,.165*z),front*T(0,-.31*y,0),s.trim,alloy)
    b:part("Vane",V(.11*x,.52*y,.04*z),front*T(side*.288*x,.06*y,-.086*z),peacock,enamel)
    local back = T(.055*side*x,-.01*y,.53*z)*A(-.12,0,.055*side)
    b:part("Coattail",V(.91*x,.82*y,.18*z),back,peacock,enamel)
    b:part("Hem",V(.92*x,.074*y,.19*z),back*T(0,-.37*y,0),s.trim,alloy)
    b:part("Stitch",V(.12*x,.68*y,.02*z),back*T(-.29*side*x,.045*y,.094*z),silk,enamel)
    b:part("Tasset",V(.16*x,.55*y,.81*z),T(.5*side*x,.075*y,0)*A(0,0,.12*side),s.metal,alloy)
end

local function leg(b,size,side,s)
    local x,y,z = size.X,size.Y,size.Z
    local shaft = T(.03*side*x,-.098*y,0)
    b:part("Greave",V(1.01*x,.68*y,1.06*z),shaft,s.metal,alloy)
    b:part("Welting",V(1.02*x,.082*y,1.08*z),shaft*T(0,.29*y,0),s.trim,alloy)
    b:part("Chevron",V(.46*x,.46*x,.10*z),shaft*T(0,.17*y,-.54*z)*A(0,0,pi/4),peacock,enamel)
    b:part("Anklet",V(1.016*x,.056*y,1.071*z),shaft*T(0,-.218*y,0),s.trim,alloy)
end

local function boot(b,size,side,s)
    local x,y,z = size.X,size.Y,size.Z
    local foot = T(.025*side*x,.01*y,0)
    b:part("Boot",V(1.03*x,1.02*y,1.06*z),foot,s.metal,enamel)
    b:part("Sole",V(1.045*x,.24*y,1.08*z),foot*T(0,-.387*y,0),peacock,alloy)
end

local function equip(char, style)
    local function mount(bone,name,shape,side)
        local part = char:WaitForChild(bone,8)
        if not part or not char.Parent then return false end
        local model = Instance.new("Model")
        model.Name = name
        shape(Kit.new(model,part),part.Size,side,style or Kit.style)
        local old = part:FindFirstChild(name)
        if old and old:GetAttribute("TrialGear") then old:Destroy() end
        model:SetAttribute("TrialGear",true)
        model.Parent = part
        return true
    end
    for _,side in {-1,1} do
        local limb = if side<0 then "Left" else "Right"
        if not mount(limb.."LowerArm","Sunforged",bracer,side)
            or not mount(limb.."UpperArm","Sunwing",shoulder,side)
            or not mount(limb.."UpperLeg","MantleTail",hip,side)
            or not mount(limb.."LowerLeg","Nightguard",leg,side)
            or not mount(limb.."Foot","Sabatons",boot,side) then return false end
    end
    return mount("UpperTorso","Eclipse",cuirass) and mount("LowerTorso","Sash",belt)
end

return {equip=equip}
