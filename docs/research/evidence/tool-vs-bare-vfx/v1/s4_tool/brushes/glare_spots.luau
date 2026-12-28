--[[brush
{"about": "眼睛被晃花后的光斑：一个个软边的白色圆光斑绕着挂点（头）慢慢飘、忽大忽小（飘到脸正前方的会自己变淡，不挡脸），这个化掉那个又冒出来。永远正对镜头，外面一圈带色的淡晕，亮天空上也看得清",
 "fields": {"count": {"default": 8},
            "radius": {"default": [1.2, 2.1]},
            "height": {"default": [-0.7, 1.1]},
            "size": {"default": [0.12, 0.3]},
            "life": {"default": 1.1},
            "drift": {"default": 50},
            "rise": {"default": 0.4},
            "amount": {"default": 1, "keys": true},
            "halo": {"default": 0.6},
            "edge": {"default": [255, 224, 150], "type": "color"}}}
]]
-- count 同时有几个；radius 离挂点多远；height 比挂点高多少；size 白心半径；life 每个活几秒；drift 每秒绕多少度；rise 一生里往上飘多高；
-- amount 0–1 还剩几成光斑（关键帧，用来慢慢变少）；halo 外晕多浓；color 白心，edge 外晕
return function(env, L)
	local rng = Random.new(L.seed)
	local n = math.max(4, math.ceil(L.count * (0.6 + 0.4 * env.quality)))
	local white, edge = env.color(L.color), env.color(L.edge)
	local spots = {}
	for i = 1, n do
		local q = { lives = {}, phase = (i - 1) / n }
		q.discs = {}
		for j = 1, 5 do -- 由外到里：淡色的晕一层层过渡到实白，叠成软边
			q.discs[j] = env.new("Part", { Shape = Enum.PartType.Cylinder, Material = Enum.Material.Neon, Color = edge:Lerp(white, math.min(1, (j - 1) / 3)), Transparency = 1 })
		end
		for j = 0, math.ceil(L.dur / L.life) + 1 do
			q.lives[j] = { ang = (i * 0.618 % 1 + rng:NextNumber(-0.3, 0.3) / n) * 2 * math.pi, r = rng:NextNumber(L.radius[1], L.radius[2]), h = L.height[1] + (L.height[2] - L.height[1]) * (((i - 1) * 0.382 + j * 0.45) % 1),
				size = rng:NextNumber(L.size[1], L.size[2]), wob = rng:NextNumber(0, 6.28) }
		end
		spots[i] = q
	end
	return function(t, alpha, cf, s)
		local c, eye = cf.Position, env.eye()
		local amount = env.sample(L.amount, t)
		for i, q in spots do
			local x = t / L.life + q.phase
			local j = math.floor(x)
			local k = x - j
			local v = q.lives[j]
			local first = j == 0 and q.phase > 0 -- 一开始就在半路的，从零冒出来
			local show = math.clamp(k / 0.18, 0, 1) * math.clamp((1 - k) / 0.35, 0, 1) * math.clamp(amount * n - i + 1, 0, 1) * alpha
			if first then
				show *= math.clamp(t / 0.12, 0, 1)
			end
			local ang = v.ang + math.rad(L.drift) * t + 0.15 * math.sin(t * 2 + v.wob) -- 各占一个方位一起慢慢转，不会挤成一团
			local p = c + (env.dir({ math.sin(ang) * v.r, v.h + L.rise * k + 0.1 * math.sin(k * 7 + v.wob), math.cos(ang) * v.r })) * s
			local off, look = p - c, (eye - c).Unit
			local ahead = off:Dot(look)
			if ahead > 0 then -- 正好飘到镜头和脸中间的，淡下去，不挡脸
				local side = off - look * ahead
				side = Vector3.new(side.X, math.max(side.Y, 0), side.Z) -- 头下面的身子也算
				show *= math.clamp((side.Magnitude / s - 0.65) / 0.3, 0, 1)
			end
			local r = v.size * s * (0.6 + 0.4 * math.clamp(k / 0.3, 0, 1)) * (1 + 0.12 * math.sin(t * 11 + v.wob))
			local face = CFrame.lookAt(p, eye)
			for d, part in q.discs do
				local rr = r * (1 + (5 - d) * 0.24)
				part.Size = Vector3.new(0.02, rr * 2, rr * 2)
				part.CFrame = (face + face.LookVector * 0.03 * d * s) * CFrame.Angles(0, math.pi / 2, 0)
				part.Transparency = 1 - show * (if d == 5 then 0.95 else L.halo * (0.15 + 0.11 * d))
			end
		end
	end
end
