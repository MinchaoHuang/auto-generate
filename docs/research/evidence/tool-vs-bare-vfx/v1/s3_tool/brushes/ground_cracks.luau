--[[brush
{"about": "地面被砸裂：几道锯齿裂缝从中心贴地劈出去，会分叉、越远越细，深色的缝里透着亮光，光先暗下去、缝后消失",
 "fields": {"radius": {"default": 4, "keys": true},
            "count": {"default": 9},
            "steps": {"default": 6},
            "width": {"default": 0.34},
            "jag": {"default": 0.35},
            "fork": {"default": 0.6},
            "light_life": {"default": 0.8},
            "glow": {"default": 0.5}}}
]]
-- radius 劈到多远（关键帧，0 到全长就是劈出来的过程）；jag 多曲折；fork 有几成裂缝分叉；light_life 缝里的光几秒后灭；color 缝里的光，color2 缝
return function(env, L)
	local rng = Random.new(L.seed)
	local c1, c2 = env.color(L.color), env.color(L.color2 or "deep")
	local root = env.new("Part", { Transparency = 1, Size = Vector3.one * 0.05 })
	local n, m = math.max(5, math.ceil(L.count * (0.5 + 0.5 * env.quality))), L.steps
	local full = 0.01
	for i = 0, 40 do full = math.max(full, env.sample(L.radius, L.dur * i / 40)) end
	local segs = {}
	local function strip(color, z, em)
		local a0, a1 = env.new("Attachment", { Parent = root }), env.new("Attachment", { Parent = root })
		return { a0 = a0, a1 = a1, b = env.new("Beam", { Parent = root, Attachment0 = a0, Attachment1 = a1, FaceCamera = false, Segments = 1, ZOffset = z,
			LightInfluence = 0, LightEmission = em, Color = ColorSequence.new(color), Enabled = false }) }
	end
	local function path(a, from, to, w, count)
		local p, last = {}, 0
		for i = 0, count do
			local u = i / count
			local r = from + (to - from) * u
			last = if i == 0 then 0 else (if i % 2 == 0 then 1 else -1) * rng:NextNumber(0.3, 1) * L.jag * (to - from) / count
			p[i] = { v = Vector3.new(math.cos(a) * r - math.sin(a) * last, 0, math.sin(a) * r + math.cos(a) * last), r = r, w = w * (1 - u) ^ 0.8 + 0.015 }
		end
		for i = 1, count do
			table.insert(segs, { p = p[i - 1], q = p[i], dark = strip(c2, 0, 0), lit = strip(c1, 0.03, L.glow) })
		end
		return p
	end
	for i = 1, n do
		local a = (i + rng:NextNumber(-0.3, 0.3)) / n * 2 * math.pi
		local far = full * rng:NextNumber(0.62, 1)
		local p = path(a, -0.06, far, L.width * rng:NextNumber(0.75, 1.2), m)
		if rng:NextNumber() < L.fork then
			local k = p[math.floor(m / 2)]
			local b = a + (if rng:NextNumber() < 0.5 then 1 else -1) * rng:NextNumber(0.5, 0.8)
			local q = path(b, 0, far * 0.35, k.w * 0.7, 2)
			for _, e in q do e.v += k.v; e.r += k.r end
			for j = #segs - 1, #segs do segs[j].p, segs[j].q = q[j - #segs + 1], q[j - #segs + 2] end
		end
	end
	return function(t, alpha, cf, s)
		local R = env.sample(L.radius, t)
		root.CFrame = CFrame.new(cf.Position.X, env.groundY + 0.05 * s, cf.Position.Z)
		local lit = math.clamp(1.3 * (1 - t / L.light_life), 0, 1)
		local function put(k, g, grow, o)
			local u = math.clamp((R - g.p.r) / math.max(g.q.r - g.p.r, 1e-3), 0, 1)
			k.b.Enabled = u > 0.02 and o > 0.01
			if not k.b.Enabled then return end
			local a, b = g.p.v * s, g.p.v:Lerp(g.q.v, u) * s
			local d = (b - a).Unit
			local flat = Vector3.yAxis:Cross(d).Unit
			-- 带子的宽度方向是 Attachment 的 Y 轴
			k.a0.CFrame, k.a1.CFrame = CFrame.fromMatrix(a, d, flat), CFrame.fromMatrix(b, d, flat)
			k.b.Width0, k.b.Width1 = g.p.w * grow * s, (g.p.w + (g.q.w - g.p.w) * u) * grow * s
			k.b.Transparency = NumberSequence.new(1 - o)
		end
		for _, g in segs do
			put(g.dark, g, 1, alpha * 0.9)
			put(g.lit, g, 0.5, alpha * lit)
		end
	end
end
