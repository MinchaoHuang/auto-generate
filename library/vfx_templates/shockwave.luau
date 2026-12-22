--!strict
-- 模板：地面冲击波 + 光柱。在角色脚下（射线找地面）放：
--   ring   贴地的发光圆环（Neon 圆柱，从小扩到 radius，同时变透明）；两层，内层白芯更快
--   pillar 一根从地面往上冲的半透明光柱，快速变细消失（“光环降临”）
--   dust   沿地面向外扩散的一圈粒子（土、水元素更明显）
-- params: parts（数组，默认 {"ring","dust"}）, radius（默认 8）, duration（默认 0.6）, height（光柱高度，默认 14）, intensity
-- 性能：每次最多 3 个临时 Part（Anchored、无碰撞、不投影、不查询），结束即删。
local TweenService = game:GetService("TweenService")
local Template = {}

local function neon(color: Color3, size: Vector3, cf: CFrame, transparency: number): Part
	local part = Instance.new("Part")
	part.Name = "AnimgenFx_shock"
	part.Shape = Enum.PartType.Cylinder
	part.Material = Enum.Material.Neon
	part.Color = color
	part.Anchored = true
	part.CanCollide = false
	part.CanQuery = false
	part.CanTouch = false
	part.CastShadow = false
	part.Size = size
	part.CFrame = cf
	part.Transparency = transparency
	part.Parent = workspace
	return part
end

