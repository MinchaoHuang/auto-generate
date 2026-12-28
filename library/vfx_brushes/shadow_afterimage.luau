--[[brush
{"about": "定格残影：角色动的时候隔一阵把整个人的姿势拓一份留在原地，一串人影顺着来路拉开，再拉细成一缕缕往上飘散",
 "fields": {"count": {"default": 7},
            "span": {"default": 0.8},
            "life": {"default": 0.7},
            "spread": {"default": [0, 0, 3]},
            "rise": {"default": 1.2},
            "near": {"default": 0.3},
            "solid": {"default": 0.8},
            "tail": {"default": "deep", "type": "color"}}}
]]
-- count 几个人影；span 从第一个到最后一个隔几秒；life 每个留几秒；spread 最早那个最后滑出去多远，near 最晚那个滑几成（0 就停在角色身上，会挡人）；
-- rise 散的时候往上飘多高；solid 最浓时多不透明；color 刚留下的颜色，tail 散掉时的颜色
return function(env, L)
	local rng = Random.new(L.seed)
	local n = math.max(2, math.ceil(L.count * (0.4 + 0.6 * env.quality)))
	local src = {}
	for _, p in env.character:GetChildren() do
		if p:IsA("BasePart") and p.Name ~= "HumanoidRootPart" then
			table.insert(src, p)
		end
	end
	local ghosts = {}
	for i = 1, n do
		local g = { at = (i - 1) / (n - 1) * L.span, old = 1 - (i - 1) / (n - 1), parts = {}, taken = false }
		for _, p in src do
			table.insert(g.parts, {
				p = env.copy(p, { Material = Enum.Material.SmoothPlastic, Transparency = 1 }), size = p.Size, home = p.CFrame, src = p,
				late = if p.Name:find("Foot") or p.Name:find("Hand") or p.Name == "Head" then -0.03 else rng:NextNumber(0, 0.15) --[[手脚和头先散，不会剩一双鞋]], side = Vector3.new(rng:NextNumber(-1, 1), 0, rng:NextNumber(-1, 1)),
				turn = CFrame.Angles(rng:NextNumber(-0.5, 0.5), rng:NextNumber(-1, 1), rng:NextNumber(-0.5, 0.5)) })
		end
		ghosts[i] = g
	end
	local c1, c2 = env.color(L.color), env.color(L.tail)
	return function(t, alpha, _, s)
		for _, g in ghosts do
			local age = t - g.at
			if age >= 0 and not g.taken then
				g.taken = true
				for _, q in g.parts do
					q.home = q.src.CFrame
				end
			end
			local k = age / L.life
			if k < 0 or k >= 1 or alpha <= 0 then
				for _, q in g.parts do
					q.p.Transparency = 1
				end
			else
				local slide = env.dir(L.spread) * s * (L.near + (1 - L.near) * g.old) * (1 - (1 - math.min(k * 1.4, 1)) ^ 2)
				for _, q in g.parts do
					local d = math.clamp((k - 0.4 - q.late) / 0.45, 0, 1) -- 这一块散到哪了
					q.p.Size = q.size * Vector3.new(1 - 0.9 * d, 1 - 0.25 * d, 1 - 0.9 * d) -- 越散越细，像一缕烟，不像掉下来的胳膊腿
					q.p.CFrame = (CFrame.new(slide + (Vector3.yAxis * L.rise + q.side * 0.5) * s * d * d) * q.home) * CFrame.new():Lerp(q.turn, d)
					q.p.Color = c1:Lerp(c2, k)
					q.p.Transparency = 1 - L.solid * alpha * math.min(age / 0.13, 1) ^ 2 * (1 - 0.2 * k) * (1 - d * d)
				end
			end
		end
	end
end
