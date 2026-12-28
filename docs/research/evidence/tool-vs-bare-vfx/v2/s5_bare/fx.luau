-- 鱼跃前滚翻：蹬地带起落叶 -> 一串树叶绕着身体钻过去、贴地卷起 -> 随起身旋上去 -> 回头戒备时飘落。
-- 所有位置都是 t 的函数。内部用测试体型的坐标（脚下为原点、面朝 -Z），最后按身高缩放并转到世界。

-- 躯干中心的轨迹，每 0.1 秒一个点；运行时再用角色真实位置修正
local PATH = {
	{0.00, 4.39, -0.11}, {0.09, 4.17, -0.30}, {0.18, 3.78, -0.70}, {0.15, 3.27, -1.58}, {0.08, 2.94, -2.48},
	{-0.06, 2.99, -3.29}, {-0.27, 3.32, -4.43}, {-0.42, 3.52, -5.52}, {-0.54, 3.38, -6.48}, {-0.50, 2.37, -7.25},
	{-0.45, 1.76, -7.83}, {-0.20, 1.56, -8.24}, {-0.04, 1.23, -8.84}, {-0.13, 1.14, -9.67}, {-0.56, 1.64, -10.65},
	{-1.25, 2.12, -11.45}, {-1.61, 2.33, -11.68}, {-1.72, 2.55, -11.71}, {-1.72, 3.09, -11.71}, {-1.64, 3.44, -11.78},
	{-1.60, 3.63, -11.87}, {-1.59, 3.72, -11.91}, {-1.58, 3.77, -11.89}, {-1.58, 3.80, -11.85}, {-1.57, 3.79, -11.82},
	{-1.57, 3.77, -11.80}, {-1.56, 3.74, -11.78}, {-1.56, 3.71, -11.77},
}
local REF_HEIGHT = 4.11 -- 测试体型的 HumanoidRootPart 离地高度
local T_START, T_TOP = 0.42, 1.98 -- 叶串从蹬地开始，到头顶散开
local T_FADE, T_END = 3.0, 3.42
local LEAD, LAG = 0.13, 0.46 -- 叶串的头领先身体、尾巴落后身体的秒数
local STRANDS, PER_STRAND = 2, 20
local SEGMENTS = 12

local GREENS = {
	Color3.fromRGB(92, 190, 52),
	Color3.fromRGB(52, 150, 48),
	Color3.fromRGB(140, 214, 66),
	Color3.fromRGB(42, 132, 54),
	Color3.fromRGB(112, 200, 60),
	Color3.fromRGB(196, 214, 72),
}
local WIND = Color3.fromRGB(178, 236, 138)

local function clamp01(x: number): number
	return math.clamp(x, 0, 1)
end
local function smooth(a: number, b: number, x: number): number
	local u = clamp01((x - a) / (b - a))
	return u * u * (3 - 2 * u)
