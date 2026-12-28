-- 离线特效预览用的“假 Roblox”：给特效模板和 VfxRuntime 提供它们用到的那一小部分 API，在 luau 命令行里跑，不需要 Studio。
-- 只负责算：部件、光带、灯在哪一刻是什么样，粒子按发射器参数模拟。画图在 scripts/fx_render.py，时间推进在 FxDriver.luau。
-- 没实现的属性一读就报错（不返回 nil 糊弄过去）；模板用到新的 API 时在这里补。
-- Random 和 Roblox 逐位一致（PCG32，2026-12-27 对照 Studio 真实输出，见 tests/test_offline_fx.py），所以冰刺、碎块的位置和 Studio 相同。
local rawtype = typeof
local sin, cos, sqrt, abs, floor, min, max = math.sin, math.cos, math.sqrt, math.abs, math.floor, math.min, math.max

function typeof(v)
	local m = type(v) == "table" and getmetatable(v)
	return (m and m.__kind) or rawtype(v)
end

-- ---------------------------------------------------------------- Vector3 / Vector2
local V = { __kind = "Vector3" }
local function v3(x, y, z)
	return setmetatable({ X = x, Y = y, Z = z }, V)
end
local vm = {}
function vm.Dot(a, b) return a.X * b.X + a.Y * b.Y + a.Z * b.Z end
function vm.Cross(a, b) return v3(a.Y * b.Z - a.Z * b.Y, a.Z * b.X - a.X * b.Z, a.X * b.Y - a.Y * b.X) end
function vm.Lerp(a, b, t) return a + (b - a) * t end
function V.__index(a, k)
	if k == "Magnitude" then
		return sqrt(a.X * a.X + a.Y * a.Y + a.Z * a.Z)
	elseif k == "Unit" then
		return a / a.Magnitude
	end
	return vm[k] or error("离线预览没有 Vector3." .. tostring(k), 2)
end
function V.__add(a, b) return v3(a.X + b.X, a.Y + b.Y, a.Z + b.Z) end
function V.__sub(a, b) return v3(a.X - b.X, a.Y - b.Y, a.Z - b.Z) end
function V.__unm(a) return v3(-a.X, -a.Y, -a.Z) end
function V.__mul(a, b)
	if type(a) == "number" then return v3(a * b.X, a * b.Y, a * b.Z) end
	if type(b) == "number" then return v3(a.X * b, a.Y * b, a.Z * b) end
	return v3(a.X * b.X, a.Y * b.Y, a.Z * b.Z)
end
function V.__div(a, b)
	if type(b) == "number" then return v3(a.X / b, a.Y / b, a.Z / b) end
	return v3(a.X / b.X, a.Y / b.Y, a.Z / b.Z)
end
function V.__eq(a, b) return a.X == b.X and a.Y == b.Y and a.Z == b.Z end
Vector3 = { new = function(x, y, z) return v3(x or 0, y or 0, z or 0) end, zero = v3(0, 0, 0), one = v3(1, 1, 1),
	xAxis = v3(1, 0, 0), yAxis = v3(0, 1, 0), zAxis = v3(0, 0, 1) }

local V2 = { __kind = "Vector2" }
V2.__index = V2
function V2.__mul(a, b) return setmetatable({ X = a.X * b, Y = a.Y * b }, V2) end
Vector2 = { new = function(x, y) return setmetatable({ X = x or 0, Y = y or 0 }, V2) end }
Vector2.one, Vector2.zero = Vector2.new(1, 1), Vector2.new(0, 0)

-- ---------------------------------------------------------------- CFrame：[1..3] 位置，[4..12] 旋转（按行）
local C = { __kind = "CFrame" }
local function cf(...)
	return setmetatable({ ... }, C)
end
local cm = {}
function cm.Inverse(a)
	local x, y, z = a[1], a[2], a[3]
	return cf(-(a[4] * x + a[7] * y + a[10] * z), -(a[5] * x + a[8] * y + a[11] * z), -(a[6] * x + a[9] * y + a[12] * z),
		a[4], a[7], a[10], a[5], a[8], a[11], a[6], a[9], a[12])
end
function cm.ToOrientation(a) -- YXZ
	return math.asin(math.clamp(-a[9], -1, 1)), math.atan2(a[6], a[12]), math.atan2(a[7], a[8])
end
function cm.VectorToWorldSpace(a, v)
	return v3(a[4] * v.X + a[5] * v.Y + a[6] * v.Z, a[7] * v.X + a[8] * v.Y + a[9] * v.Z, a[10] * v.X + a[11] * v.Y + a[12] * v.Z)
end
function cm.PointToWorldSpace(a, v) return a * v end
function cm.PointToObjectSpace(a, v) return a:Inverse() * v end
function cm.ToWorldSpace(a, b) return a * b end
function cm.ToObjectSpace(a, b) return a:Inverse() * b end
function C.__index(a, k)
	if k == "Position" then return v3(a[1], a[2], a[3])
	elseif k == "Rotation" then return cf(0, 0, 0, a[4], a[5], a[6], a[7], a[8], a[9], a[10], a[11], a[12])
	elseif k == "X" then return a[1]
	elseif k == "Y" then return a[2]
	elseif k == "Z" then return a[3]
	elseif k == "RightVector" or k == "XVector" then return v3(a[4], a[7], a[10])
	elseif k == "UpVector" or k == "YVector" then return v3(a[5], a[8], a[11])
	elseif k == "ZVector" then return v3(a[6], a[9], a[12])
	elseif k == "LookVector" then return v3(-a[6], -a[9], -a[12])
	end
	return cm[k] or error("离线预览没有 CFrame." .. tostring(k), 2)
