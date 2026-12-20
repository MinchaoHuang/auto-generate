--!strict
-- 模板：动态打光。比 glow 多了包络（快速拉起 → 保持 → 缓慢衰减）、按元素闪烁，以及可选的方向光：
--   key   挂点上的 PointLight（主色），照亮角色本身和周围
--   rim   头顶往下打的 SpotLight（副色），给角色勾一圈轮廓，“神光降临”感
--   under 脚下往上打的 SpotLight（主色），从下往上照脸，适合蓄力和暗黑系
-- params: lights（数组，默认 {"key"}）, brightness（默认 6）, range（默认 10）, attack（默认 0.05）,
--         hold（默认 0.15）, release（默认 0.6）, flicker（覆盖元素的闪烁幅度）, shadows（只给 key，默认 false）,
--         intensity（亮度倍数）
-- 性能：动态光源在手机上开销大，画质 < 0.5 时只保留 key，且 range 打七折；永远不要给多盏灯开阴影。
local Template = {}

function Template.play(ctx, params)
	local p = params or {}
	local K, pal = ctx.kit, ctx.palette
	local q = K.quality(ctx)
	local bright = (p.brightness or 6) * K.intensity(p)
	local range = (p.range or 10) * (q < 0.5 and 0.7 or 1)
	local flicker = p.flicker or pal.flicker or 0
	local made: { { inst: Light, peak: number } } = {}

	local wants = p.lights or { "key" }
	for _, kind in wants do
		if kind ~= "key" and q < 0.5 then
			continue
		end
		local light: Light
		if kind == "key" then
			local l = Instance.new("PointLight")
			l.Range = range
			l.Shadows = p.shadows == true and q >= 0.8
			l.Color = pal.main
			l.Parent = ctx.part
			light = l
		else
			local root = ctx.character:FindFirstChild("HumanoidRootPart") or ctx.part
			local att
			if kind == "rim" then
				att = K.attachment(root, "rimAtt", Vector3.new(0, 7, 1.5))
				att.Orientation = Vector3.new(-80, 0, 0) -- 向下偏后，朝向角色
			else
				att = K.attachment(root, "underAtt", Vector3.new(0, -3, -2.5))
				att.Orientation = Vector3.new(110, 0, 0) -- 向上偏后，朝向角色
			end
			local l = Instance.new("SpotLight")
			l.Face = Enum.NormalId.Front
			l.Angle = kind == "rim" and 50 or 70
			l.Range = range * 1.2
			l.Shadows = false
			l.Color = kind == "rim" and pal.accent or pal.main
			l.Parent = att
			light = l
		end
		light.Name = "AnimgenFx_light_" .. kind
		light.Brightness = 0
		table.insert(made, { inst = light, peak = kind == "key" and bright or bright * 0.8 })
	end

	local seed = math.random() * 100
	K.animate(ctx, p.attack or 0.05, p.hold or 0.15, p.release or 0.6, function(k, t)
		local f = 1
		if flicker > 0 then
			f = 1 - flicker * 0.5 + flicker * math.noise(t * 18, seed)
		end
		for _, m in made do
			m.inst.Brightness = math.max(0, m.peak * k * f)
		end
	end, function()
		for _, m in made do
			local parent = m.inst.Parent
			m.inst:Destroy()
			if parent and parent:IsA("Attachment") and parent.Name:sub(1, 10) == "AnimgenFx_" then
				parent:Destroy()
			end
		end
	end)
	return made[1] and made[1].inst
end

return Template
