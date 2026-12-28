--[[brush
{"about": "一团刺眼的闪光：正中一个全白的亮心，四周一圈长短不一的尖光芒加一道横贯的长光，一瞬间爆满，光芒越伸越长越细，最后收成一点。永远正对镜头，每根光芒带一圈深一点的边，亮天空上也看得清",
 "fields": {"radius": {"default": 2.6},
            "core_size": {"default": 0.9},
            "count": {"default": 16},
            "ray_width": {"default": 0.5},
            "streak": {"default": 1.6},
            "pop": {"default": 0.07},
            "hold": {"default": 0.1},
            "halo": {"default": 0.8},
            "edge": {"default": [255, 224, 150], "type": "color"}}}
]]
-- radius 最长的光芒伸多远；core_size 亮心半径；streak 横光是光芒的几倍长（0 就没有）；pop 多少秒爆到最大；hold 最亮停多久；
-- halo 外圈光晕多浓；color 亮心和光芒，edge 光芒的边和光晕
return function(env, L)
	local rng = Random.new(L.seed)
	local n = math.max(8, math.ceil(L.count * (0.5 + 0.5 * env.quality)))
	local white, edge = env.color(L.color), env.color(L.edge)
	local a = env.new("Part", { Transparency = 1, Size = Vector3.one * 0.05 })
	local function beam(col, z)
		local a0, a1 = env.new("Attachment", { Parent = a }), env.new("Attachment", { Parent = a })
		local b = env.new("Beam", { Parent = a, Attachment0 = a0, Attachment1 = a1, FaceCamera = true, Segments = 1, LightInfluence = 0, LightEmission = 0,
			Color = ColorSequence.new(col), ZOffset = z, Enabled = false })
		return { a0 = a0, a1 = a1, b = b }
	end
	local rays = {}
	local function ray(ang, len, w)
		table.insert(rays, { ang = ang, len = len, w = w, late = rng:NextNumber(0, 0.25), out = beam(edge, 0), mid = beam(white, 0.1) })
	end
	for i = 1, n do
		local long = i % 2 == 1
		ray((i + rng:NextNumber(-0.25, 0.25)) / n * 2 * math.pi, if long then rng:NextNumber(0.75, 1) else rng:NextNumber(0.4, 0.6), if long then 1 else 0.75)
	end
	if L.streak > 0 then
		ray(0, L.streak, 0.7)
		ray(math.pi, L.streak, 0.7)
	end
	local function disc(col)
		return env.new("Part", { Shape = Enum.PartType.Cylinder, Material = Enum.Material.Neon, Color = col, Transparency = 1 })
	end
	-- 由外到里一层层叠出软边：外面是淡淡的光晕，最里面是实白的亮心
	local rings = {}
	for i = 1, 9 do
		rings[i] = disc(edge:Lerp(white, (i - 1) / 8))
	end
	local function put(q, p0, p1, w0, w1, al)
		q.b.Enabled = al > 0.02
		q.a0.WorldPosition, q.a1.WorldPosition = p0, p1
		q.b.Width0, q.b.Width1 = w0, w1
		q.b.Transparency = NumberSequence.new(1 - math.clamp(al, 0, 1))
	end
	return function(t, alpha, cf, s)
		local c = cf.Position
		a.CFrame = CFrame.new(c)
		local face = CFrame.lookAt(c, env.eye())
		local right, up = face.RightVector, face.UpVector
		local grow = 1 - (1 - math.clamp(t / L.pop, 0, 1)) ^ 2
		local k = math.clamp((t - L.pop - L.hold) / math.max(0.05, L.dur - L.pop - L.hold), 0, 1)
		local R = L.radius * s
		-- 亮心：爆满，再快速缩没
		local r = L.core_size * s * (0.35 + 0.65 * grow) * (1 - k) ^ 1.6
		for i, d in rings do
			local f = (9 - i) / 8 -- 1 最外，0 亮心
			local rr = r * (1 + f * 1.15)
			d.Size = Vector3.new(0.02, math.max(rr * 2, 0.05), math.max(rr * 2, 0.05))
			d.CFrame = (face + face.LookVector * 0.03 * i * s) * CFrame.Angles(0, math.pi / 2, 0)
			d.Transparency = if r > 0.04 * s then 1 - alpha * (if i == 9 then 1 else L.halo * (0.05 + 0.32 * (1 - f) ^ 1.5) * (1 - k)) else 1
		end
		for _, q in rays do
			local d = right * math.cos(q.ang) + up * math.sin(q.ang)
			local kk = math.clamp((k - q.late * 0.5) / (1 - q.late * 0.5), 0, 1)
			local tip = R * q.len * (grow + 0.3 * kk)
			local root = 0.5 * r -- 根部一直连着亮心，靠变细散掉
			local wide = L.ray_width * s * q.w * (0.4 + 0.6 * grow) * (1 - kk) ^ 1.2
			local al = alpha * (1 - kk ^ 3)
			put(q.out, c + d * root, c + d * tip * 1.06, wide * 1.6, 0, al * 0.55)
			put(q.mid, c + d * root, c + d * tip, wide, 0, al)
		end
	end
end
