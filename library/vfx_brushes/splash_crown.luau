--[[brush
{"about": "贴地扫过激起的一圈水花：沿圆弧依次掀起一片往外翻卷的水帘，边沿参差、挂着白沫，再塌回地面化成一圈荡开的水沫，水帘顶上甩出水滴。圆心在 pos，扫到哪儿水就从哪儿起",
 "fields": {"turn": {"default": 0, "keys": true},
            "radius": {"default": 2.4},
            "count": {"default": 54},
            "height": {"default": 1.6},
            "curl": {"default": 0.9},
            "flare": {"default": 0.9},
            "life": {"default": 0.8},
            "drops": {"default": 24},
            "drop_size": {"default": [0.08, 0.2]},
            "body_alpha": {"default": 0.75},
            "glow": {"default": 0.1},
            "foam": {"default": "core", "type": "color"}}}
]]
-- turn 扫到的角度（度，0 在正前，向左为正），从第一个值扫到最后一个值；一定要写关键帧，不写就没有扫过的路程，画不出水花
-- curl 水帘顶往外翻出多远（stud）；flare 塌下去之前整片往外推多远；life 从掀起到塌回几秒，之后水沫再留 0.4 秒
-- color 水帘上半，color2 水帘根部（不写是 deep）
return function(env, L)
	local rng = Random.new(L.seed)
	local q = 0.5 + 0.5 * env.quality
	local n, m = math.ceil(L.count * q), math.ceil(L.drops * q)
	local first, last = env.sample(L.turn, 0), env.sample(L.turn, L.dur)
	local total = if math.abs(last - first) > 1 then last - first else 1
	local function when(u: number): number -- 扫到这一段路程的时刻
		for k = 0, 600 do
			local t = L.dur * k / 600
			if (env.sample(L.turn, t) - first) / total >= u - 1e-4 then return t end
		end
		return L.dur
	end
	local c1, c2, foam, light = env.color(L.color), env.color(L.color2 or "deep"), env.color(L.foam), env.color("accent")
	local root = env.new("Part", { Transparency = 1, Size = Vector3.one * 0.1 })
	local function strip(a: Color3, b: Color3, z: number, curved: boolean)
		local p0, p1 = env.new("Attachment", { Parent = root }), env.new("Attachment", { Parent = root })
		local beam = env.new("Beam", { Attachment0 = p0, Attachment1 = p1, FaceCamera = false, LightInfluence = 0, LightEmission = L.glow, Brightness = 1,
			Segments = if curved then 8 else 1, CurveSize0 = 0, CurveSize1 = 0, ZOffset = z, Color = ColorSequence.new(a, b), Enabled = false, Parent = root })
		return { beam = beam, p0 = p0, p1 = p1 }
	end
	local function show(k, o0: number, o1: number)
		k.beam.Enabled = o0 > 0.01 or o1 > 0.01
		k.beam.Transparency = NumberSequence.new(1 - o0, 1 - o1)
	end
	-- 边沿：大浪起伏叠小浪，相邻两条棱差得不多，连起来是圆滑的
	local knots = {}
	for i = 0, n do
		local u = i / n
		local wave = 0.95 + 0.5 * math.noise(u * 8, L.seed * 0.37, 0.5) + 0.75 * math.noise(u * 21, L.seed * 0.71, 3.5)
		local tail = math.clamp(math.min(i, n - i) / n * 14, 0, 1) -- 起头和收尾收尖，不留齐头的断面
		knots[i] = { a = math.rad(first + total * u), t0 = when(u), h = math.max(wave, 0.45) * (0.35 + 0.65 * tail), tail = tail,
			foam = math.clamp(0.55 + 1.3 * math.noise(u * 27, L.seed * 0.53, 7.5), 0.12, 1.1) * tail } -- 水沫时厚时薄
	end
	local cols, beads = {}, {}
	for i = 1, n do
		cols[i] = {
			sheet = strip(c2, c1:Lerp(light, rng:NextNumber(0.05, 0.35)), 0, true),
			spike = strip(c1, foam, 0.02, true),
			crest = strip(foam, foam, 0.04, true),
			wash = strip(foam, foam, 0.01, true),
			h = rng:NextNumber(0.95, 1.45), spiky = i % 2 == 0, off = rng:NextNumber(-0.25, 0.25), w = rng:NextNumber(0.7, 1.3),
		}
	end
	for i = 1, m do
		local u = (i - 0.5) / m
		local p = env.new("Part", { Material = Enum.Material.SmoothPlastic, Transparency = 1, Color = light:Lerp(if i % 2 == 0 then foam else c1, rng:NextNumber(0.3, 0.8)) })
		env.new("SpecialMesh", { MeshType = Enum.MeshType.Sphere, Parent = p })
		beads[i] = { p = p, a = math.rad(first + total * u) + rng:NextNumber(-0.12, 0.12), t0 = when(u) + rng:NextNumber(0.05, 0.14),
			up = rng:NextNumber(4, 10), out = rng:NextNumber(2, 5.5), size = L.drop_size[1] + (L.drop_size[2] - L.drop_size[1]) * rng:NextNumber() ^ 1.5 }
	end
	local turnDir = if total > 0 then math.pi / 2 else -math.pi / 2
	local step = math.abs(math.rad(total)) / n

	-- 某条棱这一刻的高、半径、翻卷、浓淡
	local function state(t: number, t0: number, h: number)
		local x = (t - t0) / L.life
		if x <= 0 or x >= 1 then return nil end
		-- 窜得快，落得慢
		local rise = if x < 0.25 then math.sin(x / 0.25 * math.pi / 2) else math.cos((x - 0.25) / 0.75 * math.pi / 2)
		return L.height * h * rise, L.radius + L.flare * x, L.curl * (0.25 + 0.9 * x) * math.min(rise * 1.6, 1), math.clamp((1 - x) / 0.3, 0, 1)
	end
	return function(t, alpha, cf, s)
		root.CFrame = cf
		-- 局部坐标：a 角方向，半径 r，高 y
		local function at(a: number, r: number, y: number): Vector3
			return Vector3.new(-math.sin(a) * r, y, -math.cos(a) * r) * s
		end
		local function column(k, a: number, H: number, R: number, C: number, w0: number, w1: number)
			local side = Vector3.new(-math.cos(a), 0, math.sin(a))
			local out = Vector3.new(-math.sin(a), 0, -math.cos(a))
			local tip = (out * 0.95 + Vector3.yAxis * 0.35).Unit
			k.p0.CFrame = CFrame.fromMatrix(at(a, R, 0), Vector3.yAxis, side)
			k.p1.CFrame = CFrame.fromMatrix(at(a, R + C, H), tip, side)
			k.beam.CurveSize0, k.beam.CurveSize1 = H * 0.6 * s, C * 0.6 * s
			k.beam.Width0, k.beam.Width1 = w0 * s, w1 * s
		end
		-- 沿圆弧接两点：y0、y1 是带子两头的宽度方向，m0、m1 是两头的走向（给了就弯着接，不折）
		local function link(k, p: Vector3, q2: Vector3, y0: Vector3, y1: Vector3, w0: number, w1: number, m0: Vector3?, m1: Vector3?)
			local d = if (q2 - p).Magnitude > 1e-3 then q2 - p else Vector3.xAxis * 1e-3
			local d0, d1 = (m0 or d).Unit, (m1 or d).Unit
			k.p0.CFrame = CFrame.fromMatrix(p, d0, (y0 - d0 * y0:Dot(d0)).Unit)
			k.p1.CFrame = CFrame.fromMatrix(q2, d1, (y1 - d1 * y1:Dot(d1)).Unit)
			if m0 then k.beam.CurveSize0, k.beam.CurveSize1 = d.Magnitude / 3, d.Magnitude / 3 end
			k.beam.Width0, k.beam.Width1 = w0 * s, w1 * s
		end
		-- 每条棱顶上的点
		local tops = {}
		for i, k in knots do
			local h, r, c, f = state(t, k.t0, k.h)
			tops[i] = if h then { p = at(k.a, r + c, h), f = f } else nil
		end
		for i, k in cols do
			local A, B = knots[i - 1], knots[i]
			local a = (A.a + B.a) / 2
			local H, R, C, f = state(t, (A.t0 + B.t0) / 2, (A.h + B.h) / 2)
			if H then
				local o = f * alpha
				column(k.sheet, a, H, R, C, step * R * 1.04, step * (R + C) * 1.04)
				show(k.sheet, o * L.body_alpha, o * L.body_alpha * 0.8)
				column(k.spike, a + k.off * step, H * k.h, R + 0.04, C * 1.15, step * R * k.w * 1.7, 0.03)
				show(k.spike, if k.spiky then o * 0.35 else 0, if k.spiky then o * 0.9 else 0)
			else
				show(k.sheet, 0, 0)
				show(k.spike, 0, 0)
			end
			local P, Q = tops[i - 1], tops[i]
			if P and Q then
				local before, after = tops[i - 2] or P, tops[i + 1] or Q
				link(k.crest, P.p, Q.p, Vector3.yAxis, Vector3.yAxis, 0.05 + 0.13 * A.foam, 0.05 + 0.13 * B.foam, Q.p - before.p, after.p - P.p)
				show(k.crest, P.f * alpha * 0.9, Q.f * alpha * 0.9)
			else
				show(k.crest, 0, 0)
			end
			-- 地上的水沫：水起来就有，塌完还往外荡一会儿
			local y0, y1 = (t - A.t0) / (L.life + 0.4), (t - B.t0) / (L.life + 0.4)
			if y1 > 0 and y0 < 1 then
				local ra, rb = L.radius + 0.1 + L.flare * 1.7 * y0 ^ 0.8, L.radius + 0.1 + L.flare * 1.7 * y1 ^ 0.8
				link(k.wash, at(A.a, ra, 0.06), at(B.a, rb, 0.06), at(A.a, 1, 0), at(B.a, 1, 0), (0.12 * A.tail + 0.4 * A.foam) * (1 - 0.6 * y0), (0.12 * B.tail + 0.4 * B.foam) * (1 - 0.6 * y1),
					at(A.a + turnDir, 1, 0), at(B.a + turnDir, 1, 0))
				show(k.wash, alpha * 0.65 * math.clamp((1 - y0) * 1.6, 0, 1), alpha * 0.65 * math.clamp((1 - y1) * 1.6, 0, 1))
			else
				show(k.wash, 0, 0)
			end
		end
		for _, b in beads do
			local tau = t - b.t0
			local g = 26
			local y = L.height * 0.8 + b.up * tau - g * tau * tau / 2
			if tau <= 0 or y < 0 then
				b.p.Transparency = 1
				continue
			end
			local c = cf * CFrame.Angles(0, b.a, 0)
			local v = c:VectorToWorldSpace(Vector3.new(0, b.up - g * tau, -b.out))
			local pos = c * (Vector3.new(0, y, -(L.radius + 0.6 + b.out * tau)) * s)
			b.p.Size = Vector3.new(b.size, b.size, b.size * (1.1 + v.Magnitude * 0.1)) * s
			b.p.CFrame = CFrame.lookAt(pos, pos + v)
			b.p.Transparency = 1 - alpha
		end
	end
end
