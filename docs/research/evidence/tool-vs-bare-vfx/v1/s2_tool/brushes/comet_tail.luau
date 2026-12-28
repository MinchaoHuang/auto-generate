--[[brush
{"about": "彗星尾巴：挂点（脚、手、武器）快速划过时，后面拖出一条头圆尾尖、往后流的光尾，分出几缕细丝，尾里撒满四角星；停止喷出后光尾从头到尾收掉，星星留在空中，一颗颗闪着往下飘、先后熄灭",
 "fields": {"emit": {"default": 0.4},
            "life": {"default": 0.36},
            "stream": {"default": [0, 0, -14]},
            "drag": {"default": 2.2},
            "lead": {"default": [0, 0, 0]},
            "straight": {"default": 0.5},
            "width": {"default": 1.3, "keys": true},
            "strands": {"default": 4},
            "fan": {"default": 0.8},
            "stars": {"default": 34},
            "star_size": {"default": [0.35, 0.9]},
            "spread": {"default": 0.75},
            "push": {"default": [0.2, 1.1]},
            "sink": {"default": 0.5},
            "drift": {"default": 0.5},
            "linger": {"default": [1.0, 1.9]},
            "head_star": {"default": 1.6},
            "star_color": {"default": "main", "type": "color"},
            "star_core": {"default": "core", "type": "color"},
            "core": {"default": "core", "type": "color"},
            "glow": {"default": 0.4}}}
]]
-- emit 喷多少秒；life 光尾里一点从脱手到散掉多少秒（越大尾巴越长）；stream [左, 上, 前] 尾巴往哪边流（每秒）；drag 流多快停下来；
-- straight 0 时尾巴沿挂点走过的路弯，1 时笔直拖在挂点后面；
-- lead 头部比挂点靠前多少；push 星星跟着流出去的路程是光尾的几倍 [最少, 最多]；fan 细丝在尾端散开多远；linger 每颗星活多久（从脱手算起，秒，[短, 长]）；head_star 头上那颗大星的大小，0 不画
return function(env, L)
	local rng = Random.new(L.seed)
	local q = 0.5 + 0.5 * env.quality
	local flow = env.dir(L.stream)
	local lead = env.dir(L.lead)
	local N = 16
	local body = env.band(N)
	local wisps = {}
	for i = 1, math.ceil(L.strands * q) do
		local a = (i - 0.5) / math.ceil(L.strands * q) * 2 * math.pi
		wisps[i] = { fn = env.band(N, true), y = math.sin(a) * L.fan, x = math.cos(a) * L.fan, ph = rng:NextNumber(0, 6), len = rng:NextNumber(0.85, 1.25) }
	end

	-- 四角星：两根压扁拉长的椭球交叉，中间一粒亮芯
	local cMain, cCore = env.color(L.star_color), env.color(L.star_core)
	local function ball(color: Color3)
		local p = env.new("Part", { Material = Enum.Material.Neon, Transparency = 1, Color = color })
		env.new("SpecialMesh", { MeshType = Enum.MeshType.Sphere, Parent = p })
		return p
	end
	local function star(color: Color3)
		return { ball(color), ball(color), ball(cCore) }
	end
	local function place(st, pos: Vector3, size: number, turn: number, op: number)
		if op < 0.02 or size < 0.01 then
			for _, p in st do
				p.Transparency = 1
			end
			return
		end
		local face = CFrame.lookAt(pos, env.eye()) * CFrame.Angles(0, 0, turn)
		local thin = size * 0.1
		st[1].Size, st[1].CFrame = Vector3.new(thin, size * 1.25, thin * 0.6), face
		st[2].Size, st[2].CFrame = Vector3.new(size * 0.85, thin, thin * 0.6), face
		st[3].Size, st[3].CFrame = Vector3.one * thin * 1.7, face
		for _, p in st do
			p.Transparency = 1 - op
		end
	end

	local list = {}
	local n = math.ceil(L.stars * q)
	for i = 1, n do
		local r, a = math.sqrt(rng:NextNumber()), rng:NextNumber(0, 2 * math.pi)
		local mix = if i % 3 == 0 then 0.55 else rng:NextNumber(0, 0.25)
		list[i] = {
			parts = star(cMain:Lerp(cCore, mix)),
			t0 = (i - rng:NextNumber()) / n * L.emit,
			off = Vector3.new(math.cos(a), math.sin(a), rng:NextNumber(-0.6, 0.6)) * r * L.spread,
			go = Vector3.new(math.cos(a), math.sin(a) * 0.6, rng:NextNumber(-1, 1)) * L.drift,
			push = rng:NextNumber(L.push[1], L.push[2]),
			size = L.star_size[1] + (L.star_size[2] - L.star_size[1]) * rng:NextNumber() ^ 1.8,
			life = L.linger[1] + (L.linger[2] - L.linger[1]) * rng:NextNumber(),
			ph = rng:NextNumber(0, 6.28), hz = rng:NextNumber(5, 9), turn = rng:NextNumber(-0.35, 0.35),
		}
	end
	local head = if L.head_star > 0 then star(cMain:Lerp(cCore, 0.35)) else nil

	local ts, ps = {}, {} -- 挂点走过的路
	local function path(t: number): Vector3
		if t <= ts[1] then
			return ps[1]
		end
		for i = #ts, 2, -1 do
			if t >= ts[i - 1] then
				return ps[i - 1]:Lerp(ps[i], math.clamp((t - ts[i - 1]) / (ts[i] - ts[i - 1]), 0, 1))
			end
		end
		return ps[1]
	end
	local function shed(t0: number, t: number): Vector3 -- t0 脱手的一点，此刻的起点在哪
		return path(t0):Lerp(path(math.min(t, L.emit)), L.straight)
	end
	local function carried(age: number): Vector3 -- 脱手后往后流了多远
		return flow * ((1 - math.exp(-L.drag * age)) / L.drag)
	end

	return function(t, alpha, cf, s)
		if #ts == 0 or t > ts[#ts] + 1e-4 then
			table.insert(ts, t)
			table.insert(ps, cf.Position + lead * s)
		end
		local a0, a1 = math.max(0, t - L.emit), math.min(L.life, t)
		local fade = math.clamp(1 - a0 / L.life, 0, 1)
		local W = env.sample(L.width, t) * s
		local live = a1 - a0 > 0.005 and fade > 0
		-- 光尾
		local pts = {}
		for i = 0, N do
			local age = a0 + math.max(a1 - a0, 0.001) * i / N
			pts[i + 1] = shed(t - age, t) + carried(age) * s
		end
		local axis = pts[1] - pts[N + 1]
		axis = if axis.Magnitude > 1e-3 then axis.Unit else flow.Unit
		local side = axis:Cross(Vector3.yAxis)
		side = if side.Magnitude > 1e-3 then side.Unit else Vector3.xAxis
		local up = side:Cross(axis)
		local function wide(i)
			local u = (i - 1) / N
			return W * math.min(1, 0.35 + u * 7) * math.max(1 - u, 0) ^ 0.75 * (0.3 + 0.7 * fade)
		end
		local function dense(i)
			local u = (i - 1) / N
			return if live then alpha * fade * math.max(1 - u, 0) ^ 0.7 else 0
		end
		body(pts, wide, dense)
		local open = math.min(1, (pts[1] - pts[N + 1]).Magnitude / (4 * s)) -- 尾巴还短时细丝先并着
		for _, w in wisps do
			local line = {}
			for i = 0, N do
				local u = i / N
				local wave = math.sin(u * 5 - t * 14 + w.ph) * 0.12 * u
				line[i + 1] = pts[i + 1] + (side * (w.x * open * u ^ 1.2 + wave) + up * (w.y * open * u ^ 1.2 + wave)) * s - axis * (u * (w.len - 1) * 2 * s)
			end
			w.fn(line, function(i) return 0.16 * s * (1 - (i - 1) / N * 0.7) end, function(i)
				local u = (i - 1) / N
				return if live then alpha * fade * math.min(1, u * 5) * (1 - u) ^ 0.5 * 0.9 else 0
			end)
		end
		-- 星星：跟着光尾往后流，慢下来以后飘着往下落
		for _, k in list do
			local age = t - k.t0
			if age < 0 then
				place(k.parts, cf.Position, 0, 0, 0)
			else
				local rest = math.max(age - 0.25, 0)
				local spread = math.min(1, 0.25 + age * 4)
				local pos = shed(k.t0, t) + (carried(age) * k.push + k.off * spread + k.go * rest - Vector3.yAxis * (L.sink * rest)) * s
				pos = Vector3.new(pos.X, math.max(pos.Y, env.groundY + 0.15 * s), pos.Z)
				local left = math.clamp((k.life - age) / 0.45, 0, 1)
				local tw = 0.75 + 0.25 * math.sin(age * k.hz + k.ph)
				place(k.parts, pos, k.size * s * math.min(1, age / 0.05) * tw * (0.35 + 0.65 * left), k.turn, alpha * math.min(1, left * 1.6))
			end
		end
		if head then
			local on = if t < L.emit then math.min(1, t / 0.06) else math.max(0, 1 - (t - L.emit) / 0.1)
			place(head, cf.Position + lead * s, L.head_star * s * on * (0.92 + 0.08 * math.sin(t * 40)), 0.2, alpha * on)
		end
	end
end
