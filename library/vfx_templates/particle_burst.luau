--!strict
-- 模板：多层粒子爆发。一个挂点上同时炸开几层，层次感来自“大小、速度、寿命”拉开差距：
--   flash  一两个大光团，0.15 秒内亮一下就没（打击感的来源）
--   sparks 大量细小高速火花，拉长成线（VelocityParallel + Squash），寿命短
--   embers 少量慢速余烬，按元素往上飘或往下落，寿命长（收尾的余韵）
--   ring   一圈向外扩的冲击光环贴图（面向镜头）
--   mist   烟 / 水汽 / 尘土，只在元素 mist = true 时加
-- params: layers（数组，默认 {"flash","sparks","embers","ring","mist"}）, scale（尺寸倍数，默认 1）,
--         count（火花数，默认 40；余烬按它的 1/3）, lifetime（火花寿命，默认 0.5）, spread（度，默认 180）,
--         intensity（数量和亮度倍数，默认 1）, art = { flash = 贴图名, spark, ember, ring, mist }（换成别的自画贴图）
-- 性能：默认一次约 60 粒（画质 1），手机上自动降到约 35 粒；同屏建议不超过 300 粒。
local Template = {}

local function emitter(ctx, att, look, props)
	local pe = Instance.new("ParticleEmitter")
	pe.Rate = 0
	ctx.kit.dress(pe, look)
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
			-- 画在手后面（ZOffset 为负），自己画的贴图中间很快空出来：命中那几帧拳脚要看得见
			local look = K.look(ctx, p, "flash", "flash")
			local k = look.custom and s * look.scale or s
			local pe = emitter(ctx, att, look, look.custom and {
				Color = ColorSequence.new(pal.main),
				Size = NumberSequence.new({ NumberSequenceKeypoint.new(0, 2.6 * k), NumberSequenceKeypoint.new(1, 4.2 * k) }),
				Transparency = NumberSequence.new({ NumberSequenceKeypoint.new(0, 0), NumberSequenceKeypoint.new(0.7, 0.1),
					NumberSequenceKeypoint.new(1, 0.6) }),
				Lifetime = NumberRange.new(0.3),
				Speed = NumberRange.new(0),
				Rotation = NumberRange.new(0, 360),
				LockedToPart = true,
				Brightness = 1.8 * K.intensity(p) * K.tame(pal.main),
				ZOffset = -1,
			} or {
				Color = ColorSequence.new(core, pal.main),
				Size = NumberSequence.new({ NumberSequenceKeypoint.new(0, 1.2 * s), NumberSequenceKeypoint.new(1, 2.4 * s) }),
				Transparency = NumberSequence.new({ NumberSequenceKeypoint.new(0, 0.35), NumberSequenceKeypoint.new(1, 1) }),
				Lifetime = NumberRange.new(0.1, 0.12),
				Speed = NumberRange.new(0),
				Rotation = NumberRange.new(0, 360),
				LockedToPart = true,
				Brightness = 1.5 * K.intensity(p),
				ZOffset = -1,
			})
			pe:Emit(1)
		elseif layer == "sparks" then
			local look = K.look(ctx, p, "spark")
			local k = look.custom and 1.8 * look.scale or 1 -- 自己画的火花本来就是细长的，放大、不再压扁
			local pe = emitter(ctx, att, look, {
				Color = ColorSequence.new({ ColorSequenceKeypoint.new(0, core), ColorSequenceKeypoint.new(0.3, pal.accent),
					ColorSequenceKeypoint.new(1, pal.main) }),
				Size = NumberSequence.new({ NumberSequenceKeypoint.new(0, 0), NumberSequenceKeypoint.new(0.15, 0.35 * s * k),
					NumberSequenceKeypoint.new(1, 0) }),
				Transparency = NumberSequence.new(0, 0.6),
				Lifetime = NumberRange.new(life * 0.5, life),
				Speed = NumberRange.new(pal.speed * 1.5 * s, pal.speed * 3 * s),
				Drag = pal.drag,
				SpreadAngle = Vector2.new(spread, spread),
				Orientation = Enum.ParticleOrientation.VelocityParallel,
				Squash = NumberSequence.new(look.custom and 0 or -1.5),
				ZOffset = -0.6, -- 刚炸开时全挤在拳头上：从 0 长大、画在手后面，不挡手
				Brightness = 1.6 * K.intensity(p),
			})
			pe:Emit(K.count(ctx, p, p.count or 40))
		elseif layer == "embers" then
			local elife = life * 3
			maxLife = math.max(maxLife, elife)
			local look = K.look(ctx, p, "ember")
			local k = look.custom and 1.6 * look.scale or 1
			local upright = look.custom and (pal.rise or 0) > 0 -- 火苗要竖着，不能乱转
			local pe = emitter(ctx, att, look, {
				Color = ColorSequence.new(pal.accent, pal.main),
				Size = NumberSequence.new({ NumberSequenceKeypoint.new(0, 0), NumberSequenceKeypoint.new(0.12, 0.3 * s * k),
					NumberSequenceKeypoint.new(0.3, 0.45 * s * k),
					NumberSequenceKeypoint.new(1, 0) }),
				Transparency = NumberSequence.new({ NumberSequenceKeypoint.new(0, 0.2), NumberSequenceKeypoint.new(0.7, 0.4),
					NumberSequenceKeypoint.new(1, 1) }),
				Lifetime = NumberRange.new(elife * 0.6, elife),
				Speed = NumberRange.new(pal.speed * 0.3 * s, pal.speed * 0.8 * s),
				Drag = pal.drag * 0.5,
				Acceleration = Vector3.new(0, pal.rise or 0, 0),
				SpreadAngle = Vector2.new(spread, spread),
				Rotation = upright and NumberRange.new(-25, 25) or NumberRange.new(0, 360),
				RotSpeed = upright and NumberRange.new(-20, 20) or NumberRange.new(-90, 90),
				ZOffset = -0.6,
				Brightness = 1.2 * K.intensity(p),
			})
			pe:Emit(K.count(ctx, p, (p.count or 40) / 3))
		elseif layer == "ring" then
			local look = K.look(ctx, p, "ring", "shockwave")
			local k = s * look.scale
			local pe = emitter(ctx, att, look, {
				Color = ColorSequence.new(core, pal.main),
				Size = NumberSequence.new({ NumberSequenceKeypoint.new(0, 1.5 * k), NumberSequenceKeypoint.new(1, (look.custom and 6 or 7) * k) }),
				Transparency = NumberSequence.new({ NumberSequenceKeypoint.new(0, 0.1), NumberSequenceKeypoint.new(1, 1) }),
				Lifetime = NumberRange.new(0.3),
				Speed = NumberRange.new(0),
				LockedToPart = true,
				Brightness = 1.3 * K.intensity(p) * K.tame(pal.main),
				ZOffset = -1.2,
			})
			pe:Emit(1)
		elseif layer == "mist" and pal.mist and q >= 0.4 then
			local mlife = life * 2.5
			maxLife = math.max(maxLife, mlife)
			local look = K.look(ctx, p, "mist", "smoke")
			local pe = emitter(ctx, att, look, {
				Color = ColorSequence.new(pal.accent, pal.main),
				Size = NumberSequence.new({ NumberSequenceKeypoint.new(0, 1 * s * look.scale), NumberSequenceKeypoint.new(1, 3 * s * look.scale) }),
				Transparency = NumberSequence.new({ NumberSequenceKeypoint.new(0, look.custom and 0.5 or 0.6), NumberSequenceKeypoint.new(1, look.custom and 0.7 or 1) }),
				Lifetime = NumberRange.new(mlife * 0.7, mlife),
				Speed = NumberRange.new(pal.speed * 0.2 * s, pal.speed * 0.5 * s),
				Drag = 3,
				Acceleration = Vector3.new(0, (pal.rise or 0) * 0.3, 0),
				SpreadAngle = Vector2.new(spread, spread),
				Rotation = NumberRange.new(0, 360),
				RotSpeed = NumberRange.new(-30, 30),
				LightEmission = 0.3,
				ZOffset = -1.5,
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
