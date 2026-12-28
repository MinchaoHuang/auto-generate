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
            "small": {"default": 0.5},
            "shrink": {"default": 0.75},
            "burst": {"default": 0},
            "burst_at": {"default": 0},
            "burst_reach": {"default": [1.5, 3.5]},
            "burst_height": {"default": [0.8, 2.6]},
            "drift": {"default": [0, 0, 0]},
            "rest": {"default": [0.15, 0.7]},
            "wind": {"default": 0.5},
            "shade": {"default": "deep", "type": "color"},
            "wind_alpha": {"default": 0.3},
            "air": {"default": [205, 240, 170], "type": "color"}}}
]]
-- path 卷风中心走的路线（关键帧，相对 pos）；born 叶子在几秒里先后离地；rise_time 每片从地面转到顶用几秒；radius [底, 顶]；height 升多高；
-- turns 整串绕几圈；spin 每秒转几圈；tilt 整个螺旋 [前, 左] 倾斜几度；fling 到顶后保留多少甩出去的速度；fall 每秒落多少 stud；sway 左右摆多宽；
-- small 几成叶子是小叶（取 size 的小头，零件少）；shrink 散开后缩到几成；burst 另有几片在 burst_at 秒从地面一下炸开，burst_reach 炸多远，burst_height 炸多高，
-- drift 炸开时整体再往哪边带 [左, 上, 前]；rest 每片落地后躺几秒再各自淡掉；wind 陪着叶子的软风带最宽处多宽（0 不画，中间宽两头尖），air 是它的颜色；color 到 color2 是叶子颜色的范围，shade 叶子背光那半边和叶柄往哪种颜色压
return function(env, L)
	local rng = Random.new(L.seed)
	local function less(k) return if k <= 0 then 0 else math.ceil(k * (0.2 + 0.8 * env.quality)) end
	local n, nb = less(L.count), less(L.burst)
	local c1, c2, dark = env.color(L.color), env.color(L.color2), env.color(L.shade)
	local function part(class, c)
		return env.new(class, { Color = c, Material = Enum.Material.SmoothPlastic, Transparency = 1 })
	end
	local function oval(c)
		local p = part("Part", c)
		env.new("SpecialMesh", { MeshType = Enum.MeshType.Sphere, Parent = p })
		return p
	end
	local leaves = {}
	for i = 1, n + nb do
		local burst = i > n
		local tiny = burst and i % 3 ~= 0 or (not burst and (i * 0.618034) % 1 < L.small)
		local c = c1:Lerp(c2, rng:NextNumber())
		local d = c:Lerp(dark, 0.55)
		local mix = if tiny then rng:NextNumber(0, 0.3) else rng:NextNumber(0.65, 1)
		local a = i * 2.39996 + rng:NextNumber(-0.3, 0.3)
		leaves[i] = {
			k = if burst then 0 else (i - 1) / math.max(n - 1, 1), burst = burst, tiny = tiny,
			ovals = { oval(c), oval(d) }, tips = if tiny then {} else { part("WedgePart", c), part("WedgePart", d) }, stem = part("Part", c:Lerp(dark, 0.8)),
			size = L.size[1] + (L.size[2] - L.size[1]) * mix,
			dr = rng:NextNumber(-0.35, 0.35), dy = rng:NextNumber(-0.7, 0.7), da = rng:NextNumber(-0.12, 0.12),
			roll = rng:NextNumber(0, 6.28), rate = rng:NextNumber(5, 9), phase = rng:NextNumber(0, 6.28), beat = rng:NextNumber(3.2, 4.6),
			yaw = rng:NextNumber(0, 6.28), turn = rng:NextNumber(-1.4, 1.4), fall = rng:NextNumber(0.75, 1.35), kick = rng:NextNumber(0.5, 1.4), rest = rng:NextNumber(0.03, 0.09),
			out = Vector3.new(math.cos(a), 0, math.sin(a)), reach = rng:NextNumber(L.burst_reach[1], L.burst_reach[2]), high = rng:NextNumber(L.burst_height[1], L.burst_height[2]),
			stay = rng:NextNumber(L.rest[1], L.rest[2]) }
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
	-- 风带：弯的 Beam 一节节首尾相切接起来，不会有折角；宽的淡、窄的亮叠成软边
	local bands, holder = {}, nil
	local SEG = if env.quality < 0.7 then 10 else 16
	if L.wind > 0 and n > 0 then
		holder = env.new("Part", { Transparency = 1, Size = Vector3.one * 0.05 })
		local kinds = if env.quality < 0.7 then { { 1, 0.5, 0, 0 }, { 0.4, 0.9, 0, 0 } } else { { 1, 0.35, 0, 0 }, { 0.62, 0.45, 0, 0 }, { 0.26, 0.8, 0, 0 }, { 0.2, 0.7, 0.55, 0.45 } }
		for j, q in kinds do
			local b = { q = q, at = {}, beams = {} }
			for i = 0, SEG do b.at[i] = env.new("Attachment", { Parent = holder }) end
			for i = 1, SEG do
				b.beams[i] = env.new("Beam", { Parent = holder, Attachment0 = b.at[i - 1], Attachment1 = b.at[i], FaceCamera = true, Segments = 8, Color = ColorSequence.new(env.color(L.air)),
					LightEmission = 0.15, LightInfluence = 0.3, ZOffset = j * 0.01, Enabled = false })
			end
			bands[j] = b
		end
	end
	local UP = Vector3.yAxis
	return function(t, alpha, cf, s)
		for _, q in leaves do
			local from = if q.burst then L.burst_at else q.k * L.born
			local age = t - from
			local out = if q.burst then age else age - L.rise_time
			local pos, rot, v, side0, up0, kk
			local shown = alpha
			local te = math.min(t, from + L.rise_time)
			if q.burst then
				local p = env.sample(L.path, L.burst_at)
				kk = 5
				pos = cf * (env.vec({ p[1], 0.15, p[3] }) + q.out * 0.5 * s)
				side0 = ((cf.Rotation * q.out) * q.reach + env.dir({ L.drift[1], 0, L.drift[3] })) * kk * s
				up0 = (q.high + L.drift[2]) * kk * s
				v = side0 + Vector3.yAxis * up0
			else
				kk = 2.6
				pos = orbit(cf, s, q.k, te, q.dr, q.dy, q.da)
				v = (pos - orbit(cf, s, q.k, te - 0.02, q.dr, q.dy, q.da)) / 0.02
				side0 = Vector3.new(v.X, 0, v.Z) * L.fling * q.kick
				up0 = math.max(v.Y, 0) * 0.6
			end
			local dir = if v.Magnitude > 0.1 then v.Unit else UP:Cross(cf.LookVector)
			local spin = if q.burst then t else te
			local fly = CFrame.lookAt(Vector3.zero, dir, UP) * CFrame.Angles(0.5 * math.sin(q.phase + spin * 6), 0.6 * math.sin(q.yaw + spin * 5), q.roll + spin * q.rate)
			rot = fly
			if age <= 0 then shown = 0 end
			if out > 0 then
				local g = (1 - math.exp(-kk * out)) / kk
				-- 算好哪一刻落地，躺一会儿各自淡掉
				local h = math.max(pos.Y + up0 / kk - env.groundY, 0) / (L.fall * q.fall * s)
				local land = 0.1 + (h + math.sqrt(h * h + 0.88 * h)) / 2
				shown *= math.clamp(1 - (out - land - q.stay) / 0.35, 0, 1)
				local sw = math.min(out / 0.5, 1)
				local x = pos + side0 * g + Vector3.new(0, up0 * g, 0)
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
				local glide = CFrame.Angles(0, yaw, 0) * CFrame.Angles(math.cos(ph) * 0.35 * near, 0, (math.cos(ph) * 0.6 + 0.45) * near + 0.1)
				rot = fly:Lerp(glide, math.min(out / 0.4, 1))
			end
			local len = q.size * s * math.clamp(age / 0.1, 0.05, 1) * (1 - (1 - L.shrink) * math.clamp(out / 0.5, 0, 1))
			local w, th = len * 0.25, 0.028 * s
			local at = CFrame.new(pos) * (rot - rot.Position)
			for i = 1, 2 do
				local sd = if i == 1 then 1 else -1
				local X = Vector3.new(sd * math.cos(0.36), math.sin(0.36), 0) -- 两半沿中脉折起，一亮一暗
				local Z = Vector3.zAxis
				local p, tip = q.ovals[i], q.tips[i]
				if tip then
					p.Size = Vector3.new(w * 1.25, th, len * 0.7)
					p.CFrame = at * CFrame.fromMatrix(X * (w * 0.4) + Z * (len * 0.15), X, Z:Cross(X), Z)
					tip.Size = Vector3.new(th * 0.8, w * 0.98, len * 0.62)
					tip.CFrame = at * CFrame.fromMatrix(X * (w * 0.49) - Z * (len * 0.23), X:Cross(Z), X, Z)
					tip.Transparency = 1 - shown
				else -- 小叶：两片椭圆斜着在叶尖合拢
					local Z2 = (Z + X * 0.2).Unit
					local X2 = (X - Z * 0.2).Unit
					p.Size = Vector3.new(w * 1.15, th, len)
					p.CFrame = at * CFrame.fromMatrix(X * (w * 0.38), X2, Z2:Cross(X2), Z2)
				end
				p.Transparency = 1 - shown
			end
			q.stem.Size = Vector3.new(0.035 * s, 0.036 * s, len * 1.05)
			q.stem.CFrame = at * CFrame.new(0, 0, len * 0.16)
			q.stem.Transparency = 1 - shown
		end
		if holder then
			local fade = math.clamp(t / 0.12, 0, 1) * math.clamp((L.born + L.rise_time * 0.8 - t) / 0.4, 0, 1) ^ 0.8
			local reach = math.clamp(t / (L.born * 0.7), 0.05, 1)
			for _, b in bands do
				local function at(u) return orbit(cf, s, math.clamp(reach * (1 - u), 0, 1), t, b.q[3], b.q[4], 0) end
				local function shape(u)
					local e = math.sin(math.pi * math.clamp(u, 0, 1))
					return e ^ 1.1 * (0.75 + 0.25 * math.sin(u * 11 - t * 9)), e ^ 0.8
				end
				local pts, tan = {}, {}
				for i = 0, SEG do
					local u = i / SEG
					pts[i] = at(u)
					local d = at(math.min(u + 0.004, 1)) - at(math.max(u - 0.004, 0))
					tan[i] = if d.Magnitude > 1e-4 then d.Unit else Vector3.xAxis
				end
				for i = 0, SEG do
					local up = if math.abs(tan[i].Y) > 0.98 then Vector3.zAxis else UP
					local z = tan[i]:Cross(up).Unit
					b.at[i].WorldCFrame = CFrame.fromMatrix(pts[i], tan[i], z:Cross(tan[i]), z)
				end
				for i, beam in b.beams do
					local w0, o0 = shape((i - 1) / SEG)
					local w1, o1 = shape(i / SEG)
					local d = (pts[i] - pts[i - 1]).Magnitude * 0.35
					local o = L.wind_alpha * b.q[2] * alpha * fade
					beam.Enabled = o * math.max(o0, o1) > 0.01
					beam.CurveSize0, beam.CurveSize1 = d, d
					beam.Width0, beam.Width1 = L.wind * b.q[1] * w0 * s, L.wind * b.q[1] * w1 * s
					beam.Transparency = NumberSequence.new(1 - o * o0, 1 - o * o1)
				end
			end
		end
	end
end
