--[[brush
{"about": "贴地炸开再散掉的一片雾：一团团软烟从中心翻滚着往外铺，中间先空出来，越远越大越薄，各团先后化掉。每一帧的样子固定，不像粒子那样时有时无",
 "fields": {"radius": {"default": 5, "keys": true},
            "core_radius": {"default": 0.8},
            "count": {"default": 46},
            "size": {"default": [1.8, 4]},
            "height": {"default": 1.1},
            "lift": {"default": 0.8},
            "squash": {"default": 0.7},
            "burst_time": {"default": 0.06}}}
]]
-- radius 雾铺到多远（关键帧）；core_radius 一开始多大一团；count 几团烟；size 每团从多大长到多大；height 烟堆多高；lift 散的时候再飘高多少；
-- squash 每团压扁到几成高；burst_time 多少秒内冒出来。color 刚炸开的颜色，color2 散掉时的颜色
return function(env, L)
	local rng = Random.new(L.seed)
	local n = math.ceil(L.count * (0.3 + 0.7 * env.quality))
	local c1, c2 = env.color(L.color), env.color(L.color2 or L.color)
	local a = env.new("Part", { Transparency = 1, Size = Vector3.one * 0.05 })
	local puffs = {}
	for i = 1, n do
		local a0, a1 = env.new("Attachment", { Parent = a }), env.new("Attachment", { Parent = a })
		puffs[i] = { a0 = a0, a1 = a1, dir = i * 2.39996 + rng:NextNumber(-0.3, 0.3), far = math.sqrt(rng:NextNumber(0.12, 1)), y = rng:NextNumber(0, 1), big = rng:NextNumber(0.7, 1.25),
			ang = rng:NextNumber(-0.5, 0.5), turn = rng:NextNumber(-0.5, 0.5), swirl = rng:NextNumber(0.1, 0.5), die = rng:NextNumber(0.6, 1), flip = rng:NextInteger(0, 1), dark = rng:NextNumber(0, 0.6),
			b = env.new("Beam", { Parent = a, Attachment0 = a0, Attachment1 = a1, Texture = env.texture.smoke, TextureMode = Enum.TextureMode.Stretch, TextureLength = 1, TextureSpeed = 0,
				FaceCamera = true, Segments = 1, LightInfluence = 0, LightEmission = 0, Enabled = false, ZOffset = 0.8 }) }
	end
	return function(t, alpha, cf, s)
		local eye = env.eye()
		local R = env.sample(L.radius, t)
		for _, q in puffs do
			local k = math.clamp(t / (L.dur * q.die), 0, 1)
			local o = alpha * math.clamp(t / L.burst_time, 0.25, 1) * (1 - k) ^ 1.25 * (1 - 0.35 * q.far * k)
			q.b.Enabled = o > 0.01
			if o > 0.01 then
				local grow = 1 - (1 - k) ^ 2.5
				local size = (L.size[1] + (L.size[2] - L.size[1]) * grow) * q.big * s
				local out = (L.core_radius * q.far + (R - L.core_radius) * (0.35 + 0.65 * q.far) * (0.25 + 0.75 * math.min(t / 0.12, 1))) * s
				local th = q.dir + q.swirl * grow
				local y = (L.height * q.y * (1 - 0.4 * q.far) + L.lift * k * q.y) * s + size * L.squash * 0.3
				local at = (cf * CFrame.new(math.sin(th) * out, y, -math.cos(th) * out)).Position
				local look = CFrame.lookAt(at, eye) * CFrame.Angles(0, 0, q.ang + q.turn * k + q.flip * math.pi)
				q.a0.WorldPosition, q.a1.WorldPosition = at - look.RightVector * size / 2, at + look.RightVector * size / 2
				q.b.Width0, q.b.Width1 = size * L.squash, size * L.squash
				q.b.Color = ColorSequence.new(c1:Lerp(c2, math.min(k + q.dark, 1)))
				q.b.Transparency = NumberSequence.new(1 - o)
			end
		end
	end
end
