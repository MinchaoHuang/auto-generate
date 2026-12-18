--!strict
-- 运行时特效：把特效计划绑定到动画的 KeyframeMarker 上。
-- plan（由 agent 写在 out/<clip>/vfx.json，导出成 Luau 表）：
--   { effects = { { marker = "cast", template = "element_burst", attach = "RightHand", params = { count = 60 } }, ... } }
-- aura：{ element = "fire" }，元素跟随玩家当前光环。预览时可带 timeScale（慢放），游戏里不带。
-- templates：模板名 → 模块（游戏里是 ReplicatedStorage 下的 ModuleScript；预览时由 animgen 内联传入）。
-- 2026-12-17 实测：编辑模式逐帧 StepAnimations 和 playtest 正常 Play 都能触发 marker，偏差在 1 帧以内。
local VfxRuntime = {}

function VfxRuntime.bind(track: AnimationTrack, character: Model, plan, aura, templates, elements, onFire: ((string, number) -> ())?)
	local conns = {}
	local element = (aura and aura.element) or "neutral"
	local palette = elements[element] or elements.neutral
	local byMarker: { [string]: { any } } = {}
	for _, e in plan.effects do
		byMarker[e.marker] = byMarker[e.marker] or {}
		table.insert(byMarker[e.marker], e)
	end
	for marker, list in byMarker do
		table.insert(conns, track:GetMarkerReachedSignal(marker):Connect(function()
			if onFire then
				onFire(marker, track.TimePosition)
			end
			for _, e in list do
				local mod = templates[e.template]
				if not mod then
					warn("没有特效模板：" .. tostring(e.template))
					continue
				end
				local part = character:FindFirstChild(e.attach or "HumanoidRootPart", true)
				if not (part and part:IsA("BasePart")) then
					warn("找不到挂点：" .. tostring(e.attach))
					continue
				end
				mod.play({ character = character, part = part, palette = palette, element = element,
					timeScale = aura and aura.timeScale }, e.params)
			end
		end))
	end
	return conns
end

return VfxRuntime
