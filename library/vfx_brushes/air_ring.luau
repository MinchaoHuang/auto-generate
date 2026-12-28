--[[brush
{"about": "从一点朝前迸开的一圈气浪：一圈翻卷的气团（像烟圈那样绕着环身往外翻），外沿压着几道断续的亮弧，里面是从中心盘旋甩出来的风丝，越扩越薄，最后撕成几段散掉。环面朝前，圆心在 pos",
 "fields": {"radius": {"default": 2.5, "keys": true},
            "tube": {"default": 0.5, "keys": true},
            "count": {"default": 60},
            "wisps": {"default": 13},
            "wisp_width": {"default": 0.2},
            "reach": {"default": 1.4},
            "rims": {"default": 6},
            "rim_width": {"default": 0.16},
            "swirl": {"default": 60},
            "roll": {"default": 5},
            "body": {"default": 0.9},
            "core": {"default": "core", "type": "color"},
            "glow": {"default": 0.25}}}
]]
-- radius 环的半径（关键帧）；tube 环身多粗（关键帧）；count 几团气，body 多浓；wisps 几根风丝，wisp_width 多宽，reach 往后拖多远；
-- rims 外沿几道亮弧，rim_width 多宽；swirl 整圈在寿命里绕着轴拧多少度；roll 环身每秒往外翻多少弧度。color 亮面，color2 暗面，core 亮弧
return function(env, L)
	local rng = Random.new(L.seed)
	local c1, c2, core = env.color(L.color), env.color(L.color2 or L.color), env.color(L.core)
	local cut = 0.4 + 0.6 * env.quality
	local a = env.new("Part", { Transparency = 1, Size = Vector3.one * 0.05 })
	local function beam(a0, a1, z, texture)
		return env.new("Beam", { Parent = a, Attachment0 = a0, Attachment1 = a1, Texture = texture or "", TextureMode = Enum.TextureMode.Stretch, TextureLength = 1,
			TextureSpeed = 0, FaceCamera = texture ~= nil, Segments = if texture then 1 else 3, LightInfluence = 0, LightEmission = L.glow, Enabled = false, ZOffset = z })
	end
	local puffs, curves = {}, {}
	local n = math.ceil(L.count * cut)
	for i = 1, n do
		local a0, a1 = env.new("Attachment", { Parent = a }), env.new("Attachment", { Parent = a })
		puffs[i] = { b = beam(a0, a1, 0, env.texture.smoke), a0 = a0, a1 = a1, th = (i + rng:NextNumber(-0.4, 0.4)) / n * 2 * math.pi, phi = rng:NextNumber(0, 2 * math.pi),
			big = rng:NextNumber(0.75, 1.4), die = rng:NextNumber(0.6, 1), long = rng:NextNumber(1.2, 1.9), flip = if rng:NextNumber() < 0.5 then -1 else 1 }
	end
	-- 一根曲线：从 tail 到 head 沿环走 span，半径从 r0 倍到 r1 倍，前后从 z0 到 z1（环身粗细的倍数加 reach）
	local function curve(m, from, to, q)
		local at = {}
		for i = 1, m + 1 do
			at[i] = env.new("Attachment", { Parent = a })
		end
		q.at, q.m, q.beams = at, m, {}
		for i = 1, m do
			q.beams[i] = beam(at[i], at[i + 1], 0.2)
			q.beams[i].Color = ColorSequence.new(from:Lerp(to, (i - 1) / m), from:Lerp(to, i / m))
		end
		table.insert(curves, q)
	end
	local W = math.ceil(L.wisps * cut)
	for i = 1, W do
		curve(8, c2, if i % 3 == 0 then core else c1, { th = (i + rng:NextNumber(-0.3, 0.3)) / W * 2 * math.pi, span = math.rad(rng:NextNumber(55, 115)), r0 = rng:NextNumber(0.25, 0.6),
			r1 = rng:NextNumber(0.85, 1.12), z0 = -rng:NextNumber(0.5, 1) * L.reach, z1 = rng:NextNumber(-0.4, 0.4), w = L.wisp_width * rng:NextNumber(0.5, 1), die = rng:NextNumber(0.65, 0.95), o = 0.8 })
	end
	local E = math.max(math.ceil(L.rims * cut), 3)
	for i = 1, E do
		curve(10, c1, core, { th = (i + rng:NextNumber(-0.25, 0.25)) / E * 2 * math.pi, span = math.rad(rng:NextNumber(90, 150)), r0 = rng:NextNumber(0.95, 1.05),
			r1 = rng:NextNumber(1.05, 1.18), z0 = 0, z1 = rng:NextNumber(0, 0.5), w = L.rim_width * rng:NextNumber(0.6, 1), die = rng:NextNumber(0.7, 1), o = 1 })
	end
	return function(t, alpha, cf, s)
		local R, tube = env.sample(L.radius, t) * s, env.sample(L.tube, t) * s
		local k = math.clamp(t / L.dur, 0, 1)
		local fwd, eye = cf.LookVector, env.eye()
		local spin = math.rad(L.swirl) * (1 - (1 - k) ^ 2)
		a.CFrame = cf
		local function radial(th)
			return cf.RightVector * math.cos(th) + cf.UpVector * math.sin(th)
		end
		for _, q in puffs do
			local o = alpha * L.body * math.clamp(1 - k / q.die, 0, 1) ^ 0.6
			q.b.Enabled = o > 0.01
			if o > 0.01 then
				local rad = radial(q.th + spin * 0.4)
				local phi = q.phi - L.roll * t
				local mid = cf.Position + rad * (R + math.cos(phi) * tube * 0.6) + fwd * (math.sin(phi) * tube * 0.6)
				local size = tube * 1.8 * q.big
				local along = fwd:Cross(rad) * (q.flip * math.min(size * q.long, R * 1.2) / 2)
				q.a0.WorldPosition, q.a1.WorldPosition = mid - along, mid + along
				q.b.Width0, q.b.Width1 = size, size
				q.b.Color = ColorSequence.new(c2:Lerp(c1, math.clamp(0.55 + 0.5 * math.cos(phi), 0, 1)))
				q.b.Transparency = NumberSequence.new(1 - o)
			end
		end
		for _, q in curves do
			local o = alpha * q.o * math.clamp(1.3 * (1 - k / q.die), 0, 1)
			local pts = {}
			for i = 0, q.m do
				local u = i / q.m
				local th = q.th + spin + q.span * u
				local r = R * (q.r0 + (q.r1 - q.r0) * math.sin(u * math.pi / 2)) + tube * 0.35 * u
				pts[i + 1] = cf.Position + radial(th) * r + fwd * ((q.z0 * math.min(R / s / 2, 1) * (1 - u) ^ 1.5) * s + q.z1 * tube)
			end
			for i, p in pts do
				local d = (pts[math.min(i + 1, #pts)] - pts[math.max(i - 1, 1)]).Unit
				local side = (eye - p):Cross(d)
				q.at[i].WorldCFrame = CFrame.fromMatrix(p, d, if side.Magnitude > 1e-3 then side.Unit else fwd)
			end
			for i, b in q.beams do
				b.Enabled = o > 0.01
				local u0, u1 = (i - 1) / q.m, i / q.m
				b.Width0, b.Width1 = q.w * s * math.sin(math.pi * u0) + 0.005, q.w * s * math.sin(math.pi * u1) + 0.005 -- 两头收尖
				local bow = (pts[i + 1] - pts[i]).Magnitude / 3
				b.CurveSize0, b.CurveSize1 = bow, bow
				b.Transparency = NumberSequence.new(1 - o * math.sin(math.pi * u0) ^ 0.5, 1 - o * math.sin(math.pi * u1) ^ 0.5)
			end
		end
	end
end