end
-- 分段平滑插值：keys = {{时间, 值}, ...}
local function track(keys, x: number): number
	if x <= keys[1][1] then
		return keys[1][2]
	end
	for i = 2, #keys do
		if x <= keys[i][1] then
			return keys[i - 1][2] + (keys[i][2] - keys[i - 1][2]) * smooth(keys[i - 1][1], keys[i][1], x)
		end
	end
	return keys[#keys][2]
end

-- 起跳前叶子只在脚边，腾空后叶串的头才领先身体
local function headTime(t: number): number
	return t + LEAD * smooth(T_START, 0.75, t)
end

local function pathAt(t: number): Vector3
	local f = math.clamp(t / 0.1, 0, #PATH - 1.001)
	local i = math.floor(f)
	local u = f - i
	local function p(k)
		local v = PATH[math.clamp(k + 1, 1, #PATH)]
		return Vector3.new(v[1], v[2], v[3])
	end
	local a, b, c, d = p(i - 1), p(i), p(i + 1), p(i + 2)
	return (b * 2 + (c - a) * u + (a * 2 - b * 5 + c * 4 - d) * (u * u) + (b * 3 - a - c * 3 + d) * (u * u * u)) * 0.5
end

-- 绕行轴的仰角：腾空时沿前进方向，滚翻时斜着，起身时竖直
local TILT = { { 0.5, 0.15 }, { 0.8, 0.25 }, { 1.05, 1.0 }, { 1.45, 1.05 }, { 1.75, 1.4 } }
local RADIUS = { { 0.42, 0.7 }, { 0.62, 1.9 }, { 0.9, 2.05 }, { 1.15, 2.5 }, { 1.5, 2.4 }, { 1.98, 2.6 } }
local LIFT = { { 0.42, -1.9 }, { 0.6, 0 }, { 0.95, 0.1 }, { 1.45, -0.15 }, { 1.98, 1.5 } }

-- 叶串走的曲线
local function curve(tau: number, phase: number, dr: number, dl: number): Vector3
	local tilt, r = track(TILT, tau), track(RADIUS, tau) + dr
	local axis = Vector3.new(0, math.sin(tilt), -math.cos(tilt))
	local side = Vector3.new(0, math.cos(tilt), math.sin(tilt))
	local ang = phase + 11.5 * (tau - T_START)
	local p = pathAt(tau)
		+ Vector3.new(0, track(LIFT, tau), 0)
		+ axis * dl
		+ Vector3.new(math.cos(ang) * r, 0, 0)
		+ side * (math.sin(ang) * r)
	if p.Y < 0.9 then -- 贴近地面时压平，不穿地
		p = Vector3.new(p.X, 0.22 + 0.68 * math.exp((p.Y - 0.9) / 0.68), p.Z)
	end
	return p
end

return function(character: Model, folder: Folder)
	local rng = Random.new(20)
	local hrp = character:FindFirstChild("HumanoidRootPart") :: BasePart

	-- 地面高度：两只脚的最低点，再用 Raycast 校准
	local groundY = math.huge
	for _, name in { "LeftFoot", "RightFoot" } do
		local foot = character:FindFirstChild(name) :: BasePart?
		if foot then
			groundY = math.min(groundY, foot.Position.Y - foot.Size.Y / 2)
		end
	end
	local params = RaycastParams.new()
	params.FilterType = Enum.RaycastFilterType.Exclude
	params.FilterDescendantsInstances = { character, folder }
	local hit = workspace:Raycast(hrp.Position, Vector3.new(0, -20, 0), params)
	if hit and (groundY == math.huge or math.abs(hit.Position.Y - groundY) < 1.2) then
		groundY = hit.Position.Y
	end
	if groundY == math.huge then
		groundY = hrp.Position.Y - REF_HEIGHT
	end
	local look = hrp.CFrame.LookVector
	local base = Vector3.new(hrp.Position.X, groundY, hrp.Position.Z)
	local root = CFrame.lookAt(base, base + Vector3.new(look.X, 0, look.Z))
	local scale = math.clamp((hrp.Position.Y - groundY) / REF_HEIGHT, 0.3, 4)

	local function anchor(name: string): Part
		local p = Instance.new("Part")
		p.Name = name
		p.Anchored = true
		p.CanCollide = false
		p.CanQuery = false
		p.CanTouch = false
		p.CastShadow = false
		p.Transparency = 1
		p.Size = Vector3.new(0.2, 0.2, 0.2)
		p.CFrame = root
		p.Parent = folder
		return p
	end

	-- 一片叶子 = 两瓣压扁的椭球，叶尖并拢、叶基张开，沿叶脉对折；叶串上的再加叶脉和叶柄。叶尖朝 -Z，正面朝 +Y
	local function newLeaf(len: number, color: Color3, vein: boolean)
		local function lobe(side: number): CFrame
			return CFrame.Angles(0, 0, side * 0.3) * CFrame.new(Vector3.new(side * 0.095 * len, 0, 0) * scale) * CFrame.Angles(0, side * 0.17, 0)
		end
		local leaf = {
			len = len,
			sizes = {},
			offs = { lobe(1), lobe(-1), CFrame.new(Vector3.new(0, 0.03, 0.15 * len) * scale) },
			parts = {},
			shown = -1,
		}
		local half = Vector3.new(0.38 * len, 0.07, len) * scale
		leaf.sizes = { half, half, Vector3.new(0.05, 0.06, 1.0 * len) * scale }
		for i = 1, if vein then 3 else 2 do
			local p = Instance.new("Part")
			p.Name = if i == 3 then "Vein" else "Leaf"
			p.Anchored = true
			p.CanCollide = false
			p.CanQuery = false
			p.CanTouch = false
			p.Material = Enum.Material.SmoothPlastic
			p.Color = if i == 1 then color else color:Lerp(Color3.fromRGB(235, 255, 150), if i == 2 then 0.25 else 0.7)
			p.CastShadow = i < 3
			p.Transparency = 1
			p.Size = leaf.sizes[i]
			p.CFrame = root
			if i < 3 then
				local mesh = Instance.new("SpecialMesh")
				mesh.MeshType = Enum.MeshType.Sphere
				mesh.Parent = p
			end
			p.Parent = folder
			leaf.parts[i] = p
		end
		return leaf
	end

	local function place(leaf, pos: Vector3, rot: CFrame, k: number)
		k = math.floor(clamp01(k) * 25 + 0.5) / 25
		if k ~= leaf.shown then
			leaf.shown = k
			for i, p in leaf.parts do
				p.Transparency = if k > 0 then 0 else 1
				if k > 0 then
					p.Size = leaf.sizes[i] * k
				end
			end
		end
		if k > 0 then
			local cf = root * CFrame.new(pos * scale) * rot
			for i, p in leaf.parts do
				p.CFrame = cf * leaf.offs[i]
			end
		end
	end

	-- 离手后的叶子：带阻力的上抛 + 匀速下落 + 左右摇摆，落地就停
	local GROUND = 0.09
	local function drift(leaf, p0: Vector3, v0: Vector3, dt: number, startRot: CFrame): (Vector3, CFrame)
		local k, vt = 3.2, leaf.fall
		local function height(d: number): number
			return p0.Y + (v0.Y + vt) * (1 - math.exp(-k * d)) / k - vt * d
		end
		local floor = GROUND + leaf.layer
		if height(dt) < floor then
			local a, b = 0, dt
			for _ = 1, 14 do
				local mid = (a + b) / 2
				if height(mid) < floor and mid > 0.12 then
					b = mid
				else
					a = mid
				end
			end
			dt = b
		end
		local y = math.max(height(dt), floor)
		local e = (1 - math.exp(-k * dt)) / k
		local swing = math.sin(dt * leaf.rate + leaf.seed) - math.sin(leaf.seed)
		local amp = 0.45 * smooth(0, 0.7, dt)
		local dir = Vector3.new(math.cos(leaf.yaw), 0, math.sin(leaf.yaw))
		local pos = Vector3.new(p0.X + v0.X * e, y, p0.Z + v0.Z * e) + dir * (swing * amp)
		-- 摇摆时叶面跟着倾斜；贴地时放平
		local flat = smooth(0.05, 0.9, y - floor)
		local rock = math.cos(dt * leaf.rate + leaf.seed)
		local rot = CFrame.Angles(0, leaf.yaw + leaf.turn * dt, 0)
			* CFrame.Angles((0.35 + 0.5 * rock) * flat, 0, (0.75 * rock + leaf.bank) * flat)
		return pos, startRot:Lerp(rot, smooth(0, 0.35, dt))
	end

	local function dress(leaf)
		leaf.seed = rng:NextNumber(0, 6.28)
		leaf.yaw = rng:NextNumber(0, 6.28)
		leaf.turn = rng:NextNumber(-2.2, 2.2)
		leaf.bank = rng:NextNumber(-0.4, 0.4)
		leaf.rate = rng:NextNumber(4, 6)
		leaf.fall = rng:NextNumber(2, 3.8)
		leaf.layer = rng:NextNumber(0, 0.08)
		leaf.fade = rng:NextNumber(0, 0.2)
		return leaf
	end

	-- 叶串
	local strand = {}
	for s = 1, STRANDS do
		for i = 1, PER_STRAND do
			local u = (i - 1) / (PER_STRAND - 1)
			local len = (1.5 - 0.45 * u) * rng:NextNumber(0.85, 1.12)
			local leaf = dress(newLeaf(len, GREENS[rng:NextInteger(1, #GREENS)], true))
			leaf.phase = (s - 1) * math.pi + 0.6
			leaf.lag = LAG * u + rng:NextNumber(-0.008, 0.008)
			leaf.dr = rng:NextNumber(-0.22, 0.28)
			leaf.dl = rng:NextNumber(-0.28, 0.28)
			leaf.release = T_TOP - 0.3 * u - rng:NextNumber(0, 0.3)
			leaf.push = rng:NextNumber(1, 5)
			leaf.pop = rng:NextNumber(1.5, 5.5)
			table.insert(strand, leaf)
		end
	end

	-- 蹬地、双手撑地时从地上溅起的散叶
	local scatter = {}
	local function burst(n: number, t0: number, at: Vector3, yaw0: number, spread: number, out: number, up: number)
		for i = 1, n do
			local leaf = dress(newLeaf(rng:NextNumber(0.7, 0.95), GREENS[rng:NextInteger(1, #GREENS)], false))
			local a = yaw0 + spread * ((i - 0.5) / n - 0.5)
			local d = Vector3.new(math.sin(a), 0, -math.cos(a))
			leaf.t0 = t0 + rng:NextNumber(0, 0.05)
			leaf.p0 = at + d * 0.5
			leaf.v0 = d * (out * rng:NextNumber(0.75, 1.25)) + Vector3.new(0, up * rng:NextNumber(0.7, 1.3), 0)
			leaf.spin = CFrame.Angles(rng:NextNumber(-1, 1), a, rng:NextNumber(-1, 1))
			table.insert(scatter, leaf)
		end
	end
	burst(5, 0.46, Vector3.new(-0.2, 0.15, -2.2), math.pi, 2.6, 6, 8) -- 往身后蹬
	burst(9, 0.9, Vector3.new(-0.6, 0.15, -8.9), 0, 6.28, 9, 8) -- 撑地向四周

	-- 风带：把叶子串起来的浅色细线
	local air = anchor("Wind")
	local function newBeam(a: Attachment, b: Attachment, face: boolean): Beam
		local beam = Instance.new("Beam")
		beam.Attachment0 = a
		beam.Attachment1 = b
		beam.Color = ColorSequence.new(WIND)
		beam.LightEmission = 0.15
		beam.LightInfluence = 0.3
		beam.FaceCamera = face
		beam.Segments = 6
		beam.Enabled = false
		beam.Parent = air
		return beam
	end
	local function newAttachment(): Attachment
		local a = Instance.new("Attachment")
		a.Parent = air
		return a
	end
	local ribbons = {}
	for s = 1, STRANDS do
		local r = { phase = (s - 1) * math.pi + 0.6, at = {}, beams = {} }
		for i = 0, SEGMENTS do
			r.at[i] = newAttachment()
			if i > 0 then
				r.beams[i] = newBeam(r.at[i - 1], r.at[i], true)
			end
		end
		table.insert(ribbons, r)
	end

	-- 贴地的风圈：断成几段弧，向外扩
	local rings = {}
	local function newRing(t0: number, life: number, at: Vector3, r0: number, r1: number, width: number, turn: number)
		local ring = { t0 = t0, life = life, at = at, r0 = r0, r1 = r1, width = width, turn = turn, arcs = {} }
		for i = 1, 5 do
			local a, m, b = newAttachment(), newAttachment(), newAttachment()
			ring.arcs[i] = { a = a, m = m, b = b, beams = { newBeam(a, m, true), newBeam(m, b, true) }, from = i * 1.2566 + rng:NextNumber(-0.2, 0.2), span = rng:NextNumber(0.7, 1.1) }
		end
		table.insert(rings, ring)
	end
	newRing(0.46, 0.34, Vector3.new(-0.3, 0.2, -2.3), 0.6, 2.4, 0.3, 0.5)
	newRing(0.88, 0.42, Vector3.new(-0.7, 0.2, -8.9), 0.8, 4.0, 0.42, 0.9)
	newRing(1.42, 0.5, Vector3.new(-1.3, 0.2, -11.7), 1.6, 4.2, 0.36, 1.6)

	-- 起跳和撑地的一小口尘
	local dusts = {}
	for i, d in { { 0.46, Vector3.new(-0.3, 0.25, -2.2), 8 }, { 0.9, Vector3.new(-0.7, 0.25, -8.9), 12 } } do
		local p = anchor("Dust" .. i)
		p.CFrame = root * CFrame.new(d[2] * scale)
		local e = Instance.new("ParticleEmitter")
		e.Texture = "rbxasset://textures/particles/smoke_main.dds"
		e.Color = ColorSequence.new(Color3.fromRGB(226, 226, 200))
		e.Size = NumberSequence.new({ NumberSequenceKeypoint.new(0, 0.5 * scale), NumberSequenceKeypoint.new(1, 1.7 * scale) })
		e.Transparency = NumberSequence.new({ NumberSequenceKeypoint.new(0, 0.55), NumberSequenceKeypoint.new(1, 1) })
		e.Lifetime = NumberRange.new(0.3, 0.5)
		e.Speed = NumberRange.new(3 * scale, 6 * scale)
		e.SpreadAngle = Vector2.new(80, 80)
		e.Drag = 4
		e.Rotation = NumberRange.new(0, 360)
		e.LightInfluence = 1
		e.Rate = 0
		e.Enabled = false
		e.Parent = p
		dusts[i] = { t0 = d[1], count = d[3], emitter = e, done = false }
	end

	local core = {}
	for _, name in { "UpperTorso", "LowerTorso", "Head" } do
		local p = character:FindFirstChild(name)
		if p then
			table.insert(core, p)
		end
	end
	local offset = Vector3.zero -- 真实身体中心和内置轨迹的差

	return function(t: number)
		if #core == 3 and t <= 1.9 then
			local sum = Vector3.zero
			for _, p in core do
				sum += root:PointToObjectSpace(p.Position)
			end
			local d = sum / (3 * scale) - pathAt(t)
			-- 差得离谱说明动作没在播，不跟
			offset = if d.Magnitude < 2.5 then Vector3.new(d.X, d.Y * 0.5, d.Z) else Vector3.zero
		end

		for _, leaf in strand do
			local tau = headTime(t) - leaf.lag
			if tau <= T_START or t >= T_END then
				place(leaf, Vector3.zero, CFrame.identity, 0)
				continue
			end
			local at = math.min(tau, leaf.release)
			local p = curve(at, leaf.phase, leaf.dr, leaf.dl)
			local v = (p - curve(at - 0.02, leaf.phase, leaf.dr, leaf.dl)) / 0.02
			local spin = at * 7 + leaf.seed
			-- 叶尖朝飞行方向，绕叶脉翻动，叶面朝斜上，两个机位都看得到
			local rot = CFrame.lookAt(Vector3.zero, v) * CFrame.Angles(0.35 * math.sin(spin * 1.3), 0.35 * math.cos(spin), 0.9 * math.sin(spin))
			if tau > leaf.release then
				-- 各往各的方向散，免得落下来还抱成团
				local v0 = Vector3.new(v.X * 0.12 + math.cos(leaf.seed) * leaf.push, leaf.pop, v.Z * 0.12 + math.sin(leaf.seed) * leaf.push)
				p, rot = drift(leaf, p, v0, tau - leaf.release, rot)
			end
			p += offset
			local grow = smooth(T_START, T_START + 0.12, tau)
			grow *= 1 - 0.15 * smooth(0, 0.5, tau - leaf.release) -- 散开后略小，不挡人
			local fade = 1 - smooth(T_FADE + leaf.fade, T_FADE + leaf.fade + 0.22, t)
			place(leaf, Vector3.new(p.X, math.max(p.Y, GROUND), p.Z), rot, grow * fade)
		end

		for _, leaf in scatter do
			local dt = t - leaf.t0
			if dt <= 0 or t >= T_END then
				place(leaf, Vector3.zero, CFrame.identity, 0)
			else
				local p, rot = drift(leaf, leaf.p0, leaf.v0, dt, leaf.spin)
				place(leaf, p, rot, smooth(-0.04, 0.06, dt) * (1 - smooth(1.5, 1.8, dt + leaf.fade)))
			end
		end

		for _, r in ribbons do
			local head = math.min(headTime(t), T_TOP)
			local tail = math.max(headTime(t) - LAG * 0.95, T_START)
			local live = head - tail
			local show = smooth(0, 0.12, live) * (1 - smooth(1.65, 2, t))
			local step = live / SEGMENTS
			if live > 0.02 then
				for i = 0, SEGMENTS do
					local tau = head - step * i
					local p = curve(tau, r.phase, 0, 0)
					local v = p - curve(tau + 0.01, r.phase, 0, 0)
					r.at[i].WorldCFrame = root * CFrame.new((p + offset) * scale) * CFrame.lookAt(Vector3.zero, v) * CFrame.Angles(0, math.pi / 2, 0)
				end
			end
			for i, beam in r.beams do
				beam.Enabled = live > 0.02 and show > 0
				if live > 0.02 then
					local function thick(k)
						return math.sin(math.pi * (0.06 + 0.94 * k) ^ 0.6)
					end
					local a, b = math.max(thick((i - 1) / SEGMENTS), 0), math.max(thick(i / SEGMENTS), 0)
					beam.Width0 = 0.28 * a * show * scale
					beam.Width1 = 0.28 * b * show * scale
					beam.Transparency = NumberSequence.new(1 - 0.6 * a * show, 1 - 0.6 * b * show)
					local c = (r.at[i].WorldPosition - r.at[i - 1].WorldPosition).Magnitude / 3
					beam.CurveSize0, beam.CurveSize1 = c, c
				end
			end
		end

		for _, ring in rings do
			local u = (t - ring.t0) / ring.life
			local on = u > 0 and u < 1
			for _, arc in ring.arcs do
				for _, beam in arc.beams do
					beam.Enabled = on
				end
				if on then
					local grow = 1 - (1 - u) ^ 3
					local r = (ring.r0 + (ring.r1 - ring.r0) * grow) * scale
					local center = root * CFrame.new((ring.at + Vector3.new(offset.X, 0, offset.Z)) * scale)
					local function put(att, ang)
						-- 附件的 X 轴沿切线，弯成一段弧
						local radial = Vector3.new(math.cos(ang), 0, math.sin(ang))
						local tangent = Vector3.new(-math.sin(ang), 0, math.cos(ang))
						att.WorldCFrame = center * CFrame.fromMatrix(radial * r, tangent, -radial, Vector3.new(0, 1, 0))
					end
					local from = arc.from + ring.turn * grow
					put(arc.a, from)
					put(arc.m, from + arc.span * 0.65)
					put(arc.b, from + arc.span)
					-- 两头收尖
					local w, a = ring.width * (1 - u * 0.6) * scale, 0.35 + 0.65 * u * u
					for k, beam in arc.beams do
						local c = r * 4 / 3 * math.tan(arc.span * (if k == 1 then 0.65 else 0.35) / 4)
						beam.CurveSize0, beam.CurveSize1 = c, c
						beam.Width0 = if k == 1 then 0 else w
						beam.Width1 = if k == 1 then w else 0
						beam.Transparency = if k == 1 then NumberSequence.new(1, a) else NumberSequence.new(a, 1)
					end
				end
			end
		end

		for _, d in dusts do
			if t < d.t0 then
				d.done = false
			elseif not d.done then
				d.done = true
				if t < d.t0 + 0.2 then
					d.emitter:Emit(d.count)
				end
			end
		end
	end
end
