--[[brush
{"about": "眼睛被晃花后的残影光斑：几个又软又透的圆光斑浮在挂点（头）的两侧和上方，少数大而淡、其余小而亮，各占一个方位慢慢晃，这个化掉那个又浮出来，随时间变暗、变小、变少。永远正对镜头，不会挡住脸",
 "fields": {"count": {"default": 6},
            "radius": {"default": [1.4, 2.1]},
            "arc": {"default": [-15, 195]},
            "small": {"default": 0.46},
            "big": {"default": 0.98},
            "small_alpha": {"default": 0.95},
            "big_alpha": {"default": 0.5},
            "life": {"default": 1},
            "sway": {"default": 9},
            "rise": {"default": 0.3},
            "amount": {"default": 1, "keys": true},
            "edge": {"default": [255, 212, 145], "type": "color"}}}
]]
-- count 同时有几个；radius 离挂点多远；arc 画面上占哪段弧（度，0 在画面右边，90 在正上方）；small、big 小的和大的光斑半径（三个里一个大的），
-- small_alpha、big_alpha 它们正中多不透明；life 每个活几秒；sway 左右晃多少度；rise 一生里往外飘多远；
-- amount 1–0 还剩几成（关键帧）：同时管个数、大小和亮度；color 正中，edge 边上的残影色
return function(env, L)
	local rng = Random.new(L.seed)
	local n = math.max(4, math.ceil(L.count * (0.7 + 0.3 * env.quality)))
	local m = if env.quality > 0.5 then 13 else 9
	local white, edge = env.color(L.color), env.color(L.edge)
	local step = if n % 3 == 0 then (if n % 2 == 0 then 5 else 2) else 3
	while step < n and (n % step == 0) do
		step += 1
	end
	local spots = {}
	for i = 1, n do
		local q = { discs = {}, lives = {}, phase = (i * 0.618) % 1, slot = ((i - 1) * step % n + 0.5) / n, big = i % 3 == 1 }
		-- 很多层很淡的圆片，每层只多一点点，叠出平滑的软边
		local before, peak = 0, if q.big then L.big_alpha else L.small_alpha
		for d = 1, m do
			local x = d / m
			local want = peak * x * x * (3 - 2 * x)
			q.discs[d] = { size = 1 - (d - 1) / m, a = 1 - (1 - want) / (1 - before), p = env.new("Part", { Shape = Enum.PartType.Cylinder, Material = Enum.Material.Neon, Color = edge:Lerp(white, math.min(1, x * 1.15)), Transparency = 1 }) }
			before = want
		end
		for j = 0, math.ceil(L.dur / L.life) + 1 do
			q.lives[j] = { r = rng:NextNumber(L.radius[1], L.radius[2]), size = rng:NextNumber(0.8, 1.15), wob = rng:NextNumber(0, 6.28) }
		end
		spots[i] = q
	end
	return function(t, alpha, cf, s)
		local c, eye = cf.Position, env.eye()
		local amount = math.clamp(env.sample(L.amount, t), 0, 1)
		local view = CFrame.lookAt(c, eye)
		for i, q in spots do
			local x = t / L.life + q.phase
			local j = math.floor(x)
			local k = x - j
			local v = q.lives[j]
			local show = math.clamp(k / 0.2, 0, 1) * math.clamp((1 - k) / 0.35, 0, 1) * math.clamp(amount * n - i + 1, 0, 1) * (0.5 + 0.5 * amount) * alpha
			show *= math.clamp(t / 0.15, 0, 1) * (0.9 + 0.1 * math.sin(t * 9 + v.wob))
			local ang = math.rad(L.arc[1] + (L.arc[2] - L.arc[1]) * q.slot + L.sway * math.sin(t * 2.2 + v.wob))
			local far = (v.r + L.rise * k) * s
			-- lookAt 的 RightVector 在画面上朝左
			local p = c - view.RightVector * math.cos(ang) * far + view.UpVector * math.sin(ang) * far
			local r = (if q.big then L.big else L.small) * v.size * s * (0.6 + 0.4 * amount) * (0.8 + 0.3 * k)
			local face = CFrame.lookAt(p, eye)
			for d, e in q.discs do
				e.p.Size = Vector3.new(0.02, r * 2 * e.size, r * 2 * e.size)
				e.p.CFrame = (face + face.LookVector * 0.01 * d * s) * CFrame.Angles(0, math.pi / 2, 0)
				e.p.Transparency = if show > 0.02 then 1 - e.a * show else 1
			end
		end
	end
end
