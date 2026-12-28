--!nonstrict
-- 飞踹·蓝色彗星尾：左脚出脚时拖一条星光彗尾，落地后星点慢慢散掉。
-- 所有东西都由 t 和左脚走过的轨迹算出来，同一个 t 调几次结果都一样。

-- 时间轴（秒）
local T_WAKE = 0.70 -- 起跳，脚上先亮一点
local T_KICK = 0.92 -- 出脚，彗尾拉开
local T_PEAK = 1.12 -- 腿完全蹬直
local T_OFF = 1.20 -- 开始收脚下落，彗尾断开
local T_LAND = 1.46 -- 落地
local T_END = 3.15 -- 全部消失

local WHITE = Color3.fromRGB(240, 251, 255)
local ICE = Color3.fromRGB(135, 218, 255)
local SKY = Color3.fromRGB(45, 150, 255)
local BLUE = Color3.fromRGB(18, 84, 245)
local DEEP = Color3.fromRGB(28, 36, 190)

local V3 = Vector3.new

local function clamp01(x)
	return math.clamp(x, 0, 1)
end
local function smooth(a, b, x)
	x = clamp01((x - a) / (b - a))
	return x * x * (3 - 2 * x)
end
local function outCubic(x)
	x = 1 - clamp01(x)
	return 1 - x * x * x
end

