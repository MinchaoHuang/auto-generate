--[[brush
{"about": "一圈烟须从中心贴地往外窜，走着弯路，末端翘起来打个卷，然后从根部开始断开、变细散掉。配一层 smoke 粒子就是炸开的雾",
 "fields": {"radius": {"default": 4, "keys": true},
            "inner": {"default": 0.25},
            "count": {"default": 9},
            "width": {"default": 0.8},
            "lift": {"default": 1},
            "curl": {"default": 0.6},
            "twist": {"default": 50},
            "bands_per": {"default": 10},
            "core": {"default": "deep", "type": "color"},
            "glow": {"default": 0}}}
]]
-- radius 烟须尖伸到多远（关键帧）；inner 根部从半径的几成开始；count 几条；width 最粗处；lift 末端翘多高；curl 卷的半径；twist 整条绕中心弯多少度；bands_per 每条几段
return function(env, L)
	local rng = Random.new(L.seed)
	local n = math.max(4, math.ceil(L.count * (0.3 + 0.7 * env.quality)))
	local m = if env.quality > 0.5 then L.bands_per else math.max(5, math.floor(L.bands_per * 0.7))
	local arms = {}
	for i = 1, n do
		arms[i] = { fn = env.band(m), a = (i + rng:NextNumber(-0.3, 0.3)) / n * 2 * math.pi, far = rng:NextNumber(0.7, 1.1), w = rng:NextNumber(0.65, 1.15),
			tw = math.rad(L.twist) * rng:NextNumber(0.5, 1.3), up = rng:NextNumber(0.6, 1.3), ph = rng:NextNumber(0, 6), die = rng:NextNumber(0.75, 1) }
	end
	return function(t, alpha, cf, s)
		local R = env.sample(L.radius, t) * s
		for _, q in arms do
			local k = math.clamp(t / L.dur / q.die, 0, 1)
			local pts = {}
			for i = 0, m do
				local u = i / m
				local h = math.max(u - 0.55, 0) / 0.45 -- 末端打卷的进度
				local turn = h * (2.5 + 2.5 * k)
				local c = L.curl * s * q.up * math.min(k * 4, 1)
				local out = R * q.far * (L.inner + (1 - L.inner) * u) + math.sin(turn) * c * h
				local y = 0.25 * s + (L.lift * q.up * s * math.min(k * 3, 1)) * u * u + (1 - math.cos(turn)) * c * 0.6 * h + math.sin(u * 7 + q.ph + t * 4) * 0.08 * s
				local a = q.a + q.tw * u * u + math.sin(u * 5 + q.ph + t * 2) * 0.09
				pts[i + 1] = (cf * CFrame.new(math.sin(a) * out, y, -math.cos(a) * out)).Position
			end
			local gone = math.max(k - 0.35, 0) / 0.65 -- 从根部往外断开
			q.fn(pts, function(i)
				local u = i / m
				return L.width * q.w * s * (0.25 + 0.75 * math.sin(math.pi * math.min(u * 0.85 + 0.12, 1))) * (1 - 0.7 * k)
			end, function(i)
				local u = i / m
				return alpha * math.clamp((u - gone * 1.1) * 3.5, 0, 1) * math.clamp((1 - u) * 5 + 0.1, 0, 1) * (1 - k * k)
			end)
		end
	end
end
