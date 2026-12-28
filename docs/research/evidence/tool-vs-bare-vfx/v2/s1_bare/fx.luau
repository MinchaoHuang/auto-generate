--!nonstrict
-- 金沙抡拳：左手虚晃（轻沙一抹）-> 沙粒聚到右拳 -> 右拳抡圆拖金沙弧 -> 命中黄沙炸开 -> 沙落地
-- 所有画面都是 t 的函数。拳头轨迹 = 内置参考轨迹 * 体型比例 + 运行时读到的手部误差，
-- 所以换体型能对上，掉帧时弧线也不会变成折线。

local REF_ROOT_Y = 4.113
local FPS = 30
local RIGHT_START, LEFT_START = 14, 6
local RIGHT_PATH = {{1.34,3.71,-0.84},{1.37,3.33,-0.54},{1.29,2.94,-0.16},{1.08,2.66,0.24},{0.75,2.53,0.69},{0.30,2.51,1.14},{-0.13,2.62,1.48},{-0.43,2.80,1.70},{-0.61,2.99,1.81},{-0.79,3.24,1.88},{-0.98,3.64,1.95},{-1.15,4.14,1.98},{-1.24,4.66,1.90},{-1.21,5.02,1.79},{-1.14,5.32,1.84},{-0.85,5.57,1.78},{-0.22,5.66,1.46},{0.81,5.71,0.49},{1.73,6.01,-1.38},{0.49,5.22,-3.15},{-1.28,4.64,-3.91},{-1.42,4.22,-3.62},{-1.60,3.97,-3.24},{-1.85,3.84,-2.90},{-2.00,3.73,-2.68},{-2.08,3.66,-2.54},{-2.08,3.66,-2.52},{-2.06,3.66,-2.54},{-2.05,3.65,-2.56},{-2.06,3.64,-2.58},{-2.07,3.62,-2.60},{-2.08,3.61,-2.62},{-2.10,3.59,-2.64},{-2.12,3.57,-2.66},{-2.15,3.55,-2.68},{-2.17,3.53,-2.69},{-2.19,3.51,-2.71},{-2.20,3.50,-2.71},{-2.20,3.53,-2.70}}
local LEFT_PATH = {{-1.03,3.33,-1.14},{-1.04,3.35,-1.17},{-0.99,3.44,-1.30},{-0.80,3.66,-1.62},{-0.48,3.95,-1.97},{-0.14,4.37,-2.28},{0.10,4.86,-2.46},{0.10,5.23,-2.40},{0.14,5.28,-2.37},{0.26,5.28,-2.31},{0.44,5.28,-2.23},{0.59,5.25,-2.10},{0.66,5.19,-1.93}}

local T_JAB = 0.42 -- 左拳到位
local T_HIT = 1.115 -- 右拳扫过正前方
local T_STEP = 1.10 -- 右脚踏实
local T_FOLLOW = 1.27 -- 右拳收住

local DARK = Color3.fromRGB(122, 72, 28)
local OCHRE = Color3.fromRGB(186, 117, 38)
local GOLD = Color3.fromRGB(228, 154, 42)
local SAND = Color3.fromRGB(234, 178, 98)
local PALE = Color3.fromRGB(252, 224, 160)
local SMOKE = "rbxasset://textures/particles/smoke_main.dds"

local TRAIL_SEGS = 8
local JAB_SEGS = 6

local function clamp01(x) return math.clamp(x, 0, 1) end
local function lerp(a, b, k) return a + (b - a) * k end
local function smooth(a, b, x)
	local k = clamp01((x - a) / (b - a))
	return k * k * (3 - 2 * k)
end
local function catmull(path, f)
	local n = #path
	f = math.clamp(f, 0, n - 1)
	local i = math.min(math.floor(f), n - 2)
	local u = f - i
	local a, b, c, d = path[math.max(i, 1)], path[i + 1], path[i + 2], path[math.min(i + 3, n)]
	local r = {}
	for k = 1, 3 do
		r[k] = 0.5 * (2 * b[k] + (c[k] - a[k]) * u + (2 * a[k] - 5 * b[k] + 4 * c[k] - d[k]) * u * u
			+ (3 * b[k] - a[k] - 3 * c[k] + d[k]) * u * u * u)
	end
	return r[1], r[2], r[3]
end

