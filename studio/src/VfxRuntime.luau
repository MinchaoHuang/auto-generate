--!strict
-- 运行时特效：把特效计划绑定到动画的 KeyframeMarker 上。
-- plan（由 agent 写在 out/<clip>/vfx.json，animgen vfx 展开配方后导出成 Luau 表）：
--   { effects = { { marker = "cast", template = "particle_burst", attach = "RightHand", params = { count = 60 },
--                   delay = 0.05, min_quality = 0.5 }, ... } }
--   delay：marker 触发后再等多少秒（动画时间），用来在同一个节点上错开层次；min_quality：画质低于它就跳过。
-- aura：{ element = "fire", timeScale = 0.2?, quality = 0.5? }。元素跟随玩家当前光环；timeScale 是预览慢放；
--   quality 不给时由 FxKit 按设备和图形设置判断（触屏最高 0.5）。
-- templates：模板名 → 模块（游戏里是 ReplicatedStorage 下的 ModuleScript；预览时由 animgen 内联传入）。
-- kit：library/vfx_templates/FxKit.luau（模板通过 ctx.kit 用它）。老模板不需要它，可以不传。
-- 返回的连接里包括 track.Stopped：动作停止（包括被打断）时调 FxKit.restoreAll，保证后期和 FOV 复原。
-- 2026-12-17 实测：编辑模式逐帧 StepAnimations 和 playtest 正常 Play 都能触发 marker，偏差在 1 帧以内。
local VfxRuntime = {}

function VfxRuntime.bind(track: AnimationTrack, character: Model, plan, aura, templates, elements,
	onFire: ((string, number) -> ())?, kit: any?)
	local conns = {}
	-- 元素：玩家当前光环优先，没有就用计划里从描述读出来的（plan.look.element）
	local look = plan.look or {}
	local element = (aura and aura.element) or look.element or "neutral"
	local palette = elements[element] or elements.neutral
	if look.colors and (element == look.element or not look.element) then
		-- 描述里点名的颜色（“紫色闪电”）：{ main = {r,g,b}, accent = {...}, core = {...} }，换成别的光环时不用
		palette = table.clone(palette)
		for k, c in look.colors do
			palette[k] = Color3.fromRGB(c[1], c[2], c[3])
		end
	end
	local timeScale = aura and aura.timeScale
	local ctxBase = { character = character, palette = palette, element = element, timeScale = timeScale,
		quality = aura and aura.quality, kit = kit, track = track }
	local quality = kit and kit.quality(ctxBase) or 1
	if look.art then
		-- 描述里点名的贴图（花瓣、羽毛……）：盖过元素表，但单个效果自己写的 params.art 更优先
		for _, e in plan.effects do
			e.params = e.params or {}
			local art = table.clone(look.art)
			for k, v in e.params.art or {} do
				art[k] = v
			end
			e.params.art = art
		end
	end
	local byMarker: { [string]: { any } } = {}
	for _, e in plan.effects do
		byMarker[e.marker] = byMarker[e.marker] or {}
		table.insert(byMarker[e.marker], e)
	end
	local function fire(e)
		local mod = templates[e.template]
		if not mod then
			warn("没有特效模板：" .. tostring(e.template))
			return
		end
		local part = character:FindFirstChild(e.attach or "HumanoidRootPart", true)
		if not (part and part:IsA("BasePart")) then
			warn("找不到挂点：" .. tostring(e.attach))
			return
		end
		local ctx = table.clone(ctxBase)
		ctx.part = part
		local ok, err = pcall(mod.play, ctx, e.params)
		if not ok then
			warn("特效模板 " .. tostring(e.template) .. " 出错：" .. tostring(err))
		end
	end
	for marker, list in byMarker do
		table.insert(conns, track:GetMarkerReachedSignal(marker):Connect(function()
			if onFire then
				onFire(marker, track.TimePosition)
			end
			for _, e in list do
				if e.min_quality and quality < e.min_quality then
					continue
				end
				if e.delay and e.delay > 0 then
					task.delay(e.delay / (timeScale or 1), fire, e)
				else
					fire(e)
				end
			end
		end))
	end
	if kit then
		table.insert(conns, track.Stopped:Connect(function()
			-- 留出淡出和最后一个包络的时间，再兜底复原（正常情况下各效果已经自己复原了）
			task.delay(1.5 / (timeScale or 1), kit.restoreAll)
		end))
	end
	return conns
end

return VfxRuntime
