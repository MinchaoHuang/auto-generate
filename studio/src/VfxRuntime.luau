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
-- 返回两个值：连接数组，和 release()。
--   动作停止（包括被打断）后 1.5 秒，FxKit.restore 收掉这一次播放还没结束的后期和 FOV，不碰别的播放。
--   release()：立即断开这次绑定。同一条 track 要重播时先调它，否则两份绑定会让特效叠成两份。
-- 2026-12-17 实测：编辑模式逐帧 StepAnimations 和 playtest 正常 Play 都能触发 marker，偏差在 1 帧以内。
local VfxRuntime = {}

function VfxRuntime.bind(track: AnimationTrack, character: Model, plan, aura, templates, elements,
	onFire: ((string, number) -> ())?, kit: any?)
	local conns = {}
	-- 计划写了 element 的动作（冰冻、风刃）颜色固定，不跟玩家光环走
	local element = plan.element or (aura and aura.element) or "neutral"
	local palette = elements[element] or elements.neutral
	local timeScale = aura and aura.timeScale
	local state = { cancelled = false } -- 动作中途被打断时，特效程序的层一起收掉
	local ctxBase = { character = character, palette = palette, element = element, timeScale = timeScale,
		quality = aura and aura.quality, kit = kit, state = state, stage = aura and aura.stage,
		templates = templates } -- fx_layers 从里面找自造画笔 brush_<名字>
	local quality = kit and kit.quality(ctxBase) or 1
	local byMarker: { [string]: { any } } = {}
	for _, e in plan.effects do
		byMarker[e.marker] = byMarker[e.marker] or {}
		table.insert(byMarker[e.marker], e)
	end
	if onFire then -- 没挂特效的标记（比如给音效或判定用的）也要能查触发时刻
		for _, m in plan.markers or {} do
			byMarker[m.name] = byMarker[m.name] or {}
		end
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
		if state.cancelled then -- 延后的层还没放，动作就被打断了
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
	local finished = false
	local function finish()
		if finished then
			return
		end
		finished = true
		local pos, fadeOut = track.TimePosition, (plan.fade and plan.fade.out) or 0.1
		if not track.Looped and pos > 0.01 and pos < track.Length - fadeOut - 0.15 then
			state.cancelled = true
		end
		if kit then
			-- 留出淡出和最后一个包络的时间，再兜底复原（正常情况下各效果已经自己复原了）
			task.delay(1.5 / (timeScale or 1), kit.restore, state)
		end
	end
	table.insert(conns, track.Stopped:Connect(finish))
	local function release()
		finish()
		for _, c in conns do
			c:Disconnect()
		end
		table.clear(conns)
	end
	return conns, release
end

return VfxRuntime
