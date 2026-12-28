--[[brush
{"about": "一串树叶被卷起来，绕着移动的中心螺旋上升，到顶后甩散，再左右摇摆着飘落，平躺在地上。叶子有尖头、中脉折痕和叶柄",
 "fields": {"path": {"default": [0, 1, 0], "keys": true},
            "count": {"default": 28},
            "size": {"default": [0.6, 0.95]},
            "born": {"default": 0.4},
            "rise_time": {"default": 0.55},
            "radius": {"default": [1.6, 2.6]},
            "height": {"default": 4.2},
            "turns": {"default": 1.8},
            "spin": {"default": 2.2},
            "tilt": {"default": [0, 0, 0]},
            "fling": {"default": 0.45},
            "fall": {"default": 2.4},
            "sway": {"default": 0.5},
            "wind": {"default": 0.12},
            "shade": {"default": "deep", "type": "color"},
            "wind_alpha": {"default": 0.35},
            "core": {"default": [225, 245, 205], "type": "color"}}}
]]
-- path 卷风中心走的路线（关键帧，相对 pos）；born 叶子在几秒里先后离地；rise_time 每片从地面转到顶用几秒；radius [底, 顶]；height 升多高；
-- turns 整串绕几圈；spin 每秒转几圈；tilt 整个螺旋 [前, 左] 倾斜几度；fling 到顶后保留多少甩出去的速度；fall 每秒落多少 stud；sway 左右摆多宽；
-- wind 陪着叶子的细风线多宽（0 不画），core 是它的亮芯颜色；color 到 color2 是叶子颜色的范围，shade 叶子背光那半边和叶柄往哪种颜色压
return function(env, L)
	local rng = Random.new(L.seed)
	local n = math.ceil(L.count * (0.2 + 0.8 * env.quality))
	local c1, c2, dark = env.color(L.color), env.color(L.color2), env.color(L.shade)
	local function wedge(c)
		return env.new("WedgePart", { Color = c, Material = Enum.Material.SmoothPlastic, Transparency = 1 })
	end
	local function oval(c)
		local p = env.new("Part", { Color = c, Material = Enum.Material.SmoothPlastic, Transparency = 1 })
		env.new("SpecialMesh", { MeshType = Enum.MeshType.Sphere, Parent = p })
		return p
	end
	local leaves = {}
	for i = 1, n do
		local c = c1:Lerp(c2, rng:NextNumber())
		local d = c:Lerp(dark, 0.55)
		leaves[i] = {
			k = (i - 1) / math.max(n - 1, 1),
			parts = { oval(c), wedge(c), oval(d), wedge(d), env.new("Part", { Color = c:Lerp(dark, 0.8), Material = Enum.Material.SmoothPlastic, Transparency = 1 }) },
			size = rng:NextNumber(L.size[1], L.size[2]), dr = rng:NextNumber(-0.35, 0.35), dy = rng:NextNumber(-0.7, 0.7), da = rng:NextNumber(-0.12, 0.12),
			roll = rng:NextNumber(0, 6.28), rate = rng:NextNumber(5, 9), phase = rng:NextNumber(0, 6.28), beat = rng:NextNumber(3.2, 4.6),
			yaw = rng:NextNumber(0, 6.28), turn = rng:NextNumber(-1.4, 1.4), fall = rng:NextNumber(0.8, 1.25), kick = rng:NextNumber(0.5, 1.4), rest = rng:NextNumber(0.03, 0.09) }
	end
	local tilt = CFrame.Angles(-math.rad(L.tilt[1]), 0, math.rad(L.tilt[2]))
	-- 第 k（0–1）片在 t 时刻绕到哪
	local function orbit(cf, s, k, t, dr, dy, da)
		local u = math.clamp((t - k * L.born) / L.rise_time, 0, 1)
		local r = L.radius[1] + (L.radius[2] - L.radius[1]) * u + dr
		local a = (L.spin * t - L.turns * k) * 2 * math.pi + da
		local off = tilt * Vector3.new(math.cos(a) * r, 0, -math.sin(a) * r)
		local p = env.sample(L.path, t)
		local w = cf * (env.vec({ p[1], 0, p[3] }) + (off + Vector3.new(0, 0.25 + (L.height + dy) * u ^ 1.15, 0)) * s)
		return Vector3.new(w.X, math.max(w.Y, env.groundY + 0.12 * s), w.Z)
	end
	local lines = {}
	if L.wind > 0 then
		for i = 1, (if env.quality < 0.7 then 1 else 2) do
			lines[i] = { env.band(28, true), (i - 1.5) * 0.5, rng:NextNumber(-0.25, 0.25) }
		end
	end
	local UP = Vector3.yAxis
	return function(t, alpha, cf, s)
		for _, q in leaves do
			local age = t - q.k * L.born
			local out = age - L.rise_time
			local pos, rot
			if age <= 0 then
				for _, p in q.parts do p.Transparency = 1 end
				continue
			end
			local te = math.min(t, q.k * L.born + L.rise_time)
			pos = orbit(cf, s, q.k, te, q.dr, q.dy, q.da)
			local v = (pos - orbit(cf, s, q.k, te - 0.02, q.dr, q.dy, q.da)) / 0.02
			local dir = if v.Magnitude > 0.1 then v.Unit else UP:Cross(cf.LookVector)
			local fly = CFrame.lookAt(Vector3.zero, dir, UP) * CFrame.Angles(0.5 * math.sin(q.phase + te * 6), 0.6 * math.sin(q.yaw + te * 5), q.roll + te * q.rate)
			rot = fly
			if out > 0 then
				local kk = 2.6
				local g = (1 - math.exp(-kk * out)) / kk
				local sw = math.min(out / 0.5, 1)
				local flat = Vector3.new(v.X, 0, v.Z) * L.fling * q.kick
				local x = pos + flat * g + Vector3.new(0, math.max(v.Y, 0) * 0.6 * g, 0)
				local ft = math.max(out - 0.1, 0)
				local y = x.Y - L.fall * q.fall * s * (ft * ft / (ft + 0.22))
				local ground = env.groundY + q.rest * s
				local near = math.clamp((y - ground) / (0.7 * s), 0, 1) -- 1 还在空中，0 已经落地
				local ph = q.phase + out * q.beat
				local yaw = q.yaw + q.turn * math.min(out, 1.6)
				local side = Vector3.new(math.cos(yaw), 0, math.sin(yaw))
				-- 落地后停住：摆动按离地高度收掉
				pos = Vector3.new(x.X, math.max(y, ground), x.Z) + side * (math.sin(ph) - math.sin(q.phase)) * L.sway * s * sw * near
					+ Vector3.new(0, math.cos(2 * ph) * 0.12 * s * sw * near, 0)
				local glide = CFrame.Angles(0, yaw, 0) * CFrame.Angles(math.cos(ph) * 0.35 * near, 0, math.cos(ph) * 0.85 * near + 0.1)
				rot = fly:Lerp(glide, math.min(out / 0.4, 1))
			end
			local grow = math.min(age / 0.1, 1)
			local len = q.size * s * grow
			local w, th = len * 0.25, 0.05 * s
			local at = CFrame.new(pos) * (rot - rot.Position)
			for i = 1, 4 do
				local sd = if i <= 2 then 1 else -1
				local X = Vector3.new(sd * math.cos(0.3), math.sin(0.3), 0) -- 两半沿中脉折起，一亮一暗
				local Z = Vector3.zAxis
				local p = q.parts[i]
				if i % 2 == 1 then -- 圆的叶身
					p.Size = Vector3.new(w * 1.25, th, len * 0.7)
					p.CFrame = at * CFrame.fromMatrix(X * (w * 0.4) + Z * (len * 0.15), X, Z:Cross(X), Z)
				else -- 收尖的叶尖
					p.Size = Vector3.new(th * 0.8, w * 0.98, len * 0.62)
					p.CFrame = at * CFrame.fromMatrix(X * (w * 0.49) - Z * (len * 0.23), X:Cross(Z), X, Z)
				end
				p.Transparency = 1 - alpha
			end
			local st = q.parts[5] -- 中脉连着叶柄
			st.Size = Vector3.new(0.04 * s, 0.065 * s, len * 1.12)
			st.CFrame = at * CFrame.new(0, 0, len * 0.14)
			st.Transparency = 1 - alpha
		end
		-- 细风线：沿着同一条螺旋，叶子散开时收掉
		local fade = math.clamp(t / 0.15, 0, 1) * math.clamp((L.born + L.rise_time * 0.75 - t) / 0.25, 0, 1)
		for _, l in lines do
			local pts = {}
			for i = 0, 28 do
				pts[i + 1] = orbit(cf, s, math.clamp(math.min(t / L.born, 1) * (1 - i / 28), 0, 1), t, l[2], l[3], 0)
			end
			l[1](pts, function(i) return L.wind * s * math.sin(math.pi * math.clamp(i / 28, 0.03, 0.97)) end, function() return L.wind_alpha * alpha * fade end)
		end
	end
end
