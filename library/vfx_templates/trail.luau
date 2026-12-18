--!strict
-- 模板：拖尾。在部件上挂一条 Trail，持续 duration 秒后关掉（比如出拳、挥手的那一段）。
-- params: duration (默认 0.4), width (默认 0.5), lifetime (默认 0.25)
local Template = {}

function Template.play(ctx, params)
	local p = params or {}
	local w = (p.width or 0.5) / 2
	local a0 = Instance.new("Attachment")
	a0.Name = "AnimgenFx_trail0"
	a0.Position = Vector3.new(0, w, 0)
	a0.Parent = ctx.part
	local a1 = Instance.new("Attachment")
	a1.Name = "AnimgenFx_trail1"
	a1.Position = Vector3.new(0, -w, 0)
	a1.Parent = ctx.part
	local tr = Instance.new("Trail")
	tr.Attachment0, tr.Attachment1 = a0, a1
	tr.Color = ColorSequence.new(ctx.palette.main, ctx.palette.accent)
	tr.LightEmission = 1
	tr.Transparency = NumberSequence.new(0.1, 1)
	local ts = ctx.timeScale or 1
	tr.Lifetime = (p.lifetime or 0.25) / ts
	tr.Parent = ctx.part
	task.delay((p.duration or 0.4) / ts, function()
		tr.Enabled = false
		task.wait(tr.Lifetime)
		tr:Destroy()
		a0:Destroy()
		a1:Destroy()
	end)
	return tr
end

return Template
