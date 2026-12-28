--[[brush
{"about": "挂点（拳头、脚、武器）快速挥过时拖出的一道沙尘：贴着走过的路线是一条实的沙流，边走边散成翻滚的沙雾，沙粒从里面甩出来、往下掉、落在地上。只有动得快才有沙，慢的时候几乎没有",
 "fields": {"life": {"default": 0.4},
            "width": {"default": 0.9},
            "puffs": {"default": 34},
            "spacing": {"default": 0.33},
            "puff_size": {"default": [0.7, 1.9]},
            "puff_alpha": {"default": 0.75},
            "rough": {"default": 0.3},
            "strands": {"default": 7},
            "spread": {"default": 0.55},
            "sag": {"default": 1.6},
            "min_speed": {"default": 5},
            "grains": {"default": 48},
            "grain_size": {"default": [0.06, 0.15]},
            "gravity": {"default": 16},
            "light": {"default": "core", "type": "color"},
            "core": {"default": "main", "type": "color"},
            "body_alpha": {"default": 0.45},
            "glow": {"default": 0}}}
]]
-- life 沙流拖多少秒；width 沙流多宽；spacing 每走多少 stud 掉一团沙雾；puff_size 沙雾从多大散到多大，rough 沙雾偏离路线多远（边沿多毛）；strands 沙流里几条细沙线，spread 尾巴散开多宽；
-- sag 沙雾每秒往下沉多少；grains 几粒沙；gravity 沙粒掉得多快；min_speed 挂点每秒走多少 stud 才起沙；color 沙的本色，color2 散掉时的暗色，light 沙线和亮沙粒的颜色；core、body_alpha 中间那条实沙流的颜色和浓淡
return function(env, L)
	local rng = Random.new(L.seed)
	local q = 0.45 + 0.55 * env.quality
	local c1, c2, c3 = env.color(L.color), env.color(L.color2 or L.color), env.color(L.light)
	local root = env.new("Part", { Transparency = 1, Size = Vector3.one * 0.05 })
	local seg = if env.quality > 0.5 then 22 else 13
	local body = env.band(seg)
	local threads = {}
	for i = 1, math.ceil(L.strands * q) do
		local a = i * 2.39996
		threads[i] = { side = math.cos(a) * rng:NextNumber(0.4, 1), up = math.sin(a) * rng:NextNumber(0.4, 1), ph = rng:NextNumber(0, 9), life = rng:NextNumber(0.65, 1.15), w = rng:NextNumber(0.6, 1.3), beams = {} }
		for k = 1, seg do
			local a0, a1 = env.new("Attachment", { Parent = root }), env.new("Attachment", { Parent = root })
			threads[i].beams[k] = { a0 = a0, a1 = a1, b = env.new("Beam", { Parent = root, Attachment0 = a0, Attachment1 = a1, FaceCamera = true, Segments = 1, LightInfluence = 0,
				LightEmission = L.glow, Color = ColorSequence.new(c1:Lerp(c3, rng:NextNumber(0.2, 1))), Enabled = false, ZOffset = 0.3 }) }
		end
	end
	local puffs, grains = {}, {}
	local np, ng = math.ceil(L.puffs * q), math.ceil(L.grains * q)
	for i = 1, np do -- 每团沙雾一张朝镜头的烟图，样子只由脱手后多久决定
		local a0, a1 = env.new("Attachment", { Parent = root }), env.new("Attachment", { Parent = root })
		puffs[i] = { at = (i - 0.5) * L.spacing * L.puffs / np, a0 = a0, a1 = a1, big = rng:NextNumber(0.5, 1.35), ang = rng:NextNumber(-3, 3), turn = rng:NextNumber(-1, 1), hold = L.life * 1.7 * rng:NextNumber(0.6, 1.4),
			off = Vector3.new(rng:NextNumber(-1, 1), rng:NextNumber(-1, 1), rng:NextNumber(-1, 1)) * L.rough, dark = rng:NextNumber(0, 0.4),
			b = env.new("Beam", { Parent = root, Attachment0 = a0, Attachment1 = a1, Texture = env.texture.smoke, TextureMode = Enum.TextureMode.Stretch, TextureLength = 1, TextureSpeed = 0,
				FaceCamera = true, Segments = 1, LightInfluence = 0, LightEmission = 0, Enabled = false, ZOffset = 0.2 }) }
	end
	for i = 1, ng do
		local w = L.grain_size[1] + (L.grain_size[2] - L.grain_size[1]) * rng:NextNumber() ^ 1.6
		grains[i] = { at = (i - 0.5 + rng:NextNumber(-0.4, 0.4)) * L.spacing * L.puffs / ng, w = w, v = Vector3.new(rng:NextNumber(-1, 1), rng:NextNumber(-0.5, 1.3), rng:NextNumber(-1, 1)) * 2.4, carry = rng:NextNumber(0.02, 0.13),
			spin = CFrame.Angles(rng:NextNumber(0, 6), rng:NextNumber(0, 6), 0), off = Vector3.new(rng:NextNumber(-1, 1), rng:NextNumber(-1, 1), rng:NextNumber(-1, 1)) * 0.35,
			p = env.new("Part", { Size = Vector3.one * 0.05, Material = Enum.Material.SmoothPlastic, Color = c1:Lerp(if i % 3 == 0 then c2 else c3, rng:NextNumber(0, 0.8)), Transparency = 1 }) }
	end
	local path = {} -- 挂点走过的路：时刻、位置、累计路程
	local function at(when: number): Vector3 -- 按时刻取平滑过的位置
		local n = #path
		if n == 1 or when >= path[n].t then return path[n].p end
		if when <= path[1].t then return path[1].p end
		local i = n - 1
		while path[i].t > when do i -= 1 end
		local a, b = path[i], path[i + 1]
		local z, c = path[i - 1] or a, path[i + 2] or b
		local u = (when - a.t) / (b.t - a.t)
		return 0.5 * (2 * a.p + (b.p - z.p) * u + (2 * z.p - 5 * a.p + 4 * b.p - c.p) * u * u + (3 * a.p - z.p - 3 * b.p + c.p) * u * u * u)
	end
	local function passed(d: number) -- 走到第 d stud 的时刻和那时的速度；还没走到就是 nil
		if path[#path].d < d then return nil end
		local i = 1
		while path[i + 1] and path[i + 1].d < d do i += 1 end
		local a, b = path[i], path[i + 1]
		if not b then return nil end
		local when = a.t + (b.t - a.t) * (d - a.d) / math.max(b.d - a.d, 1e-4)
		return when, (b.p - a.p) / (b.t - a.t)
	end
	return function(t, alpha, cf, s)
		if #path == 0 or t > path[#path].t then
			local last = path[#path]
			table.insert(path, { t = t, p = cf.Position, d = if last then last.d + (cf.Position - last.p).Magnitude / s else 0 })
		end
		local eye = env.eye()
		local function speedy(when: number): number -- 0 慢 1 快：慢的时候不起沙
			return math.clamp(((at(when) - at(when - 0.034)).Magnitude / 0.034 / s - L.min_speed) / 12, 0, 1)
		end
		local span = math.min(L.life, t)
		local pts, fast = {}, {}
		for i = 0, seg do
			local age = span * i / seg
			pts[i + 1] = at(t - age) - Vector3.yAxis * (L.sag * 0.6 * s * age * age)
			fast[i] = speedy(t - age)
		end
		body(pts, function(i) -- i 从 1 到 seg+1
			local u = (i - 1) / seg
			return L.width * s * (0.6 + 0.4 * math.min(u * 8, 1)) * (1 - u) ^ 0.7 * (0.35 + 0.65 * fast[i - 1])
		end, function(i)
			return alpha * L.body_alpha * math.min((1 - (i - 1) / seg) * 2.2, 1) * fast[i - 1]
		end)
		for _, h in threads do
			local prev, po = nil :: any, 0
			for i = 0, seg do
				local u = i / seg
				local p = pts[i + 1]
				local along = (pts[math.max(i, 1)] - pts[math.min(i + 2, seg + 1)])
				along = if along.Magnitude > 1e-3 then along.Unit else Vector3.zAxis
				local side = along:Cross(Vector3.yAxis)
				side = if side.Magnitude > 1e-2 then side.Unit else Vector3.xAxis
				local wide = L.spread * s * (0.5 + 0.6 * u)
				local wav = math.sin(u * 9 + h.ph + t * 6) * 0.18 * u
				local here = p + side * ((h.side + wav) * wide) + side:Cross(along) * ((h.up + wav) * wide)
				local o = alpha * 0.8 * math.clamp(1 - u / h.life, 0, 1) ^ 0.6 * fast[i]
				if prev then
					local g = h.beams[i]
					g.b.Enabled = math.max(o, po) > 0.03 and (here - prev).Magnitude > 1e-3
					if g.b.Enabled then
						g.a0.WorldPosition, g.a1.WorldPosition = prev, here
						local w = 0.055 * h.w * s
						g.b.Width0, g.b.Width1 = w * (1 - (i - 1) / seg * 0.6), w * (1 - u * 0.6)
						g.b.Transparency = NumberSequence.new(1 - po, 1 - o)
					end
				end
				prev, po = here, o
			end
		end
		for _, f in puffs do
			local born, v = passed(f.at)
			local k = if born then (t - born) / f.hold else -1
			local o = if k >= 0 and k < 1 then alpha * L.puff_alpha * (1 - k) ^ 1.1 * speedy(born) else 0
			f.b.Enabled = o > 0.01
			if o > 0.01 then
				local grow = 1 - (1 - k) ^ 2.5
				local size = (L.puff_size[1] + (L.puff_size[2] - L.puff_size[1]) * grow) * f.big * s
				local p = at(born) + f.off * s + v.Unit * (0.4 * grow * s) - Vector3.yAxis * (L.sag * 0.6 * (t - born) ^ 2 * s)
				local look = CFrame.lookAt(p, eye) * CFrame.Angles(0, 0, f.ang + f.turn * k)
				f.a0.WorldPosition, f.a1.WorldPosition = p - look.RightVector * size / 2, p + look.RightVector * size / 2
				f.b.Width0, f.b.Width1 = size, size
				f.b.Color = ColorSequence.new(c1:Lerp(c2, math.min(k * 0.6 + f.dark, 1)))
				f.b.Transparency = NumberSequence.new(1 - o)
			end
		end
		for _, g in grains do
			local born, v = passed(g.at)
			g.p.Transparency = 1
			if born and t >= born and speedy(born) > 0.15 then
				local age = t - born
				local from, v0, G = at(born) + g.off * s, v * g.carry + g.v * s, L.gravity * s
				local drop = from.Y - env.groundY - 0.03 * s
				local land = (v0.Y + math.sqrt(v0.Y * v0.Y + 2 * G * math.max(drop, 0))) / G
				local a = math.min(age, land)
				local p = from + v0 * a - Vector3.yAxis * (G * a * a / 2)
				local w = g.w * s * math.min((eye - p).Magnitude / (13 * s), 1) -- 飞到镜头前的缩小，不然像砖块
				if age < land then
					local vel = v0 - Vector3.yAxis * (G * a)
					g.p.Size = Vector3.new(w, w, w * (1 + math.min(vel.Magnitude / s * 0.08, 1.5)))
					g.p.CFrame = CFrame.lookAt(p, p + vel) * CFrame.Angles(0, 0, g.v.X)
				else
					g.p.Size = Vector3.new(w * 1.2, 0.04 * s, w * 1.2)
					g.p.CFrame = CFrame.new(p) * CFrame.Angles(0, g.v.X * 3, 0)
				end
				g.p.Transparency = 1 - alpha
			end
		end
	end
end
