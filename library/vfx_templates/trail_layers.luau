--!strict
-- 模板：多层拖尾。挂在会挥动的部件上（手、脚、武器），三层叠出“热芯 + 色带 + 外发光”：
--   core  细而亮的白芯，寿命最短
--   body  主色色带，宽度 = width
--   glow  副色宽光晕，半透明，寿命最长（手机上省掉）
-- 外加一路沿途掉落的小火花（sparkle = true 时）。
-- params: duration（拖尾开着的时长，默认 0.4）, width（默认 0.6）, lifetime（色带寿命，默认 0.3）,
--         sparkle（默认 true）, intensity（亮度倍数，默认 1）
local Template = {}

local function trail(ctx, name: string, w: number, life: number, colors: ColorSequence, transp: NumberSequence, brightness: number)
	local K = ctx.kit
	local a0 = K.attachment(ctx.part, name .. "0", Vector3.new(0, w / 2, 0))
	local a1 = K.attachment(ctx.part, name .. "1", Vector3.new(0, -w / 2, 0))
	local tr = Instance.new("Trail")
	tr.Name = "AnimgenFx_" .. name
	tr.Attachment0, tr.Attachment1 = a0, a1
	tr.Color = colors
	tr.Transparency = transp
	tr.LightEmission = ctx.palette.emission or 1
	tr.LightInfluence = 0
	tr.FaceCamera = true
	tr.MinLength = 0.05
	tr.Lifetime = K.secs(ctx, life)
	tr.WidthScale = NumberSequence.new(1, 0.2)
	pcall(function()
		(tr :: any).Brightness = brightness
	end)
	tr.Parent = ctx.part
	return { tr, a0, a1 }
end

function Template.play(ctx, params)
	local p = params or {}
	local K, pal = ctx.kit, ctx.palette
	local w = p.width or 0.6
	local life = p.lifetime or 0.3
	local i = K.intensity(p)
	local q = K.quality(ctx)
	local core = K.color(ctx, "core")
	local made = {}
	local function add(list)
		for _, x in list do
			table.insert(made, x)
		end
	end
	add(trail(ctx, "trailCore", w * 0.25, life * 0.6, ColorSequence.new(core),
		NumberSequence.new({ NumberSequenceKeypoint.new(0, 0), NumberSequenceKeypoint.new(1, 1) }), 4 * i))
	add(trail(ctx, "trailBody", w, life, ColorSequence.new(pal.main, pal.accent),
		NumberSequence.new({ NumberSequenceKeypoint.new(0, 0.15), NumberSequenceKeypoint.new(1, 1) }), 2.5 * i))
	if q >= 0.5 then
		add(trail(ctx, "trailGlow", w * 2.2, life * 1.6, ColorSequence.new(pal.accent, pal.main),
			NumberSequence.new({ NumberSequenceKeypoint.new(0, 0.65), NumberSequenceKeypoint.new(1, 1) }), 1.2 * i))
	end
	local pe
	if p.sparkle ~= false then
		local att = K.attachment(ctx.part, "trailSparks")
		table.insert(made, att)
		pe = Instance.new("ParticleEmitter")
		pe.Texture = K.textures[pal.spark or "sparkle"] or K.textures.sparkle
		pe.Color = ColorSequence.new(core, pal.main)
		pe.LightEmission = pal.emission or 1
		pe.LightInfluence = 0
		pe.Size = NumberSequence.new(0.25, 0)
		pe.Transparency = NumberSequence.new(0, 1)
		pe.Lifetime = NumberRange.new(0.3, 0.6)
		pe.Speed = NumberRange.new(0.5, 2)
		pe.SpreadAngle = Vector2.new(180, 180)
		pe.Acceleration = Vector3.new(0, pal.rise or 0, 0)
		pe.Rate = 60 * i * (0.35 + 0.65 * q)
		pe.TimeScale = ctx.timeScale or 1
		pe.Parent = att
	end
	K.later(ctx, p.duration or 0.4, function()
		local maxLife = 0
		for _, x in made do
			if x:IsA("Trail") then
				x.Enabled = false
				maxLife = math.max(maxLife, x.Lifetime)
			end
		end
		if pe then
			pe.Enabled = false
		end
		task.wait(math.max(maxLife, K.secs(ctx, 0.6)))
		for _, x in made do
			x:Destroy()
		end
	end)
	return made[1]
end

return Template