return function(character: Model, folder: Folder)
	local root = character:FindFirstChild("HumanoidRootPart")
	local foot = character:FindFirstChild("LeftFoot")
	local otherFoot = character:FindFirstChild("RightFoot")

	local groundY = math.min(foot.Position.Y - foot.Size.Y / 2, otherFoot.Position.Y - otherFoot.Size.Y / 2)
	local S = math.clamp((root.Position.Y - groundY) / 4.113, 0.4, 3) -- 体型比例
	local look = root.CFrame.LookVector
	local fwd = V3(look.X, 0, look.Z).Unit
	local up = V3(0, 1, 0)
	local right = fwd:Cross(up).Unit
	local perp = (up * 0.76 - fwd * 0.65).Unit -- 和起脚方向大致垂直
	local rng = Random.new(20)
	local function rand(a, b)
		return a + (b - a) * rng:NextNumber()
	end

	---------------------------------------------------------------- 建东西
	local function newPart(color, sphere)
		local p = Instance.new("Part")
		p.Anchored = true
		p.CanCollide = false
		p.CanTouch = false
		p.CanQuery = false
		p.CastShadow = false
		p.Material = Enum.Material.Neon
		p.Color = color
		p.Transparency = 1
		p.Size = V3(0.1, 0.1, 0.1)
		if sphere then
			local m = Instance.new("SpecialMesh")
			m.MeshType = Enum.MeshType.Sphere
			m.Parent = p
		end
		p.Parent = folder
		return p
	end

	local anchor = newPart(BLUE, false)
	anchor.CFrame = CFrame.new(V3(root.Position.X, groundY, root.Position.Z))
	local origin = anchor.Position

	-- 尖角星：从中心向外的三角形 Beam（中心宽、尖端收到 0），始终朝向镜头
	-- arms 2 = 竖直细菱形，4 = 平面十字，6 = 再加前后两角，侧面看也是星
	local ARM = { up, -up, right, -right, fwd, -fwd }
	local ARM_LEN = { 0.72, 0.72, 0.5, 0.5, 0.5, 0.5 }
	local function newStar(core, tip, arms, zOffset)
		local star = { center = Instance.new("Attachment"), tips = {}, beams = {} }
		star.center.Parent = anchor
		for i = 1, arms do
			local a = Instance.new("Attachment")
			a.Parent = anchor
			local b = Instance.new("Beam")
			b.Attachment0 = star.center
			b.Attachment1 = a
			b.FaceCamera = true
			b.Segments = 1
			b.CurveSize0 = 0
			b.CurveSize1 = 0
			b.Width1 = 0
			b.LightInfluence = 0
			b.LightEmission = 0.25
			b.ZOffset = zOffset or 0
			b.Color = ColorSequence.new(core, tip)
			b.Transparency = NumberSequence.new(0, 0)
			b.Enabled = false
			b.Parent = anchor
			star.tips[i] = a
			star.beams[i] = b
		end
		return star
	end
	-- tilt/yaw：绕“前方”轴、竖直轴转多少
	local function setStar(star, pos, len, thick, tilt, yaw)
		local on = len >= 0.03
		for _, b in star.beams do
			b.Enabled = on
			b.Width0 = len * thick
		end
		if not on then
			return
		end
		star.center.CFrame = CFrame.new(pos - origin)
		local ct, st = math.cos(tilt), math.sin(tilt)
		local cy, sy = math.cos(yaw), math.sin(yaw)
		for i, a in star.tips do
			local d = ARM[i]
			local x, y, z = d:Dot(right), d:Dot(up), d:Dot(fwd)
			x, y = x * ct - y * st, x * st + y * ct
			x, z = x * cy - z * sy, x * sy + z * cy
			a.CFrame = CFrame.new(pos - origin + (right * x + up * y + fwd * z) * (len * ARM_LEN[i]))
		end
	end

	-- 一串首尾相接的 Beam，沿给定的点弯成光滑的带子
	local function newRibbon(count, zOffset, emission)
		local atts, beams = {}, {}
		for i = 1, count + 1 do
			local a = Instance.new("Attachment")
			a.Parent = anchor
			atts[i] = a
		end
		for i = 1, count do
			local b = Instance.new("Beam")
			b.Attachment0 = atts[i]
			b.Attachment1 = atts[i + 1]
			b.FaceCamera = true
			b.Segments = 6
			b.LightInfluence = 0
			b.LightEmission = emission
			b.ZOffset = zOffset
			b.Enabled = false
			b.Parent = anchor
			beams[i] = b
		end
		return { atts = atts, beams = beams }
	end
	local function hideRibbon(r)
		for _, b in r.beams do
			b.Enabled = false
		end
	end
	-- pts/widths/alphas/colors 都是 count+1 个；alpha 1 = 实
	local function setRibbon(r, pts, widths, alphas, colors, closed)
		local n = #pts
		for i, p in pts do
			local a = pts[i - 1] or (closed and pts[n - 1]) or p
			local b = pts[i + 1] or (closed and pts[2]) or p
			local d = b - a
			d = if d.Magnitude > 1e-4 then d.Unit else fwd
			local side = d:Cross(right)
			side = if side.Magnitude > 0.05 then side.Unit else d:Cross(up).Unit
			r.atts[i].CFrame = CFrame.fromMatrix(p - origin, d, side, d:Cross(side))
		end
		for i, b in r.beams do
			local len = (pts[i + 1] - pts[i]).Magnitude
			local on = len > 0.015 and math.max(alphas[i], alphas[i + 1]) > 0.01 and math.max(widths[i], widths[i + 1]) > 0.01
			b.Enabled = on
			if on then
				b.CurveSize0 = len / 3
				b.CurveSize1 = len / 3
				b.Width0 = widths[i]
				b.Width1 = widths[i + 1]
				b.Transparency = NumberSequence.new(1 - alphas[i], 1 - alphas[i + 1])
				b.Color = ColorSequence.new(colors[i], colors[i + 1])
			end
		end
	end

	---------------------------------------------------------------- 左脚轨迹
	local hist = {} -- { {t, pos}, ... }
	local function record(t)
		while #hist > 0 and hist[#hist][1] >= t - 1e-5 do
			table.remove(hist)
		end
		table.insert(hist, { t, foot.Position })
	end
	local function footAt(q)
		local n = #hist
		if q <= hist[1][1] then
			return hist[1][2]
		elseif q >= hist[n][1] then
			return hist[n][2]
		end
		local lo, hi = 1, n
		while hi - lo > 1 do
			local mid = (lo + hi) // 2
			if hist[mid][1] <= q then
				lo = mid
			else
				hi = mid
			end
		end
		local h1, h2 = hist[lo], hist[hi]
		local h0, h3 = hist[lo - 1] or h1, hist[hi + 1] or h2
		local dt = h2[1] - h1[1]
		local u = (q - h1[1]) / dt
		local m1 = (h2[2] - h0[2]) * (dt / math.max(h2[1] - h0[1], 1e-4))
		local m2 = (h3[2] - h1[2]) * (dt / math.max(h3[1] - h1[1], 1e-4))
		local u2, u3 = u * u, u * u * u
		return h1[2] * (2 * u3 - 3 * u2 + 1) + m1 * (u3 - 2 * u2 + u) + h2[2] * (3 * u2 - 2 * u3) + m2 * (u3 - u2)
	end

	-- 某一刻脚上放出的光有多强
	local function power(q)
		local wake = 0.45 * smooth(T_WAKE, T_WAKE + 0.08, q)
		return (wake + 0.55 * smooth(T_KICK - 0.12, T_KICK + 0.05, q)) * (1 - smooth(T_OFF - 0.02, T_OFF + 0.08, q))
	end

	-- 尾巴被甩向身后偏左，从身体旁边扫过去，正后方的镜头也看得见
	local function wake(q, k)
		local g = k ^ 1.25 * (0.35 + 0.65 * smooth(T_WAKE, T_KICK + 0.12, q))
		return (fwd * -3.4 - right * 3.2 + up * 0.9) * (S * g)
	end

	---------------------------------------------------------------- 彗尾
	local TAIL_N, TAIL_LIFE = 18, 0.56
	local tail = {
		{ r = newRibbon(TAIL_N, 0, 0), w = 2.0, a = 0.3, c0 = BLUE, c1 = DEEP },
		{ r = newRibbon(TAIL_N, 0.1, 0.1), w = 1.45, a = 0.8, c0 = SKY, c1 = BLUE },
		{ r = newRibbon(TAIL_N, 0.2, 0.3), w = 0.85, a = 0.95, c0 = ICE, c1 = SKY },
		{ r = newRibbon(TAIL_N, 0.3, 0.6), w = 0.38, a = 1, c0 = WHITE, c1 = ICE },
	}
	local function updateTail(t)
		local live = t > T_WAKE and t < T_OFF + 0.08 + TAIL_LIFE
		if not live then
			for _, L in tail do
				hideRibbon(L.r)
			end
			return
		end
		local pts, age, pow = {}, {}, {}
		for i = 0, TAIL_N do
			local k = i / TAIL_N
			local q = math.max(t - TAIL_LIFE * k, T_WAKE)
			age[i + 1] = clamp01((t - q) / TAIL_LIFE)
			pts[i + 1] = footAt(q) + wake(q, age[i + 1])
			pow[i + 1] = power(q)
		end
		for li, L in tail do
			local ws, as, cs = {}, {}, {}
			for i, k in age do
				-- 脚跟后面最宽，往后收成尖；越靠里的层越短
				local reach = clamp01(1 - k * (1 + 0.12 * (li - 1)))
				ws[i] = L.w * S * pow[i] * reach ^ 0.6 * (0.75 + 0.25 * smooth(0, 0.12, k))
				as[i] = L.a * reach ^ 0.4 * math.min(1, pow[i] * 2)
				cs[i] = L.c0:Lerp(L.c1, k)
			end
			setRibbon(L.r, pts, ws, as, cs, false)
		end
	end

	-- 绕着彗尾散开的细光丝，活得比主尾久
	local WISP_N, WISP_LIFE = 14, 0.62
	local wisps = {}
	for i, c in { SKY, BLUE, ICE, BLUE } do
		wisps[i] = {
			r = newRibbon(WISP_N, 0.05, 0.1),
			phase = i * math.pi / 2 + 0.5,
			spread = ({ 1.5, 2.0, 1.1, 1.75 })[i],
			w = ({ 0.32, 0.28, 0.22, 0.2 })[i],
			c = c,
		}
	end
	local function updateWisps(t)
		if t < T_WAKE or t > T_OFF + 0.08 + WISP_LIFE then
			for _, w in wisps do
				hideRibbon(w.r)
			end
			return
		end
		for _, w in wisps do
			local pts, ws, as, cs = {}, {}, {}, {}
			for i = 0, WISP_N do
				local q = math.max(t - WISP_LIFE * i / WISP_N, T_WAKE)
				local k = clamp01((t - q) / WISP_LIFE)
				local ang = w.phase + (q - T_KICK) * 9
				local r = S * (0.22 + w.spread * k ^ 0.8) * (0.4 + 0.6 * smooth(T_WAKE, T_KICK + 0.1, q))
				pts[i + 1] = footAt(q) + wake(q, k) + right * (math.cos(ang) * r) + perp * (math.sin(ang) * r)
				ws[i + 1] = w.w * S * power(q) * (1 - k) ^ 0.6
				as[i + 1] = 0.95 * (1 - k) ^ 0.5
				cs[i + 1] = w.c:Lerp(BLUE, k)
			end
			setRibbon(w.r, pts, ws, as, cs, false)
		end
	end

	---------------------------------------------------------------- 彗头
	local coma = newPart(SKY, true)
	local comaOuter = newPart(BLUE, true)
	local headStar = newStar(WHITE, SKY, 6, 0.5)
	local light = Instance.new("PointLight")
	light.Color = SKY
	light.Range = 7 * S
	light.Brightness = 0
	light.Shadows = false
	light.Parent = coma
	local function updateHead(t)
		local p = power(t)
		if p < 0.02 or t < T_WAKE then
			coma.Transparency = 1
			comaOuter.Transparency = 1
			light.Brightness = 0
			setStar(headStar, origin, 0, 0, 0, 0)
			return
		end
		local pos = footAt(t)
		local v = pos - footAt(t - 0.05)
		local dir = if v.Magnitude > 0.05 then (v.Unit + fwd).Unit else fwd
		local side = dir:Cross(up).Unit
		local cf = CFrame.fromMatrix(pos - dir * (0.25 * S), side, side:Cross(dir), -dir)
		local pulse = 1 + 0.08 * math.sin(t * 60)
		coma.CFrame = cf
		coma.Size = V3(0.95, 0.95, 1.9) * (S * p * pulse)
		coma.Transparency = 0.45
		comaOuter.CFrame = cf
		comaOuter.Size = V3(1.45, 1.45, 2.6) * (S * p * pulse)
		comaOuter.Transparency = 0.72
		light.Brightness = 1.2 * p
		local flash = 1 + 0.6 * smooth(T_PEAK - 0.06, T_PEAK, t) * (1 - smooth(T_PEAK, T_PEAK + 0.14, t))
		setStar(headStar, pos + fwd * (0.45 * S), 2.0 * S * p * flash, 0.16, t * 2.5 - 2.6, 0)
	end

	---------------------------------------------------------------- 蹬直一瞬：一圈向后掠的放射光芒
	local RING_N = 16
	local rays = {}
	for i = 1, 12 do
		local long = i % 2 == 0
		local ang = (i + rand(-0.3, 0.3)) / 12 * math.pi * 2
		rays[i] = {
			s = newStar(WHITE, if long then SKY else ICE, 1, 0.3),
			dir = (right * math.cos(ang) + up * math.sin(ang) - fwd * 0.45).Unit,
			len = if long then rand(1.9, 2.6) else rand(0.9, 1.4),
		}
	end
	local function setRing(rb, center, ax, ay, r, w, a, c)
		local pts, ws, as, cs = {}, {}, {}, {}
		for i = 0, RING_N do
			local g = i / RING_N * math.pi * 2
			pts[i + 1] = center + ax * (math.cos(g) * r) + ay * (math.sin(g) * r)
			ws[i + 1], as[i + 1], cs[i + 1] = w, a, c
		end
		setRibbon(rb, pts, ws, as, cs, true)
	end
	local function updateBurst(t)
		local k = (t - T_PEAK) / 0.26
		local on = k >= 0 and k < 1
		local c = if on then footAt(T_PEAK) else origin
		local e = outCubic(k)
		for _, r in rays do
			local b = r.s.beams[1]
			b.Enabled = on
			if on then
				local p = c + r.dir * (S * (0.7 + 2.2 * e)) - origin
				r.s.center.CFrame = CFrame.new(p)
				r.s.tips[1].CFrame = CFrame.new(p + r.dir * (S * r.len * (1 - 0.6 * k)))
				b.Width0 = S * 0.24 * (1 - k)
			end
		end
	end

	---------------------------------------------------------------- 落地：贴地一圈淡光
	local landRing = newRibbon(RING_N, 0.05, 0.1)
	local function updateLand(t)
		local k = (t - T_LAND) / 0.42
		if k < 0 or k >= 1 then
			hideRibbon(landRing)
			return
		end
		local p = footAt(T_LAND)
		local c = V3(p.X, groundY + 0.18 * S, p.Z)
		setRing(landRing, c, right, fwd, S * (0.5 + 1.9 * outCubic(k)), S * 0.26 * (1 - k), 0.9 * (1 - k * k), SKY)
	end

	---------------------------------------------------------------- 星点：从脚边落下，留在空中，慢慢散
	local stars = {}
	local function addStar(birth, big, core, tip)
		local a = rand(0, math.pi * 2)
		table.insert(stars, {
			big = big,
			obj = newStar(core, tip, if big then 6 else 2),
			birth = birth,
			die = T_END - 0.8 * rng:NextNumber() ^ 1.8,
			off = right * math.cos(a) + perp * (math.sin(a) * 0.9) + fwd * rand(-0.35, 0.2),
			spread = 0.45 + 1.95 * math.sqrt(rng:NextNumber()),
			size = if big then rand(0.8, 1.75) else rand(0.35, 0.65),
			drag = rand(0.15, 0.95),
			fall = rand(0.25, 0.75),
			phase = rand(0, 6.28),
			spin = rand(-0.8, 0.8),
			tw = rand(7, 12),
		})
	end
	local BIG, SMALL = 26, 42
	local palette = { { WHITE, SKY }, { ICE, BLUE }, { ICE, SKY }, { SKY, BLUE } }
	for i = 1, BIG do
		addStar(0.80 + 0.62 * (i - 0.5) / BIG, true, palette[i % 4 + 1][1], palette[i % 4 + 1][2])
	end
	for i = 1, SMALL do
		addStar(0.74 + 0.72 * (i - 0.5) / SMALL, false, palette[i % 4 + 1][1], palette[i % 4 + 1][2])
	end
	local function updateStars(t)
		for _, s in stars do
			local age = t - s.birth
			local size, pos = 0, nil
			if age > 0 and t < s.die then
				local p0 = footAt(s.birth)
				local vel = (p0 - footAt(s.birth - 0.04)) / 0.04
				local slow = math.max(0, t - T_LAND)
				pos = p0
					+ wake(s.birth, s.drag * (1 - math.exp(-3.5 * age)))
					+ s.off * (S * (0.25 + s.spread * (1 - math.exp(-3.2 * age)) + 0.35 * slow))
					+ vel * (0.045 * (1 - math.exp(-6 * age))) -- 被脚带着滑一小段
					- up * (S * s.fall * slow)
					+ right * (S * 0.12 * math.sin(t * 2 + s.phase))
				if pos.Y < groundY + 0.2 * S then
					pos = V3(pos.X, groundY + 0.2 * S, pos.Z)
				end
				local pop = smooth(0, 0.07, age) * (1 + 0.5 * (1 - smooth(0.07, 0.25, age)))
				local fade = 1 - smooth(s.die - 0.65, s.die, t)
				local twinkle = 0.8 + 0.2 * math.sin(t * s.tw + s.phase)
				size = S * s.size * pop * math.sqrt(fade) * twinkle
			end
			setStar(
				s.obj,
				pos or origin,
				size,
				if s.big then 0.2 else 0.42,
				0.22 * math.sin(s.phase + age * s.spin),
				0.5 * math.sin(s.phase * 2 + age * s.spin)
			)
		end
	end

	return function(t: number)
		record(t)
		updateTail(t)
		updateWisps(t)
		updateHead(t)
		updateBurst(t)
		updateLand(t)
		updateStars(t)
	end
end