end
function C.__mul(a, b)
	if getmetatable(b) == V then
		return v3(a[1] + a[4] * b.X + a[5] * b.Y + a[6] * b.Z, a[2] + a[7] * b.X + a[8] * b.Y + a[9] * b.Z, a[3] + a[10] * b.X + a[11] * b.Y + a[12] * b.Z)
	end
	local r = { a[1] + a[4] * b[1] + a[5] * b[2] + a[6] * b[3], a[2] + a[7] * b[1] + a[8] * b[2] + a[9] * b[3], a[3] + a[10] * b[1] + a[11] * b[2] + a[12] * b[3] }
	for i = 4, 10, 3 do
		for j = 4, 6 do
			r[i + j - 4] = a[i] * b[j] + a[i + 1] * b[j + 3] + a[i + 2] * b[j + 6]
		end
	end
	return setmetatable(r, C)
end
function C.__add(a, v)
	return cf(a[1] + v.X, a[2] + v.Y, a[3] + v.Z, a[4], a[5], a[6], a[7], a[8], a[9], a[10], a[11], a[12])
end
function C.__sub(a, v) return a + -v end
CFrame = {}
CFrame.identity = cf(0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1)
function CFrame.fromMatrix(p, x, y, z)
	z = z or x:Cross(y).Unit
	return cf(p.X, p.Y, p.Z, x.X, y.X, z.X, x.Y, y.Y, z.Y, x.Z, y.Z, z.Z)
end
function CFrame.lookAt(eye, at, up)
	local z = (eye - at).Unit
	local x = (up or Vector3.yAxis):Cross(z)
	x = if x.Magnitude > 1e-6 then x.Unit else Vector3.xAxis
	return CFrame.fromMatrix(eye, x, z:Cross(x), z)
end
function CFrame.new(x, y, z, ...)
	if x == nil then return CFrame.identity end
	if type(x) ~= "number" then
		return if y then CFrame.lookAt(x, y) else cf(x.X, x.Y, x.Z, 1, 0, 0, 0, 1, 0, 0, 0, 1)
	end
	if select("#", ...) == 9 then return cf(x, y, z, ...) end
	assert(select("#", ...) == 0, "离线预览的 CFrame.new 只支持位置、位置加目标、12 个数")
	return cf(x, y, z, 1, 0, 0, 0, 1, 0, 0, 0, 1)
end
function CFrame.fromAxisAngle(v, t)
	local u, c, s = v.Unit, cos(t), sin(t)
	local x, y, z, k = u.X, u.Y, u.Z, 1 - c
	return cf(0, 0, 0, c + x * x * k, x * y * k - z * s, x * z * k + y * s, y * x * k + z * s, c + y * y * k, y * z * k - x * s, z * x * k - y * s, z * y * k + x * s, c + z * z * k)
end
function CFrame.Angles(x, y, z)
	return CFrame.fromAxisAngle(Vector3.xAxis, x) * CFrame.fromAxisAngle(Vector3.yAxis, y) * CFrame.fromAxisAngle(Vector3.zAxis, z)
end
CFrame.fromEulerAnglesXYZ = CFrame.Angles
function CFrame.fromOrientation(x, y, z)
	return CFrame.fromAxisAngle(Vector3.yAxis, y) * CFrame.fromAxisAngle(Vector3.xAxis, x) * CFrame.fromAxisAngle(Vector3.zAxis, z)
end
function cm.Lerp(a, b, t) -- 位置直线，旋转走最短弧
	local r = a.Rotation:Inverse() * b.Rotation
	local ang = math.acos(math.clamp((r[4] + r[8] + r[12] - 1) / 2, -1, 1))
	local axis = v3(r[11] - r[9], r[6] - r[10], r[7] - r[5])
	local rot = a.Rotation
	if ang > 1e-6 then
		if axis.Magnitude < 1e-6 then -- 正好半圈
			axis = v3(sqrt(max(0, (r[4] + 1) / 2)), sqrt(max(0, (r[8] + 1) / 2)), sqrt(max(0, (r[12] + 1) / 2)))
			if axis.X > 0.1 then
				axis = v3(axis.X, if r[5] < 0 then -axis.Y else axis.Y, if r[6] < 0 then -axis.Z else axis.Z)
			elseif r[9] < 0 then
				axis = v3(axis.X, axis.Y, -axis.Z)
			end
		end
		rot *= CFrame.fromAxisAngle(axis, ang * t)
	end
	return rot + a.Position:Lerp(b.Position, t)
end

-- ---------------------------------------------------------------- 颜色和序列
local Col = { __kind = "Color3" }
local colm = {}
Col.__index = colm
Color3 = { new = function(r, g, b) return setmetatable({ R = r or 0, G = g or 0, B = b or 0 }, Col) end }
function Color3.fromRGB(r, g, b) return Color3.new(r / 255, g / 255, b / 255) end
function colm.Lerp(a, b, t) return Color3.new(a.R + (b.R - a.R) * t, a.G + (b.G - a.G) * t, a.B + (b.B - a.B) * t) end

