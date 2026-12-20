--!strict
-- 模板：多层粒子爆发。一个挂点上同时炸开几层，层次感来自“大小、速度、寿命”拉开差距：
--   flash  一两个大光团，0.15 秒内亮一下就没（打击感的来源）
--   sparks 大量细小高速火花，拉长成线（VelocityParallel + Squash），寿命短
--   embers 少量慢速余烬，按元素往上飘或往下落，寿命长（收尾的余韵）
--   ring   一圈向外扩的冲击光环贴图（面向镜头）
--   mist   烟 / 水汽 / 尘土，只在元素 mist = true 时加
-- params: layers（数组，默认 {"flash","sparks","embers","ring","mist"}）, scale（尺寸倍数，默认 1）,
--         count（火花数，默认 40；余烬按它的 1/3）, lifetime（火花寿命，默认 0.5）, spread（度，默认 180）,
--         intensity（数量和亮度倍数，默认 1）
-- 性能：默认一次约 60 粒（画质 1），手机上自动降到约 35 粒；同屏建议不超过 300 粒。
local Template = {}

local function emitter(ctx, att, tex: string, props)
	local pe = Instance.new("ParticleEmitter")
	pe.Rate = 0
	pe.Texture = ctx.kit.textures[tex] or tex
	pe.LightEmission = ctx.palette.emission or 1
	pe.LightInfluence = 0
	pe.TimeScale = ctx.timeScale or 1
	pe.ZOffset = 1
	for k, v in props do
		(pe :: any)[k] = v
	end
	pe.Parent = att
	return pe
end

function Template.play(ctx, params)
	local p = params or {}
	local K, pal = ctx.kit, ctx.palette
	local s = p.scale or 1
	local life = p.lifetime or 0.5
	local spread = p.spread or 180
	local layers = p.layers or { "flash", "sparks", "embers", "ring", "mist" }
	local att = K.attachment(ctx.part, "burst")
	local core = K.color(ctx, "core")
	local q = K.quality(ctx)
	local maxLife = life
	for _, layer in layers do
		if layer == "flash" then
			local pe = emitter(ctx, att, "flash", {
				Color = ColorSequence.new(core, pal.main),
				Size = NumberSequence.new({ NumberSequenceKeypoint.new(0, 1.4 * s), NumberSequenceKeypoint.new(1, 2.8 * s) }),
				Transparency = NumberSequence.new({ NumberSequenceKeypoint.new(0, 0.1), NumberSequenceKeypoint.new(1, 1) }),
				Lifetime = NumberRange.new(0.12, 0.16),
				Speed = NumberRange.new(0),
				Rotation = NumberRange.new(0, 360),
				LockedToPart = true,
				Brightness = 2 * K.intensity(p),
				ZOffset = 2,
			})
			pe:Emit(q > 0.4 and 2 or 1)
		elseif layer == "sparks" then
			local pe = emitter(ctx, att, pal.spark or "spark", {
				Color = ColorSequence.new({ ColorSequenceKeypoint.new(0, core), ColorSequenceKeypoint.new(0.3, pal.accent),
					ColorSequenceKeypoint.new(1, pal.main) }),
				Size = NumberSequence.new({ NumberSequenceKeypoint.new(0, 0.35 * s), NumberSequenceKeypoint.new(1, 0) }),
				Transparency = NumberSequence.new(0, 0.6),
				Lifetime = NumberRange.new(life * 0.5, life),
				Speed = NumberRange.new(pal.speed * 1.5 * s, pal.speed * 3 * s),
				Drag = pal.drag,
				SpreadAngle = Vector2.new(spread, spread),
				Orientation = Enum.ParticleOrientation.VelocityParallel,
				Squash = NumberSequence.new(-1.5),
				Brightness = 2 * K.intensity(p),
			})
			pe:Emit(K.count(ctx, p, p.count or 40))
		elseif layer == "embers" then
			local elife = life * 3
			maxLife = math.max(maxLife, elife)
			local pe = emitter(ctx, att, pal.ember or "sparkle", {
				Color = ColorSequence.new(pal.accent, pal.main),
				Size = NumberSequence.new({ NumberSequenceKeypoint.new(0, 0.25 * s), NumberSequenceKeypoint.new(0.2, 0.45 * s),
					NumberSequenceKeypoint.new(1, 0) }),
				Transparency = NumberSequence.new({ NumberSequenceKeypoint.new(0, 0.2), NumberSequenceKeypoint.new(0.7, 0.4),
					NumberSequenceKeypoint.new(1, 1) }),
				Lifetime = NumberRange.new(elife * 0.6, elife),
				Speed = NumberRange.new(pal.speed * 0.3 * s, pal.speed * 0.8 * s),
				Drag = pal.drag * 0.5,
				Acceleration = Vector3.new(0, pal.rise or 0, 0),
				SpreadAngle = Vector2.new(spread, spread),
				Rotation = NumberRange.new(0, 360),
				RotSpeed = NumberRange.new(-90, 90),
				Brightness = 1.5 * K.intensity(p),
			})
			pe:Emit(K.count(ctx, p, (p.count or 40) / 3))
		elseif layer == "ring" then
			local pe = emitter(ctx, att, "shockwave", {
				Color = ColorSequence.new(core, pal.main),
				Size = NumberSequence.new({ NumberSequenceKeypoint.new(0, 1 * s), NumberSequenceKeypoint.new(1, 7 * s) }),
				Transparency = NumberSequence.new({ NumberSequenceKeypoint.new(0, 0.1), NumberSequenceKeypoint.new(1, 1) }),
				Lifetime = NumberRange.new(0.3),
				Speed = NumberRange.new(0),
				LockedToPart = true,
				Brightness = 2 * K.intensity(p),
			})
			pe:Emit(1)
		elseif layer == "mist" and pal.mist and q >= 0.4 then
			local mlife = life * 2.5
			maxLife = math.max(maxLife, mlife)
			local pe = emitter(ctx, att, "smoke", {
				Color = ColorSequence.new(pal.accent, pal.main),
				Size = NumberSequence.new({ NumberSequenceKeypoint.new(0, 1 * s), NumberSequenceKeypoint.new(1, 3.5 * s) }),
				Transparency = NumberSequence.new({ NumberSequenceKeypoint.new(0, 0.6), NumberSequenceKeypoint.new(1, 1) }),
				Lifetime = NumberRange.new(mlife * 0.7, mlife),
				Speed = NumberRange.new(pal.speed * 0.2 * s, pal.speed * 0.5 * s),
				Drag = 3,
				Acceleration = Vector3.new(0, (pal.rise or 0) * 0.3, 0),
				SpreadAngle = Vector2.new(spread, spread),
				Rotation = NumberRange.new(0, 360),
				RotSpeed = NumberRange.new(-30, 30),
				LightEmission = 0.3,
			})
			pe:Emit(K.count(ctx, p, 6))
		end
	end
	K.later(ctx, maxLife + 0.5, function()
		att:Destroy()
	end)
	return att
end

return Template
