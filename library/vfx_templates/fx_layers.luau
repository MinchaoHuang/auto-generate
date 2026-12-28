--!strict
-- 模板：特效程序。agent 在 vfx.json 的 "layers" 里按帧写形状层，src/animgen/fx_program.py 检查并换算成秒，这里照着画。
-- 写法见 .agents/skills/animgen-vfx/SKILL.md。每一层的样子只由“从开始过了多久”决定（粒子除外），所以预览能精确停在某一帧。
-- 只用 Roblox 自带的部件、材质、Beam 和内置粒子贴图，不需要上传素材。
-- 坐标 [左, 上, 前]、角度 [转向(向左为正), 前倾, 左倾]，和动作程序一样；尺寸按角色大小缩放。
local Template = {}

local EASE = {
	lin = function(x) return x end,
	["in"] = function(x) return x * x end,
	in3 = function(x) return x * x * x end,
	out = function(x) return 1 - (1 - x) * (1 - x) end,
	out3 = function(x) return 1 - (1 - x) ^ 3 end,
	io = function(x) return x * x * (3 - 2 * x) end,
}

local function sample(keys: any, t: number): any
	if t <= keys[1][1] then
		return keys[1][2]
	end
	for i = 2, #keys do
		local a, b = keys[i - 1], keys[i]
		if t < b[1] then
			local x = EASE[b[3] or "lin"]((t - a[1]) / math.max(b[1] - a[1], 1e-4))
			if type(a[2]) == "number" then
				return a[2] + (b[2] - a[2]) * x
			end
			local out = {}
			for k, v in a[2] do
				out[k] = v + (b[2][k] - v) * x
			end
			return out
		end
	end
	return keys[#keys][2]
end

local function vec(v: any, s: number): Vector3
	return Vector3.new(-v[1], v[2], -v[3]) * s
end

local function turn(r: any): CFrame
	return CFrame.Angles(0, math.rad(r[1]), 0) * CFrame.Angles(-math.rad(r[2]), 0, 0) * CFrame.Angles(0, 0, math.rad(r[3]))
end

local function newPart(env, class: string, L): BasePart
	local p = Instance.new(class) :: BasePart
	p.Name = "AnimgenFx_" .. L.kind
	p.Anchored, p.CanCollide, p.CanQuery, p.CanTouch, p.CastShadow = true, false, false, false, false
	p.TopSurface, p.BottomSurface = Enum.SurfaceType.Smooth, Enum.SurfaceType.Smooth
	p.Material = (Enum.Material :: any)[L.material or "Neon"]
	p.Color = env.color(L.color)
	p.Parent = env.folder
	return p
end

local function anchorPart(env, L): BasePart
	local p = newPart(env, "Part", L)
	p.Transparency = 1
	p.Size = Vector3.one * 0.1
	return p
end

-- 一条由很多段 Beam 接成的带子。joints[i] = {CFrame（X 沿带子，Y 沿宽度）, 宽, 不透明度}
local function strip(anchor: BasePart, n: number, color: Color3, color2: Color3, glow: number, bright: number, z: number)
	local atts, beams = {}, {}
	for i = 1, n + 1 do
		atts[i] = Instance.new("Attachment")
		atts[i].Parent = anchor
	end
	for i = 1, n do
		local b = Instance.new("Beam")
		b.Attachment0, b.Attachment1 = atts[i], atts[i + 1]
		b.CurveSize0, b.CurveSize1, b.Segments = 0, 0, 1
		b.FaceCamera, b.LightInfluence, b.LightEmission, b.Brightness, b.ZOffset = false, 0, glow, bright, z
		b.Color = ColorSequence.new(color2:Lerp(color, (i - 1) / n), color2:Lerp(color, i / n))
		b.Parent = anchor
		beams[i] = b
	end
	-- bend：每段转过多少弧度，按圆弧弯过去，大环就不会看出折线
	return function(joints: { any }, bend: number?)
		local half = math.tan((bend or 0) / 4) * 4 / 3
		for i, j in joints do
			atts[i].CFrame = j[1]
		end
		for i, b in beams do
			local a, c = joints[i], joints[i + 1]
			b.Width0, b.Width1 = a[2], c[2]
			if bend then
				local reach = (a[1].Position - c[1].Position).Magnitude / math.max(2 * math.sin(bend / 2), 1e-3)
				b.CurveSize0, b.CurveSize1, b.Segments = half * reach, half * reach, 4
			end
			b.Transparency = NumberSequence.new(1 - a[3], 1 - c[3])
			b.Enabled = a[3] > 0.01 or c[3] > 0.01
		end
	end
end

-- 几层半透明的带子叠出“外沿最亮、往里化开”的厚度
local function strips(env, L, anchor, n)
	local c1, c2, core = env.color(L.color), env.color(L.color2 or L.color), env.color(L.core or "core")
	local g = L.glow or 0.4
	local out = {}
	local function add(w: number, o: number, off: number, bright: number, isCore: boolean?)
		local z = #out * 0.01
		local a, b = c1, c2
		if isCore then
			a, b = core, core
		elseif (L.span_max or 0) >= 350 then -- 整圈的环沿弧长渐变会有接缝，改成从外沿 color 到里面 color2
			a = c1:Lerp(c2, math.clamp((0.32 - off) / 0.24, 0, 1))
			b = a
		end
		table.insert(out, { strip(anchor, n, a, b, g, bright, z), w, o, off })
	end
	-- 一层比一层窄、往外沿靠，每层只加一点点，叠起来就是平滑的渐变，看不出色带
	local rich = env.quality > 0.5 -- 触屏设备的画质最高就是 0.5，要落在省的这一档；改条数时同步 fx_program.py 的 BANDS
	local layers = if rich then 10 else 6
	for i = 1, layers do
		local u = (i - 1) / (layers - 1)
		add(1.8 - 1.5 * u, 1 - (1 - 0.9) ^ ((0.3 + 1.2 * u) / layers), 0.08 + 0.24 * u, 1)
	end
	local cores = if rich then 6 else 3
	for i = 1, cores do -- 亮芯也化开，不然像一根灯管
		local u = i / cores
		add(0.55 - 0.45 * u, 0.12 + 0.5 * u * u, 0.4, 1 + u, true)
	end
	return out -- {画法, 宽度倍数, 不透明度倍数, 往外沿偏多少}
end

local function taperOf(kind: string?, u: number): number
	if kind == "none" then
		return 1
	elseif kind == "tail" then
		return u ^ 0.8
	end
	return math.sin(math.pi * math.clamp(u, 0, 1)) ^ 0.7
end

-- 朝着镜头的带子（拖尾、电弧）：点列 → 关节
local function facing(anchor: BasePart, pts: { Vector3 }, width: (number) -> number, alpha: (number) -> number)
	local eye = workspace.CurrentCamera.CFrame.Position
	local joints, inv, last = {}, anchor.CFrame:Inverse(), Vector3.xAxis
	for i, p in pts do
		local d = (pts[math.min(i + 1, #pts)] - pts[math.max(i - 1, 1)])
		d = if d.Magnitude > 1e-3 then d.Unit else last
		last = d
		local w = (eye - p):Cross(d)
		w = if w.Magnitude > 1e-3 then w.Unit else Vector3.yAxis
		joints[i] = { inv * CFrame.fromMatrix(p, d, w), width(i), alpha(i) }
	end
	return joints
end

local BUILD: { [string]: (any, any) -> (number, number, CFrame, number) -> () } = {}

-- 弧刃、斩击、冲击环：带子躺在水平面上，圆心在 pos，弧的中点朝前；rot 把它立起来或斜过来
function BUILD.arc(env, L)
	local a = anchorPart(env, L)
	local n = math.clamp(math.ceil(L.span_max / 15), 8, 24)
	local bands = if L.strands then {} else strips(env, L, a, n)
	-- 丝状：很多条细带，长短、快慢、离圆心的远近各不相同（风、速度线、水流）
	local rng = Random.new(L.seed)
	for i = 1, math.ceil((L.strands or 0) * (0.5 + 0.5 * env.quality)) do
		local bright = i % 3 == 0
		local c = env.color(if bright then (L.core or "core") else L.color)
		table.insert(bands, { strip(a, n, c, env.color(L.color2 or L.color), L.glow or 0.4, if bright then 2 else 1.3, i * 0.01),
			rng:NextNumber(0.05, 0.2) * (L.thin or 1), rng:NextNumber(0.45, 1), rng:NextNumber(-0.5, 0.5),
			from = 0, to = 1, rise = rng:NextNumber(-0.2, 0.2), flow = rng:NextNumber(0.5, 1.5) })
		local b = bands[#bands]
		if L.span_max >= 350 then -- 整圈的丝从任意角度起头，不然缺口都挤在一侧，看着偏心
			b.from = rng:NextNumber()
			b.to = b.from + rng:NextNumber(0.35, 0.75)
		else
			b.from, b.to = rng:NextNumber(0, 0.35), rng:NextNumber(0.65, 1)
		end
	end
	return function(t, alpha, cf, s)
		a.CFrame = cf
		local R, span, W = sample(L.radius, t) * s, math.rad(sample(L.span, t)), sample(L.width, t) * s
		local spin = math.rad(sample(L.spin, t))
		local head, tail, tilt = sample(L.head, t), sample(L.tail, t), math.rad(L.tilt or 0)
		for _, band in bands do
			local joints = {}
			for i = 0, n do
				local u = i / n
				local along = if band.from then band.from + (band.to - band.from) * u else u
				local ang = (tail + (head - tail) * along - 0.5) * span + spin
				local radial = Vector3.new(-math.sin(ang), 0, -math.cos(ang))
				local tangent = Vector3.new(-math.cos(ang), 0, math.sin(ang))
				local across = radial * math.cos(tilt) + Vector3.yAxis * math.sin(tilt)
				local w = W * taperOf(L.taper, u)
				local off = across * (W * taperOf(L.taper, along) * band[4])
				if band.from then
					w = W * taperOf("both", u)
					off += (Vector3.yAxis * math.cos(tilt) - radial * math.sin(tilt)) * (W * band.rise * math.sin((along + t * band.flow) * 6))
				end
				joints[i + 1] = { CFrame.fromMatrix(radial * R + off, tangent, across), w * band[2],
					if head - tail < 0.01 then 0 else alpha * band[3] }
			end
			band[1](joints, math.max((head - tail) * span * (if band.from then band.to - band.from else 1) / n, 1e-3))
		end
	end
end

-- 跟着身体部位走过的路线画带子
function BUILD.ribbon(env, L)
	local a = anchorPart(env, L)
	local n = 16
	local bands = strips(env, L, a, n)
	local hist: { { any } } = {}
	return function(t, alpha, cf, s)
		if #hist > 0 and t - hist[#hist][1] < 1e-4 then -- 同一时刻重画（换机位）不重复记点
			hist[#hist][2] = cf.Position
		else
			table.insert(hist, { t, cf.Position })
		end
		a.CFrame = CFrame.new(cf.Position)
		while #hist > 2 and hist[2][1] < t - L.life do
			table.remove(hist, 1)
		end
		local pts, k = {}, 1
		for i = 0, n do -- 从尾到头
			local from = math.max(t - L.life, hist[1][1]) -- 刚起步时路还短，按已有的路摊开，尾巴才收得尖
			local q = from + (t - from) * i / n
			while k < #hist - 1 and hist[k + 1][1] < q do
				k += 1
			end
			local p0, p1 = hist[k], hist[math.min(k + 1, #hist)]
			-- 过每个点的平滑曲线，动作快时一帧走很远，直线连会有折角
			local a0, a3 = hist[math.max(k - 1, 1)][2], hist[math.min(k + 2, #hist)][2]
			local b1, b2 = p0[2], p1[2]
			local w = math.clamp((q - p0[1]) / math.max(p1[1] - p0[1], 1e-4), 0, 1)
			pts[i + 1] = b1 + (b2 - a0) * (w / 2) + (a0 * 2 - b1 * 5 + b2 * 4 - a3) * (w * w / 2) + (b1 * 3 - a0 - b2 * 3 + a3) * (w ^ 3 / 2)
		end
		local W = sample(L.width, t) * s
		for _, band in bands do
			band[1](facing(a, pts, function(i)
				return W * band[2] * ((i - 1) / n) ^ 0.7 * (1 - ((i - 1) / n) ^ 5) ^ 0.5 -- 头尾都收尖
			end, function(i)
				return alpha * band[3] * ((i - 1) / n)
			end))
		end
	end
end

-- 电弧、光索：pos 到 to 之间的折线，每秒换 rate 次形状
function BUILD.bolt(env, L)
	local a = anchorPart(env, L)
	local n = 12
	local bands = strips(env, L, a, n)
	return function(t, alpha, cf, s)
		local target = env.frame(L.to_at or L.at, L, t, L.to)
		a.CFrame = CFrame.new(cf.Position)
		local rng = Random.new(L.seed + math.floor(t * (L.rate or 18)))
		local d = target.Position - cf.Position
		local pts = {}
		for i = 0, n do
			local u = i / n
			local j = (L.jag or 0.35) * s * math.sin(math.pi * u) ^ 0.5
			pts[i + 1] = cf.Position + d * u + Vector3.new(rng:NextNumber(-j, j), rng:NextNumber(-j, j), rng:NextNumber(-j, j))
		end
		local W = sample(L.width, t) * s
		for _, band in bands do
			band[1](facing(a, pts, function()
				return W * band[2]
			end, function()
				return alpha * band[3]
			end))
		end
	end
end

-- 单个实体：球、柱、方块（光球、光柱、冰柱）
function BUILD.solid(env, L)
	local p = newPart(env, "Part", L)
	if L.shape == "cylinder" then
		(p :: Part).Shape = Enum.PartType.Cylinder
	elseif L.shape ~= "box" then
		local m = Instance.new("SpecialMesh")
		m.MeshType = Enum.MeshType.Sphere
		m.Parent = p
	end
	return function(t, alpha, cf, s)
		local z = sample(L.size, t)
		if L.shape == "cylinder" then -- 圆柱的轴是 X，转成竖着的
			p.Size = Vector3.new(z[2], z[1], z[3]) * s
			p.CFrame = cf * CFrame.Angles(0, 0, math.pi / 2)
		else
			p.Size = Vector3.new(z[1], z[2], z[3]) * s
			p.CFrame = cf
		end
		p.Transparency = 1 - alpha
	end
end

-- 一堆碎块。shape spike = 尖刺，chunk = 方碎块。飞出去之前长在原处（或贴在身体上），fly 之后按抛物线飞、落地停住
local function pieces(env, L, list)
	local fly = L.fly
	return function(t, alpha, cf, s)
		local grow = sample(L.grow, t)
		for _, r in list do
			local home = if r.part then r.part.CFrame * r.cf else cf * r.cf
			local k = math.clamp(grow * (1 + r.late) - r.late, 0, 1) -- 不同时长出来
			if fly and t >= fly then
				if not r.p0 then
					r.p0 = home
					for _, p in r.wedges or { r.box } do
						p.CastShadow = true -- 飞散和落地的碎块要有影子，才看得出离地多高
					end
					local out = home.Position - env.center()
					out = if L.fly_dir then env.dir(L.fly_dir) else (if out.Magnitude > 0.05 then out.Unit else Vector3.yAxis)
					out = if L.fly_dir then out else Vector3.new(out.X, math.max(out.Y, 0.2), out.Z).Unit -- 比胯低的也往外飞，不往地里钻
					r.v = (out + r.jit * 0.45 + Vector3.yAxis * 0.35) * (L.speed or 10) * r.k * s
				end
				local tau, g, y0 = t - fly, (L.gravity or 30) * s, r.p0.Position.Y - env.groundY
				local flat = r.p0.Rotation
				if g > 0 then
					local z = r.size * (if r.part then 1 else s)
					local thin = if r.wedges then z.X else math.min(z.X, z.Y, z.Z)
					local land = (r.v.Y + math.sqrt(math.max(0, r.v.Y ^ 2 + 2 * g * math.max(y0 - thin * 0.45, 0)))) / g
					tau = math.min(tau, land)
					-- 落地前翻平，最薄的一面贴地躺着，不竖着悬在地上
					flat = CFrame.Angles(0, r.spin * 7, 0) * (if thin == z.X then CFrame.Angles(0, 0, math.pi / 2)
						elseif thin == z.Z then CFrame.Angles(math.pi / 2, 0, 0) else CFrame.identity)
					r.settle = math.clamp(1 - (land - tau) / math.min(0.25, math.max(land, 0.01)), 0, 1)
				end
				home = CFrame.new(r.p0.Position + r.v * tau - Vector3.yAxis * (g * tau * tau / 2)) * (r.p0.Rotation
					* CFrame.fromAxisAngle(r.axis, tau * r.spin)):Lerp(flat, (r.settle or 0) ^ 2)
			end
			local z = r.size * (if r.part then 1 else s)
			local vis = if k <= 0.02 then 0 else alpha
			if r.wedges then
				local h = math.max(z.Y * k, 0.02)
				local size = Vector3.new(z.X * (0.4 + 0.6 * k), h, z.Z * (0.4 + 0.6 * k) / 2)
				for side, w in r.wedges do
					w.Size = size
					w.CFrame = home * CFrame.Angles(0, if side == 1 then 0 else math.pi, 0) * CFrame.new(0, h / 2, -size.Z / 2)
					w.Transparency = 1 - vis
				end
			else
				r.box.Size = z * math.max(k, 0.02)
				r.box.CFrame = home
				r.box.Transparency = 1 - vis
			end
		end
	end
end

local function dress(env, L, rng, r)
	local tint = env.color(L.color):Lerp(env.color(L.color2 or L.color), rng:NextNumber())
	if r.box then
		r.box.Color = tint
	else
		r.wedges[1].Color, r.wedges[2].Color = tint, tint:Lerp(Color3.new(0, 0, 0), 0.12)
	end
	r.late = rng:NextNumber(0, L.stagger or 0.5)
	r.jit = rng:NextUnitVector()
	r.axis = rng:NextUnitVector()
	r.k = rng:NextNumber(0.6, 1.3)
	r.spin = rng:NextNumber(2, 9)
	return r
end

local BODY = { "UpperTorso", "LowerTorso", "Head", "LeftUpperArm", "RightUpperArm", "LeftLowerArm", "RightLowerArm", "LeftHand", "RightHand",
	"LeftUpperLeg", "RightUpperLeg", "LeftLowerLeg", "RightLowerLeg", "LeftFoot", "RightFoot" }

local function bodyParts(env, L): { BasePart }
	local out = {}
	for _, n in L.parts or BODY do
		local p = env.character:FindFirstChild(n)
		if p and p:IsA("BasePart") then
			table.insert(out, p)
		end
	end
	return out
end

function BUILD.shards(env, L)
	local rng, list = Random.new(L.seed), {}
	local parts = if L.area == "body" then bodyParts(env, L) else {}
	local count = math.max(3, math.floor(L.count * (0.5 + 0.5 * env.quality)))
	for i = 1, count do
		local k = rng:NextNumber(1 - (L.vary or 0.4), 1 + (L.vary or 0.4))
		local r: any = { size = Vector3.new(L.size[1] * k, L.size[2] * k, L.size[1] * k * rng:NextNumber(0.7, 1.1)) }
		local ang, R, lean = (i + rng:NextNumber(-0.3, 0.3)) / count * 2 * math.pi, L.r or 1.5, math.rad(L.lean or 25)
		local ringDir = Vector3.new(math.cos(ang), 0, math.sin(ang))
		local at, up
		if #parts > 0 then
			r.part = parts[(i - 1) % #parts + 1]
			local d = rng:NextUnitVector()
			d = Vector3.new(d.X, d.Y * 0.5, d.Z).Unit
			at, up = d * r.part.Size * 0.42, d
			r.size *= env.scale
		elseif L.area == "ball" then
			local d = rng:NextUnitVector()
			at, up = d * R * rng:NextNumber(0.2, 1), d
		else -- ring / disc：立在地面上，往外倒 lean 度
			at = ringDir * (if L.area == "disc" then R * math.sqrt(rng:NextNumber()) else R * rng:NextNumber(0.85, 1.15))
			up = Vector3.yAxis * math.cos(lean) + ringDir * math.sin(lean)
		end
		local side = up:Cross(Vector3.new(0.31, 0.17, 0.94)).Unit
		r.cf = CFrame.fromMatrix(at, side, up) * CFrame.Angles(0, rng:NextNumber(0, math.pi), 0)
		if L.shape == "chunk" then
			r.box = newPart(env, "Part", L)
		else
			r.wedges = { newPart(env, "WedgePart", L), newPart(env, "WedgePart", L) }
		end
		list[i] = dress(env, L, rng, r)
	end
	return pieces(env, L, list)
end

-- 包住身体的硬壳：每个部位几块转过角度的方块叠成棱角
function BUILD.shell(env, L)
	local rng, list = Random.new(L.seed), {}
	for _, part in bodyParts(env, L) do
		for _ = 1, L.chunks or 2 do
			local function a()
				return math.rad(rng:NextNumber(-14, 14))
			end
			local pad = (L.pad or 0.25) * rng:NextNumber(0.6, 1.2) * env.scale
			table.insert(list, dress(env, L, rng, { part = part, cf = CFrame.Angles(a(), a() * 2, a()),
				size = part.Size + Vector3.one * pad, box = newPart(env, "Part", L) }))
		end
	end
	return pieces(env, L, list)
end

function BUILD.light(env, L)
	local a = anchorPart(env, L)
	local l = Instance.new("PointLight")
	l.Color, l.Shadows = env.color(L.color), false
	l.Parent = a
	return function(t, alpha, cf, s)
		a.CFrame = cf
		l.Range, l.Brightness = sample(L.range, t) * s, sample(L.power, t) * alpha
	end
end

function BUILD.particles(env, L)
	local a = anchorPart(env, L)
	local s = env.scale
	local r = L.area_size or { 0.2, 0.2, 0.2 }
	a.Size = Vector3.new(math.max(r[1], 0.05), math.max(r[2], 0.05), math.max(r[3], 0.05)) * s
	local pe = Instance.new("ParticleEmitter")
	pe.Texture = env.kit.textures[if L.texture == "element" then env.style.ember elseif L.texture == "element_spark" then env.style.spark else L.texture or "glow"] or env.kit.textures.glow
	pe.Color = ColorSequence.new(env.color(L.color), env.color(L.color2 or L.color))
	pe.LightEmission, pe.LightInfluence = L.glow or 0.5, 0
	local z = L.size
	pe.Size = NumberSequence.new({ NumberSequenceKeypoint.new(0, z[1] * s, z[1] * s * 0.3), NumberSequenceKeypoint.new(1, z[2] * s) })
	local o = L.opacity or 0.9
	pe.Transparency = NumberSequence.new({ NumberSequenceKeypoint.new(0, 1 - o), NumberSequenceKeypoint.new(0.6, 1 - o * 0.7), NumberSequenceKeypoint.new(1, 1) })
	pe.Lifetime = NumberRange.new(L.life[1], L.life[2])
	pe.Speed = NumberRange.new(L.speed[1] * s, L.speed[2] * s)
	pe.SpreadAngle = Vector2.one * (L.spread or 180)
	pe.Drag, pe.Brightness = L.drag or 0, L.bright or 1.5
	pe.Acceleration = env.dir(L.accel or { 0, 0, 0 }) * s
	pe.Rotation = NumberRange.new(0, if L.stretch then 0 else 360)
	pe.RotSpeed = NumberRange.new(-(L.spin or 0), L.spin or 0)
	if L.stretch then
		pe.Orientation = Enum.ParticleOrientation.VelocityParallel
		pe.Squash = NumberSequence.new(-L.stretch)
	end
	if L.outward then -- 从一圈边上贴地往外喷（尘浪），area_size 是这一圈的大小
		pe.Shape, pe.ShapeStyle = Enum.ParticleEmitterShape.Cylinder, Enum.ParticleEmitterShapeStyle.Surface
		pe.ShapeInOut = Enum.ParticleEmitterShapeInOut.Outward
		a.Size = Vector3.new(a.Size.X, math.min(a.Size.Y, 0.2 * s), a.Size.Z)
	end
	pe.Rate, pe.Enabled = 0, true
	pe.TimeScale = env.timeScale
	pe.ZOffset = L.front or (if L.texture == "smoke" then 1.2 else 0.3) -- 烟往镜头前挪，贴地时不会被地面切出直边
	pe.Parent = a
	local q = 0.35 + 0.65 * env.quality
	local fired = false
	return function(t, alpha, cf)
		local d = if L.outward then Vector3.yAxis else env.dir(L.dir or { 0, 1, 0 })
		a.CFrame = CFrame.new(cf.Position) * CFrame.fromMatrix(Vector3.zero, d:Cross(Vector3.new(0.31, 0.17, 0.94)).Unit, d.Unit)
		if not fired and L.burst then
			pe:Emit(math.ceil(L.burst * q))
		end
		fired = true
		pe.Rate = if alpha > 0.01 then (L.rate or 0) * q else 0
	end
end

-- ---------------------------------------------------------------- 自造画笔：library/vfx_brushes/<名字>.luau
-- 画笔是 function(env, L) → draw(t, alpha, cf, s)，和上面的 BUILD 一样；只多一组工具，写法见 .agents/skills/animgen-vfx/brush.md。
local SAFE = { Part = true, WedgePart = true, SpecialMesh = true, Attachment = true, Beam = true, Trail = true, ParticleEmitter = true,
	PointLight = true, SpotLight = true, Highlight = true }

local function ghostly(p: BasePart) -- 特效部件不碰撞、不挡射线、不会掉
	p.Anchored, p.CanCollide, p.CanQuery, p.CanTouch, p.Massless = true, false, false, false, true
end

local function toolbox(env, L)
	env.sample, env.texture = sample, env.kit.textures
	env.eye = function(): Vector3
		return workspace.CurrentCamera.CFrame.Position
	end
	env.vec = function(v): Vector3
		return vec(v, env.scale)
	end
	env.new = function(class: string, props: { [string]: any }?): any
		assert(SAFE[class], "画笔不能新建 " .. tostring(class))
		local x: any = Instance.new(class :: any)
		x.Name = "AnimgenFx_" .. L.kind
		local parent = env.folder
		if x:IsA("BasePart") then
			x.CastShadow, x.Material, x.Color = false, Enum.Material.Neon, env.color(L.color)
			x.TopSurface, x.BottomSurface = Enum.SurfaceType.Smooth, Enum.SurfaceType.Smooth
		elseif class == "ParticleEmitter" then
			x.TimeScale, x.LightInfluence = env.timeScale, 0 -- 预览会慢放
		end
		for k, v in props or {} do
			if k == "Parent" then
				parent = v
			elseif class == "Trail" and k == "Lifetime" then
				x.Lifetime = v / env.timeScale
			else
				x[k] = v
			end
		end
		if x:IsA("BasePart") then
			ghostly(x)
		end
		assert(parent == env.folder or parent:IsDescendantOf(env.folder), "画笔建的东西只能放在自己的 env.folder 里")
		x.Parent = parent
		return x
	end
	-- 照着一个部件（特效的或角色的）做一份只有外形的副本：不带关节、贴图、脚本，留在此刻的位置
	env.copy = function(part: BasePart, props: { [string]: any }?): any
		local c: any = part:Clone()
		for _, d in c:GetChildren() do
			if not d:IsA("DataModelMesh") then -- 关节留着会把真角色拽住
				d:Destroy()
			end
		end
		if c:IsA("MeshPart") then
			c.TextureID = "" -- 不去掉的话 Color、Material 盖不住衣服
		end
		c.Name, c.CastShadow = "AnimgenFx_" .. L.kind, false
		for k, v in props or {} do
			c[k] = v
		end
		ghostly(c)
		c.Parent = env.folder
		return c
	end
	-- 穿过一串世界坐标点、朝着镜头的光带，n 段。默认叠好几层，边缘柔；plain 只画一层，省十倍。返回 fn(点 {Vector3}（n+1 个）, 宽(i), 不透明度(i))
	env.band = function(n: number, plain: boolean?)
		local a = anchorPart(env, L)
		local bands = if plain then { { strip(a, n, env.color(L.color), env.color(L.color2 or L.color), L.glow or 0.4, 1, 0), 1, 1 } } else strips(env, L, a, n)
		return function(pts: { Vector3 }, width: (number) -> number, alpha: (number) -> number)
			assert(#pts == n + 1, "env.band 要给 n+1 个点")
			a.CFrame = CFrame.new(pts[1])
			for _, band in bands do
				band[1](facing(a, pts, function(i) return width(i) * band[2] end, function(i) return alpha(i) * band[3] end))
			end
		end
	end
	return env
end

function Template.play(ctx, params)
	local K = ctx.kit
	local root = ctx.character:FindFirstChild("HumanoidRootPart") :: BasePart
	local groundY = K.ground(ctx).Y
	-- 参考身材：根离地 3 stud（方块人）。高个子的特效跟着放大
	local scale = math.clamp((root.Position.Y - groundY) / 3, 0.6, 2.5)
	local store = workspace:FindFirstChild("AnimgenFx_Layers") or Instance.new("Folder")
	store.Name = "AnimgenFx_Layers"
	store.Parent = workspace
	local function ground(): CFrame
		local _, yaw = root.CFrame:ToOrientation()
		return CFrame.new(root.Position.X, groundY, root.Position.Z) * CFrame.Angles(0, yaw, 0)
	end
	for _, L in params.layers do
		if L.min_quality and K.quality(ctx) < L.min_quality then
			continue
		end
		local folder = Instance.new("Folder")
		folder.Name = L.kind
		if L.n then
			folder:SetAttribute("layer", L.n) -- 数部件时认得出是哪一层
		end
		folder.Parent = store
		local start = ground()
		local pinned: { [string]: Vector3 } = {}
		local env
		env = { kit = K, character = ctx.character, folder = folder, scale = scale, groundY = groundY, quality = K.quality(ctx),
			timeScale = ctx.timeScale or 1,
			style = ctx.palette,
			color = function(c) return K.color(ctx, c) end,
			dir = function(v): Vector3 return (start.Rotation * Vector3.new(-v[1], v[2], -v[3])) end,
			center = function(): Vector3
				local t = ctx.character:FindFirstChild("LowerTorso") or root
				return (t :: BasePart).Position
			end,
			frame = function(at: string?, layer, t: number, pos): CFrame
				local base = if layer.follow then ground() else start
				if at and at ~= "root" then
					local part = ctx.character:FindFirstChild(at) :: BasePart
					local p = if layer.follow or not pinned[at] then part.Position else pinned[at]
					pinned[at] = p
					base = CFrame.new(p) * base.Rotation
				end
				return base * CFrame.new(vec(sample(pos, t), scale)) * turn(sample(layer.rot, t))
			end }
		local build = BUILD[L.kind]
		if L.brush then
			build = ctx.templates and ctx.templates["brush_" .. L.kind]
			toolbox(env, L)
		end
		local ok, draw = pcall(build or function() error("没有这种画笔，游戏里要有 Templates/brush_" .. tostring(L.kind)) end, env, L)
		if not ok then
			folder:Destroy()
			warn("特效层 " .. tostring(L.kind) .. " 出错：" .. tostring(draw))
			continue
		end
		local linger = if L.kind == "particles" then L.life[2] else 0 -- 停发之后等剩下的粒子飘完
		K.run(ctx, L.dur + linger, function(t)
			local s = scale * sample(L.scale, t)
			draw(t, if t > L.dur then 0 else math.clamp(sample(L.alpha, t), 0, 1), env.frame(L.at, L, t, L.pos), s)
		end, function()
			folder:Destroy()
		end)
	end
	return store
end

return Template