function Template.play(ctx, params)
	local p = params or {}
	local K, pal = ctx.kit, ctx.palette
	local i = K.intensity(p)
	local radius = (p.radius or 8) * math.max(0.5, i)
	local dur = p.duration or 0.6
	local realDur = K.secs(ctx, dur)
	local ground = K.ground(ctx) + Vector3.new(0, 0.06, 0)
	-- 圆柱的轴是 X，转 90° 让它平躺
	local flat = CFrame.new(ground) * CFrame.Angles(0, 0, math.rad(90))
	local made = {}
	for _, kind in (p.parts or { "ring", "dust" }) do
		local ringLook = K.look(ctx, p, "ring", "shockwave")
		if kind == "ring" and ringLook.custom then
			-- 自己画的冲击环：一张贴地的粒子，中间是空的，不会盖住脚
			local holder = neon(pal.main, Vector3.new(0.05, 0.05, 0.05), CFrame.new(ground + Vector3.new(0, 0.05, 0)), 1)
			local att = Instance.new("Attachment")
			att.Parent = holder
			local pe = Instance.new("ParticleEmitter")
			pe.Rate = 0
			local k = K.dress(pe, ringLook)
			pe.Color = ColorSequence.new(pal.main)
			pe.LightEmission = pal.emission or 1
			pe.LightInfluence = 0
			pe.Brightness = 2 * i
			pe.Orientation = Enum.ParticleOrientation.VelocityPerpendicular
			pe.EmissionDirection = Enum.NormalId.Top
			pe.Speed = NumberRange.new(0.01)
			pe.Rotation = NumberRange.new(0, 360)
			pe.Size = NumberSequence.new({ NumberSequenceKeypoint.new(0, radius * 0.5 * k),
				NumberSequenceKeypoint.new(0.35, radius * 1.5 * k), NumberSequenceKeypoint.new(1, radius * 2 * k) })
			pe.Transparency = NumberSequence.new({ NumberSequenceKeypoint.new(0, 0.05), NumberSequenceKeypoint.new(1, 0.5) })
			pe.Lifetime = NumberRange.new(dur)
			pe.TimeScale = ctx.timeScale or 1
			pe.Parent = att
			pe:Emit(1)
			table.insert(made, holder)
		elseif kind == "ring" then
			local outer = neon(pal.main, Vector3.new(0.08, 1, 1), flat, 0.45)
			local inner = neon(K.color(ctx, "core"), Vector3.new(0.1, 0.6, 0.6), flat + Vector3.new(0, 0.02, 0), 0.3)
			TweenService:Create(outer, TweenInfo.new(realDur, Enum.EasingStyle.Quart, Enum.EasingDirection.Out),
				{ Size = Vector3.new(0.08, radius * 2, radius * 2), Transparency = 1 }):Play()
			TweenService:Create(inner, TweenInfo.new(realDur * 0.6, Enum.EasingStyle.Quart, Enum.EasingDirection.Out),
				{ Size = Vector3.new(0.1, radius * 1.3, radius * 1.3), Transparency = 1 }):Play()
			table.insert(made, outer)
			table.insert(made, inner)
		elseif kind == "pillar" then
			-- 从地面往上冲：先是贴地的短柱，0.15 倍时长内冲到全高，同时变细变透明（不要整根实心挡住角色）
			local h = p.height or 14
			local function at(height: number): CFrame
				return CFrame.new(ground + Vector3.new(0, height / 2, 0)) * CFrame.Angles(0, 0, math.rad(90))
			end
			local pillar = neon(K.color(ctx, "core"):Lerp(pal.main, 0.5), Vector3.new(1, 1.6, 1.6), at(1), 0.6)
			TweenService:Create(pillar, TweenInfo.new(realDur * 0.15, Enum.EasingStyle.Quad, Enum.EasingDirection.Out),
				{ Size = Vector3.new(h, 1.4, 1.4), CFrame = at(h) }):Play()
			TweenService:Create(pillar, TweenInfo.new(realDur * 0.5, Enum.EasingStyle.Quad, Enum.EasingDirection.In),
				{ Transparency = 1 }):Play()
			task.delay(realDur * 0.15, function()
				if pillar.Parent then
					TweenService:Create(pillar, TweenInfo.new(realDur * 0.35, Enum.EasingStyle.Quad, Enum.EasingDirection.In),
						{ Size = Vector3.new(h, 0.2, 0.2) }):Play()
				end
			end)
			table.insert(made, pillar)
		elseif kind == "dust" then
			local holder = neon(pal.main, Vector3.new(0.05, 0.05, 0.05), CFrame.new(ground), 1)
			local att = Instance.new("Attachment")
			att.Parent = holder
			local pe = Instance.new("ParticleEmitter")
			pe.Rate = 0
			local dust = pal.mist and K.look(ctx, p, "mist", "smoke") or K.look(ctx, p, "spark")
			local k = K.dress(pe, dust)
			pe.Color = ColorSequence.new(pal.accent, pal.main)
			pe.LightEmission = pal.mist and 0.3 or (pal.emission or 1)
			pe.LightInfluence = 0
			pe.Size = NumberSequence.new({ NumberSequenceKeypoint.new(0, 0.6 * k), NumberSequenceKeypoint.new(1, (dust.custom and 1.6 or 2) * k) })
			pe.Transparency = NumberSequence.new({ NumberSequenceKeypoint.new(0, 0.3), NumberSequenceKeypoint.new(1, 1) })
			pe.Lifetime = NumberRange.new(dur * 0.8, dur * 1.4)
			pe.Speed = NumberRange.new(radius * 1.2, radius * 1.8)
			pe.Drag = 3
			pe.Shape = Enum.ParticleEmitterShape.Disc
			pe.ShapeStyle = Enum.ParticleEmitterShapeStyle.Surface
			pe.TimeScale = ctx.timeScale or 1
			pe.Parent = att
			-- 贴地圆盘发射，向上 85° 散开 + 重力，读起来是一圈沿地面向外翻滚的尘 / 光
			pe.Orientation = Enum.ParticleOrientation.FacingCamera
			pe.EmissionDirection = Enum.NormalId.Top
			pe.SpreadAngle = Vector2.new(85, 85)
			pe.Acceleration = Vector3.new(0, -4, 0)
			pe:Emit(K.count(ctx, p, 24))
			table.insert(made, holder)
		end
	end
	K.later(ctx, dur * 1.6 + 0.3, function()
		for _, x in made do
			x:Destroy()
		end
	end)
	return made[1]
end

return Template
