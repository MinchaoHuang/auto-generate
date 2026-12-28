--[[brush
{"about": "一拳打爆的一团黄沙：从一点猛地炸开，一道道沙柱朝四面喷出（顺着 dir 的方向喷得最远），中间翻起一大团沙云，沙粒飞出去落到地上，沙云再慢慢往下沉、变薄散掉",
 "fields": {"dir": {"default": [0, 0.2, 1]},
            "push": {"default": 0.5},
            "jets": {"default": 22},
            "reach": {"default": 4},
            "jet_width": {"default": 0.9},
            "jet_core": {"default": 0.16},
            "jet_time": {"default": 0.45},
            "puffs": {"default": 34},
            "radius": {"default": 2.2},
            "size": {"default": [1.1, 2.6]},
            "cloud_alpha": {"default": 0.85},
            "drift": {"default": 1.2},
            "sink": {"default": 1.2},
            "grains": {"default": 56},
            "grain_size": {"default": [0.07, 0.2]},
            "speed": {"default": [6, 17]},
            "gravity": {"default": 26},
            "light": {"default": "core", "type": "color"}}}
]]
-- dir [左, 上, 前] 拳头打过去的方向；push 0 四面一样，1 几乎全朝 dir；jets 几道沙柱，reach 喷多远，jet_time 多少秒喷完散掉，jet_core 沙柱中间那道实芯占多宽（大了像星芒，0 就只剩沙雾）；
-- puffs 几团沙云，radius 沙云铺多开，size 每团从多大长到多大；drift 沙云顺着 dir 飘多远；sink 往下沉多少；color 沙的本色，color2 散掉时的暗色，light 刚炸开的亮色
return function(env, L)
	local rng = Random.new(L.seed)
	local q = 0.4 + 0.6 * env.quality
	local c1, c2, c3 = env.color(L.color), env.color(L.color2 or L.color), env.color(L.light)
	local root = env.new("Part", { Transparency = 1, Size = Vector3.one * 0.05 })
	local ahead = env.dir(L.dir).Unit
	-- 一团沙雾：一个发射点放一粒大烟，朝 d 冲出 far 远再被空气拖住
	local function puff(d: Vector3, far: number, z1: number, z2: number, life: number, o: number, drag: number, dark: number)
		local k = env.scale * env.sample(L.scale, 0)
		local a = env.new("Attachment", { Parent = root })
		return { a = a, d = d, off = far * 0.4, e = env.new("ParticleEmitter", { Parent = a, Texture = env.texture.smoke, Rate = 0, LightEmission = 0, Brightness = 1.15, ZOffset = 0.2,
			Color = ColorSequence.new({ ColorSequenceKeypoint.new(0, c3:Lerp(c1, dark)), ColorSequenceKeypoint.new(0.12, c1:Lerp(c2, dark * 0.7)), ColorSequenceKeypoint.new(1, c1:Lerp(c2, 0.5 + dark * 0.5)) }),
			Size = NumberSequence.new({ NumberSequenceKeypoint.new(0, z1 * k), NumberSequenceKeypoint.new(0.2, (z1 * 0.35 + z2 * 0.65) * k), NumberSequenceKeypoint.new(1, z2 * k) }),
			Transparency = NumberSequence.new({ NumberSequenceKeypoint.new(0, 1 - o), NumberSequenceKeypoint.new(0.35, 1 - o * 0.8), NumberSequenceKeypoint.new(0.7, 1 - o * 0.35), NumberSequenceKeypoint.new(1, 1) }),
			Lifetime = NumberRange.new(life), Speed = NumberRange.new(far * 0.6 * drag * k), SpreadAngle = Vector2.zero, Drag = drag,
			Acceleration = (ahead * L.drift - Vector3.yAxis * L.sink) * (k * drag * 0.4), Rotation = NumberRange.new(-180, 180), RotSpeed = NumberRange.new(-35, 35) }) }
	end
	local function around(i: number, n: number): (Vector3, number) -- 球面上均匀的第 i 个方向，往 ahead 偏；第二个值是偏向 ahead 的程度
		local y = 1 - 2 * (i - 0.5) / n
		local r, a = math.sqrt(1 - y * y), i * 2.39996 + rng:NextNumber(-0.25, 0.25)
		local d = Vector3.new(math.cos(a) * r, y, math.sin(a) * r)
		d = (d + ahead * L.push).Unit
		return d, d:Dot(ahead)
	end
	local jets, puffs, grains = {}, {}, {}
	local nj, np, ng = math.ceil(L.jets * q), math.ceil(L.puffs * q), math.ceil(L.grains * q)
	for i = 1, nj do
		local d, f = around(i, nj)
		-- 一道沙柱：一条亮芯（两头尖的细带）加外面一层沙雾
		local thin = {}
		for k = 1, 4 do
			local a0, a1 = env.new("Attachment", { Parent = root }), env.new("Attachment", { Parent = root })
			thin[k] = { a0 = a0, a1 = a1, b = env.new("Beam", { Parent = root, Attachment0 = a0, Attachment1 = a1, FaceCamera = true, Segments = 1, LightInfluence = 0, LightEmission = 0.05, Enabled = false, ZOffset = 0.2,
				Color = ColorSequence.new(c1:Lerp(c3, rng:NextNumber(0, 0.7))) }) }
		end
		jets[i] = { d = d, far = (0.65 + 0.35 * math.max(f, 0) * (1 + L.push)) * rng:NextNumber(0.6, 1.1), w = rng:NextNumber(0.6, 1.2), live = rng:NextNumber(0.75, 1.1), thin = thin }
		for k = 1, 3 do -- 沙柱外面的沙雾：越靠尖越小
			table.insert(puffs, puff(d, L.reach * jets[i].far * (0.3 + 0.22 * k), L.jet_width * (1.5 - 0.3 * k), L.jet_width * (2.3 - 0.5 * k), L.jet_time * jets[i].live * 1.3, L.cloud_alpha, 9, rng:NextNumber(0, 0.4)))
		end
	end
	for i = 1, np do
		local d, f = around(i, np)
		local big = rng:NextNumber(0.5, 1.2)
		table.insert(puffs, puff(d, L.radius * rng:NextNumber(0.2, 1.35) ^ 0.7 * (0.75 + 0.35 * f), L.size[1] * big, L.size[2] * big, L.dur * rng:NextNumber(0.45, 0.98), L.cloud_alpha, 7, rng:NextNumber(0, 0.5)))
	end
	for i = 1, ng do
		local d = around(i, ng)
		d = (d + Vector3.yAxis * 0.25).Unit
		grains[i] = { v = d * (L.speed[1] + (L.speed[2] - L.speed[1]) * rng:NextNumber()), w = L.grain_size[1] + (L.grain_size[2] - L.grain_size[1]) * rng:NextNumber() ^ 1.8, roll = rng:NextNumber(0, 6),
			p = env.new("Part", { Size = Vector3.one * 0.05, Material = Enum.Material.SmoothPlastic, Color = c1:Lerp(if i % 3 == 0 then c2 else c3, rng:NextNumber(0, 0.8)), Transparency = 1 }) }
	end
	local fired = false
	return function(t, alpha, cf, s)
		local o0 = cf.Position
		for _, j in jets do
			local k = math.clamp(t / (L.jet_time * j.live), 0, 1)
			local tip = L.reach * j.far * s * (0.45 + 0.55 * (1 - (1 - math.min(k * 1.6 + 0.15, 1)) ^ 3))
			local foot = tip * math.clamp((k - 0.15) * 1.05, 0, 1)
			local o = alpha * 0.75 * (1 - k) ^ 0.7
			local fall = Vector3.yAxis * (L.gravity * 0.25 * s * t * t)
			local function pt(u: number): Vector3 -- 沿着沙柱，越靠外掉得越多
				return o0 + j.d * (foot + (tip - foot) * u) - fall * u * u
			end
			for n, h in j.thin do
				h.b.Enabled = o > 0.02
				if o > 0.02 then
					h.a0.WorldPosition, h.a1.WorldPosition = pt((n - 1) / 4), pt(n / 4)
					local function wide(u) return L.jet_width * L.jet_core * j.w * s * (1 - u) ^ 0.8 * math.min(u * 4 + 0.4, 1) * (1 - 0.5 * k) end
					h.b.Width0, h.b.Width1 = wide((n - 1) / 4), wide(n / 4)
					h.b.Transparency = NumberSequence.new(1 - o)
				end
			end
		end
		if not fired then
			fired = true
			for _, f in puffs do
				f.a.WorldCFrame = CFrame.fromMatrix(o0 + f.d * f.off * s, f.d:Cross(Vector3.new(0.31, 0.17, 0.94)).Unit, f.d)
				f.e:Emit(1)
			end
		end
		for _, g in grains do
			local v0, G = g.v * s, L.gravity * s
			local land = (v0.Y + math.sqrt(v0.Y * v0.Y + 2 * G * math.max(o0.Y - env.groundY - 0.03 * s, 0))) / G
			local a = math.min(t, land)
			local p = o0 + v0 * a - Vector3.yAxis * (G * a * a / 2)
			local w = g.w * s * math.min((env.eye() - p).Magnitude / (13 * s), 1) -- 飞到镜头前的缩小，不然像砖块
			if t < land then
				local vel = v0 - Vector3.yAxis * (G * a)
				g.p.Size = Vector3.new(w, w, w * (1 + math.min(vel.Magnitude / s * 0.08, 1.8)))
				g.p.CFrame = CFrame.lookAt(p, p + vel) * CFrame.Angles(0, 0, g.roll)
			else
				g.p.Size = Vector3.new(w * 1.3, 0.04 * s, w * 1.3)
				g.p.CFrame = CFrame.new(p) * CFrame.Angles(0, g.roll, 0)
			end
			g.p.Transparency = 1 - alpha
		end
	end
end
