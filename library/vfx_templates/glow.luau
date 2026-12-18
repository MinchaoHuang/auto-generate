--!strict
-- 模板：光效闪一下。在部件上放一个 PointLight，亮度从峰值线性衰减到 0。
-- params: brightness (默认 6), range (默认 12), duration (秒，默认 0.5)
local Template = {}

function Template.play(ctx, params)
	local p = params or {}
	local light = Instance.new("PointLight")
	light.Name = "AnimgenFx_glow"
	light.Color = ctx.palette.main
	light.Brightness = p.brightness or 6
	light.Range = p.range or 12
	light.Parent = ctx.part
	local peak, dur = light.Brightness, (p.duration or 0.5) / (ctx.timeScale or 1)
	local t0 = os.clock()
	task.spawn(function()
		while light.Parent and os.clock() - t0 < dur do
			light.Brightness = peak * (1 - (os.clock() - t0) / dur)
			task.wait()
		end
		light:Destroy()
	end)
	return light
end

return Template
