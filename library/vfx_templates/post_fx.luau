--!strict
-- 模板：后期短暂拉起再复原。只在看这个角色的本地玩家屏幕上生效（FxKit.isViewer），所以必须在客户端跑。
-- 做法：不改游戏原有的 Lighting 效果，而是在 CurrentCamera 下临时新建自己的效果（名字 AnimgenFx_*），
-- 包络结束后删除；ColorCorrection 和已有效果叠加，删掉就等于复原。Lighting 里已经有 Bloom / SunRays 时，
-- 改用 FxKit.borrow 在原值上加增量，最后一个效果结束时复原原值。动作停止后 VfxRuntime 会调 FxKit.restore，只收这一次播放的效果。
-- params: effects（数组，默认 {"bloom","color"}；可选 "rays"、"blur"、"flash"）, attack（默认 0.06）,
--         hold（默认 0.12）, release（默认 0.5）, intensity（默认 1）, nearby（旁观者多近也生效，stud，默认 0）,
--         mood（"power" 默认：按元素偏色、提对比和饱和度；"sad"：褪色、变暗、偏冷，用在失望泄气）
--   bloom：Bloom 强度和范围拉高，亮的特效会“溢出”
--   color：按元素色调偏色 + 提对比和饱和度
--   flash：一帧白闪（Brightness 冲高），只用在最重的命中 / 爆发
--   rays：SunRays（需要场景里有太阳方向，室内效果弱）
--   blur：短暂景深（模糊背景、突出角色），画质 < 0.8 不开
-- 画质 < 0.35 时整个跳过；< 0.6 时只做 color（手机上 Bloom 和 SunRays 可能不生效或很贵）。
local Lighting = game:GetService("Lighting")
local RunService = game:GetService("RunService")
local Template = {}

function Template.play(ctx, params)
	local p = params or {}
	local K, pal = ctx.kit, ctx.palette
	if not K.isViewer(ctx, p.nearby) then
		return nil
	end
	local q = K.quality(ctx)
	if q < 0.35 then
		return nil
	end
	local cam = workspace.CurrentCamera
	if not cam then
		return nil
	end
	local i = K.intensity(p)
	-- 编辑模式预览不碰 Lighting 里已有的效果（中途保存 place 会把拉高的值存进去），一律新建临时效果
	local canBorrow = RunService:IsRunning()
	local key = {} -- 本次效果的借用标识
	local made: { Instance } = {}
	local steps: { (number) -> () } = {}
	local borrowedProps: { { Instance | string } } = {}

	local function own(className: string, name: string)
		local e = Instance.new(className)
		e.Name = "AnimgenFx_" .. name
		e.Parent = cam
		table.insert(made, e)
		return e
	end
	local function borrow(inst: Instance, prop: string, delta: number)
		table.insert(steps, function(k)
			K.borrow(inst, prop, key, delta * k)
		end)
		table.insert(borrowedProps, { inst, prop })
	end

	for _, kind in (p.effects or { "bloom", "color" }) do
		if q < 0.6 and kind ~= "color" then
			continue
		end
		if kind == "bloom" then
			local existing = Lighting:FindFirstChildOfClass("BloomEffect")
			local strength = (pal.bloom or 1) * i
			if canBorrow and existing and existing.Enabled then
				borrow(existing, "Intensity", 0.8 * strength)
				borrow(existing, "Size", 16 * strength)
				borrow(existing, "Threshold", -0.25 * strength)
			else
				local e = own("BloomEffect", "bloom") :: BloomEffect
				e.Threshold, e.Intensity, e.Size = 0.95, 0, 24
				table.insert(steps, function(k)
					e.Intensity = 1.2 * strength * k
					e.Threshold = 0.95 - 0.25 * strength * k
				end)
			end
		elseif kind == "color" or kind == "flash" then
			local e = own("ColorCorrectionEffect", kind) :: ColorCorrectionEffect
			local tint = pal.tint or Color3.new(1, 1, 1)
			table.insert(steps, function(k)
				if kind == "flash" then
					e.Brightness = 0.45 * i * k
				elseif p.mood == "sad" then
					e.TintColor = Color3.new(1, 1, 1):Lerp(Color3.fromRGB(200, 210, 235), math.min(1, k * i))
					e.Contrast = -0.05 * i * k
					e.Saturation = -0.55 * i * k
					e.Brightness = -0.06 * i * k
				else
					e.TintColor = Color3.new(1, 1, 1):Lerp(tint, math.min(1, k * i))
					e.Contrast = 0.18 * i * k
					e.Saturation = 0.25 * i * k
					e.Brightness = 0.04 * i * k
				end
			end)
		elseif kind == "rays" then
			local existing = Lighting:FindFirstChildOfClass("SunRaysEffect")
			local strength = (pal.rays or 0.6) * i
			if canBorrow and existing and existing.Enabled then
				borrow(existing, "Intensity", 0.15 * strength)
			else
				local e = own("SunRaysEffect", "rays") :: SunRaysEffect
				e.Spread = 0.6
				table.insert(steps, function(k)
					e.Intensity = 0.2 * strength * k
				end)
			end
		elseif kind == "blur" and q >= 0.8 then
			local e = own("DepthOfFieldEffect", "blur") :: DepthOfFieldEffect
			local dist = (cam.CFrame.Position - ctx.part.Position).Magnitude
			e.FocusDistance = dist
			e.InFocusRadius = 6
			e.NearIntensity = 0
			table.insert(steps, function(k)
				e.FarIntensity = 0.45 * k
			end)
		end
	end
	if #steps == 0 then
		for _, e in made do
			e:Destroy()
		end
		return nil
	end

	local attack, hold, release = p.attack or 0.06, p.hold or 0.12, p.release or 0.5
	if table.find(p.effects or {}, "flash") then
		attack = math.min(attack, 0.03)
	end
	K.holdScreen(ctx, key, K.animate(ctx, attack, hold, release, function(k)
		for _, f in steps do
			f(k)
		end
	end, function()
		K.freeScreen(ctx, key)
		for _, e in made do
			e:Destroy()
		end
		for _, bp in borrowedProps do
			K.giveBack(bp[1] :: Instance, bp[2] :: string, key)
		end
	end))
	return made[1]
end

return Template
