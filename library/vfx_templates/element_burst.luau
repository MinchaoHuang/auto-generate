--!strict
-- 模板：元素爆发。在指定部件上炸开一团元素粒子，带一圈冲击光点。
-- params: count (默认 50), size (默认 0.6), lifetime (默认 0.8), spread (度，默认 180)
-- ctx: { part: BasePart, palette: {main, accent, speed, drag}, element: string, timeScale: number? }
-- timeScale < 1 是预览用的慢放（编辑模式截一张图要 0.4 秒实时），游戏里为 nil。
local Template = {}

function Template.play(ctx, params)
	local p = params or {}
	local att = Instance.new("Attachment")
	att.Name = "AnimgenFx_burst"
	att.Parent = ctx.part
	local pal = ctx.palette
	local pe = Instance.new("ParticleEmitter")
	pe.Rate = 0
	pe.Color = ColorSequence.new(pal.main, pal.accent)
	pe.LightEmission = 1
	pe.Size = NumberSequence.new(p.size or 0.6, 0)
	pe.Transparency = NumberSequence.new(0, 1)
	pe.Lifetime = NumberRange.new((p.lifetime or 0.8) * 0.7, p.lifetime or 0.8)
	pe.Speed = NumberRange.new(pal.speed * 0.6, pal.speed)
	pe.Drag = pal.drag
	local spread = p.spread or 180
	pe.SpreadAngle = Vector2.new(spread, spread)
	local ts = ctx.timeScale or 1
	pe.TimeScale = ts
	pe.Parent = att
	pe:Emit(p.count or 50)
	task.delay(((p.lifetime or 0.8) + 0.5) / ts, function()
		att:Destroy()
	end)
	return att
end

return Template
