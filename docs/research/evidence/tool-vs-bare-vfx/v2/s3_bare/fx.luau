--!nonstrict
-- 重力托举 → 攥拳压缩 → 砸地碎开。所有状态只由 t 决定（粒子除外）。
local V3, CF, RGB = Vector3.new, CFrame.new, Color3.fromRGB
local ANG = CFrame.Angles
local TAU = math.pi * 2

local INK = RGB(36, 6, 62) -- 球心、裂缝底
local DEEP = RGB(70, 22, 140)
local VIOLET = RGB(94, 32, 200)
local ORCHID = RGB(122, 56, 215)
local LILAC = RGB(166, 122, 232)
local HOT = RGB(226, 204, 250)
local STONE = RGB(92, 84, 104)

-- 关键时刻（秒）
local T_BORN, T_LIFT, T_TOP = 0.36, 0.72, 1.2
local T_GRIP, T_GRIPPED = 1.5, 1.66
local T_DROP, T_HIT = 1.95, 2.1
local T_FALL = 2.68 -- 手离地，悬着的碎片失重结束
local T_END = 4.0

local function clamp01(x: number): number
	return math.clamp(x, 0, 1)
end
local function ramp(t: number, a: number, b: number): number
	return clamp01((t - a) / (b - a))
end
local function smooth(t: number, a: number, b: number): number
	local x = ramp(t, a, b)
	return x * x * (3 - 2 * x)
end
local function out(t: number, a: number, b: number): number
	local x = 1 - ramp(t, a, b)
	return 1 - x * x * x
end
local function mix(a: number, b: number, x: number): number
	return a + (b - a) * x
