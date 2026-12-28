--[[brush
{"about": "一颗浮着的重力球：近黑的核、半透明的球壳、球面上旋着往两极收的亮纹、一圈亮边，外面几道弧线打着旋被吸进来。crush 从 0 到 1 时吸得更急、球被攥得发抖",
 "fields": {"radius": {"default": 1.1, "keys": true},
            "crush": {"default": 0, "keys": true},
            "stretch": {"default": 1, "keys": true},
            "body": {"default": 0.5},
            "core_size": {"default": 0.74},
            "turn": {"default": 150},
            "swirls": {"default": 6},
            "streams": {"default": 8},
            "reach": {"default": 2.1},
            "tilt": {"default": 24},
            "tail": {"default": 0, "keys": true},
            "tail_life": {"default": 0.14},
            "rim": {"default": "accent", "type": "color"},
            "glow": {"default": 0.35}}}
]]
-- radius 球半径；stretch 竖直方向拉长几倍（下砸时 >1，拍扁时 <1）；body 球壳多不透明；core_size 黑核占几成；turn 每秒转多少度；
-- swirls 球面几道亮纹；streams 外面几道被吸进来的弧线，从 reach 倍半径处开始；tilt 吸积盘歪多少度；tail 飞快时身后光尾多浓（0 没有），tail_life 拖几秒的路；color 球壳，color2 核，rim 亮边和纹路
return function(env, L)
	local rng = Random.new(L.seed)
	local q = env.quality
	local c1, c2, rim = env.color(L.color), env.color(L.color2 or "deep"), env.color(L.rim)
	local function ball(color, material)
		local p = env.new("Part", { Color = color, Material = material, Transparency = 1 })
		env.new("SpecialMesh", { MeshType = Enum.MeshType.Sphere, Parent = p })
		return p
	end
	local core, shell = ball(c2, Enum.Material.SmoothPlastic), ball(c1, Enum.Material.SmoothPlastic)
	local root = env.new("Part", { Transparency = 1, Size = Vector3.one * 0.05 })
	-- 一条曲线：几条朝镜头的弯光带首尾相切接起来，接缝看不出
	local function line(n, color)
		local att, beams = {}, {}
		for i = 0, n do att[i] = env.new("Attachment", { Parent = root }) end
		for i = 1, n do
			beams[i] = env.new("Beam", { Parent = root, Attachment0 = att[i - 1], Attachment1 = att[i], FaceCamera = true, Segments = 5,
				LightInfluence = 0, LightEmission = L.glow, Color = ColorSequence.new(color), Enabled = false })
		end
		return function(at, width, op)
			for i = 0, n do
				local p, v = at(i / n), at((i + 0.05) / n) - at((i - 0.05) / n)
				v = if v.Magnitude > 1e-5 then v.Unit else Vector3.xAxis
				local y = v:Cross(if math.abs(v.Y) < 0.9 then Vector3.yAxis else Vector3.xAxis).Unit
				att[i].WorldCFrame = CFrame.fromMatrix(p, v, y)
			end
			for i, b in beams do
				local bend = (att[i].WorldPosition - att[i - 1].WorldPosition).Magnitude / 3
				b.CurveSize0, b.CurveSize1 = bend, bend
				local a0, a1 = op((i - 1) / n), op(i / n)
				b.Enabled = a0 > 0.01 or a1 > 0.01
				b.Transparency = NumberSequence.new(1 - a0, 1 - a1)
				b.Width0, b.Width1 = width((i - 1) / n), width(i / n)
			end
		end
	end
	local halo, edge = ball(c1, Enum.Material.SmoothPlastic), line(if q > 0.5 then 16 else 10, rim)
	local wake = { line(5, c1), line(5, rim) }
	local shine = ball(rim, Enum.Material.Neon) -- 左上一点高光，看得出是球不是圆片
	local swirls, streams = {}, {}
	for i = 1, math.max(3, math.ceil(L.swirls * (0.4 + 0.6 * q))) do
		swirls[i] = { fn = line(if q > 0.5 then 7 else 5, rim), a = i / L.swirls * 2 * math.pi, y = rng:NextNumber(-0.15, 0.15), w = rng:NextNumber(0.7, 1.3) }
	end
	for i = 1, math.max(4, math.ceil(L.streams * (0.4 + 0.6 * q))) do
		streams[i] = { fn = line(if q > 0.5 then 6 else 4, if i % 2 == 0 then rim else c1), a = i * 2.39996, ph = rng:NextNumber(), rate = rng:NextNumber(0.75, 1.15),
			far = rng:NextNumber(0.8, 1.1), h = rng:NextNumber(-0.1, 0.1), w = rng:NextNumber(0.7, 1.3) }
	end
	return function(t, alpha, cf, s)
		local k = env.sample(L.crush, t)
		local st = env.sample(L.stretch, t)
		local R = env.sample(L.radius, t) * s
		local jit = k * 0.05 * R
		local c = cf.Position + Vector3.new(math.noise(t * 23, 1.5), math.noise(t * 23, 7.5), math.noise(t * 23, 13.5)) * jit * 2
		local flat = 1 / math.sqrt(math.max(st, 0.05)) -- 体积不变
		root.CFrame = CFrame.new(c)
		local size = Vector3.new(flat, st, flat) * (2 * R)
		core.Size, core.CFrame, core.Transparency = size * L.core_size, CFrame.new(c), 1 - alpha
		shell.Size, shell.CFrame, shell.Transparency = size, CFrame.new(c), 1 - alpha * L.body
		local squash = Vector3.new(flat, st, flat)
		-- 亮边：正对镜头的一圈
		local look = env.eye() - c
		local d = math.max(look.Magnitude, R * 1.5)
		local side = look:Cross(Vector3.yAxis)
		side = if side.Magnitude > 1e-3 then side.Unit else Vector3.xAxis
		local up = side:Cross(look).Unit
		local mid, r = c + look.Unit * (R * R / d), R * math.sqrt(1 - (R / d) ^ 2)
		local function circle(grow)
			return function(u)
				local a = u * 2 * math.pi
				return mid + (side * math.cos(a) + up * math.sin(a)) * squash * r * grow
			end
		end
		halo.Size, halo.CFrame, halo.Transparency = size * 1.16, CFrame.new(c), 1 - 0.22 * alpha
		edge(circle(0.99), function(u) return (0.09 + 0.05 * math.sin(u * 4 * math.pi + t * 5)) * R end, function() return alpha end)
		local spot = mid + (up * 0.52 - side * 0.42) * r * squash
		shine.Size, shine.Transparency = Vector3.new(0.3, 0.14, 0.05) * R, 1 - alpha * 0.7
		shine.CFrame = CFrame.lookAt(spot + look.Unit * R * 0.45, env.eye()) * CFrame.Angles(0, 0, math.rad(40))
		-- 光尾：沿着刚走过的路
		local T = env.sample(L.tail, t)
		for i, w in wake do
			w(function(u) return env.frame(L.at, L, math.max(t - u * L.tail_life, 0), L.pos).Position end,
				function(u) return (if i == 1 then 1.7 else 0.7) * R * (1 - u) ^ 0.8 end,
				function(u) return T * alpha * (if i == 1 then 0.6 else 0.7) * (1 - u) end)
		end
		-- 球面的旋纹：绕着歪轴，从赤道往两极收
		local ax = CFrame.new(c) * cf.Rotation * CFrame.Angles(math.rad(L.tilt), 0, math.rad(L.tilt))
		local spin = math.rad(L.turn) * t * (1 + k * 0.8)
		for i, w in swirls do
			local pole = if i % 2 == 0 then 1 else -1
			w.fn(function(u)
				local lat = pole * (0.08 + 1.2 * u)
				local a = w.a + spin - u * 2.6
				local p = Vector3.new(math.cos(a) * math.cos(lat), math.sin(lat), math.sin(a) * math.cos(lat))
				local v = ax.Rotation * p
				return c + v * squash * R * 1.02
			end, function(u) return 0.17 * R * w.w * math.sin(math.pi * math.clamp(u * 0.9 + 0.08, 0, 1)) end,
			function(u) return alpha * 0.85 * math.sin(math.pi * math.clamp(u * 0.92 + 0.04, 0, 1)) end)
		end
		-- 吸进来的弧线
		for _, m in streams do
			local x = (m.ph + t * m.rate * (1 + k)) % 1
			local reach = L.reach * m.far
			m.fn(function(u)
				local e = math.clamp(x * 1.35 - 0.35 * u, 0, 1) -- u=0 是前头，先到球面
				local rr = reach + (0.98 - reach) * e ^ 1.4
				local a = m.a + e * 3.4 + spin * 0.25
				return ax * (Vector3.new(math.cos(a) * rr, m.h * rr, math.sin(a) * rr) * R)
			end, function(u) return 0.11 * R * m.w * (1 - u) ^ 0.7 * math.clamp(u * 8 + 0.2, 0, 1) end,
			function(u) return alpha * 0.9 * (1 - u) * math.clamp(math.min(x * 5, (1 - x) * 6), 0, 1) end)
		end
	end
end
