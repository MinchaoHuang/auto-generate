--[[brush
{"about": "一团刺眼的闪光：正中一个全白的亮心，边缘平滑化开，四周一圈长短不一的细光芒由亮到无地射出去，加一道横贯的长光；一瞬间爆满，光芒越伸越长越细，最后收成一点。永远正对镜头",
 "fields": {"radius": {"default": 2.8},
            "core_size": {"default": 0.8},
            "soft": {"default": 1.9},
            "count": {"default": 20},
            "ray_width": {"default": 0.2},
            "streak": {"default": 1.7},
            "pop": {"default": 0.07},
            "hold": {"default": 0.1},
            "bright": {"default": 1.4},
            "edge": {"default": [255, 240, 205], "type": "color"}}}
]]
-- radius 最长的光芒伸多远；core_size 实白亮心半径；soft 光晕化开到亮心的几倍远；streak 横光是光芒的几倍长（0 就没有）；
-- pop 多少秒爆到最大；hold 最亮停多久；bright 光芒多亮；color 亮心和光芒，edge 光晕最外面的颜色
return function(env, L)
	local rng = Random.new(L.seed)
	local n = math.max(10, math.ceil(L.count * (0.5 + 0.5 * env.quality)))
	local white, edge = env.color(L.color), env.color(L.edge)
	local a = env.new("Part", { Transparency = 1, Size = Vector3.one * 0.05 })
	local function beam(z)
		local a0, a1 = env.new("Attachment", { Parent = a }), env.new("Attachment", { Parent = a })
		-- LightEmission 1 是叠加发光；写 0 的话白色在 Studio 里会发灰，像纸片
		local b = env.new("Beam", { Parent = a, Attachment0 = a0, Attachment1 = a1, FaceCamera = true, Segments = 1, LightInfluence = 0, LightEmission = 1, Brightness = L.bright,
			Color = ColorSequence.new(white), ZOffset = z, Enabled = false })
		return { a0 = a0, a1 = a1, b = b }
	end
	local rays = {}
	local function ray(ang, len, w)
		-- 三条粗细不同的叠在一起：外面淡、里面亮，边缘就不硬
		table.insert(rays, { ang = ang, len = len, w = w, late = rng:NextNumber(0, 0.25), { beam(0), 2.6, 0.16 }, { beam(0.05), 1.5, 0.3 }, { beam(0.1), 0.6, 0.95 } })
	end
	for i = 1, n do
		local long = i % 2 == 1
		ray((i + rng:NextNumber(-0.3, 0.3)) / n * 2 * math.pi, if long then rng:NextNumber(0.75, 1.05) else rng:NextNumber(0.45, 0.65), if long then 1 else 0.7)
	end
	if L.streak > 0 then
		ray(0, L.streak, 0.8)
		ray(math.pi, L.streak, 0.8)
	end
	-- 很多层很淡的圆片，每层只多一点点不透明度，叠出来是平滑的渐变，看不出一圈圈
	local m = if env.quality > 0.5 then 26 else 16
	local rings, before = {}, 0
	for i = 1, m do
		local x = i / m -- 1 是亮心
		local want = math.min(0.97, x ^ 1.9)
		local f = 1 - (i - 1) / (m - 1)
		rings[i] = { f = f, a = 1 - (1 - want) / (1 - before), p = env.new("Part", { Shape = Enum.PartType.Cylinder, Material = Enum.Material.Neon, Color = edge:Lerp(white, math.min(1, x * 1.6)), Transparency = 1 }) }
		before = want
	end
	return function(t, alpha, cf, s)
		local c = cf.Position
		a.CFrame = CFrame.new(c)
		local face = CFrame.lookAt(c, env.eye())
		local right, up = face.RightVector, face.UpVector
		local grow = 1 - (1 - math.clamp(t / L.pop, 0, 1)) ^ 2
		local k = math.clamp((t - L.pop - L.hold) / math.max(0.05, L.dur - L.pop - L.hold), 0, 1)
		local R = L.radius * s
		local r = L.core_size * s * (0.35 + 0.65 * grow) * (1 - k) ^ 1.4
		for i, q in rings do
			local d = math.max(0.05, 2 * r * (0.55 + (L.soft - 0.55) * q.f))
			q.p.Size = Vector3.new(0.02, d, d)
			q.p.CFrame = (face + face.LookVector * 0.012 * i * s) * CFrame.Angles(0, math.pi / 2, 0)
			q.p.Transparency = if r > 0.03 * s then 1 - q.a * alpha * (1 - k ^ 3) else 1
		end
		for _, q in rays do
			local d = right * math.cos(q.ang) + up * math.sin(q.ang)
			local kk = math.clamp((k - q.late * 0.5) / (1 - q.late * 0.5), 0, 1)
			local tip = R * q.len * (grow + 0.3 * kk)
			local wide = L.ray_width * s * q.w * (0.4 + 0.6 * grow) * (1 - kk) ^ 1.1
			for _, e in q do
				if type(e) == "table" then
					local b = e[1]
					local al = math.clamp(alpha * (1 - kk ^ 3) * e[3], 0, 1)
					b.b.Enabled = al > 0.02
					b.a0.WorldPosition, b.a1.WorldPosition = c + d * r * 0.4, c + d * tip
					b.b.Width0, b.b.Width1 = wide * e[2], 0
					b.b.Transparency = NumberSequence.new(1 - al, 1) -- 根部最亮，到尖上化没
				end
			end
		end
	end
end