return function(character: Model, folder: Folder)
	local rng = Random.new(71)
	local function rnd(a, b) return rng:NextNumber(a, b) end

	---------------------------------------------------------------- 坐标与体型
	local root = character:FindFirstChild("HumanoidRootPart") :: BasePart
	local rootCF = root.CFrame
	local origin = rootCF.Position
	local look = Vector3.new(rootCF.LookVector.X, 0, rootCF.LookVector.Z)
	look = if look.Magnitude > 1e-3 then look.Unit else Vector3.new(0, 0, -1)
	local UP = Vector3.new(0, 1, 0)
	local right = look:Cross(UP).Unit

	local footY = math.huge
	for _, name in { "LeftFoot", "RightFoot" } do
		local foot = character:FindFirstChild(name)
		if foot then footY = math.min(footY, foot.Position.Y - foot.Size.Y / 2) end
	end
	if footY == math.huge then footY = origin.Y - REF_ROOT_Y end
	local groundY = footY
	local params = RaycastParams.new()
	params.FilterType = Enum.RaycastFilterType.Exclude
	params.FilterDescendantsInstances = { character, folder }
	local ray = workspace:Raycast(origin, Vector3.new(0, -20, 0), params)
	if ray and math.abs(ray.Position.Y - footY) < 1.2 then groundY = ray.Position.Y end
	local S = math.clamp((origin.Y - groundY) / REF_ROOT_Y, 0.4, 4)

	-- 局部方向（x 右，y 上，z 后，单位是参考体型的 stud）转世界
	local function dir(x, y, z) return right * (x * S) + UP * (y * S) - look * (z * S) end
	local base = Vector3.new(origin.X, groundY, origin.Z)

	local anchor = Instance.new("Part")
	anchor.Name = "FxAnchor"
	anchor.Size = Vector3.new(0.05, 0.05, 0.05)
	anchor.Transparency = 1
	anchor.Anchored, anchor.CanCollide, anchor.CanTouch, anchor.CanQuery = true, false, false, false
	anchor.CastShadow = false
	anchor.CFrame = CFrame.new(origin)
	anchor.Parent = folder

	---------------------------------------------------------------- 拳头轨迹
	local function newHand(name, path, startFrame, t0, t1)
		local part = character:FindFirstChild(name)
		local records = {}
		local hand = {}
		local function ref(tau)
			local x, y, z = catmull(path, tau * FPS - startFrame)
			return base + dir(x, y, z)
		end
		function hand.record(t)
			while #records > 0 and records[#records].t >= t - 1e-6 do table.remove(records) end
			if part and t >= t0 and t <= t1 then
				table.insert(records, { t = t, e = part.Position - ref(t) })
			end
		end
		function hand.at(tau)
			local p, n = ref(tau), #records
			if n == 0 then return p end
			if tau <= records[1].t then return p + records[1].e end
			for i = 2, n do
				local b = records[i]
				if tau <= b.t then
					local a = records[i - 1]
					return p + a.e:Lerp(b.e, (tau - a.t) / (b.t - a.t))
				end
			end
			return p + records[n].e
		end
		return hand
	end
	local R = newHand("RightHand", RIGHT_PATH, RIGHT_START, 0.47, 1.73)
	local L = newHand("LeftHand", LEFT_PATH, LEFT_START, 0.2, 0.6)

	---------------------------------------------------------------- 画笔
	local function newBeam(texture, z)
		local a0, a1 = Instance.new("Attachment"), Instance.new("Attachment")
		a0.Parent, a1.Parent = anchor, anchor
		local b = Instance.new("Beam")
		b.Attachment0, b.Attachment1 = a0, a1
		b.FaceCamera = true
		b.LightInfluence = 0
		b.LightEmission = 0
		b.Segments = if texture then 1 else 4
		b.TextureMode = Enum.TextureMode.Stretch
		b.TextureLength = 1
		b.TextureSpeed = 0
		if texture then b.Texture = texture end
		b.ZOffset = z or 0
		b.CurveSize0, b.CurveSize1 = 0, 0
		b.Enabled = false
		b.Parent = anchor
		return { beam = b, a0 = a0, a1 = a1 }
	end
	local function axisCF(p, x)
		x = if x.Magnitude > 1e-4 then x.Unit else right
		local h = if math.abs(x.Y) > 0.95 then right else UP
		local z = x:Cross(h).Unit
		return CFrame.fromMatrix(p, x, z:Cross(x), z)
	end
	-- 一段弯曲的笔触，两端切线、宽度、不透明度分别给
	local function stroke(s, p0, p1, d0, d1, w0, w1, o0, o1)
		local len = (p1 - p0).Magnitude
		if len < 0.02 or (o0 < 0.02 and o1 < 0.02) or (w0 < 0.005 and w1 < 0.005) then
			s.beam.Enabled = false
			return
		end
		s.a0.WorldCFrame = axisCF(p0, d0)
		s.a1.WorldCFrame = axisCF(p1, d1)
		s.beam.CurveSize0, s.beam.CurveSize1 = len / 3, len / 3
		s.beam.Width0, s.beam.Width1 = w0, w1
		s.beam.Transparency = NumberSequence.new(clamp01(1 - o0), clamp01(1 - o1))
		s.beam.Enabled = true
	end

	-- 按弧长重采样 [ta, tb] 内的拳头轨迹
	local function sampleArc(hand, ta, tb, n)
		local N = 40
		local pts, len = {}, { [0] = 0 }
		for i = 0, N do
			pts[i] = hand.at(lerp(ta, tb, i / N))
			if i > 0 then len[i] = len[i - 1] + (pts[i] - pts[i - 1]).Magnitude end
		end
		local out, j = {}, 1
		for k = 0, n do
			local want = len[N] * k / n
			while j < N and len[j] < want do j += 1 end
			local u = clamp01((want - len[j - 1]) / math.max(len[j] - len[j - 1], 1e-5))
			out[k] = { p = pts[j - 1]:Lerp(pts[j], u), tau = lerp(ta, tb, (j - 1 + u) / N) }
		end
		return out, len[N]
	end

	-- 多股沙流组成的拖尾。strand: {off 截面位置, w 宽, o 不透明度, tail 尾长比例, color}
	local function newRibbon(defs, segs, z)
		local list = {}
		for _, d in defs do
			local segsList = {}
			for i = 1, segs do
				segsList[i] = newBeam(nil, z + d.z)
				segsList[i].beam.Color = ColorSequence.new(d.color)
			end
			table.insert(list, { d = d, segs = segsList, seed = rnd(0, 6) })
		end
		return list
	end
	local function hideRibbon(list)
		for _, st in list do
			for _, s in st.segs do s.beam.Enabled = false end
		end
	end
	local function drawRibbon(list, segs, hand, t, t0, t1, life, center, down, scaleW, power)
		local tb = math.min(t, t1)
		local ta = math.max(t0, t - life)
		if t < t0 or tb - ta < 0.004 then hideRibbon(list) return end
		local arc, total = sampleArc(hand, ta, tb, segs)
		if total < 0.08 * S then hideRibbon(list) return end
		for _, st in list do
			local d, q = st.d, {}
			for k = 0, segs do
				local a = arc[k]
				local u = k / segs -- 0 尾 1 拳
				local age = t - a.tau
				local inward = center - a.p
				inward = Vector3.new(inward.X, 0, inward.Z)
				inward = if inward.Magnitude > 0.05 then inward.Unit else Vector3.zero
				local spread = (0.45 + 0.55 * math.sin(math.pi * clamp01(1.08 - u) ^ 0.7)) * power(a.tau)
				local across = inward * 0.55 - UP * down
				local wob = math.sin(u * 9 + st.seed + a.tau * 20) * 0.10 * S * math.min(age * 6, 1)
				local lag = smooth(0, d.tail, 1 - u)
				q[k] = {
					p = a.p + across * (d.off * spread * S) - inward * (4.2 * age * (1 - age) * S * power(a.tau)) -- 离心甩开
						+ UP * (wob - 2.2 * age * age * S),
					w = d.w * S * scaleW * power(a.tau) * math.sin(math.pi * clamp01(0.16 + 0.84 * (1 - lag))) ^ 0.8
						* (1 - lag * lag),
					o = d.o * (1 - lag) ^ 0.7 * (1 - smooth(life * 0.55, life, age)),
				}
			end
			local function tangent(k)
				return q[math.min(k + 1, segs)].p - q[math.max(k - 1, 0)].p
			end
			for k = 1, segs do
				local a, b = q[k - 1], q[k]
				stroke(st.segs[k], a.p, b.p, tangent(k - 1), tangent(k), a.w, b.w, a.o, b.o)
			end
		end
	end

	-- 朝向镜头的软沙团
	local puffs = {}
	local function puff(d)
		d.s = newBeam(SMOKE, d.z or 0)
		d.s.beam.Color = ColorSequence.new(d.color)
		d.roll = rnd(0, 6.28)
		d.spin = rnd(-0.8, 0.8)
		table.insert(puffs, d)
	end
	local function travel(v, k, age) return v * ((1 - math.exp(-k * age)) / k) end
	local function drawPuffs(t)
		local cam = workspace.CurrentCamera
		local cr = if cam then cam.CFrame.RightVector else right
		local cu = if cam then cam.CFrame.UpVector else UP
		for _, d in puffs do
			local age = t - d.t0
			if age < 0 or age >= d.life then
				d.s.beam.Enabled = false
			else
				local k = age / d.life
				local size = lerp(d.r0, d.r1, 1 - (1 - k) ^ 3) * S
				local p = d.from(t) + travel(d.v, d.drag, age) - UP * (d.g * age * age * S)
				p = Vector3.new(p.X, math.max(p.Y, groundY + size * 0.28), p.Z)
				local ang = d.roll + d.spin * age
				local ax = (cr * math.cos(ang) + cu * math.sin(ang)) * (size / 2)
				local o = d.o * math.min(1, 0.45 + age / 0.06) * (1 - smooth(0.4, 1, k))
				d.s.a0.WorldPosition, d.s.a1.WorldPosition = p - ax, p + ax
				d.s.beam.Width0, d.s.beam.Width1 = size, size
				d.s.beam.Transparency = NumberSequence.new(clamp01(1 - o))
				d.s.beam.Enabled = o > 0.02
			end
		end
	end

	-- 实体沙粒：抛物线，落地后停一会儿再缩没
	local grains = {}
	local function grain(d)
		local p = Instance.new("Part")
		p.Name = "Sand"
		p.Material = Enum.Material.Sand
		p.Color = d.color
		p.Size = Vector3.new(d.size * S, d.size * S * 0.8, d.size * S * 1.2)
		p.Anchored, p.CanCollide, p.CanTouch, p.CanQuery = true, false, false, false
		p.CastShadow = false
		p.Transparency = 1
		p.Parent = folder
		d.part = p
		d.full = p.Size
		d.rx, d.ry = rnd(-14, 14), rnd(-14, 14)
		table.insert(grains, d)
	end
	local function drawGrains(t)
		for _, d in grains do
			local age = t - d.t0
			if age < 0 or age >= d.life then
				d.part.Transparency = 1
			else
				local p, spinAge
				if d.pull then -- 聚沙：绕着拳头收进去
					local k = age / d.life
					local r = d.pull * (1 - k * k) * S
					local a = d.ang + k * 4.2
					p = R.at(t) + (right * math.cos(a) - look * math.sin(a)) * r + UP * (r * d.tilt)
					spinAge = age
				else
					p = d.from() + travel(d.v, d.drag, age) - UP * (d.g * age * age * S)
					spinAge = age
					local floorY = groundY + d.full.Y * 0.4
					if p.Y < floorY then
						p = Vector3.new(p.X, floorY, p.Z)
						spinAge = 0
					end
				end
				local grow = math.min(1, age / 0.04) * (1 - smooth(0.7, 1, age / d.life))
				d.part.Size = d.full * math.max(grow, 0.05)
				d.part.CFrame = CFrame.new(p) * CFrame.Angles(d.rx * spinAge, d.ry * spinAge, d.rx)
				d.part.Transparency = 0
			end
		end
	end

	---------------------------------------------------------------- 每一拍的内容
	local torso = character:FindFirstChild("UpperTorso") or root
	local function hitPoint() return R.at(T_HIT) end
	local function jabPoint() return L.at(T_JAB) end
	local function pick(...) return (select(rng:NextInteger(1, select("#", ...)), ...)) end

	-- 1 左手虚晃：三股淡沙 + 一小撮
	local jabRibbon = newRibbon({
		{ off = -0.15, w = 0.16, o = 0.75, tail = 0.8, color = SAND, z = 0 },
		{ off = 0.12, w = 0.26, o = 0.85, tail = 1.0, color = GOLD, z = 0 },
		{ off = 0.42, w = 0.12, o = 0.7, tail = 0.7, color = OCHRE, z = 0 },
	}, JAB_SEGS, 0)
	for i = 1, 5 do
		local a = i / 5 * 6.28
		puff({ t0 = T_JAB - 0.01, life = 0.34, from = jabPoint, v = dir(math.cos(a) * 5.5, math.sin(a) * 5 + 1.5, -3),
			drag = 6, g = 0.4, r0 = 0.7, r1 = 2.0, o = 0.8, color = pick(SAND, GOLD) })
	end
	for _ = 1, 10 do
		grain({ t0 = T_JAB, life = rnd(0.35, 0.55), from = jabPoint, v = dir(rnd(-4, 4), rnd(-1, 4.5), rnd(-6, -1)),
			drag = 2.5, g = 11, size = rnd(0.05, 0.09), color = pick(GOLD, SAND, OCHRE) })
	end

	-- 2 蓄力：沙粒绕着右拳收拢，拳上裹沙
	for i = 1, 20 do
		local t0 = lerp(0.52, 0.84, i / 20)
		grain({ t0 = t0, life = rnd(0.2, 0.28), pull = rnd(0.9, 1.7), ang = rnd(0, 6.28), tilt = rnd(-0.7, 0.7),
			size = rnd(0.06, 0.11), color = pick(GOLD, SAND, OCHRE) })
	end
	for i = 1, 4 do
		puff({ t0 = 0.6 + i * 0.075, life = 0.26, from = function(t) return R.at(t) end, v = Vector3.zero, drag = 1, g = 0,
			r0 = 1.3 + i * 0.1, r1 = 0.7, o = 0.3 + i * 0.09, color = pick(GOLD, SAND) })
	end

	-- 3 抡拳：九股长短不一的细沙丝，中间露缝，体积交给沿途的沙团
	local swingRibbon = newRibbon({
		{ off = 1.25, w = 0.08, o = 0.7, tail = 0.55, color = DARK, z = 0 },
		{ off = 0.98, w = 0.15, o = 0.75, tail = 0.8, color = OCHRE, z = 0 },
		{ off = 0.72, w = 0.09, o = 0.8, tail = 0.62, color = SAND, z = 0 },
		{ off = 0.5, w = 0.2, o = 0.8, tail = 0.92, color = GOLD, z = 0 },
		{ off = 0.24, w = 0.12, o = 0.85, tail = 0.7, color = OCHRE, z = 0 },
		{ off = 0.02, w = 0.24, o = 0.9, tail = 1.0, color = GOLD, z = 0 },
		{ off = -0.1, w = 0.09, o = 1.0, tail = 0.75, color = PALE, z = 0.1 },
		{ off = -0.34, w = 0.13, o = 0.8, tail = 0.85, color = SAND, z = 0 },
		{ off = -0.62, w = 0.06, o = 0.75, tail = 0.5, color = GOLD, z = 0 },
	}, TRAIL_SEGS, 0)
	local function swingPower(tau) return lerp(0.28, 1, smooth(0.93, 1.05, tau)) end
	local swingTimes = { 0.95, 0.975, 0.995, 1.008, 1.018, 1.026, 1.033, 1.039, 1.045, 1.051, 1.057, 1.063, 1.069, 1.075, 1.081, 1.087, 1.093, 1.099, 1.105, 1.112, 1.12, 1.13 }
	for i, tau in swingTimes do
		puff({ t0 = tau + 0.008, life = rnd(0.42, 0.66), from = function() return R.at(tau) end,
			v = dir(rnd(-0.8, 0.8), rnd(-1.6, 0.2), rnd(-0.8, 0.8)), drag = 3, g = 0.6, r0 = 0.85, r1 = rnd(1.7, 2.5),
			o = 0.72, z = -0.2, color = if i % 3 == 0 then OCHRE elseif i % 3 == 1 then GOLD else SAND })
	end
	for i = 1, 34 do
		local tau = lerp(0.98, 1.14, (i - rnd(0, 1)) / 34)
		local j = dir(rnd(-0.25, 0.25), rnd(-0.7, 0.3), rnd(-0.25, 0.25))
		local along = (R.at(tau + 0.01) - R.at(tau - 0.01))
		along = if along.Magnitude > 1e-3 then along.Unit else look
		grain({ t0 = tau + 0.01, life = rnd(0.4, 0.75), from = function() return R.at(tau) + j end,
			v = along * (rnd(1, 7) * S) + dir(rnd(-1.5, 1.5), rnd(-1, 2.5), rnd(-1.5, 1.5)), drag = 2, g = 11,
			size = rnd(0.05, 0.11), color = pick(GOLD, GOLD, SAND, OCHRE) })
	end

	-- 4 命中：闪一下 + 沙舌 + 环 + 沙团 + 沙粒，主方向顺着拳头（向左前方）
	local HX, HY, HZ = -0.86, 0.05, -0.5
	local flash = {}
	for i = 1, 9 do
		local s = newBeam(nil, 0.6)
		s.beam.Color = ColorSequence.new(PALE, SAND)
		s.beam.LightEmission = 0.4
		flash[i] = { s = s, ang = i / 9 * 6.28 + rnd(-0.2, 0.2), len = if i % 2 == 0 then 1.5 else 2.5 }
	end
	local tongues = {}
	for i = 1, 24 do
		local a = i / 24 * 6.28 + rnd(-0.15, 0.15)
		local open = if i % 2 == 0 then rnd(0.8, 1.3) else rnd(0.15, 0.75)
		-- 以 (HX,HY,HZ) 为轴的圆锥
		local sx, sy, sz = 0.5 * math.cos(a), math.sin(a), -0.86 * math.cos(a)
		local sp = rnd(13, 21)
		local col = pick(GOLD, GOLD, SAND, OCHRE)
		local t1, t2 = newBeam(nil, 0.1), newBeam(nil, 0.1)
		for _, s in { t1, t2 } do s.beam.Color = ColorSequence.new(col) end
		tongues[i] = { segs = { t1, t2 }, w = rnd(0.13, 0.34), life = rnd(0.26, 0.38),
			v = dir((HX + sx * open) * sp, (HY + sy * open) * sp + 2, (HZ + sz * open) * sp) }
	end
	local ring = {}
	for i = 1, 12 do
		ring[i] = newBeam(nil, 0.2)
		ring[i].beam.Color = ColorSequence.new(SAND)
	end
	for i = 1, 36 do
		local a = i * 2.399
		local rr = math.sqrt(i / 36)
		local vy = math.sin(a) * rr
		local sp = rnd(10, 17)
		local push = rnd(0.05, 1.45) * (1.15 - 0.5 * rr) -- 中间冲得远，边上散得开
		puff({ t0 = T_HIT + (if i <= 14 then 0 else rnd(0, 0.03)), life = rnd(0.62, 1.05), from = hitPoint,
			v = dir((push * HX + 0.55 * math.cos(a) * rr) * sp, (vy * 0.85 + 0.12) * sp, (push * HZ - 0.75 * math.cos(a) * rr) * sp),
			drag = 4.6, g = 0.9, r0 = 1.3, r1 = rnd(1.9, 3.4), o = 0.95,
			z = if vy > 0 then 0 else -0.1,
			color = if vy < -0.35 then OCHRE elseif vy < 0.25 then GOLD else SAND })
	end
	for _ = 1, 78 do
		local a, open = rnd(0, 6.28), rnd(0.1, 1.15)
		local sp = rnd(6, 17)
		grain({ t0 = T_HIT, life = rnd(0.7, 1.25), from = hitPoint,
			v = dir((HX + 0.5 * math.cos(a) * open) * sp, math.sin(a) * open * sp + 3, (HZ - 0.86 * math.cos(a) * open) * sp),
			drag = 2.2, g = 13, size = rnd(0.05, 0.1) + 0.08 * rnd(0, 1) ^ 4, color = pick(GOLD, GOLD, SAND, OCHRE, DARK) })
	end
	local light = Instance.new("PointLight")
	light.Color = GOLD
	light.Range = 7 * S
	light.Shadows = false
	light.Brightness = 0
	light.Enabled = false
	light.Parent = anchor

	-- 5 踏步扬尘 + 余沙从拳上往下漏
	local foot = character:FindFirstChild("RightFoot")
	local stepPos = base + dir(0.97, 0, -3.15)
	for i = 1, 8 do
		local a = i / 8 * 6.28
		puff({ t0 = T_STEP + 0.01, life = rnd(0.45, 0.6), from = function() return stepPos + UP * (0.15 * S) end,
			v = dir(math.cos(a) * 6, 0.7, math.sin(a) * 6), drag = 5, g = 0, r0 = 0.5, r1 = rnd(1.0, 1.5), o = 0.6,
			color = if i % 2 == 0 then SAND else OCHRE })
	end
	for i = 1, 14 do
		local tau = lerp(1.24, 1.66, i / 14)
		local j = dir(rnd(-0.2, 0.2), -0.2, rnd(-0.2, 0.2))
		grain({ t0 = tau, life = rnd(0.5, 0.62), from = function() return R.at(tau) + j end,
			v = dir(rnd(-0.6, 0.6), 0, rnd(-0.6, 0.6)), drag = 2, g = 13, size = rnd(0.05, 0.08), color = pick(GOLD, SAND) })
	end

	---------------------------------------------------------------- 命中瞬间的线条
	local function drawHit(t)
		local age = t - T_HIT
		local c = if age >= 0 then hitPoint() else origin
		anchor.CFrame = CFrame.new(c) -- 灯跟着命中点；笔触用世界坐标，每帧重设，不受影响
		local cam = workspace.CurrentCamera
		local cr = if cam then cam.CFrame.RightVector else right
		local cu = if cam then cam.CFrame.UpVector else UP

		local fk = age / 0.11
		for _, f in flash do
			if age < 0 or fk >= 1 then
				f.s.beam.Enabled = false
			else
				local d = cr * math.cos(f.ang) + cu * math.sin(f.ang)
				local reach = f.len * S * (0.55 + 0.45 * math.min(1, fk * 3))
				local from = reach * 0.75 * fk * fk
				stroke(f.s, c + d * from, c + d * reach, d, d, 0.55 * S * (1 - fk), 0.01, 1, 0.9)
			end
		end
		for _, g in tongues do
			local k = age / g.life
			if age < 0 or k >= 1 then
				for _, s in g.segs do s.beam.Enabled = false end
			else
				local function at(a) return c + travel(g.v, 5.5, a) - UP * (9 * a * a * S) end
				local head, tail = age + 0.02, age * k * 0.85
				local w = g.w * S * (1 - k) ^ 0.6
				local width = { 0.3 * w, w, 0 }
				local o = 0.9 * (1 - smooth(0.35, 1, k))
				for i, s in g.segs do
					local a0, a1 = lerp(tail, head, (i - 1) / 2), lerp(tail, head, i / 2)
					local p0, p1 = at(a0), at(a1)
					stroke(s, p0, p1, at(a0 + 0.004) - at(math.max(a0 - 0.004, 0)), at(a1 + 0.004) - at(a1 - 0.004),
						width[i], width[i + 1], o, o)
				end
			end
		end
		local rk = age / 0.18
		local axis = dir(HX, 0.1, -1.1).Unit
		local e1 = axis:Cross(UP).Unit
		local e2 = e1:Cross(axis)
		local rad = lerp(0.7, 3.1, 1 - (1 - clamp01(rk)) ^ 3) * S
		for i, s in ring do
			if age < 0 or rk >= 1 then
				s.beam.Enabled = false
			else
				local a0, a1 = (i - 1) / 12 * 6.2832, i / 12 * 6.2832
				local function on(a) return e1 * math.cos(a) + e2 * math.sin(a) end
				local function tan(a) return e2 * math.cos(a) - e1 * math.sin(a) end
				local w = 0.2 * S * (1 - rk)
				local mod0, mod1 = math.max(0, math.sin(a0 * 2 + 0.6)), math.max(0, math.sin(a1 * 2 + 0.6))
				stroke(s, c + on(a0) * rad, c + on(a1) * rad, tan(a0), tan(a1), w * mod0, w * mod1,
					0.6 * (1 - rk) * mod0, 0.6 * (1 - rk) * mod1)
			end
		end
		light.Enabled = age >= 0 and age < 0.25
		if light.Enabled then
			light.Brightness = 1.2 * (1 - age / 0.25)
		end
	end

	---------------------------------------------------------------- 每帧
	return function(t: number)
		R.record(t)
		L.record(t)
		if foot and t <= T_STEP + 0.06 and t >= T_STEP - 0.05 then
			stepPos = Vector3.new(foot.Position.X, groundY, foot.Position.Z)
		end
		drawHit(t) -- 会挪 anchor，所以放在其他笔触之前
		local center = torso.Position
		drawRibbon(jabRibbon, JAB_SEGS, L, t, 0.25, 0.45, 0.2, center, 0.8, 1, function() return 1 end)
		drawRibbon(swingRibbon, TRAIL_SEGS, R, t, 0.62, T_FOLLOW, if t < 0.98 then 0.22 else 0.34, center, 0.8, 1.3, swingPower)
		drawPuffs(t)
		drawGrains(t)
	end
end
