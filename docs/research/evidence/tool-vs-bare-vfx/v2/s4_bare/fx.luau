--!nonstrict
-- 致盲：脸前爆白光（0.03~0.6 秒）→ 光屑散开变成头边飘的白色光斑（0.3~3.7 秒）→ 光斑一颗颗淡掉
local WHITE = Color3.fromRGB(255, 255, 255)
local WARM = Color3.fromRGB(255, 246, 218)
local PALE = Color3.fromRGB(255, 226, 158)
local SEED = 17 -- 光斑排布，挑过一组不扎堆、不挡脸的

local function clamp01(x) return math.clamp(x, 0, 1) end
local function smooth(a, b, x)
	x = clamp01((x - a) / (b - a))
	return x * x * (3 - 2 * x)
end
local function easeOut(x) return 1 - (1 - clamp01(x)) ^ 3 end
local function hash(a, b)
	local v = math.sin(a * 127.1 + b * 311.7) * 43758.5453
	return v - math.floor(v)
end

return function(character: Model, folder: Folder)
	local head = character:WaitForChild("Head") :: BasePart
	local root = character:WaitForChild("HumanoidRootPart") :: BasePart
	local rFoot = character:FindFirstChild("RightFoot") :: BasePart?
	local lFoot = character:FindFirstChild("LeftFoot") :: BasePart?

	local fwd = Vector3.new(root.CFrame.LookVector.X, 0, root.CFrame.LookVector.Z).Unit
	local right = Vector3.new(-fwd.Z, 0, fwd.X)
	local up = Vector3.new(0, 1, 0)
	local groundY = root.Position.Y - 4.1
	if rFoot and lFoot then
		groundY = math.min(rFoot.Position.Y - rFoot.Size.Y / 2, lFoot.Position.Y - lFoot.Size.Y / 2)
	end
	local S = math.clamp((head.Position.Y - groundY) / 5.8, 0.4, 3) -- 体型比例

	-- 所有挂点都放在一个看不见的部件上
	local origin = head.Position + fwd * (1.75 * S) + up * (0.1 * S)
	local holder = Instance.new("Part")
	holder.Name = "BlindHolder"
	holder.Anchored = true
	holder.CanCollide = false
	holder.CanTouch = false
	holder.CanQuery = false
	holder.CastShadow = false
	holder.Transparency = 1
	holder.Size = Vector3.new(0.1, 0.1, 0.1)
	holder.CFrame = CFrame.new(origin)
	holder.Parent = folder

	local function attach(name)
		local a = Instance.new("Attachment")
		a.Name = name
		a.Parent = holder
		return a
	end

	-- 朝向镜头的软边光团：同心圆叠出边缘淡、中间白的渐变
	local function glow(name, layers, brightness)
		local at = attach(name)
		local gui = Instance.new("BillboardGui")
		gui.Name = name
		gui.Adornee = at
		gui.LightInfluence = 0
		gui.Brightness = brightness
		gui.AlwaysOnTop = false
		gui.ClipsDescendants = false
		gui.Enabled = false
		local frames = {}
		for i, l in layers do
			local f = Instance.new("Frame")
			f.AnchorPoint = Vector2.new(0.5, 0.5)
			f.Position = UDim2.fromScale(0.5, 0.5)
			f.Size = UDim2.fromScale(l[1], l[1])
			f.BorderSizePixel = 0
			f.BackgroundColor3 = l[3]
			f.BackgroundTransparency = 1
			f.ZIndex = i
			local c = Instance.new("UICorner")
			c.CornerRadius = UDim.new(0.5, 0)
			c.Parent = f
			f.Parent = gui
			frames[i] = f
		end
		gui.Parent = at
		return function(worldPos, size, alpha)
			if alpha <= 0.01 or size <= 0.01 then
				gui.Enabled = false
				return
			end
			gui.Enabled = true
			at.Position = worldPos - origin
			gui.Size = UDim2.fromScale(size, size)
			for i, l in layers do
				frames[i].BackgroundTransparency = 1 - l[2] * alpha
			end
		end
	end

	-- 按半径给目标不透明度，反推每层要叠多少，层数够多就看不出圈
	local function radial(n, inner, power, edge)
		local layers, prev = {}, 0
		for i = 1, n do
			local k = i / n
			local target = 0.96 * (k * k * (3 - 2 * k)) ^ power
			layers[i] = { 1 - (1 - inner) * (i - 1) / (n - 1), 1 - (1 - target) / (1 - prev), edge:Lerp(WHITE, clamp01(target / 0.3)) }
			prev = target
		end
		return layers
	end
	local flashLayers = radial(44, 0.16, 1.7, PALE)
	local spotLayers = radial(14, 0.42, 1.1, PALE)

	-- 1) 爆闪
	local setFlash = glow("Flash", flashLayers, 1.6)

	local core = Instance.new("Part")
	core.Name = "FlashCore"
	core.Shape = Enum.PartType.Ball
	core.Material = Enum.Material.Neon
	core.Color = WHITE
	core.Anchored = true
	core.CanCollide = false
	core.CanTouch = false
	core.CanQuery = false
	core.CastShadow = false
	core.Transparency = 1
	core.Size = Vector3.new(0.1, 0.1, 0.1)
	core.CFrame = CFrame.new(origin)
	core.Parent = folder

	local light = Instance.new("PointLight")
	light.Color = Color3.fromRGB(255, 248, 225)
	light.Range = 12 * S
	light.Brightness = 0
	light.Shadows = false
	light.Parent = holder

	-- 人物被照得过曝（描在自己的 Highlight 上，不改角色）
	local wash = Instance.new("Highlight")
	wash.Name = "Overexposed"
	wash.Adornee = character
	wash.DepthMode = Enum.HighlightDepthMode.Occluded
	wash.FillColor = Color3.fromRGB(255, 252, 238)
	wash.FillTransparency = 1
	wash.OutlineTransparency = 1
	wash.Enabled = false
	wash.Parent = folder

	-- 光芒：四根长的成十字星，其余长短不一
	local rays = {}
	local function ray(dir, len, width, delay)
		local a0, a1 = attach("RayIn"), attach("RayOut")
		local b = Instance.new("Beam")
		b.Attachment0 = a0
		b.Attachment1 = a1
		b.FaceCamera = true
		b.Segments = 12
		b.CurveSize0 = 0
		b.CurveSize1 = 0
		b.LightInfluence = 0
		b.LightEmission = 0.8
		b.Color = ColorSequence.new({
			ColorSequenceKeypoint.new(0, WHITE),
			ColorSequenceKeypoint.new(0.45, WARM),
			ColorSequenceKeypoint.new(1, PALE),
		})
		b.Enabled = false
		b.Parent = holder
		table.insert(rays, { a0 = a0, a1 = a1, b = b, dir = dir.Unit, len = len * S, w = width * S, delay = delay })
	end
	ray(right, 6, 0.6, 0)
	ray(-right, 6, 0.6, 0)
	ray(up, 4.6, 0.55, 0)
	ray(-up, 3.2, 0.5, 0)
	for i = 1, 16 do
		local a = (i + 0.1 + 0.6 * hash(i, 1)) / 16 * math.pi * 2
		local d = right * math.cos(a) + up * math.sin(a) + fwd * (hash(i, 2) * 1.1 - 0.3)
		ray(d, 2.2 + 2.2 * hash(i, 3), 0.16 + 0.2 * hash(i, 4), 0.05 * hash(i, 5))
	end

	-- 光屑
	local sparkAt = attach("Sparks")
	local sparks = Instance.new("ParticleEmitter")
	sparks.Texture = "rbxasset://textures/particles/sparkles_main.dds"
	sparks.Rate = 0
	sparks.Enabled = false
	sparks.Lifetime = NumberRange.new(0.35, 0.75)
	sparks.Speed = NumberRange.new(5 * S, 11 * S)
	sparks.Drag = 5
	sparks.SpreadAngle = Vector2.new(180, 180)
	sparks.Rotation = NumberRange.new(0, 360)
	sparks.LightEmission = 0.5
	sparks.LightInfluence = 0
	sparks.Color = ColorSequence.new(WHITE, PALE)
	sparks.Size = NumberSequence.new({
		NumberSequenceKeypoint.new(0, 0.45 * S),
		NumberSequenceKeypoint.new(1, 0),
	})
	sparks.Parent = sparkAt

	-- 2) 光斑：每颗反复“亮起、慢慢飘、淡掉”，每次换个地方
	local SPOTS = 10
	local spots = {}
	for i = 1, SPOTS do
		spots[i] = {
			set = glow("Spot" .. i, spotLayers, 1.5),
			life = 1.05 + 0.45 * hash(i, 11),
			start = 0.24 + 0.55 * ((i * 0.618) % 1),
			big = i % 3 == 1,
		}
	end

	-- 3) 退步落地的一点薄尘
	local function dust(name)
		local at = attach(name)
		local p = Instance.new("ParticleEmitter")
		p.Texture = "rbxasset://textures/particles/smoke_main.dds"
		p.Rate = 0
		p.Enabled = false
		p.Lifetime = NumberRange.new(0.35, 0.6)
		p.Speed = NumberRange.new(1.5 * S, 3 * S)
		p.Drag = 4
		p.EmissionDirection = Enum.NormalId.Top
		p.SpreadAngle = Vector2.new(75, 75)
		p.Rotation = NumberRange.new(0, 360)
		p.RotSpeed = NumberRange.new(-40, 40)
		p.LightInfluence = 1
		p.Color = ColorSequence.new(Color3.fromRGB(214, 204, 186))
		p.Size = NumberSequence.new({
			NumberSequenceKeypoint.new(0, 0.35 * S),
			NumberSequenceKeypoint.new(1, 1.1 * S),
		})
		p.Transparency = NumberSequence.new({
			NumberSequenceKeypoint.new(0, 0.55),
			NumberSequenceKeypoint.new(1, 1),
		})
		p.Parent = at
		return at, p
	end
	local steps = {}
	for _, s in { { 0.66, rFoot }, { 1.47, lFoot } } do
		if s[2] then
			local at, p = dust("StepDust")
			table.insert(steps, { t = s[1], foot = s[2], at = at, p = p, done = false })
		end
	end

	local sparked = false
	local lastT = 0
	local center = head.Position -- 光斑群的中心，比头慢半拍，晃的时候会拖着走

	return function(t: number)
		local dt = math.max(0, t - lastT)
		lastT = t
		center = center:Lerp(head.Position, 1 - math.exp(-dt * 7))

		-- 爆闪：0.03 起，0.1 最亮，撑到 0.2，再收掉
		local on = smooth(0.02, 0.08, t)
		local fade = 1 - smooth(0.22, 0.68, t)
		local a = on * fade
		local grow = 0.35 + 0.65 * easeOut((t - 0.02) / 0.12)
		setFlash(origin, 7.6 * S * grow * (0.6 + 0.4 * fade), a)
		core.Transparency = if a > 0.02 then 1 - clamp01(a * 1.3) else 1
		local cs = math.max(0.05, 1.15 * S * grow * fade)
		core.Size = Vector3.new(cs, cs, cs)
		light.Brightness = 2.6 * a * fade
		wash.FillTransparency = 1 - 0.5 * on * (1 - smooth(0.12, 0.42, t))
		wash.Enabled = wash.FillTransparency < 0.99

		for _, r in rays do
			local rt = t - 0.03 - r.delay
			local ra = smooth(0, 0.04, rt) * (1 - smooth(0.2, 0.42, rt))
			if ra > 0.01 then
				local out = r.len * easeOut(rt / 0.16)
				local inn = r.len * 0.75 * smooth(0.14, 0.42, rt)
				r.a0.Position = r.dir * math.min(inn, out - 0.05)
				r.a1.Position = r.dir * out
				r.b.Width0 = r.w * (0.35 + 0.65 * ra)
				r.b.Width1 = 0
				r.b.Transparency = NumberSequence.new({
					NumberSequenceKeypoint.new(0, 1 - ra),
					NumberSequenceKeypoint.new(0.6, 1 - 0.85 * ra),
					NumberSequenceKeypoint.new(1, 1),
				})
				r.b.Enabled = true
			else
				r.b.Enabled = false
			end
		end

		if not sparked and t >= 0.05 then
			sparked = true
			if t < 0.4 then sparks:Emit(26) end
		end

		-- 光斑
		for i, s in spots do
			local alpha, size, pos = 0, 0, center
			local k = math.floor((t - s.start) / s.life)
			local born = s.start + k * s.life
			if k >= 0 and born < (if s.big then 2.2 else 2.65) then
				local u = (t - born) / s.life
				local seed = i * 7 + k * 53 + SEED * 1.37
				-- 方位按颗数错开，保证头四周都有；正前、正后的抬到额头以上，不糊住脸和后脑勺
				local ang = (i / SPOTS + k * 0.3 + 0.1 * hash(seed, 1)) * math.pi * 2 + (u - 0.5) * 0.7 * (if i % 2 == 0 then 1 else -1)
				local f = math.cos(ang)
				local h = -1.1 + 2.3 * hash(seed, 2)
				if math.abs(f) > 0.5 then h = 0.9 + 1.1 * hash(seed, 2) end
				local rad = 1.6 + 0.8 * hash(seed, 3)
				h += 0.55 * (u - 0.3) + 0.08 * math.sin(t * 3.1 + i)
				local target = center + (fwd * (f * rad) + right * (math.sin(ang) * rad * 1.25) + up * h) * S
				-- 第一批从爆闪里飞出来
				pos = if k == 0 then origin:Lerp(target, easeOut(u / 0.35)) else target
				local calm = 1 - 0.35 * smooth(2.4, 3.4, t) -- 缓过来以后变小
				local base = if s.big then 1.25 + 0.35 * hash(seed, 4) else 0.5 + 0.35 * hash(seed, 4)
				size = base * S * calm * (0.5 + 0.5 * easeOut(u / 0.2)) * (1 - 0.6 * smooth(0.7, 1, u)) * (1 + 0.06 * math.sin(t * 9 + i * 2))
				alpha = smooth(0, 0.08, u) * (1 - smooth(0.8, 1, u)) * (0.92 + 0.08 * math.sin(t * 13 + i * 1.7))
			end
			s.set(pos, size, alpha)
		end

		for _, s in steps do
			if not s.done and t >= s.t then
				s.done = true
				if t < s.t + 0.3 then
					local fp = s.foot.Position
					s.at.Position = Vector3.new(fp.X, groundY + 0.1, fp.Z) - origin
					s.p:Emit(7)
				end
			end
		end
	end
end
