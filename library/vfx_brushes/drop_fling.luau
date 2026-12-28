--[[brush
{"about": "从挂点（手、脚、武器）甩出去的一串水珠：先是一道水线，随即断成水滴沿抛物线飞，落地摊成小水印再干掉",
 "fields": {"count": {"default": 24},
            "window": {"default": 0.18},
            "dir": {"default": [1, 0.4, 0.2]},
            "sweep": {"default": [40, -40]},
            "scatter": {"default": 7},
            "speed": {"default": [9, 16]},
            "gravity": {"default": 30},
            "size": {"default": [0.08, 0.18]},
            "strand": {"default": 0.3},
            "strand_width": {"default": 0.3},
            "splat": {"default": 2.2},
            "foam": {"default": "core", "type": "color"}}}
]]
-- window 多少秒内甩完；dir [左, 上, 前] 甩的方向；sweep 甩的时候方向从哪转到哪（度，绕竖轴，向左为正）；
-- scatter 每滴偏多少度；strand 水线多久断开（秒，0 就没有水线）；splat 落地后水印是水珠的几倍宽
return function(env, L)
	local rng = Random.new(L.seed)
	local n = math.ceil(L.count * (0.5 + 0.5 * env.quality))
	local aim = CFrame.lookAt(Vector3.zero, env.dir(L.dir).Unit)
	local c1, light, foam = env.color(L.color), env.color("accent"), env.color(L.foam)
	local root = env.new("Part", { Transparency = 1, Size = Vector3.one * 0.1 })
	local drops, lines = {}, {}
	for i = 1, n do
		local p = env.new("Part", { Material = Enum.Material.SmoothPlastic, Transparency = 1,
			Color = if i % 3 == 0 then light:Lerp(foam, 0.8) else c1:Lerp(light, rng:NextNumber(0.2, 0.9)) })
		env.new("SpecialMesh", { MeshType = Enum.MeshType.Sphere, Parent = p })
		local u, sc = (i - 1) / (n - 1), math.rad(L.scatter)
		local d = (CFrame.Angles(0, math.rad(L.sweep[1] + (L.sweep[2] - L.sweep[1]) * u) + rng:NextNumber(-sc, sc), 0) * aim * CFrame.Angles(rng:NextNumber(-1.6, 1.6) * sc, 0, 0)).LookVector
		-- 水线走的是没有抖动的那条路，水滴在它两边
		local smooth = (CFrame.Angles(0, math.rad(L.sweep[1] + (L.sweep[2] - L.sweep[1]) * u), 0) * aim).LookVector * ((L.speed[1] + L.speed[2]) / 2)
		drops[i] = { p = p, smooth = smooth, hold = L.strand * rng:NextNumber(0.6, 1.2), fat = math.sin(math.pi * math.clamp(u, 0.04, 0.96)) * rng:NextNumber(0.6, 1.2), t0 = u * L.window, v = d * (L.speed[1] + (L.speed[2] - L.speed[1]) * rng:NextNumber()),
			size = L.size[1] + (L.size[2] - L.size[1]) * rng:NextNumber() ^ 1.4, from = nil :: any }
		if i > 1 and L.strand > 0 then
			local a, b = env.new("Attachment", { Parent = root }), env.new("Attachment", { Parent = root })
			lines[i] = { a = a, b = b, beam = env.new("Beam", { Attachment0 = a, Attachment1 = b, FaceCamera = false, LightInfluence = 0, LightEmission = 0.1,
				Brightness = 1, Segments = 6, Color = ColorSequence.new(if i % 2 == 0 then light else light:Lerp(foam, 0.6), if i % 2 == 0 then light:Lerp(foam, 0.6) else light), Enabled = false, Parent = root }) }
		end
	end
	local t0, p0, t1, p1 = nil :: any, nil :: any, nil :: any, nil :: any -- 上一刻、这一刻挂点在哪
	return function(t, alpha, cf, s)
		if t1 == nil or t > t1 then
			t0, p0 = t1, p1
			t1, p1 = t, cf.Position
		end
		root.CFrame = CFrame.new(cf.Position)
		for i, k in drops do
			local tau = t - k.t0
			k.line = nil
			if tau < 0 then
				k.p.Transparency = 1
				continue
			end
			k.from = k.from or (if t0 then p0:Lerp(p1, math.clamp((k.t0 - t0) / (t1 - t0), 0, 1)) else p1) -- 脱手那一刻的位置，两次画之间的按时刻补
			k.line = k.from + k.smooth * s * tau - Vector3.yAxis * (L.gravity * s * tau * tau / 2)
			local v0, g, y0 = k.v * s, L.gravity * s, k.from.Y - env.groundY
			local land = (v0.Y + math.sqrt(v0.Y * v0.Y + 2 * g * math.max(y0, 0))) / g
			local w = k.size * s
			if tau < land then
				local v = v0 - Vector3.yAxis * (g * tau)
				local pos = k.from + v0 * tau - Vector3.yAxis * (g * tau * tau / 2)
				local long = 1 + math.min(v.Magnitude / s * 0.09, 1.4)
				k.p.Size = Vector3.new(w, w, w * long)
				k.p.CFrame = CFrame.lookAt(pos, pos + v)
				k.p.Transparency = 1 - alpha
			else
				local wide = w * (1 + (L.splat - 1) * math.min((tau - land) / 0.12, 1))
				local pos = k.from + v0 * land
				k.p.Size = Vector3.new(wide, 0.06 * s, wide)
				k.p.CFrame = CFrame.new(pos.X, env.groundY + 0.03 * s, pos.Z)
				k.p.Transparency = 1 - alpha * 0.8 * math.clamp(1 - (tau - land - 0.15) / 0.6, 0, 1)
			end
		end
		local eye = env.eye()
		local function edge(at: Vector3, along: Vector3): (Vector3, Vector3) -- 走向，和朝镜头的宽度方向
			local d = along.Unit
			local y = (eye - at):Cross(d)
			return d, if y.Magnitude > 1e-3 then y.Unit else Vector3.yAxis
		end
		for i, l in lines do
			local p, q = drops[i].line, drops[i - 1].line
			-- 每个点自己变细，先断的那个点收成尖
			local o0 = math.clamp(1 - (t - drops[i].t0) / drops[i].hold, 0, 1)
			local o1 = math.clamp(1 - (t - drops[i - 1].t0) / drops[i - 1].hold, 0, 1)
			l.beam.Enabled = p ~= nil and q ~= nil and math.max(o0, o1) > 0.03 and (q - p).Magnitude > 1e-2
			if l.beam.Enabled then
				local before, after = drops[i + 1] and drops[i + 1].line or p, drops[i - 2] and drops[i - 2].line or q
				local d0, y0 = edge(p, q - before)
				local d1, y1 = edge(q, after - p)
				l.a.WorldCFrame, l.b.WorldCFrame = CFrame.fromMatrix(p, d0, y0), CFrame.fromMatrix(q, d1, y1)
				local reach, thin = (q - p).Magnitude / 3, L.strand_width * s
				l.beam.CurveSize0, l.beam.CurveSize1 = reach, reach
				l.beam.Width0, l.beam.Width1 = drops[i].fat * thin * o0 ^ 0.6, drops[i - 1].fat * thin * o1 ^ 0.6
				l.beam.Transparency = NumberSequence.new(1 - math.min(o0 * 2.5, 1) * alpha * 0.85, 1 - math.min(o1 * 2.5, 1) * alpha * 0.85)
			end
		end
	end
end
