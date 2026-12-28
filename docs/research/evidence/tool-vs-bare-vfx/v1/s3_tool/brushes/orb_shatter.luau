--[[brush
{"about": "一颗球砸在地上碎开：整个球壳裂成一块块带弧度的三角壳片，先撑开一道缝，再贴地往四周崩飞、落地弹一下、躺一会儿再消失。圆心在 pos",
 "fields": {"radius": {"default": 1},
            "count": {"default": 40},
            "thick": {"default": 0.14},
            "crack": {"default": 0.05},
            "speed": {"default": [5, 13]},
            "up": {"default": [3, 9]},
            "gravity": {"default": 34},
            "bright": {"default": 0.35},
            "away": {"default": [0, 0, 0]},
            "edge": {"default": "accent", "type": "color"}}}
]]
-- crack 裂开一道缝撑几秒才飞；speed 往外飞多快；up 往上多快；bright 有几成碎片是亮的 edge 色，其余从 color 到 color2；away [左, 上, 前] 整体再偏向哪边（stud/秒）
return function(env, L)
	local rng = Random.new(L.seed)
	local c1, c2, edge = env.color(L.color), env.color(L.color2 or "deep"), env.color(L.edge)
	local n = math.ceil(L.count * (0.5 + 0.5 * env.quality))
	local side = math.sqrt(4 * math.pi / n) -- 单位球上每片摊到的边长
	local push = env.dir(L.away)
	local bits = {}
	for i = 1, n do
		local y = 1 - 2 * (i - 0.5) / n
		local a = i * 2.39996
		local r = math.sqrt(1 - y * y)
		local d = Vector3.new(math.cos(a) * r, y, math.sin(a) * r)
		local hot = rng:NextNumber() < L.bright
		local z = rng:NextNumber(0.75, 1.35)
		local flat = Vector3.new(d.X, 0, d.Z)
		flat = if flat.Magnitude > 0.05 then flat.Unit else Vector3.new(math.cos(a), 0, math.sin(a))
		bits[i] = { d = d, flat = flat, size = Vector3.new(L.thick, side * z * 1.15, side * 1.15 / z ^ 0.5),
			p = env.new("WedgePart", { Transparency = 1, Color = if hot then edge else c1:Lerp(c2, rng:NextNumber(0, 0.8)), Material = Enum.Material.SmoothPlastic }),
			rot = CFrame.lookAt(Vector3.zero, d) * CFrame.Angles(0, math.pi / 2, 0) * CFrame.Angles(rng:NextNumber(0, 6.28), 0, 0),
			v = rng:NextNumber(L.speed[1], L.speed[2]), up = rng:NextNumber(L.up[1], L.up[2]) * (0.55 + 0.45 * (y + 1)),
			axis = Vector3.new(rng:NextNumber(-1, 1), rng:NextNumber(-1, 1), rng:NextNumber(-1, 1)), w = rng:NextNumber(6, 15), yaw = rng:NextNumber(0, 6.28), die = rng:NextNumber(0.65, 1) }
		if bits[i].axis.Magnitude < 0.1 then bits[i].axis = Vector3.xAxis end
	end
	return function(t, alpha, cf, s)
		local R = L.radius * s
		for _, b in bits do
			local open = 1 + 0.25 * math.clamp(t / math.max(L.crack, 1e-3), 0, 1)
			local home = cf.Position + b.d * R * open
			local floor = env.groundY + L.thick * 0.6 * s
			home = Vector3.new(home.X, math.max(home.Y, floor), home.Z)
			local f = math.max(t - L.crack, 0)
			local g = L.gravity
			local h = (home.Y - floor) / s
			local land = (b.up + math.sqrt(b.up * b.up + 2 * g * h)) / g
			local drag = (1 - math.exp(-2.2 * math.min(f, land))) / 2.2
			local at = home + (b.flat * b.v * s + push) * drag
			local turn = CFrame.fromAxisAngle(b.axis.Unit, b.w * math.min(f, land)) * b.rot
			if f < land then
				at += Vector3.yAxis * (b.up * f - g * f * f / 2) * s
			else -- 落地：小弹一下，放平
				local e = f - land
				local hop = 0.25 * (b.up + 3)
				at = Vector3.new(at.X, floor + math.max(0, hop * e - g * e * e / 2) * s, at.Z) + b.flat * math.min(e, 0.2) * b.v * 0.25 * s
				turn = turn:Lerp(CFrame.Angles(0, b.yaw, math.pi / 2), math.clamp(e / 0.14, 0, 1))
			end
			local left = math.clamp((L.dur * b.die - t) / 0.3, 0, 1)
			b.p.Size = b.size * Vector3.new(s, R, R) * (0.5 + 0.5 * left)
			b.p.CFrame = CFrame.new(at) * turn
			b.p.Transparency = 1 - alpha * left
		end
	end
end
