--[[brush
{"about": "一股一股往上顶的软烟：每股是一团自己往外翻卷的烟圈加一条细尾巴，芯子亮、边上和底下暗，涨大后各团先后拉长、变淡、飘散。数量和铺开调大、pop 调高就是噗地喷出的蘑菇烟；调扁贴地就是脚边的尘",
 "fields": {"times": {"default": [0]},
            "life": {"default": 0.9},
            "rise": {"default": 2},
            "drift": {"default": 0.5},
            "spread": {"default": 0.4},
            "squash": {"default": 0.8},
            "size": {"default": 0.9},
            "last": {"default": 1},
            "blobs": {"default": 9},
            "pop": {"default": 3},
            "churn": {"default": 2.5},
            "tail": {"default": 0.3},
            "stem": {"default": 0.7},
            "heat": {"default": 0.5},
            "solid": {"default": 0.9},
            "fade": {"default": 0.45},
            "hot": {"default": "core", "type": "color"}}}
]]
-- times 每股在这层开始后第几秒冒出来；life 每股活几秒；rise 冲多高，drift 之后再慢慢飘多高；spread 烟圈半径，squash 上下压扁到几成；size 每团软烟的直径；
-- last 最后一股是第一股的几倍大（越来越气）；blobs 一股几团；pop 冲出来多猛（3 是一股气，12 以上是噗地炸开）；churn 一辈子翻卷多少弧度；tail 几成的团排成尾巴，stem 尾巴比头矮几成；
-- heat 芯子的亮色到寿命几成时褪完；solid 最浓时多不透明；fade 寿命过了几成开始散；color 受光的颜色，color2 边上和底下的暗色，hot 刚喷出来时芯子的颜色
return function(env, L)
	local rng = Random.new(L.seed)
	local n = math.max(5, math.ceil(L.blobs * (0.5 + 0.5 * env.quality)))
	local lit, dark, hot = env.color(L.color), env.color(L.color2 or "deep"), env.color(L.hot)
	local gap = math.huge
	for i = 2, #L.times do gap = math.min(gap, L.times[i] - L.times[i - 1]) end
	local slots = math.min(#L.times, math.ceil(L.life / gap) + 1)
	local base = env.new("Part", { Transparency = 1, Size = Vector3.one * 0.05 })
	local function sprite(z)
		local a0, a1 = env.new("Attachment", { Parent = base }), env.new("Attachment", { Parent = base })
		return { a0 = a0, a1 = a1, b = env.new("Beam", { Parent = base, Attachment0 = a0, Attachment1 = a1, Texture = env.texture.smoke, TextureMode = Enum.TextureMode.Stretch, TextureLength = 1, TextureSpeed = 0,
			FaceCamera = true, Segments = 1, LightInfluence = 0, LightEmission = 0, Enabled = false, ZOffset = z }) }
	end
	local pool = {} -- 同时在空中的几股轮流用；每团两张：后面一张暗的大，前面一张亮的小、偏上
	for i = 1, slots * n do pool[i] = { sprite(0), sprite(0.6) } end
	local function put(sp, at, eye, w, h, ang, color, o)
		sp.b.Enabled = o > 0.01
		if o <= 0.01 then return end
		local side = (CFrame.lookAt(at, eye) * CFrame.Angles(0, 0, ang)).RightVector * w / 2
		sp.a0.WorldPosition, sp.a1.WorldPosition = at - side, at + side
		sp.b.Width0, sp.b.Width1 = h, h
		sp.b.Color, sp.b.Transparency = ColorSequence.new(color), NumberSequence.new(1 - o)
	end
	local puffs = {}
	for i, at in L.times do
		local puff = { at = at, big = if #L.times > 1 then 1 + (L.last - 1) * (i - 1) / (#L.times - 1) else 1, q = {} }
		local tails = math.floor(n * L.tail)
		for j = 1, n do
			local tail = if j > n - tails then (j - n + tails) / tails else 0
			puff.q[j] = { tail = tail, mid = j <= math.max(1, n // 7), th = j * 2.39996 + rng:NextNumber(-0.3, 0.3), phi = j * 1.7 + rng:NextNumber(-0.4, 0.4), r = rng:NextNumber(0.4, 0.6),
				big = rng:NextNumber(0.8, 1.25) * (1 - 0.45 * tail), die = rng:NextNumber(0.62, 1) * (1 - 0.25 * tail), ang = rng:NextNumber(-3, 3), turn = rng:NextNumber(-0.7, 0.7),
				wx = rng:NextNumber(-1, 1), wz = rng:NextNumber(-1, 1), up = rng:NextNumber(0.4, 1.3) }
		end
		puffs[i] = puff
	end
	return function(t, alpha, cf, s)
		for _, o in pool do o[1].b.Enabled, o[2].b.Enabled = false, false end
		local eye = env.eye()
		for i, puff in puffs do
			local age = t - puff.at
			if age >= 0 and not puff.from then puff.from = cf.Position end -- 冒出来那一刻的位置，之后就留在空中
			if age >= 0 and age < L.life then
				local m = puff.big * s
				local tall = (1 + puff.big) / 2 * s
				for j, q in puff.q do
					local k = age / L.life / q.die
					if k < 1 then
						local go = 1 - (1 - math.min(k + 0.02, 1)) ^ L.pop
						local gone = math.max(0, (k - L.fade) / (1 - L.fade))
						local phi = q.phi - L.churn * k -- 里面往上、外面往下翻
						local out = if q.tail > 0 then 0.16 elseif q.mid then 0 else 0.5 + q.r * math.cos(phi)
						local y = if q.tail > 0 then -0.4 elseif q.mid then 0.1 else q.r * 1.5 * math.sin(phi)
						local th = q.th + 0.5 * k
						local wide = L.spread * out * m * (0.2 + 0.8 * go) * (1 + 0.45 * gone)
						local size = L.size * q.big * m * (0.35 + 0.65 * go) * (1 + 0.2 * gone)
						local high = (L.rise * go * (1 - L.stem * q.tail) + L.drift * k * q.up) * tall + L.spread * L.squash * y * m * go
						local at = puff.from + Vector3.new(math.sin(th) * wide + q.wx * 0.5 * gone * m, high, math.cos(th) * wide + q.wz * 0.5 * gone * m)
						local o = alpha * L.solid * (1 - gone) ^ 1.3
						local ang = (q.ang + q.turn * k) * (1 - gone) + math.pi / 2 * gone -- 散的时候竖着拉成烟丝
						local warm = math.clamp(1 - k / L.heat, 0, 1)
						local shade = math.clamp(0.5 + y * 0.6 - 0.3 * q.tail, 0, 1)
						local pair = pool[((i - 1) % slots) * n + j]
						put(pair[1], at - Vector3.new(0, size * 0.1, 0), eye, size * 1.2 * (1 + 0.6 * gone), size * 1.1 * (1 - 0.55 * gone), ang, dark:Lerp(lit, 0.45 * warm), o)
						put(pair[2], at + Vector3.new(0, size * 0.1, 0), eye, size * 0.8 * (1 + 0.6 * gone), size * 0.72 * (1 - 0.55 * gone), ang + 1, dark:Lerp(lit, 0.35 + 0.65 * shade):Lerp(hot, warm * (if q.mid or q.tail > 0 then 0.95 else 0.6)), o * 0.85)
					end
				end
			end
		end
	end
end
