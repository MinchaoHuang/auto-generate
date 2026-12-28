--[[brush
{"about": "暗影残影：角色动的时候隔一阵把整个人的剪影留在原地，一整片平涂的影子（没有关节缝和高光），越早的越淡；随即每个部位各化成一团烟，先还拼成人形，再往上飘散",
 "fields": {"count": {"default": 5},
            "span": {"default": 0.6},
            "life": {"default": 0.75},
            "spread": {"default": [0, 0, 3]},
            "near": {"default": 0.3},
            "solid": {"default": 0.8},
            "tail": {"default": "deep", "type": "color"},
            "smoke": {"default": 22},
            "smoke_size": {"default": [1.1, 1.9]},
            "smoke_alpha": {"default": 0.6},
            "rise": {"default": 1.4}}}
]]
-- count 几个影子；span 从第一个到最后一个隔几秒；life 每个留几秒；spread 最早那个滑出去多远，near 最晚那个滑几成；
-- solid 最浓时多不透明；color 刚留下的颜色，tail 散掉时的颜色；
-- smoke 每个影子化出几团烟，smoke_size 烟团是所在部位的几倍大（从几倍长到几倍），smoke_alpha 烟多浓，rise 烟往上飘多高
return function(env, L)
	local rng = Random.new(L.seed)
	local n = math.max(3, math.ceil(L.count * (0.5 + 0.5 * env.quality)))
	local m = math.ceil(L.smoke * (0.4 + 0.6 * env.quality))
	local c1, c2 = env.color(L.color), env.color(L.tail)
	local src = {}
	for _, p in env.character:GetChildren() do
		if p:IsA("BasePart") and p.Name ~= "HumanoidRootPart" then
			table.insert(src, p)
		end
	end
	local order = { "UpperTorso", "LowerTorso", "Head", "LeftUpperLeg", "RightUpperLeg", "LeftLowerLeg", "RightLowerLeg", "LeftUpperArm", "RightUpperArm", "LeftLowerArm", "RightLowerArm", "LeftFoot", "RightFoot" }
	local rank = {} -- 烟先分给大的部位，手机上团数少时人形还在
	for i, name in order do
		for j, p in src do
			if p.Name == name then
				rank[i] = j
			end
		end
	end
	local ghosts = {}
	for i = 1, n do
		local g = { at = (i - 1) / (n - 1) * L.span, old = 1 - (i - 1) / (n - 1), parts = {}, puffs = {}, taken = false }
		for j, p in src do
			-- 深色 Neon 不受光，就是一片平涂的影子；Highlight 涂不了一串散件
			local c
			if p.Name == "Head" then -- 头换成椭球，半透明时才不会透出眼眶和牙
				c = env.new("Part", { Size = p.Size * 0.96, Transparency = 1 })
				env.new("SpecialMesh", { Parent = c, MeshType = Enum.MeshType.Sphere })
			else
				c = env.copy(p, { Material = Enum.Material.Neon, Transparency = 1 })
			end
			g.parts[j] = { p = c, size = c.Size, home = p.CFrame, src = p }
		end
		local a = env.new("Part", { Transparency = 1, Size = Vector3.one * 0.05 })
		for j = 1, m do
			local a0, a1 = env.new("Attachment", { Parent = a }), env.new("Attachment", { Parent = a })
			g.puffs[j] = { a0 = a0, a1 = a1, src = rank[(j - 1) % #order + 1] or 1, ang = rng:NextNumber(0, 6.28), turn = rng:NextNumber(-0.7, 0.7), late = rng:NextNumber(0, 0.12), big = rng:NextNumber(0.9, 1.15),
				off = Vector3.new(rng:NextNumber(-1, 1), rng:NextNumber(0.4, 1.2), rng:NextNumber(-1, 1)),
				b = env.new("Beam", { Parent = a, Attachment0 = a0, Attachment1 = a1, Texture = env.texture.smoke, TextureMode = Enum.TextureMode.Stretch, TextureLength = 1, TextureSpeed = 0,
					FaceCamera = true, Segments = 1, LightInfluence = 0, LightEmission = 0, Color = ColorSequence.new(c2), Enabled = false, ZOffset = 0.4 }) }
		end
		ghosts[i] = g
	end
	return function(t, alpha, _, s)
		local eye = env.eye()
		for _, g in ghosts do
			local age = t - g.at
			if age >= 0 and not g.taken then
				g.taken = true
				for _, q in g.parts do
					q.home = q.src.CFrame
				end
			end
			local k = age / L.life
			local on = k >= 0 and k < 1 and alpha > 0
			local slide = env.dir(L.spread) * s * (L.near + (1 - L.near) * g.old) * (1 - (1 - math.clamp(k * 1.2, 0, 1)) ^ 2)
			local show = if on then alpha * math.clamp(age / 0.1, 0, 1) * (1 - 0.25 * math.clamp((k - 0.1) / 0.35, 0, 1)) * (1 - math.clamp((k - 0.45) / 0.27, 0, 1)) else 0 -- 先慢慢淡一点，到四成五之后很快让给烟，半透明时叠出来的关节缝留不住
			for _, q in g.parts do
				q.p.CFrame = q.home + slide
				q.p.Color = c1:Lerp(c2, math.clamp(k * 1.3, 0, 1))
				q.p.Transparency = if show > 0.02 then 1 - L.solid * show else 1
			end
			for _, q in g.puffs do
				local u = math.clamp((k - 0.2 - q.late) / (0.8 - q.late), 0, 1)
				local a = if on then L.smoke_alpha * alpha * math.min(u * 4, 1) * (1 - u) ^ 1.2 else 0
				q.b.Enabled = a > 0.01
				if a > 0.01 then
					local size = math.clamp(g.parts[q.src].size.Magnitude, 1.1 * s, 2.4 * s) * (L.smoke_size[1] + (L.smoke_size[2] - L.smoke_size[1]) * u) * q.big
					local at = g.parts[q.src].home.Position + slide + (Vector3.new(q.off.X * 0.7, q.off.Y * L.rise, q.off.Z * 0.7) * u ^ 1.6) * s
					local look = CFrame.lookAt(at, eye) * CFrame.Angles(0, 0, q.ang + q.turn * u)
					q.a0.WorldPosition, q.a1.WorldPosition = at - look.RightVector * size / 2, at + look.RightVector * size / 2
					q.b.Width0, q.b.Width1 = size, size
					q.b.Transparency = NumberSequence.new(1 - a)
				end
			end
		end
	end
end
