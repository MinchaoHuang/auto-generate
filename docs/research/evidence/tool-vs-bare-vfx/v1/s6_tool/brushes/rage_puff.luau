--[[brush
{"about": "卡通怒气：从挂点一股一股往上顶的云团，一个大芯子外面鼓满小包，前头大、后头拖着小尾巴，翻滚着涨大再化掉；化的时候从柄到顶一个包一个包收进芯子里缩没；铺开和数量调大就是噗地喷出的一大团蘑菇云，调小贴地就是脚边的小尘团",
 "fields": {"times": {"default": [0]},
            "life": {"default": 0.8},
            "rise": {"default": 2},
            "spread": {"default": 0.35},
            "squash": {"default": 0.8},
            "size": {"default": 0.5},
            "last": {"default": 1},
            "blobs": {"default": 9},
            "pop": {"default": 3},
            "stream": {"default": 0.3},
            "stem": {"default": 0.5},
            "sway": {"default": 0.15},
            "shade": {"default": "deep", "type": "color"}}}
]]
-- times 每股在这层开始后第几秒冒出来；life 每股活几秒；rise 升多高；spread 云团半径，squash 上下压扁到几成；size 外面小包的直径；
-- last 最后一股是第一股的几倍大（中间渐变，越来越气）；blobs 一股几个包；pop 冲出来多猛（3 是一股气，7 以上是噗地炸开）；stream 尾巴比头晚多久（占 life 的几成）；
-- stem 尾巴最后比头矮几成（越大拖得越长）；sway 边升边摆多少。color 刚冒出来的颜色，color2 化掉时的颜色，shade 云底背光的颜色
return function(env, L)
	local rng = Random.new(L.seed)
	local n = math.max(5, math.ceil(L.blobs * (0.55 + 0.45 * env.quality)))
	local c1, c2, c3 = env.color(L.color), env.color(L.color2 or L.color), env.color(L.shade)
	local gap = math.huge
	for i = 2, #L.times do gap = math.min(gap, L.times[i] - L.times[i - 1]) end
	local slots = math.min(#L.times, math.ceil(L.life * (1 + L.stream) / gap) + 1)
	local pool = {} -- 同时在空中的几股轮流用
	for i = 1, slots * n do
		pool[i] = env.new("Part", { Shape = Enum.PartType.Ball, Material = Enum.Material.SmoothPlastic, Transparency = 1, Size = Vector3.one * 0.05, CastShadow = false })
	end
	local puffs = {}
	for i, at in L.times do
		local puff = { at = at, big = if #L.times > 1 then 1 + (L.last - 1) * (i - 1) / (#L.times - 1) else 1, phase = rng:NextNumber(0, 6), side = rng:NextNumber(0, 6), q = {} }
		for j = 1, n do
			local u = if j == 1 then 0.2 else (j - 1.5) / (n - 1)
			local tail = math.max(0, (u - 0.72) / 0.28) -- 前七成的包鼓成云头，其余排成下面的细柄
			local y = if tail > 0 then -0.6 elseif j == 1 then 0 else 1 - 1.75 * u / 0.72
			local out = if tail > 0 then rng:NextNumber(0.1, 0.28) elseif j == 1 then 0 else math.sqrt(1 - y * y) * rng:NextNumber(0.85, 1.12)
			puff.q[j] = { u = u, tail = tail, y = y, out = out, th = j * 2.39996 + rng:NextNumber(-0.25, 0.25),
				big = if j == 1 then L.spread * 1.9 * L.squash + L.size * 0.4 else L.size * rng:NextNumber(0.75, 1.25) * (1 - 0.4 * tail),
				die = if j == 1 then 0.84 elseif tail > 0 then rng:NextNumber(0.62, 0.72) else 0.8 + 0.1 * y + rng:NextNumber(-0.08, 0.1),
				tone = rng:NextNumber(-0.12, 0.12), roll = rng:NextNumber(0.3, 0.9), beat = rng:NextNumber(0, 6) }
		end
		puffs[i] = puff
	end
	return function(t, alpha, cf, s)
		for _, p in pool do p.Transparency = 1 end
		for i, puff in puffs do
			local age = t - puff.at
			if age >= 0 and not puff.from then puff.from = cf.Position end -- 冒出来那一刻的位置，之后就留在空中
			if age >= 0 and age < L.life * (1 + L.stream) then
				local m = puff.big * s
				for j, q in puff.q do
					local k = (age / L.life - q.u * L.stream) / q.die
					if k > 0 and k < 1 then
						local gone = math.max(0, (k - 0.55) / 0.45)
						local go = 1 - (1 - k) ^ L.pop
						local size = q.big * m * (0.4 + 0.6 * go) * (1 + 0.08 * math.sin(q.beat + k * 9)) * (1 - gone * gone)
						local th = q.th + q.roll * k
						local out = L.spread * q.out * m * (0.3 + 0.7 * go) * (1 - 0.55 * gone)
						local bend = math.sin(puff.phase + k * 4 - q.u * 1.5) * L.sway * m * go
						local y = (L.rise * (go + 0.18 * k) * (1 - L.stem * q.tail) + L.spread * L.squash * q.y * go) * m
						local low = math.clamp(0.25 - q.y * 0.5, 0, 0.6)
						local p = pool[((i - 1) % slots) * n + j]
						p.Size = Vector3.one * size
						p.CFrame = CFrame.new(puff.from + Vector3.new(math.sin(th) * out + math.cos(puff.side) * bend, y, math.cos(th) * out + math.sin(puff.side) * bend))
						p.Color = c1:Lerp(c2, math.clamp(k + q.tone, 0, 1)):Lerp(c3, low)
						p.Transparency = 1 - math.min(1, alpha * 1.5)
					end
				end
			end
		end
	end
end