local function sequence(kind: string)
	local S = { __kind = kind }
	S.__index = S
	return { new = function(a, b)
		if type(a) == "table" and getmetatable(a) == nil then return setmetatable({ Keypoints = a }, S) end
		return setmetatable({ Keypoints = { { Time = 0, Value = a, Envelope = 0 }, { Time = 1, Value = if b == nil then a else b, Envelope = 0 } } }, S)
	end }
end
NumberSequence, ColorSequence = sequence("NumberSequence"), sequence("ColorSequence")
NumberSequenceKeypoint = { new = function(t, v, e) return { Time = t, Value = v, Envelope = e or 0 } end }
ColorSequenceKeypoint = { new = function(t, v) return { Time = t, Value = v } end }
NumberRange = { new = function(a, b) return { Min = a, Max = b or a } end }
TweenInfo = { new = function(t, style, dir) return { Time = t or 1, Style = style and style.Name or "Quad", Dir = dir and dir.Name or "Out" } end }

-- 序列在 t 处的值；env 是 -1..1 的随机数，乘上 Envelope
local function at(seq, t: number, env: number?)
	local ks = seq.Keypoints
	local function val(k) return if env and k.Envelope ~= 0 then k.Value + env * k.Envelope else k.Value end
	if t <= ks[1].Time then return val(ks[1]) end
	for i = 2, #ks do
		local a, b = ks[i - 1], ks[i]
		if t < b.Time then
			local x, va, vb = (t - a.Time) / max(b.Time - a.Time, 1e-6), val(a), val(b)
			if type(va) == "number" then return va + (vb - va) * x end
			return va:Lerp(vb, x)
		end
	end
	return val(ks[#ks])
end

-- ---------------------------------------------------------------- Random：PCG32，和 Roblox 一致。64 位状态拆成 4 个 16 位
local Rnd = { __kind = "Random" }
Rnd.__index = Rnd
local M1, M2, M3, M4 = 0x7F2D, 0x4C95, 0xF42D, 0x5851 -- 6364136223846793005 从低到高
local function next32(r): number
	local a, b, c, d = r[1], r[2], r[3], r[4]
	local n = a * M1 + 105
	local lo = n % 65536
	n = floor(n / 65536) + a * M2 + b * M1
	local l2 = n % 65536
	n = floor(n / 65536) + a * M3 + b * M2 + c * M1
	local l3 = n % 65536
	n = floor(n / 65536) + a * M4 + b * M3 + c * M2 + d * M1
	r[1], r[2], r[3], r[4] = lo, l2, l3, n % 65536
	local hi32, lo32 = d * 65536 + c, b * 65536 + a
	-- ((old >> 18) ^ old) >> 27 的低 32 位，再按 old >> 59 右旋
	local sl = bit32.bor(bit32.rshift(lo32, 18), bit32.lshift(hi32, 14))
	local xl, xh = bit32.bxor(sl, lo32), bit32.bxor(bit32.rshift(hi32, 18), hi32)
	return bit32.rrotate(bit32.bor(bit32.rshift(xl, 27), bit32.lshift(xh, 5)), bit32.rshift(hi32, 27))
end
Random = { new = function(seed: number?)
	local r = setmetatable({ 0, 0, 0, 0 }, Rnd)
	next32(r)
	local s = floor(seed or 0) -- 64 位加法
	local neg = if s < 0 then 65535 else 0
	local n = 0
	for i = 1, 4 do
		n += r[i] + (if i <= 2 then bit32.extract(s % 4294967296, (i - 1) * 16, 16) elseif neg > 0 then neg else floor(s / 4294967296) % 65536 * (if i == 3 then 1 else 0))
		r[i] = n % 65536
		n = floor(n / 65536)
	end
	next32(r)
	return r
end }
function Rnd.NextNumber(r, a: number?, b: number?): number
	local l = next32(r)
	local u = (l / 4294967296 + next32(r)) / 4294967296
	return if a then a + ((b :: number) - a) * u else u
end
function Rnd.NextInteger(r, a: number, b: number): number
	return a + min(floor(r:NextNumber() * (b - a + 1)), b - a)
end
function Rnd.NextUnitVector(r)
	local ang = next32(r) / 4294967296 * 2 * math.pi
	local z = next32(r) / 4294967296 * 2 - 1
	local q = sqrt(max(0, 1 - z * z))
	return v3(q * cos(ang), q * sin(ang), z)
end

-- ---------------------------------------------------------------- Enum、信号、时钟
local function autoEnum(path)
	return setmetatable({}, { __index = function(t, k)
		local v = { Name = k, EnumType = path }
		t[k] = v
		return v
	end })
end
Enum = setmetatable({}, { __index = function(t, k)
	local e = autoEnum(k)
	t[k] = e
	return e
end })

local function signal()
	local s = { list = {} }
	function s.Connect(_, fn)
		local c = { Connected = true }
		s.list[c] = fn
		function c.Disconnect()
			c.Connected = false
			s.list[c] = nil
		end
		return c
	end
	function s.Once(_, fn)
		local c
		c = s:Connect(function(...)
			c.Disconnect()
			fn(...)
		end)
		return c
	end
	function s.fire(...)
		for _, fn in table.clone(s.list) do fn(...) end
	end
	return s
end

local Shim: any = { now = 0, warnings = {}, notDrawn = {}, at = at, signal = signal }
os = { clock = function() return Shim.now end, time = os.time }
function warn(...)
	local out = {}
	for _, x in { ... } do table.insert(out, tostring(x)) end
	local line = table.concat(out, " ")
	if not table.find(Shim.warnings, line) then table.insert(Shim.warnings, line) end
end

local queue = {}
local function resume(co, ...)
	local ok, err = coroutine.resume(co, ...)
	if not ok then warn(err) end
end
task = {}
function task.spawn(fn, ...)
	local co = coroutine.create(fn)
	resume(co, ...)
	return co
end
function task.delay(t, fn, ...)
	local e = { at = Shim.now + (t or 0), co = coroutine.create(fn), args = { ... } }
	table.insert(queue, e)
	return e
end
function task.defer(fn, ...) return task.delay(0, fn, ...) end
function task.wait(t)
	table.insert(queue, { at = Shim.now + max(t or 0, 1e-4), co = coroutine.running(), args = {} })
	return coroutine.yield()
end
function task.cancel(e) e.dead = true end

-- ---------------------------------------------------------------- Instance
local DEFAULTS = {
	BasePart = { Transparency = 0, Color = Color3.fromRGB(163, 162, 165), Size = v3(4, 1.2, 2), CFrame = CFrame.identity, Material = Enum.Material.Plastic,
		Anchored = false, CanCollide = true, CastShadow = true, Shape = Enum.PartType.Block, Reflectance = 0 },
	Attachment = { CFrame = CFrame.identity },
	Beam = { Width0 = 1, Width1 = 1, CurveSize0 = 0, CurveSize1 = 0, Segments = 10, FaceCamera = false, LightInfluence = 0, LightEmission = 0, Brightness = 1,
		ZOffset = 0, Enabled = true, Color = ColorSequence.new(Color3.new(1, 1, 1)), Transparency = NumberSequence.new(0.5),
		Texture = "", TextureLength = 1, TextureMode = Enum.TextureMode.Stretch, TextureSpeed = 1 },
	Trail = { Texture = "", TextureLength = 1, TextureMode = Enum.TextureMode.Stretch, Lifetime = 2, LightEmission = 0, LightInfluence = 0, Brightness = 1, FaceCamera = false, MinLength = 0.1, Enabled = true,
		WidthScale = NumberSequence.new(1), Color = ColorSequence.new(Color3.new(1, 1, 1)), Transparency = NumberSequence.new(0.5) },
	ParticleEmitter = { Rate = 20, Enabled = true, TimeScale = 1, Texture = "rbxasset://textures/particles/sparkles_main.dds", Color = ColorSequence.new(Color3.new(1, 1, 1)),
		LightEmission = 0, LightInfluence = 0, Brightness = 1, Size = NumberSequence.new(1), Transparency = NumberSequence.new(0), Squash = NumberSequence.new(0),
		Lifetime = NumberRange.new(5, 10), Speed = NumberRange.new(5), SpreadAngle = Vector2.new(0, 0), Drag = 0, Acceleration = v3(0, 0, 0), Rotation = NumberRange.new(0),
		RotSpeed = NumberRange.new(0), ZOffset = 0, LockedToPart = false, Orientation = Enum.ParticleOrientation.FacingCamera, EmissionDirection = Enum.NormalId.Top,
		Shape = Enum.ParticleEmitterShape.Box, ShapeStyle = Enum.ParticleEmitterShapeStyle.Volume, ShapeInOut = Enum.ParticleEmitterShapeInOut.Outward },
	PointLight = { Range = 8, Brightness = 1, Color = Color3.new(1, 1, 1), Enabled = true, Shadows = false },
	SpotLight = { Range = 16, Brightness = 1, Color = Color3.new(1, 1, 1), Enabled = true, Angle = 90, Face = Enum.NormalId.Front, Shadows = false },
	SpecialMesh = { MeshType = Enum.MeshType.Head, Scale = v3(1, 1, 1) },
	Camera = { CFrame = CFrame.identity, FieldOfView = 70, CameraType = Enum.CameraType.Custom },
	Folder = {}, Model = {}, Workspace = {}, WedgePart = {}, Part = {},
}
-- 能写但离线用不上的属性。不在这里和 DEFAULTS 里的名字一写就报错，免得拼错的属性到了 Studio 才出错
local ALSO = { any = "Name Parent Archivable", BasePart = "Position Orientation Rotation CanQuery CanTouch Massless Locked TopSurface BottomSurface LeftSurface RightSurface FrontSurface BackSurface MaterialVariant",
	Attachment = "Position Orientation WorldPosition WorldCFrame Visible", Beam = "Attachment0 Attachment1",
	Trail = "Attachment0 Attachment1 MaxLength", SpecialMesh = "Offset VertexColor MeshId TextureId",
	ParticleEmitter = "VelocityInheritance WindAffectsDrag ShapePartial FlipbookLayout FlipbookMode FlipbookFramerate FlipbookStartRandom",
	Camera = "Focus", Workspace = "CurrentCamera" }
for k, v in ALSO do
	local set = {}
	for n in v:gmatch("%S+") do set[n] = true end
	ALSO[k] = set
end
local NOT_DRAWN = { Highlight = "轮廓光", BloomEffect = "后期", ColorCorrectionEffect = "后期", SunRaysEffect = "后期", DepthOfFieldEffect = "后期", BlurEffect = "后期",
	AudioPlayer = "声音", AudioEmitter = "声音", Wire = "声音", Sound = "声音" }
local PARTS = { Part = true, WedgePart = true }
local raw = setmetatable({}, { __mode = "k" }) -- 实例 → {class, props, children}
local Inst = { __kind = "Instance" }
local im = {}

local function detach(self)
	local p = raw[self].props.Parent
	if p then
		local ch = raw[p].children
		local i = table.find(ch, self)
		if i then table.remove(ch, i) end
	end
end
local function worldOf(self)
	local d = raw[self]
	if d.class == "Attachment" then
		local p = d.props.Parent
		return (if p then worldOf(p) else CFrame.identity) * (d.props.CFrame or CFrame.identity)
	end
	return d.props.CFrame or CFrame.identity
end
function im.IsA(self, c)
	local k = raw[self].class
	return k == c or c == "Instance" or (c == "BasePart" and PARTS[k] == true) or (c == "Light" and k:sub(-5) == "Light") or (c == "DataModelMesh" and k == "SpecialMesh")
end
function im.GetChildren(self) return table.clone(raw[self].children) end
function im.GetDescendants(self)
	local out = {}
	local function walk(x)
		for _, c in raw[x].children do
			table.insert(out, c)
			walk(c)
		end
	end
	walk(self)
	return out
end
function im.FindFirstChild(self, name, deep)
	for _, c in if deep then self:GetDescendants() else raw[self].children do
		if c.Name == name then return c end
	end
	return nil
end
function im.FindFirstChildOfClass(self, class)
	for _, c in raw[self].children do
		if raw[c].class == class then return c end
	end
	return nil
end
im.FindFirstChildWhichIsA = function(self, class)
	for _, c in raw[self].children do
		if c:IsA(class) then return c end
	end
	return nil
end
function im.Destroy(self)
	detach(self)
	raw[self].props.Parent = nil
	raw[self].dead = true
	for _, c in table.clone(raw[self].children) do c:Destroy() end
end
function im.IsDescendantOf(self, other)
	local p = raw[self].props.Parent
	while p do
		if p == other then return true end
		p = raw[p].props.Parent
	end
	return false
end
function im.Clone(self)
	local d = raw[self]
	local c = Instance.new(d.class)
	for k, v in d.props do
		if k ~= "Parent" then raw[c].props[k] = v end
	end
	raw[c].attrs, raw[c].body = table.clone(d.attrs), d.body
	for _, x in d.children do x:Clone().Parent = c end
	return c
end
function im.GetAttribute(self, k) return raw[self].attrs[k] end
function im.SetAttribute(self, k, v) raw[self].attrs[k] = v end
function im.Emit(self, n) raw[self].pending = (raw[self].pending or 0) + (n or 16) end
function im.Raycast(_, origin, dir)
	if dir.Y >= 0 or origin.Y < Shim.groundY or origin.Y + dir.Y > Shim.groundY then return nil end
	local k = (Shim.groundY - origin.Y) / dir.Y
	return { Position = origin + dir * k, Normal = Vector3.yAxis, Distance = (dir * k).Magnitude }
end
function Inst.__index(self, k)
	local d = raw[self]
	local v = d.props[k]
	if v ~= nil then return v end
	if k == "Parent" then return nil end
	if k == "Position" and (d.class == "Attachment" or PARTS[d.class]) then return (d.props.CFrame or CFrame.identity).Position end
	if k == "WorldPosition" and d.class == "Attachment" then return worldOf(self).Position end
	if k == "WorldCFrame" and d.class == "Attachment" then return worldOf(self) end
	if PARTS[d.class] and DEFAULTS.BasePart[k] ~= nil then return DEFAULTS.BasePart[k] end
	local def = DEFAULTS[d.class]
	if def and def[k] ~= nil then return def[k] end
	if im[k] then return im[k] end
	local child = im.FindFirstChild(self, k)
	if child then return child end
	if NOT_DRAWN[d.class] then return 0 end
	error(`离线预览没有 {d.class}.{tostring(k)}`, 2)
end
function Inst.__newindex(self, k, v)
	local d = raw[self]
	if Shim.locked and (d.body and d.props.Parent == Shim.locked or self == Shim.locked or k == "Parent" and v and (v == Shim.locked or v:IsDescendantOf(Shim.locked))) then
		error("画笔不能改角色，也不能往角色身上挂东西（" .. tostring(k) .. "）", 2)
	end
	local base = if PARTS[d.class] then "BasePart" else d.class
	if not NOT_DRAWN[d.class] and not ALSO.any[k] and DEFAULTS[base][k] == nil and not (ALSO[base] and ALSO[base][k]) then
		error(`{d.class} 没有属性 {tostring(k)}，或离线预览不认识它`, 2)
	end
	if k == "Parent" then
		assert(not d.dead or v == nil, "已经 Destroy 的实例不能再设 Parent")
		detach(self)
		d.props.Parent = v
		if v then table.insert(raw[v].children, self) end
		if NOT_DRAWN[d.class] then Shim.notDrawn[NOT_DRAWN[d.class]] = true end
	elseif k == "Position" and (d.class == "Attachment" or PARTS[d.class]) then
		d.props.CFrame = (d.props.CFrame or CFrame.identity).Rotation + v
	elseif k == "Orientation" and typeof(v) == "Vector3" then
		d.props.CFrame = CFrame.fromOrientation(math.rad(v.X), math.rad(v.Y), math.rad(v.Z)) + self.Position
	elseif k == "WorldPosition" then
		d.props.CFrame = (d.props.CFrame or CFrame.identity).Rotation + worldOf(d.props.Parent):Inverse() * v
	elseif k == "WorldCFrame" then
		d.props.CFrame = worldOf(d.props.Parent):Inverse() * v
	else
		d.props[k] = v
	end
end
Instance = { new = function(class, parent)
	assert(DEFAULTS[class] or NOT_DRAWN[class], "离线预览没有 " .. tostring(class) .. " 这种实例，在 studio/offline/RobloxShim.luau 里补")
	local self = setmetatable({}, Inst)
	raw[self] = { class = class, props = { Name = class }, children = {}, attrs = {} }
	if parent then self.Parent = parent end
	return self
end }
RaycastParams = { new = function() return {} end }

workspace = Instance.new("Workspace")
workspace.CurrentCamera = Instance.new("Camera")
local heartbeat = signal()
local bound = {}
local tweens = {}
local STYLE = { Linear = 1, Sine = 1.6, Quad = 2, Cubic = 3, Quart = 4, Quint = 5, Exponential = 7 }
local lighting = Instance.new("Folder")
local services = {
	RunService = { Heartbeat = heartbeat, RenderStepped = heartbeat, PreRender = heartbeat, IsRunning = function() return false end, IsClient = function() return true end,
		BindToRenderStep = function(_, name, _, fn) bound[name] = fn end, UnbindFromRenderStep = function(_, name) bound[name] = nil end },
	Players = {}, UserInputService = {}, Lighting = lighting,
	TweenService = { Create = function(_, inst, info, goal)
		local done = signal()
		return { Completed = done, Cancel = function() end, Play = function()
			local from = {}
			for k in goal do from[k] = inst[k] end
			table.insert(tweens, { inst = inst, info = info, goal = goal, from = from, t0 = Shim.now, done = done })
		end }
	end },
}
game = { GetService = function(_, name) return services[name] or error("离线预览没有服务 " .. name, 2) end }

-- ---------------------------------------------------------------- 时间推进：定时器、补间、粒子、拖尾
local FACE = { Top = v3(0, 1, 0), Bottom = v3(0, -1, 0), Front = v3(0, 0, -1), Back = v3(0, 0, 1), Left = v3(-1, 0, 0), Right = v3(1, 0, 0) }
local rng = Random.new(7) -- 粒子自己的随机数：同一份计划每次出图一样。Studio 里粒子本来就每次不同

local function spawnOne(self, d, host, dt)
	local size = if PARTS[raw[host].class] then host.Size else Vector3.zero
	local w = worldOf(host)
	local off
	if self.Shape.Name == "Cylinder" or self.Shape.Name == "Disc" then
		local a, r = rng:NextNumber(0, 2 * math.pi), if self.ShapeStyle.Name == "Surface" then 1 else sqrt(rng:NextNumber())
		off = v3(cos(a) * r * size.X / 2, if self.Shape.Name == "Disc" then 0 else rng:NextNumber(-0.5, 0.5) * size.Y, sin(a) * r * size.Z / 2)
	elseif self.Shape.Name == "Sphere" then
		off = rng:NextUnitVector() * (if self.ShapeStyle.Name == "Surface" then 1 else rng:NextNumber() ^ (1 / 3)) * size / 2
	else
		off = v3(rng:NextNumber(-0.5, 0.5) * size.X, rng:NextNumber(-0.5, 0.5) * size.Y, rng:NextNumber(-0.5, 0.5) * size.Z)
	end
	local dir = FACE[self.EmissionDirection.Name]
	if self.Shape.Name == "Cylinder" and self.ShapeStyle.Name == "Surface" and size.Magnitude > 0 then
		dir = v3(off.X, 0, off.Z).Unit
	end
	local sp = self.SpreadAngle
	if sp.X > 0 or sp.Y > 0 then
		local side = (if abs(dir.Y) < 0.9 then Vector3.yAxis else Vector3.xAxis):Cross(dir).Unit
		local ax, ay = math.rad(rng:NextNumber(-sp.X, sp.X)), math.rad(rng:NextNumber(-sp.Y, sp.Y))
		dir = CFrame.fromAxisAngle(side, ax) * CFrame.fromAxisAngle(side:Cross(dir), ay) * dir
	end
	local p = { age = rng:NextNumber() * dt, life = rng:NextNumber(self.Lifetime.Min, self.Lifetime.Max), rot = rng:NextNumber(self.Rotation.Min, self.Rotation.Max),
		spin = rng:NextNumber(self.RotSpeed.Min, self.RotSpeed.Max), env = rng:NextNumber(-1, 1), id = rng:NextInteger(0, 9999) }
	p.pos, p.vel = w * off, w:VectorToWorldSpace(dir) * rng:NextNumber(self.Speed.Min, self.Speed.Max)
	p.locked = if self.LockedToPart then w:Inverse() * p.pos else nil
	table.insert(d.live, p)
end

local function stepParticles(self, dt)
	local d = raw[self]
	local host = d.props.Parent
	d.live = d.live or {}
	dt *= self.TimeScale
	local keep = {}
	local drag = 0.5 ^ (self.Drag * dt)
	for _, p in d.live do
		p.age += dt
		if p.age < p.life then
			p.vel = p.vel * drag + self.Acceleration * dt
			p.pos += p.vel * dt
			p.rot += p.spin * dt
			table.insert(keep, p)
		end
	end
	d.live = keep
	d.owed = (d.owed or 0) + (if self.Enabled then self.Rate * dt else 0)
	for _ = 1, floor(d.owed) do spawnOne(self, d, host, dt) end
	d.owed %= 1
	for _ = 1, d.pending or 0 do spawnOne(self, d, host, 0) end
	d.pending = 0
end

local function stepTrail(self)
	local d = raw[self]
	d.path = d.path or {}
	if self.Enabled then
		table.insert(d.path, { Shim.now, self.Attachment0.WorldPosition, self.Attachment1.WorldPosition })
	end
	while d.path[1] and Shim.now - d.path[1][1] > self.Lifetime do table.remove(d.path, 1) end
end

function Shim.timers()
	table.sort(queue, function(a, b) return a.at < b.at end)
	while queue[1] and queue[1].at <= Shim.now + 1e-6 do
		local e = table.remove(queue, 1)
		if not e.dead then resume(e.co, table.unpack(e.args)) end
		table.sort(queue, function(a, b) return a.at < b.at end)
	end
	heartbeat.fire(0)
	for _, fn in table.clone(bound) do fn(0) end
	for i = #tweens, 1, -1 do
		local w = tweens[i]
		local x = math.clamp((Shim.now - w.t0) / max(w.info.Time, 1e-4), 0, 1)
		local n = STYLE[w.info.Style] or 2
		local k = if w.info.Dir == "In" then x ^ n elseif w.info.Dir == "Out" then 1 - (1 - x) ^ n else x * x * (3 - 2 * x)
		for prop, b in w.goal do
			local a = w.from[prop]
			w.inst[prop] = if type(a) == "number" then a + (b - a) * k else a:Lerp(b, k)
		end
		if x >= 1 then
			table.remove(tweens, i)
			w.done.fire()
		end
	end
end
function Shim.simulate(dt)
	for _, x in workspace:GetDescendants() do
		local c = raw[x].class
		if c == "ParticleEmitter" then stepParticles(x, dt) elseif c == "Trail" then stepTrail(x) end
	end
end

-- ---------------------------------------------------------------- 快照：这一刻要画的东西，都是世界坐标
local function push(out, ...)
	for _, v in { ... } do
		if type(v) == "number" then
			table.insert(out, v)
		elseif getmetatable(v) == Col then
			table.insert(out, v.R) table.insert(out, v.G) table.insert(out, v.B)
		else
			table.insert(out, v.X) table.insert(out, v.Y) table.insert(out, v.Z)
		end
	end
	return out
end
function Shim.markBody(part, name) raw[part].body = name end
-- 每一层（fx_layers 的一个文件夹）现在有多少部件、光带、粒子
function Shim.count()
	local out = {}
	local store = workspace:FindFirstChild("AnimgenFx_Layers")
	for _, f in if store then store:GetChildren() else {} do
		local parts, beams, particles = 0, 0, 0
		for _, x in f:GetDescendants() do
			local c = raw[x].class
			if PARTS[c] then parts += 1
			elseif c == "Beam" and x.Enabled then beams += 1
			elseif c == "Trail" and raw[x].path then beams += #raw[x].path
			elseif c == "ParticleEmitter" and raw[x].live then particles += #raw[x].live end
		end
		table.insert(out, { f:GetAttribute("layer") or 0, parts, beams, particles })
	end
	return out
end
-- 特效放完后还留在场上的东西（角色和镜头除外）
function Shim.left(character)
	local out = {}
	for _, x in workspace:GetDescendants() do
		if x ~= character and x.Name ~= "AnimgenFx_Layers" and not raw[x].body and raw[x].class ~= "Camera" then table.insert(out, raw[x].class) end
	end
	return out
end
local MESH = { Sphere = "ball", Cylinder = "cylinder", Brick = "block", Wedge = "wedge" }
local function shapeOf(x)
	local m, size = x:FindFirstChildOfClass("SpecialMesh"), x.Size
	if m then
		local s = MESH[m.MeshType.Name]
		if not s then warn("离线预览不会画 SpecialMesh 的 " .. m.MeshType.Name .. "，当成方块画") end
		return s or "block", size * m.Scale
	end
	local s = if raw[x].class == "WedgePart" then "wedge" else x.Shape.Name:lower()
	if s == "ball" then size = Vector3.one * min(size.X, size.Y, size.Z) -- Roblox 的球不会压扁，要椭球得用 SpecialMesh
	elseif s == "cylinder" then size = v3(size.X, min(size.Y, size.Z), min(size.Y, size.Z))
	elseif s ~= "wedge" and s ~= "block" then
		warn("离线预览不会画 Shape " .. x.Shape.Name .. "，当成方块画")
		s = "block"
	end
	return s, size
end

-- 贴图文件名（不带目录和扩展名），画图那边按它找替身；没有贴图是空串
local function texName(x) return x.Texture:match("([%w_]+)%.%w+$") or x.Texture end
-- 光带、拖尾的贴图：{名字, 沿长度重复几遍, 起点挪多少}。Stretch：整条重复 TextureLength 遍；Wrap、Static：每 TextureLength stud 一遍
local function texAlong(x, length: number, speed: number)
	if x.Texture == "" then return nil end
	local n = if x.TextureMode == Enum.TextureMode.Stretch then x.TextureLength else length / max(x.TextureLength, 1e-4)
	return { name = texName(x), rep = n, shift = -(speed * Shim.now) % 1 }
end
local function trailLength(path): number
	local n = 0
	for i = 2, #path do n += ((path[i][2] + path[i][3]) / 2 - (path[i - 1][2] + path[i - 1][3]) / 2).Magnitude end
	return n
end
function Shim.snapshot(character)
	local eye = workspace.CurrentCamera.CFrame.Position
	local s = { parts = {}, beams = {}, beam_tex = {}, beam_ramp = {}, strips = {}, lights = {}, particles = {} }
	for _, x in workspace:GetDescendants() do
		local c = raw[x].class
		if PARTS[c] and x.Transparency < 0.995 and x.Parent ~= character then
			local shape, size = shapeOf(x)
			table.insert(s.parts, { shape = shape, body = raw[x].body, cf = table.clone(x.CFrame), size = push({}, size), color = push({}, x.Color), alpha = 1 - x.Transparency, material = x.Material.Name, shadow = x.CastShadow })
		elseif c == "Beam" and x.Enabled then
			local a0, a1 = x.Attachment0, x.Attachment1
			local w0, w1 = a0.WorldCFrame, a1.WorldCFrame
			local ca, cb, ta, tb = x.Color.Keypoints, x.Color.Keypoints, x.Transparency.Keypoints, x.Transparency.Keypoints
			local y0, y1 = w0.UpVector, w1.UpVector
			if x.FaceCamera then
				local d = w1.Position - w0.Position
				y0 = (eye - w0.Position):Cross(d).Unit
				y1 = (eye - w1.Position):Cross(d).Unit
			end
			local p0, p1, p2, p3 = w0.Position, w0.Position + w0.RightVector * x.CurveSize0, w1.Position - w1.RightVector * x.CurveSize1, w1.Position
			local id = tostring(#s.beams)
			if x.Texture ~= "" then
				local length, last = 0, p0
				for i = 1, 10 do
					local u = i / 10
					local p = p0 * (1 - u) ^ 3 + p1 * (3 * u * (1 - u) ^ 2) + p2 * (3 * u * u * (1 - u)) + p3 * u ^ 3
					length, last = length + (p - last).Magnitude, p
				end
				s.beam_tex[id] = texAlong(x, length, x.TextureSpeed)
			end
			if #ca > 2 or #ta > 2 then -- 中间还有关键点：每段的端点各取一次（Roblox 也只在这些点上变色）
				local ramp = {}
				for i = 0, max(1, x.Segments) do
					local u = i / max(1, x.Segments)
					table.insert(ramp, push({}, at(x.Color, u), 1 - at(x.Transparency, u)))
				end
				s.beam_ramp[id] = ramp
			end
			table.insert(s.beams, push({}, p0, p1, p2, p3,
				y0, y1, x.Width0, x.Width1, ca[1].Value, cb[#cb].Value, 1 - ta[1].Value, 1 - tb[#tb].Value, x.LightEmission, x.Brightness, x.ZOffset, x.Segments))
		elseif c == "Trail" and raw[x].path and #raw[x].path > 1 then
			local pts, path = {}, raw[x].path
			for i, p in path do
				local u = (Shim.now - p[1]) / max(x.Lifetime, 1e-4)
				local mid, half = (p[2] + p[3]) / 2, (p[2] - p[3]) / 2
				if x.FaceCamera then
					local d = path[min(i + 1, #path)][2] - path[max(i - 1, 1)][2]
					local side = (eye - mid):Cross(d)
					half = if side.Magnitude > 1e-4 then side.Unit * half.Magnitude else half
				end
				half *= at(x.WidthScale, u)
				table.insert(pts, push({}, mid + half, mid - half, at(x.Color, u), 1 - at(x.Transparency, u)))
			end
			table.insert(s.strips, { points = pts, emission = x.LightEmission, bright = x.Brightness, tex = texAlong(x, trailLength(path), 0) })
		elseif (c == "PointLight" or c == "SpotLight") and x.Enabled and x.Brightness > 0.001 then
			table.insert(s.lights, push({}, worldOf(x.Parent).Position, x.Color, x.Range, x.Brightness))
		elseif c == "ParticleEmitter" and raw[x].live and #raw[x].live > 0 then
			local list, host = {}, worldOf(x.Parent)
			for _, p in raw[x].live do
				local u = p.age / p.life
				table.insert(list, push({}, if p.locked then host * p.locked else p.pos, p.vel, at(x.Size, u, p.env), at(x.Squash, u), p.rot, at(x.Color, u),
					1 - math.clamp(at(x.Transparency, u, p.env), 0, 1), p.id))
			end
			table.insert(s.particles, { list = list, texture = texName(x), emission = x.LightEmission, bright = x.Brightness,
				z = x.ZOffset, orient = x.Orientation.Name })
		end
	end
	return s
end

function Shim.json(v): string
	local t = type(v)
	if t == "number" then
		return if v ~= v or v == math.huge or v == -math.huge then "0" else string.format("%.5g", v)
	elseif t == "boolean" then return tostring(v)
	elseif t == "string" then
		return '"' .. v:gsub('[%c"\\]', function(ch) return string.format("\\u%04x", ch:byte()) end) .. '"'
	end
	local out = {}
	if v[1] ~= nil or next(v) == nil then
		for _, x in ipairs(v) do table.insert(out, Shim.json(x)) end
		return "[" .. table.concat(out, ",") .. "]"
	end
	for k, x in v do table.insert(out, Shim.json(k) .. ":" .. Shim.json(x)) end
	return "{" .. table.concat(out, ",") .. "}"
end

return Shim
