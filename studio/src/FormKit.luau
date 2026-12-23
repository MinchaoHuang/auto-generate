-- 本地零件建模。静态装配使用模型坐标，装备装配使用挂点局部坐标。
local V, T, A = Vector3.new, CFrame.new, CFrame.Angles
local pi = math.pi
local Kit = {style=require(script.Parent.FormStyle)}
Kit.__index = Kit

function Kit.new(model, mount)
    assert(model:IsA("Model") and (mount == nil or mount:IsA("BasePart")), "invalid assembly")
    return setmetatable({model=model, mount=mount}, Kit)
end

function Kit:part(name, size, cf, color, material, shape)
    assert(size.X>0 and size.Y>0 and size.Z>0, "invalid size for "..name)
    local p
    if shape == "Wedge" or shape == "CornerWedge" then
        p = Instance.new(shape.."Part")
    else
        p = Instance.new("Part")
        p.Shape = Enum.PartType[shape or "Block"]
    end
    local mount = self.mount
    p.Name, p.Size, p.Color, p.Material = name, size, color, material or Enum.Material.SmoothPlastic
    p.Anchored, p.Massless, p.CanCollide = mount == nil, true, false
    p.CanTouch, p.CanQuery = false, false
    p.CastShadow = material ~= Enum.Material.Neon and size.Magnitude > .55
    p.TopSurface, p.BottomSurface = Enum.SurfaceType.Smooth, Enum.SurfaceType.Smooth
    p.CFrame = if mount then mount.CFrame*cf else cf
    if mount then
        local weld = Instance.new("WeldConstraint")
        weld.Part0, weld.Part1, weld.Parent = mount, p, p
        p:SetAttribute("FormMount",mount.Name)
    end
    p.Parent = self.model
    return p
end

function Kit:disc(name, cf, radius, thickness, color, material)
    return self:part(name,V(thickness,2*radius,2*radius),cf*A(0,0,pi/2),color,material,"Cylinder")
end

function Kit:bar(name, a, b, width, color, material, depth)
    local d = b-a
    assert(d.Magnitude > .0001, "zero length bar")
    local up = if math.abs(d.Unit.Y) > .999 then V(1,0,0) else V(0,1,0)
    return self:part(name,V(width,depth or width,d.Magnitude),CFrame.lookAt((a+b)*.5,b,up),color,material)
end

-- 用内切多边形的外侧边长连接各段，避免环的外沿出现缺口。
function Kit:ring(name, cf, radius, width, thickness, segments, color, material, a, z)
    a,z = a or 0,z or 2*pi
    assert(segments>=1 and segments%1==0 and segments<=128 and radius>width/2, "invalid ring")
    local step = (z-a)/segments
    assert(math.abs(step)<pi and step~=0, "invalid arc angle")
    local span = 2*(radius+width*.5)*math.tan(math.abs(step)*.5)
    local pieces = {}
    for i=1,segments do
        local frame = cf*A(0,0,a+(i-.5)*step)*T(radius,0,0)
        pieces[i] = self:part(name,V(width,span,thickness),frame,color,material)
    end
    return pieces
end

-- 一块中板、两块端板与四个楔角，互不叠面。局部 XY 为轮廓，Z 为厚度。
function Kit:plate(name, cf, size, bevel, color, material)
    local x,y,z = size.X,size.Y,size.Z
    local b = bevel
    assert(b>0 and b*2<math.min(x,y), "invalid bevel")
    local pieces = {}
    local function put(dim, frame, shape)
        table.insert(pieces,self:part(name,dim,cf*frame,color,material,shape))
    end
    put(V(x,y-2*b,z),T())
    for _,sy in {-1,1} do
        local cy = sy*(y-b)*.5
        put(V(x-2*b,b,z),T(0,cy,0))
        for _,sx in {-1,1} do
            local back = V(-sx,0,0)
            local up = V(0,sy,0)
            put(V(z,b,b),CFrame.fromMatrix(V(sx*(x-b)*.5,cy,0),up:Cross(back),up,back),"Wedge")
        end
    end
    return pieces
end

-- Studio 的 CornerWedgePart 顶点位于局部 (+X,+Y,-Z)。
-- 每个象限向中轴收拢，调换局部 X/Z 使镜像两侧都保持右手坐标系。
function Kit:gem(name, cf, size, color, material)
    local pieces = {}
    local half = size*.5
    for _,sy in {-1,1} do
        local up = V(0,sy,0)
        for _,sx in {-1,1} do
            for _,sz in {-1,1} do
                local center = V(sx*half.X,sy*half.Y,sz*half.Z)*.5
                local flip = sx*sy*sz > 0
                local right = if flip then V(0,0,-sz) else V(-sx,0,0)
                local dim = if flip then V(half.Z,half.Y,half.X) else half
                local frame = cf*CFrame.fromMatrix(center,right,up)
                table.insert(pieces,self:part(name,dim,frame,color,material,"CornerWedge"))
            end
        end
    end
    return pieces
end

return Kit
