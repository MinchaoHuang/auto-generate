--[[brush
{"about": "一拳打爆的一团黄沙：从一点猛地炸开，正中一团亮核，外圈是颜色更深、一坨一坨往外翻的沙浪，一道道沙柱顺着 dir 喷得最远；随后沙浪往前飘、往下塌，漏下一缕缕细沙，落到地上铺成一层沙尘再慢慢散掉，沙粒留在地上",
 "fields": {"dir": {"default": [0, 0.2, 1]},
            "push": {"default": 0.5},
            "back": {"default": 0.45},
            "jets": {"default": 22},
            "reach": {"default": 4},
            "jet_width": {"default": 0.9},
            "jet_core": {"default": 0.16},
            "jet_time": {"default": 0.45},
            "puffs": {"default": 38},
            "radius": {"default": 2.2},
            "size": {"default": [1.1, 2.6]},
            "cloud_alpha": {"default": 0.85},
            "stay": {"default": 0.45},
            "drift": {"default": 1.2},
            "sink": {"default": 6},
            "heart": {"default": 1.8},
            "heart_time": {"default": 0.3},
            "pours": {"default": 16},
            "grains": {"default": 56},
            "grain_size": {"default": [0.07, 0.2]},
            "speed": {"default": [6, 17]},
            "gravity": {"default": 26},
            "light": {"default": "core", "type": "color"}}}
]]
-- dir [左, 上, 前] 拳头打过去的方向；push 0 四面一样，1 几乎全朝 dir；back 朝 dir 反面的沙飞多远（几成，小了就不会糊到出拳的人身上）；
-- jets 几道沙柱，reach 喷多远，jet_time 多少秒喷完散掉，jet_core 沙柱中间那道实芯占多宽（大了像星芒）；
-- puffs 几团沙浪，radius 铺多开，size 每团从多大长到多大；stay 前几成时间保持浓，之后各团先后散；drift 顺着 dir 飘多远；sink 往下塌的加速度；
-- heart 命中亮核多大，heart_time 多少秒暗下去；pours 几缕漏下来的细沙；color 沙的本色，color2 外圈和散掉时的暗色，light 亮核的颜色
-- 沙团都是朝镜头的烟图，样子只由 t 决定，不用粒子
return function(env, L)
	local rng = Random.new(L.seed)
	local q = 0.4 + 0.6 * env.quality
	local c1, c2, c3 = env.color(L.color), env.color(L.color2 or L.color), env.color(L.light)
	local root = env.new("Part", { Transparency = 1, Size = Vector3.one * 0.05 })
	local ahead = env.dir(L.dir).Unit
	local function sheet(z: number, glow: number)
		local a0, a1 = env.new("Attachment", { Parent = root }), env.new("Attachment", { Parent = root })
		return { a0 = a0, a1 = a1, ang = rng:NextNumber(-3, 3), turn = rng:NextNumber(-1.1, 1.1), b = env.new("Beam", { Parent = root, Attachment0 = a0, Attachment1 = a1, Texture = env.texture.smoke, TextureMode = Enum.TextureMode.Stretch,
			TextureLength = 1, TextureSpeed = 0, FaceCamera = true, Segments = 1, LightInfluence = 0, LightEmission = glow, Enabled = false, ZOffset = z }) }
	end
	local function streak(c: Color3)
		local a0, a1 = env.new("Attachment", { Parent = root }), env.new("Attachment", { Parent = root })
		return { a0 = a0, a1 = a1, b = env.new("Beam", { Parent = root, Attachment0 = a0, Attachment1 = a1, FaceCamera = true, Segments = 1, LightInfluence = 0, LightEmission = 0.05, Enabled = false, ZOffset = 0.3, Color = ColorSequence.new(c) }) }
	end
	local function show(h, p: Vector3, size: number, k: number, c: Color3, o: number) -- 把一张烟图摆在 p
		h.b.Enabled = o > 0.01
		if o > 0.01 then
			local side = (CFrame.lookAt(p, env.eye()) * CFrame.Angles(0, 0, h.ang + h.turn * k)).RightVector * size / 2
			h.a0.WorldPosition, h.a1.WorldPosition = p - side, p + side
			h.b.Width0, h.b.Width1 = size, size
			h.b.Color, h.b.Transparency = ColorSequence.new(c), NumberSequence.new(1 - math.min(o, 1))
		end
	end
	local function around(i: number, n: number): (Vector3, number) -- 球面上均匀的第 i 个方向，往 ahead 偏；第二个值是这个方向该飞几成远
		local y = 1 - 2 * (i - 0.5) / n
		local r, a = math.sqrt(1 - y * y), i * 2.39996 + rng:NextNumber(-0.25, 0.25)
		local d = (Vector3.new(math.cos(a) * r, y, math.sin(a) * r) + ahead * L.push).Unit
		return d, L.back + (1 - L.back) * math.clamp(d:Dot(ahead) * 0.8 + 0.6, 0, 1)
	end
	local jets, puffs, heart, pours, grains = {}, {}, {}, {}, {}
	local nj, np, ng = math.ceil(L.jets * q), math.ceil(L.puffs * q), math.ceil(L.grains * q)
	for i = 1, nj do
		local d, f = around(i, nj)
		local thin, mist = {}, {}
		for k = 1, 4 do thin[k] = streak(c1:Lerp(c3, rng:NextNumber(0.1, 0.8))) end
		for k = 1, 2 do mist[k] = sheet(0.1, 0) end
		jets[i] = { d = d, far = f * rng:NextNumber(0.6, 1.1), w = rng:NextNumber(0.6, 1.2), live = rng:NextNumber(0.75, 1.15), thin = thin, mist = mist }
	end
	for i = 1, np do
		local d, f = around(i, np)
		local far = rng:NextNumber(0.1, 1.15) ^ 0.6
		puffs[i] = { d = d, far = far * f, big = rng:NextNumber(0.6, 1.2) * (1.15 - 0.35 * far), h = sheet(0.25 * (1 - far), 0), -- 越靠外越小越暗，靠里的叠在前面
			dark = math.clamp((far - 0.45) * 1.3, 0, 0.75) + rng:NextNumber(0, 0.2), die = L.stay + (1 - L.stay) * rng:NextNumber(0.3, 1), fall = rng:NextNumber(0.5, 1.3) }
	end
	for i = 1, math.ceil(5 * q) do
		heart[i] = { h = sheet(0.9, 0.35), off = Vector3.new(rng:NextNumber(-1, 1), rng:NextNumber(-1, 1), rng:NextNumber(-1, 1)) * 0.28, big = rng:NextNumber(0.7, 1.1) }
	end
	for i = 1, math.ceil(L.pours * q) do
		local a, r = i * 2.39996, math.sqrt(rng:NextNumber(0.05, 1)) * 0.95
		pours[i] = { h = streak(c1:Lerp(c3, rng:NextNumber(0, 0.35))), x = math.cos(a) * r, z = math.sin(a) * r, y = rng:NextNumber(-0.7, 0.2), t0 = rng:NextNumber(0.12, 0.5) * L.dur, len = rng:NextNumber(0.8, 1.9), w = rng:NextNumber(0.04, 0.09) }
	end
	for i = 1, ng do
		local d, f = around(i, ng)
		d = (d + Vector3.yAxis * 0.25).Unit
		grains[i] = { v = d * (f * (L.speed[1] + (L.speed[2] - L.speed[1]) * rng:NextNumber())), w = L.grain_size[1] + (L.grain_size[2] - L.grain_size[1]) * rng:NextNumber() ^ 1.8, roll = rng:NextNumber(0, 6),
			p = env.new("Part", { Size = Vector3.one * 0.05, Material = Enum.Material.SmoothPlastic, Color = c1:Lerp(if i % 3 == 0 then c2 else c3, rng:NextNumber(0, 0.8)), Transparency = 1 }) }
	end
	return function(t, alpha, cf, s)
		local o0 = cf.Position
		local slide = ahead * (L.drift * s * (1 - math.exp(-3 * t)))
		for _, j in jets do
			local k = math.clamp(t / (L.jet_time * j.live), 0, 1)
			local tip = L.reach * j.far * s * (0.45 + 0.55 * (1 - (1 - math.min(k * 1.6 + 0.15, 1)) ^ 3))
			local foot = tip * math.clamp((k - 0.15) * 1.05, 0, 1)
			local o = if k < 1 then alpha * 0.75 * (1 - k) ^ 0.7 else 0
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
			for n, h in j.mist do -- 沙柱外面的沙雾：越靠尖越小
				show(h, pt(0.3 + 0.35 * n - 0.1), L.jet_width * j.w * (2.3 - 0.6 * n) * (0.7 + 0.6 * k) * s, k, c1:Lerp(c2, 0.25 + 0.35 * k), o * L.cloud_alpha)
			end
		end
		for _, f in puffs do
			local k = math.clamp(t / (L.dur * f.die), 0, 1)
			local out = 1 - math.exp(-9 * t) * 0.65 -- 一出来就有三成多远，很快冲到头，再慢慢往外翻
			local size = (L.size[1] + (L.size[2] - L.size[1]) * (1 - math.exp(-7 * t))) * f.big * (1 + 0.25 * k) * s
			local p = o0 + f.d * (L.radius * f.far * (out + 0.35 * k) * s) + slide - Vector3.yAxis * (L.sink * f.fall * 0.5 * math.max(t - 0.12, 0) ^ 2 * s)
			local floor = env.groundY + size * 0.3
			if p.Y < floor then -- 塌到地上就往四周铺开
				local flat = Vector3.new(f.d.X, 0, f.d.Z)
				p = Vector3.new(p.X, floor, p.Z) + flat * math.min((floor - p.Y) * 0.5, 1.6 * s)
			end
			local o = alpha * L.cloud_alpha * (1 - math.clamp((k - L.stay) / (1 - L.stay), 0, 1)) ^ 1.2
			show(f.h, p, size, k * 1.5, c1:Lerp(c2, math.min(f.dark + 0.35 * k, 1)), o)
		end
		for _, f in heart do
			local k = math.clamp(t / L.heart_time, 0, 1)
			show(f.h, o0 + slide * 0.6 + f.off * (1 + k) * L.heart * s, L.heart * f.big * (0.85 + 0.6 * k) * s, k, c3:Lerp(c1, k * k), alpha * 0.9 * (1 - k * k))
		end
		for _, f in pours do
			local a = t - f.t0
			local from = o0 + slide + Vector3.new(f.x, f.y, f.z) * (L.radius * s) - Vector3.yAxis * (L.sink * 0.3 * t * t * s)
			local top = from.Y - L.gravity * 0.35 * s * math.max(a, 0) ^ 2
			local low = math.max(top - f.len * math.min(math.max(a, 0) * 5, 1) * s, env.groundY + 0.03 * s)
			f.h.b.Enabled = a > 0 and top > low
			if f.h.b.Enabled then
				f.h.a0.WorldPosition, f.h.a1.WorldPosition = Vector3.new(from.X, top, from.Z), Vector3.new(from.X, low, from.Z)
				f.h.b.Width0, f.h.b.Width1 = f.w * 0.4 * s, f.w * s
				f.h.b.Transparency = NumberSequence.new(1, 1 - alpha * 0.6)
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
				g.p.Size = Vector3.new(w * 1.5, 0.05 * s, w * 1.5)
				g.p.CFrame = CFrame.new(p) * CFrame.Angles(0, g.roll, 0)
			end
			g.p.Transparency = 1 - alpha
		end
	end
end
