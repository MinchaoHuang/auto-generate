--[[brush
{"about": "地上的石块被引力拽起来，绕着挂点打旋浮着；到 drop 那一刻全被一把拽下去砸回地面、弹一下。pos 是引力中心，写关键帧就跟着走",
 "fields": {"count": {"default": 12},
            "size": {"default": [0.2, 0.5]},
            "orbit": {"default": [1.7, 2.6]},
            "spread": {"default": 0.9},
            "sink": {"default": 0.6},
            "rise": {"default": 0.9},
            "stagger": {"default": 0.5},
            "drop": {"default": 1.5},
            "fall": {"default": 0.18},
            "turn": {"default": 70},
            "vein": {"default": 0.4}}}
]]
-- orbit 绕多大的圈 [近, 远]；spread 上下散多开；sink 整圈比中心低多少；rise 一块从地面升到位几秒；stagger 前后错开几秒；
-- drop 第几秒开始往下拽，fall 几秒砸到地；vein 有几成石块是发光的（color2）
return function(env, L)
	local rng = Random.new(L.seed)
	local c1, c2 = env.color(L.color), env.color(L.color2 or "accent")
	local rocks = {}
	for i = 1, math.ceil(L.count * (0.5 + 0.5 * env.quality)) do
		local hot = rng:NextNumber() < L.vein
		local z = L.size[1] + (L.size[2] - L.size[1]) * rng:NextNumber() ^ 1.4
		rocks[i] = { p = env.new("Part", { Transparency = 1, Color = if hot then c2 else c1:Lerp(Color3.new(0, 0, 0), rng:NextNumber(0, 0.35)), Material = if hot then Enum.Material.Neon else Enum.Material.Slate }),
			size = Vector3.new(z, z * rng:NextNumber(0.6, 0.95), z * rng:NextNumber(0.7, 1.2)) * (if hot then 0.6 else 1), a = i * 2.39996, r = rng:NextNumber(L.orbit[1], L.orbit[2]),
			y = rng:NextNumber(-1, 1) * L.spread - L.sink, t0 = rng:NextNumber(0, L.stagger), late = rng:NextNumber(0, 0.05), w = rng:NextNumber(0.7, 1.3),
			rot = CFrame.Angles(rng:NextNumber(0, 6), rng:NextNumber(0, 6), rng:NextNumber(0, 6)), axis = Vector3.new(rng:NextNumber(-1, 1), 1, rng:NextNumber(-1, 1)).Unit, out = rng:NextNumber(1.2, 3), up = rng:NextNumber(3, 6) }
	end
	local function hover(k, t, cf, s)
		local x = math.clamp((t - k.t0) / L.rise, 0, 1)
		local e = x * x * (3 - 2 * x)
		local a = k.a + math.rad(L.turn) * k.w * t
		local r = k.r * (1.25 - 0.25 * e)
		local c = cf.Position
		local up = c.Y + (k.y + 0.12 * math.sin(t * 3 + k.a)) * s
		return Vector3.new(c.X + math.cos(a) * r * s, env.groundY + (math.max(up, env.groundY + 0.2 * s) - env.groundY) * e, c.Z + math.sin(a) * r * s), x
	end
	return function(t, alpha, cf, s)
		for _, k in rocks do
			local half = k.size.Y * 0.4 * s
			local at, x = hover(k, math.min(t, L.drop + k.late), cf, s)
			local f = t - L.drop - k.late
			local spin = t * 1.6 * k.w
			if f > 0 then
				local u = f / L.fall
				if u < 1 then
					at = Vector3.new(at.X, at.Y + (env.groundY + half - at.Y) * u * u, at.Z)
				else -- 砸到地上弹一下，往外滚一点停住
					local b = f - L.fall
					local dir = Vector3.new(math.cos(k.a), 0, math.sin(k.a))
					local flight = 2 * k.up / 30
					at = Vector3.new(at.X, env.groundY + half + math.max(0, k.up * b - 15 * b * b) * s, at.Z) + dir * k.out * math.min(b, flight) * s
					spin = (L.drop + k.late + L.fall) * 1.6 * k.w + math.min(b, flight) * 9
				end
			end
			k.p.Size = k.size * s
			k.p.CFrame = CFrame.new(at) * CFrame.fromAxisAngle(k.axis, spin) * k.rot
			k.p.Transparency = 1 - alpha * math.clamp(x * 8, 0, 1)
		end
	end
end
