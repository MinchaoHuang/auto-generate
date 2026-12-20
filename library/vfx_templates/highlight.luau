--!strict
-- 模板：角色轮廓发光（Highlight）。整个角色描一圈副色轮廓，身体内部泛一层主色，按包络淡入淡出。
-- 适合“力量灌满全身”的瞬间（蓄力完成、光环亮相）。
-- params: fill（内部最浓时的不透明度 0..1，默认 0.35）, outline（轮廓不透明度，默认 1）, attack（默认 0.08）,
--         hold（默认 0.4）, release（默认 0.6）, through_walls（默认 false：只在可见时描边）, intensity
-- 性能：客户端同时最多显示 255 个 Highlight（超出的被忽略）；每个都有渲染开销，用完即删，不要长期挂着。
local Template = {}

function Template.play(ctx, params)
	local p = params or {}
	local K, pal = ctx.kit, ctx.palette
	local i = math.min(1, K.intensity(p))
	local h = Instance.new("Highlight")
	h.Name = "AnimgenFx_highlight"
	h.Adornee = ctx.character
	h.FillColor = pal.main
	h.OutlineColor = pal.accent
	h.DepthMode = p.through_walls and Enum.HighlightDepthMode.AlwaysOnTop or Enum.HighlightDepthMode.Occluded
	h.FillTransparency = 1
	h.OutlineTransparency = 1
	h.Parent = ctx.character
	local fill, outline = (p.fill or 0.35) * i, (p.outline or 1) * i
	K.animate(ctx, p.attack or 0.08, p.hold or 0.4, p.release or 0.6, function(k)
		h.FillTransparency = 1 - fill * k
		h.OutlineTransparency = 1 - outline * k
	end, function()
		h:Destroy()
	end)
	return h
end

return Template