end
local function keys(list, t: number): number
	if t <= list[1][1] then
		return list[1][2]
	end
	for i = 2, #list do
		if t <= list[i][1] then
			local a, b = list[i - 1], list[i]
			return mix(a[2], b[2], (t - a[1]) / (b[1] - a[1]))
		end
	end
	return list[#list][2]
end

-- 球心高度，跟着右手抬起的节奏；下砸段和拳头同步
local BALL_Y = {
	{ 0.36, 2.5 }, { 0.6, 2.85 }, { 0.73, 3.15 }, { 0.8, 3.6 }, { 0.87, 4.3 }, { 0.93, 5.1 }, { 1.0, 5.9 },
	{ 1.07, 6.25 }, { 1.13, 6.45 }, { 1.2, 6.6 }, { 1.5, 6.7 }, { 1.6, 6.4 }, { 1.67, 6.4 }, { 1.87, 6.95 },
	{ 1.95, 7.05 }, { 2.0, 6.1 }, { 2.05, 3.4 }, { 2.1, 0.55 },
}
local BALL_R = {
	{ 0.36, 0 }, { 0.5, 0.42 }, { 0.72, 0.62 }, { 1.0, 1.05 }, { 1.2, 1.45 }, { 1.5, 1.5 },
	{ 1.56, 1.65 }, { 1.64, 0.85 }, { 1.7, 0.98 }, { 1.95, 0.94 }, { 2.1, 1.1 },
}

return function(character: Model, folder: Folder)
	local root = character:FindFirstChild("HumanoidRootPart") :: BasePart
	local hand = (character:FindFirstChild("RightHand") or root) :: BasePart
	local rng = Random.new(71)

	-- 地面：先射线，射不到用脚底
	local groundY = math.huge
	local params = RaycastParams.new()
	params.FilterType = Enum.RaycastFilterType.Exclude
	params.FilterDescendantsInstances = { character, folder }
	params.RespectCanCollide = true
	local hit = workspace:Raycast(root.Position, V3(0, -20, 0), params)
	if hit then
		groundY = hit.Position.Y
	else
		for _, name in { "LeftFoot", "RightFoot" } do
			local foot = character:FindFirstChild(name) :: BasePart?
			if foot then
				groundY = math.min(groundY, foot.Position.Y - foot.Size.Y / 2)
			end
		end
	end
	if groundY == math.huge then
		groundY = root.Position.Y - 3
	end
	local S = math.clamp((root.Position.Y - groundY) / 4.1, 0.5, 2.5)

	local look = root.CFrame.LookVector
	local base = CFrame.lookAt(V3(root.Position.X, groundY, root.Position.Z), V3(root.Position.X + look.X, groundY, root.Position.Z + look.Z))
	local function world(x: number, y: number, z: number): CFrame -- 角色坐标（-Z 朝前），按体型缩放
		return base * CF(x * S, y * S, z * S)
	end

	local function part(shape: string, color: Color3, material: Enum.Material?): BasePart
		local p
		if shape == "Wedge" then
			p = Instance.new("WedgePart")
		else
			p = Instance.new("Part");
			(p :: Part).Shape = (Enum.PartType :: any)[shape]
		end
		p.Anchored = true
		p.CanCollide = false
		p.CanTouch = false
		p.CanQuery = false
		p.CastShadow = false
		p.TopSurface = Enum.SurfaceType.Smooth
		p.BottomSurface = Enum.SurfaceType.Smooth
		p.Material = material or Enum.Material.Neon
		p.Color = color
		p.Transparency = 1
		p.Size = V3(0.05, 0.05, 0.05)
		p.CFrame = base
		p.Parent = folder
		return p
	end
	local function hide(p: BasePart)
		p.Transparency = 1
	end
	-- size 已经是最终大小（含 S）
	local function put(p: BasePart, cf: CFrame, x: number, y: number, z: number, tr: number)
		if tr >= 0.99 or math.min(x, y, z) <= 0.004 then
			p.Transparency = 1
			return
		end
		p.Size = V3(math.max(x, 0.05), math.max(y, 0.05), math.max(z, 0.05))
		p.CFrame = cf
		p.Transparency = tr
	end

	---------------------------------------------------------------- 光带
	local anchor = part("Block", INK)
	anchor.CFrame = CF(base.Position)
	local function ribbon(color: Color3, emission: number)
		local a, b = Instance.new("Attachment"), Instance.new("Attachment")
		a.Parent = anchor
		b.Parent = anchor
		local beam = Instance.new("Beam")
		beam.Attachment0 = a
		beam.Attachment1 = b
		beam.FaceCamera = true
		beam.Segments = 24
		beam.LightInfluence = 0
		beam.LightEmission = emission
		beam.Color = ColorSequence.new(color)
		beam.Transparency = NumberSequence.new(0)
		beam.Enabled = false
		beam.Parent = anchor
		return { a = a, b = b, beam = beam }
	end
	-- 半圆：cf 的 XY 平面里，从 0 到 180 度，尾细头粗
	local function arc(r, cf: CFrame, radius: number, w0: number, w1: number)
		if radius < 0.02 or w1 < 0.01 then
			r.beam.Enabled = false
			return
		end
		r.beam.Enabled = true
		r.a.WorldCFrame = cf * CF(radius, 0, 0) * ANG(0, 0, math.pi / 2)
		r.b.WorldCFrame = cf * CF(-radius, 0, 0) * ANG(0, 0, -math.pi / 2)
		r.beam.CurveSize0 = radius * 4 / 3
		r.beam.CurveSize1 = radius * 4 / 3
		r.beam.Width0 = w0
		r.beam.Width1 = w1
	end
	local orbit = {}
	for i = 1, 8 do
		orbit[i] = ribbon(if i <= 4 then LILAC elseif i <= 6 then ORCHID else VIOLET, 0.25)
	end
	local tether = { ribbon(ORCHID, 0.2), ribbon(LILAC, 0.3), ribbon(VIOLET, 0.1) }
	local tail = { ribbon(VIOLET, 0.1), ribbon(LILAC, 0.25) }
	tail[1].beam.Transparency = NumberSequence.new(0.35)
	tail[2].beam.ZOffset = 0.3
	local palmRing = { ribbon(LILAC, 0.3), ribbon(ORCHID, 0.2) }

	---------------------------------------------------------------- 部件
	local core = part("Ball", INK)
	local shell = part("Ball", VIOLET)
	local halo = part("Ball", ORCHID)
	local flash = part("Ball", HOT)
	local palmOrb = part("Ball", ORCHID)
	local dome = part("Ball", ORCHID)
	local scorch = part("Cylinder", INK)

	-- 地面引力圈：断开的弧段
	local field = {}
	for i = 1, 18 do
		field[i] = part("Block", if i % 3 == 0 then LILAC else VIOLET)
	end
	-- 上升的光条
	local lifts = {}
	for i = 1, 10 do
		lifts[i] = {
			p = part("Block", if i % 2 == 0 then ORCHID else VIOLET),
			a = i / 10 * TAU + rng:NextNumber(-0.25, 0.25),
			r = rng:NextNumber(1.35, 2.1),
			phase = rng:NextNumber(),
			len = rng:NextNumber(0.9, 1.7),
		}
	end
	-- 被托起的碎石
	local rocks = {}
	for i = 1, 14 do
		rocks[i] = {
			p = part(if i % 3 == 0 then "Wedge" else "Block", STONE:Lerp(INK, rng:NextNumber(0, 0.45)), Enum.Material.Slate),
			order = i,
			a = i * 2.39996,
			r = rng:NextNumber(1.75, 2.5),
			y = rng:NextNumber(-1.9, 0.9),
			s = rng:NextNumber(0.26, 0.56),
			delay = rng:NextNumber(0, 0.22),
			rot = V3(rng:NextNumber(-3, 3), rng:NextNumber(-3, 3), rng:NextNumber(-3, 3)),
		}
	end
	-- 下砸拖出的速度线
	local streaks = {}
	for i = 1, 8 do
		local a = i / 8 * TAU
		streaks[i] = {
			p = part("Block", if i % 3 == 0 then LILAC elseif i % 2 == 0 then ORCHID else VIOLET),
			x = math.cos(a) * rng:NextNumber(0.45, 0.95),
			z = math.sin(a) * rng:NextNumber(0.45, 0.95),
			len = rng:NextNumber(2.2, 4.6),
		}
	end
	-- 球的碎片
	local shards = {}
	for i = 1, 34 do
		local big = i <= 12
		local a = i * 2.39996 + rng:NextNumber(-0.2, 0.2)
		local up = rng:NextNumber(0.15, 1.4)
		shards[i] = {
			p = part("Wedge", ({ VIOLET, DEEP, ORCHID, INK, VIOLET, LILAC })[(i - 1) % 6 + 1], if i % 3 == 0 then Enum.Material.Neon else Enum.Material.SmoothPlastic),
			dir = V3(math.cos(a) * math.cos(up), math.sin(up), math.sin(a) * math.cos(up)),
			reach = if big then rng:NextNumber(2.6, 4.0) else rng:NextNumber(3.4, 5.4),
			size = if big then V3(rng:NextNumber(0.42, 0.62), rng:NextNumber(0.8, 1.2), rng:NextNumber(0.45, 0.7))
				else V3(rng:NextNumber(0.2, 0.32), rng:NextNumber(0.35, 0.6), rng:NextNumber(0.2, 0.32)),
			rot = V3(rng:NextNumber(-3, 3), rng:NextNumber(-3, 3), rng:NextNumber(-3, 3)),
			drop = rng:NextNumber(0, 0.16),
			tilt = rng:NextNumber(0, TAU),
		}
	end
	for i, s in shards do
		if i % 3 ~= 0 then
			s.p.Reflectance = 0.12
			s.p.Color = s.p.Color:Lerp(RGB(170, 90, 255), 0.35) -- 不自发光，提亮一点
		end
	end
	-- 地裂：每条三段折线，底是深色，上面是会熄的亮芯（单层，颜色随时间变）
	local cracks = {}
	for i = 1, 9 do
		local a = i / 9 * TAU + rng:NextNumber(-0.2, 0.2)
		local x, z, d = math.cos(a) * 0.5, math.sin(a) * 0.5, 0.5
		for j = 1, 3 do
			a += rng:NextNumber(0.2, 0.5) * (if (i + j) % 2 == 0 then 1 else -1)
			local len = rng:NextNumber(0.95, 1.55)
			local nx, nz = x + math.cos(a) * len, z + math.sin(a) * len
			table.insert(cracks, {
				p = part("Block", LILAC), x0 = x, z0 = z, x1 = nx, z1 = nz, len = len,
				start = (j - 1) * 0.035, w = ({ 0.34, 0.22, 0.12 })[j],
			})
			x, z = nx, nz
			d += len
		end
	end
	-- 冲击环
	local wave = {}
	for i = 1, 22 do
		wave[i] = part("Block", ORCHID)
	end

	---------------------------------------------------------------- 粒子和光
	local function emitter(parent: Instance, texture: string, color: Color3): ParticleEmitter
		local e = Instance.new("ParticleEmitter")
		e.Texture = texture
		e.Color = ColorSequence.new(color)
		e.LightInfluence = 0
		e.Rate = 0
		e.Enabled = false
		e.Parent = parent
		return e
	end
	local motes = emitter(halo, "rbxasset://textures/particles/sparkles_main.dds", ORCHID)
	motes.Shape = Enum.ParticleEmitterShape.Sphere
	motes.ShapeInOut = Enum.ParticleEmitterShapeInOut.Inward
	motes.ShapeStyle = Enum.ParticleEmitterShapeStyle.Surface
	motes.Rate = 45
	motes.Lifetime = NumberRange.new(0.3, 0.5)
	motes.Speed = NumberRange.new(1.5 * S, 3 * S)
	motes.Size = NumberSequence.new(0.34 * S, 0.05)
	motes.LightEmission = 0.6
	local burstAt = Instance.new("Attachment")
	burstAt.Parent = anchor
	local dust = emitter(burstAt, "rbxasset://textures/particles/smoke_main.dds", RGB(150, 140, 165))
	dust.LightInfluence = 0.6
	dust.Lifetime = NumberRange.new(0.6, 1.1)
	dust.Speed = NumberRange.new(9 * S, 17 * S)
	dust.Drag = 5
	dust.SpreadAngle = Vector2.new(82, 82)
	dust.Rotation = NumberRange.new(0, 360)
	dust.RotSpeed = NumberRange.new(-40, 40)
	dust.Size = NumberSequence.new(0.8 * S, 2.3 * S)
	dust.Transparency = NumberSequence.new({
		NumberSequenceKeypoint.new(0, 0.7), NumberSequenceKeypoint.new(0.4, 0.84), NumberSequenceKeypoint.new(1, 1),
	})
	local sparks = emitter(burstAt, "rbxasset://textures/particles/sparkles_main.dds", ORCHID)
	sparks.LightEmission = 0.6
	sparks.Lifetime = NumberRange.new(0.4, 0.9)
	sparks.Speed = NumberRange.new(10 * S, 24 * S)
	sparks.Drag = 3
	sparks.Acceleration = V3(0, -14 * S, 0)
	sparks.SpreadAngle = Vector2.new(75, 75)
	sparks.Size = NumberSequence.new(0.5 * S, 0)

	local light = Instance.new("PointLight")
	light.Color = ORCHID
	light.Shadows = false
	light.Brightness = 0
	light.Parent = anchor
	anchor.CFrame = world(0.5, 0, -4)

	local emitted = false
	local impact = world(1.5, 0, -3.5)
	burstAt.WorldCFrame = impact * CF(0, 0.4 * S, 0)

	---------------------------------------------------------------- 每帧
	return function(t: number)
		local by = keys(BALL_Y, t)
		local fall = ramp(t, T_DROP, T_HIT)
		local gather = smooth(t, T_BORN, T_TOP)
		local grip = smooth(t, T_GRIP, T_GRIPPED)
		local alive = t > T_BORN and t < T_HIT + 0.05
		local bob = math.sin(t * 5) * 0.08 * gather * (1 - grip)
		-- 攥住以后球在抖
		local shake = grip * (1 - fall) * 0.06
		local bx = mix(mix(0.95, 0.8, gather), 1.5, fall) + math.sin(t * 91) * shake
		local bz = mix(mix(-3.3, -4.3, gather), -3.5, fall) + math.cos(t * 77) * shake
		local ball = world(bx, by + bob, bz)
		local R = keys(BALL_R, t) * S
		local handPos = hand.Position

		-- 重力球 ------------------------------------------------------
		if alive then
			local squash = ramp(t, T_HIT - 0.01, T_HIT + 0.05)
			-- 下落时拉长，落地压扁
			local sy = 1 + math.sin(fall * math.pi) * 0.45 - squash * 0.45
			local sx = 1 - math.sin(fall * math.pi) * 0.12 + squash * 0.5
			local function sphere(p: BasePart, k: number, tr: number)
				-- Ball 形状只能等比，椭球交给 SpecialMesh
				local mesh = p:FindFirstChildOfClass("SpecialMesh")
				if not mesh then
					mesh = Instance.new("SpecialMesh");
					(mesh :: SpecialMesh).MeshType = Enum.MeshType.Sphere
					mesh.Parent = p
				end
				(mesh :: SpecialMesh).Scale = V3(sx, sy, sx)
				put(p, ball, 2 * R * k, 2 * R * k, 2 * R * k, tr)
			end
			sphere(core, mix(0.72, 0.66, grip), 0)
			shell.Color = VIOLET:Lerp(ORCHID, grip)
			sphere(shell, 1, mix(0.68, 0.55, grip))
			sphere(halo, 1.22 + 0.05 * math.sin(t * 13), 0.86)
		else
			hide(core)
			hide(shell)
			hide(halo)
		end
		motes.Enabled = t > T_BORN + 0.1 and t < T_DROP

		-- 绕球的光环：四条贴着球面，四条成吸积盘；攥拳时猛收、转快
		local spin = t * 5 + grip * (t - T_GRIP) * 16
		for i, r in orbit do
			if alive and fall < 1 then
				local close = i <= 4
				local side = if i % 2 == 0 then math.pi else 0
				local pair = (i + 1) // 2
				local cf, rad, w
				if close then
					cf = ball * ANG(0.5 + pair * 1.1, pair * 1.7 + t * 1.5, 0) * ANG(0, 0, spin * (1 + pair * 0.2) + side)
					rad, w = R * 1.03, 0.17 * S
				else
					cf = ball * ANG(0, 0, if pair == 3 then 0.3 else -0.4) * ANG(math.pi / 2 + (if pair == 3 then 0.5 else -0.3), 0, 0) * ANG(0, 0, -spin * (if pair == 3 then 1 else 0.75) + side)
					rad = R * (if pair == 3 then 1.62 else 2.0) * mix(1, 0.88, grip)
					w = (if pair == 3 then 0.3 else 0.2) * S
				end
				w *= clamp01(R / S) * (1 - fall * 0.6)
				arc(r, cf, rad, 0, w)
			else
				r.beam.Enabled = false
			end
		end

		-- 掌心 --------------------------------------------------------
		local palmOn = smooth(t, 0.22, 0.45) * (1 - smooth(t, T_GRIP, T_GRIP + 0.1))
		local fist = smooth(t, T_GRIP + 0.05, T_GRIPPED) * (1 - smooth(t, T_HIT, T_HIT + 0.25))
		local toBall = ball.Position - handPos
		local palmPos = handPos + (if toBall.Magnitude > 0.01 then toBall.Unit else V3(0, 1, 0)) * 0.45 * S * palmOn
		local po = (0.42 * palmOn + 0.95 * fist) * S
		put(palmOrb, CF(palmPos), po, po, po, if fist > palmOn then 0.5 else 0.15)
		for i, r in palmRing do
			local k = math.max(palmOn, fist)
			arc(r, CF(palmPos) * ANG(math.pi / 2 + 0.25, 0, 0) * ANG(0, 0, t * 9 + i * math.pi), (0.62 - 0.1 * fist) * S * k, 0, 0.12 * S * k)
		end
		-- 手到球的牵引带：攥拳后绷直变细，下砸时一起扯下去
		for i, r in tether do
			local on = smooth(t, T_BORN + 0.08, T_LIFT) * (1 - ramp(t, T_HIT - 0.03, T_HIT))
			if on > 0.01 and toBall.Magnitude > R + 0.1 then
				local a = t * 6 + i * TAU / 3
				local loose = mix(1, 0.12, grip)
				local dir = CFrame.lookAt(palmPos, ball.Position)
				local bend = ANG(math.sin(a) * 0.9 * loose, math.cos(a) * 0.9 * loose, 0)
				local axis = ANG(0, math.pi / 2, 0) -- LookVector 对到附件的 X 轴
				r.a.WorldCFrame = dir * bend * axis
				r.b.WorldCFrame = CF(ball.Position) * (dir - dir.Position) * CF(0, 0, R * 0.8) * bend * axis
				local d = toBall.Magnitude * 0.42
				r.beam.CurveSize0 = d
				r.beam.CurveSize1 = d
				r.beam.Width0 = 0.07 * S * on
				r.beam.Width1 = mix(0.2, 0.14, grip) * S * on
				r.beam.Enabled = true
			else
				r.beam.Enabled = false
			end
		end

		-- 地面引力圈和上升光条 ------------------------------------------
		local fieldOn = smooth(t, T_BORN, 0.7) * (1 - smooth(t, T_GRIP, T_GRIP + 0.2))
		for i, p in field do
			local ringIn = i > 12
			local n, k = if ringIn then 6 else 12, if ringIn then i - 12 else i
			local rad = (if ringIn then 1.35 else 2.3) * mix(1.35, 1, fieldOn) * S
			local a = k / n * TAU + t * (if ringIn then -2.2 else 1.3)
			local w = if ringIn then 0.12 else 0.2
			put(p, world(0.8, 0.06, -4.2) * ANG(0, -a, 0) * CF(rad, 0, 0),
				w * S * fieldOn, 0.06 * S, rad * TAU / n * (if ringIn then 0.5 else 0.72), 0.1)
		end
		for _, l in lifts do
			local u = (t * 1.5 + l.phase) % 1
			local on = smooth(t, 0.6, 0.85) * (1 - smooth(t, T_GRIP, T_GRIP + 0.12))
			local body = math.sin(u * math.pi) * on
			put(l.p, world(0.8 + math.cos(l.a) * l.r, 0.3 + u * math.max(by - 1.2, 1), -4.2 + math.sin(l.a) * l.r),
				0.09 * S * body, l.len * S * body, 0.09 * S * body, 0.15)
		end

		-- 碎石：离地 → 绕球 → 攥拳时被吸进去
		for _, k in rocks do
			local up = smooth(t, T_LIFT - 0.12 + k.delay, T_TOP + k.delay * 0.6)
			local suck = ramp(t, T_GRIP, T_GRIPPED + 0.02)
			suck *= suck
			if t > T_BORN + k.delay and suck < 1 then
				local a = k.a + t * 0.9 + suck * 2.5
				local tremble = (1 - up) * math.sin(t * 60 + k.a) * 0.03
				local rad = mix(k.r, 0.3, suck)
				local y = mix(mix(k.s * 0.2 + tremble, by + k.y, up), by, suck)
				local s = k.s * S * smooth(t, T_BORN + k.delay, T_BORN + k.delay + 0.15) * (1 - suck * 0.6)
				put(k.p, world(0.8 + math.cos(a) * rad, y, -4.2 + math.sin(a) * rad) * ANG(k.rot.X * t * up, k.rot.Y + t * up, k.rot.Z * up),
					s, s * 0.8, s * 1.15, 0)
			elseif t > T_HIT and t < T_END then
				-- 落地时同一批石头从坑沿翘起来一圈，收招时沉回去
				local i = k.order
				local a = i / #rocks * TAU
				local e = out(t, T_HIT + 0.01, T_HIT + 0.11) * (1 - smooth(t, 3.2 + k.delay, 3.75 + k.delay))
				local h = (0.85 + k.s * 1.5) * S
				put(k.p, impact * ANG(0, -a, 0) * CF(mix(0.7, 1.35 + k.s * 0.8, e) * S, (e - 0.72) * h * 0.5, 0) * ANG(0, 0.3 * math.sin(i * 5), -0.62),
					0.3 * S, h * e, (0.5 + k.s * 0.5) * S, 0)
			else
				hide(k.p)
			end
		end

		-- 下砸速度线
		for _, l in streaks do
			local top = keys(BALL_Y, t - 0.05 - l.len * 0.012)
			local on = ramp(t, T_DROP, T_DROP + 0.04) * (1 - ramp(t, T_HIT, T_HIT + 0.09))
			local len = math.min(l.len, math.max(top - by, 0) + 0.4)
			if t >= T_HIT then
				len = l.len
			end
			local w = 0.075 * S * on
			put(l.p, world(bx + l.x, by + 0.3 + len / 2, bz + l.z), w, len * S * on, w, 0.1)
		end

		-- 球后面的锥形拖尾：上尖下宽
		for i, r in tail do
			local on = ramp(t, T_DROP, T_DROP + 0.05) * (1 - ramp(t, T_HIT, T_HIT + 0.08))
			local top = math.min(keys(BALL_Y, t - (if i == 1 then 0.1 else 0.06)) + 0.8, 7.6)
			r.beam.Enabled = on > 0.02
			r.a.WorldCFrame = world(bx - 0.15, math.max(top, by + 0.5), bz) * ANG(0, 0, -math.pi / 2)
			r.b.WorldCFrame = ball * ANG(0, 0, -math.pi / 2)
			r.beam.Width0 = 0
			r.beam.Width1 = R * (if i == 1 then 1.9 else 0.7) * on
		end

		-- 攥拳和落地的闪 --------------------------------------------------
		local gripFlash = ramp(t, T_GRIPPED - 0.06, T_GRIPPED - 0.02) * (1 - ramp(t, T_GRIPPED, T_GRIPPED + 0.09))
		if t < T_HIT - 0.01 then
			put(flash, ball, R * 1.6 * gripFlash, R * 1.6 * gripFlash, R * 1.6 * gripFlash, 0.1)
		else
			local f = out(t, T_HIT - 0.01, T_HIT + 0.1)
			local d = 3.2 * S * f
			put(flash, impact * CF(0, 0.5 * S, 0), d, d, d, mix(0.05, 1, ramp(t, T_HIT + 0.03, T_HIT + 0.15)))
		end
		do
			local d = mix(1.5, 8.4, out(t, T_HIT, T_HIT + 0.3)) * S
			put(dome, impact, d, d, d, if t < T_HIT then 1 else mix(0.68, 1, ramp(t, T_HIT, T_HIT + 0.24)))
		end

		-- 冲击环
		for i, p in wave do
			local e = out(t, T_HIT, T_HIT + 0.45)
			local rad = mix(0.8, 6, e) * S
			local w = mix(1.0, 0, ramp(t, T_HIT + 0.02, T_HIT + 0.45)) * S
			if t < T_HIT then
				hide(p)
			else
				put(p, impact * ANG(0, -i / 22 * TAU, 0) * CF(rad, 0.1 * S, 0) * ANG(0, 0, 0.35),
					w, 0.1 * S, rad * TAU / 22 * 1.04, 0.1)
			end
		end

		-- 地裂：从亮到暗，最后收细
		local cool = smooth(t, T_HIT + 0.12, 3.2)
		local crackColor = if cool < 0.5 then LILAC:Lerp(VIOLET, cool * 2) else VIOLET:Lerp(INK, cool * 2 - 1)
		local crackGone = smooth(t, 3.35, T_END)
		for _, c in cracks do
			local g = out(t, T_HIT + c.start, T_HIT + c.start + 0.09)
			if t < T_HIT + c.start then
				hide(c.p)
			else
				local dx, dz = c.x1 - c.x0, c.z1 - c.z0
				local cf = impact * CF((c.x0 + dx * g / 2) * S, 0.05 * S, (c.z0 + dz * g / 2) * S) * ANG(0, math.atan2(dx, dz), 0)
				c.p.Color = crackColor
				put(c.p, cf, c.w * S * (1 - crackGone), 0.07 * S, c.len * g * 1.08 * S, 0)
			end
		end
		do
			local d = 2.4 * S * out(t, T_HIT, T_HIT + 0.12) * (1 - crackGone * 0.4)
			put(scorch, impact * CF(0, 0.03 * S, 0) * ANG(0, 0, math.pi / 2), 0.05, d, d, if t < T_HIT then 1 else mix(0.15, 1, crackGone))
		end

		-- 碎片：炸开 → 在失重里悬停慢转 → 手一抬，重重落地、熄灭
		for _, s in shards do
			if t < T_HIT + 0.02 then
				hide(s.p)
				continue
			end
			local e = out(t, T_HIT + 0.02, T_HIT + 0.34)
			local float = math.max(t - T_HIT - 0.3, 0)
			local p = s.dir * (0.5 + s.reach * e)
			local y = 0.4 + p.Y + math.min(float, 0.6) * 0.45
			local f0 = T_FALL + s.drop
			local rest = s.size.X * 0.5 + 0.03
			local dt = math.max(t - f0, 0)
			local yy = y - 24 * dt * dt
			local landed = yy <= rest
			local land = clamp01(dt / math.sqrt(math.max(y - rest, 0.01) / 24))
			local turn = 1.6 * e + math.min(math.max(t - T_HIT, 0), 0.75) * 0.5
			local spinCF = ANG(s.rot.X * turn, s.rot.Y * turn, s.rot.Z * turn)
			local lie = ANG(0, s.tilt, 0) * ANG(0, 0, math.pi / 2)
			local rot = spinCF:Lerp(lie, land * land)
			local k = S * ramp(t, T_HIT, T_HIT + 0.06) * (1 - smooth(t, 3.25 + s.drop, 3.8 + s.drop))
			put(s.p, impact * CF(p.X * S, (if landed then rest else yy) * S, p.Z * S) * rot,
				s.size.X * k, s.size.Y * k, s.size.Z * k, 0)
		end

		if t >= T_HIT and not emitted then
			emitted = true
			dust:Emit(22)
			sparks:Emit(46)
		end

		-- 灯
		if t < T_HIT then
			light.Brightness = 0.6 * gather + 0.5 * grip
			light.Range = 11 * S
		else
			light.Brightness = 2 * (1 - ramp(t, T_HIT, T_HIT + 0.45))
			light.Range = 15 * S
		end
	end
end
