--!strict
-- 游戏里播放 animgen 产出的动作：一次调用完成 加载动画 → 绑特效（VfxRuntime）→ 绑程序化修饰（ProceduralLayers）→ 淡入播放。
--
-- 依赖由游戏传入（都在 `animgen game-kit` 生成的 Animgen 文件夹里）：
--   local Animgen = ReplicatedStorage.Animgen
--   local AnimgenPlayer = require(Animgen.AnimgenPlayer)
--   local player = AnimgenPlayer.new({
--     animations = require(Animgen.AnimgenAnimations),   -- clip 名 → { animationId, fps, fade, loop, travel, markers, effects, procedural }
--     VfxRuntime = require(Animgen.VfxRuntime),
--     ProceduralLayers = require(Animgen.ProceduralLayers),
--     elements = require(Animgen.Elements),
--     kit = require(Animgen.FxKit),
--     templates = { [模板名] = require(Animgen.Templates[模板名]), ... },
--   })
--   local track = player:play(character, "auto2_fire_uppercut", {
--     targets = { enemy = enemyHumanoidRootPart },   -- 给 look_at / hand_reach 用；不给就跳过这些层
--     aura = { element = "fire" },                   -- 特效元素跟随玩家当前光环
--   })
--   player:stop(track)   -- 提前打断时用，按 bundle 的淡出时间停；循环动作（走、跑、待机）只有这样才会停
--
-- 会位移的动作（entry.travel）：播放时 HumanoidRootPart 留在起点，只有身体往前走；动作停下后，淡出的同时把
-- HumanoidRootPart 挪到身体所在的位置，画面上人停在原处，不会被拉回起点。路上有墙或别的角色就停在前面。
-- 不想挪就传 { travel = false }。客户端只会挪自己的角色，会位移的 NPC 动作要在服务器上播放。
--
-- 谁来调：玩家角色在拥有它的客户端上调（纯表现，不影响物理和判定），NPC 可以在服务器或每个客户端上调。
-- 动画资产的归属：资产要和游戏同一个所有者（同一个用户或同一个群组），否则要给游戏授权 Use（见 `animgen grant`）。
local Players = game:GetService("Players")
local RunService = game:GetService("RunService")

local AnimgenPlayer = {}
AnimgenPlayer.__index = AnimgenPlayer

export type Deps = {
	animations: { [string]: any },
	VfxRuntime: any?,
	ProceduralLayers: any?,
	elements: any?,
	kit: any?,
	templates: { [string]: any }?,
}

function AnimgenPlayer.new(deps: Deps)
	local self = setmetatable({}, AnimgenPlayer)
	self.deps = deps
	-- 用普通表加 Destroying 清理：弱表里的 Instance 没有别的 Lua 引用时会被提前回收，同一个动作就会加载成两条 track
	self.cache = {} -- animator → { clip → AnimationTrack }
	self.playing = {} -- track → { entry, release }，还没收尾的那一次播放
	return self
end

local function animatorOf(character: Model): Animator?
	local humanoid = character:FindFirstChildOfClass("Humanoid")
	if not humanoid then
		return nil
	end
	local animator = humanoid:FindFirstChildOfClass("Animator")
	if not animator then
		animator = Instance.new("Animator")
		animator.Parent = humanoid
	end
	return animator
end

-- 只加载不播放：提前加载可以避免第一次播放时等资产下载
function AnimgenPlayer:load(character: Model, clip: string): (AnimationTrack?, any)
	local entry = self.deps.animations[clip]
	if not entry then
		warn("[AnimgenPlayer] 没有这个动作：" .. tostring(clip))
		return nil, nil
	end
	local animator = animatorOf(character)
	if not animator then
		warn("[AnimgenPlayer] 角色没有 Humanoid：" .. character:GetFullName())
		return nil, entry
	end
	local byClip = self.cache[animator]
	if not byClip then
		byClip = {}
		self.cache[animator] = byClip
		animator.Destroying:Once(function()
			for _, t in byClip do
				local p = self.playing[t]
				if p then
					p.release()
				end
			end
			self.cache[animator] = nil
		end)
	end
	local track = byClip[clip]
	if not track then
		local anim = Instance.new("Animation")
		anim.AnimationId = entry.animationId
		track = animator:LoadAnimation(anim)
		-- 导出的 loop 是表 { period_s, natural_speed, in_place }，不循环时是 false。
		-- 循环动作一直在放，优先级要低于招式，不然出招时两个动作各占一半
		local loop = entry.loop
		track.Looped = loop ~= nil and loop ~= false
		track.Priority = if not track.Looped then Enum.AnimationPriority.Action
			elseif type(loop) == "table" and (loop.natural_speed or 0) > 0.5 then Enum.AnimationPriority.Movement
			else Enum.AnimationPriority.Idle
		byClip[clip] = track
	end
	return track, entry
end

-- 客户端只挪自己的角色；别人的角色和 NPC 的位置归服务器管，在服务器上播放时由服务器挪
local function mayMove(character: Model): boolean
	if RunService:IsServer() then
		return true
	end
	local me = Players.LocalPlayer
	return me ~= nil and me.Character == character
end

-- 动作停下后把 HumanoidRootPart 挪到身体所在的位置。每帧挪的量正好抵掉身体随淡出往回退的量。
-- travel 是每帧骨盆的水平位移 { {x, z}, ... }（HumanoidRootPart 坐标系，参考体型）。返回 finish()：立刻挪完剩下的。
local function carryRoot(track: AnimationTrack, character: Model, root: BasePart, travel: { { number } }, fps: number,
	scale: number): () -> ()
	local function at(t: number): Vector3
		local x = math.clamp(t * fps, 0, #travel - 1)
		local i = math.floor(x)
		local a, b = travel[i + 1], travel[math.min(i + 2, #travel)]
		return Vector3.new(a[1] + (b[1] - a[1]) * (x - i), 0, a[2] + (b[2] - a[2]) * (x - i)) * scale
	end
	local held = Vector3.zero -- 停下那一刻身体相对 HumanoidRootPart 的偏移
	local lastT, lastW = 0, 0
	local reach: number? = nil -- 前面有障碍时只走其中一段（0 到 1）
	local moved = Vector3.zero
	local stoppedAt = 0
	local conn: RBXScriptConnection
	local function moveTo(goal: Vector3)
		local r = reach
		if not r then
			r = 1
			local dist = held.Magnitude
			if dist > 0.05 then
				local params = RaycastParams.new()
				params.FilterType = Enum.RaycastFilterType.Exclude
				params.FilterDescendantsInstances = { character }
				params.RespectCanCollide = true
				local hit = workspace:Spherecast(root.Position, 1, root.CFrame:VectorToWorldSpace(held), params)
				if hit then
					r = math.clamp(hit.Distance / dist, 0, 1)
				end
			end
			reach = r
		end
		local step = goal * (r :: number) - moved
		if step.Magnitude > 1e-4 then
			moved += step
			root.CFrame += root.CFrame:VectorToWorldSpace(step)
		end
	end
	local done = false
	local function finish()
		if done then
			return
		end
		done = true
		conn:Disconnect()
		if character.Parent then
			moveTo(held)
		end
	end
	-- PreSimulation：这一帧的动画姿势已经算好、还没进物理，这时挪根和身体的回退正好同步
	conn = RunService.PreSimulation:Connect(function()
		if not character.Parent then
			finish()
			return
		end
		if track.IsPlaying then
			lastT, lastW = track.TimePosition, track.WeightCurrent
			held = at(lastT) * lastW
			stoppedAt = os.clock()
			return
		end
		-- 淡出时动画可能还在往前走，也可能停在原处；不让它倒回去
		lastT = math.max(lastT, track.TimePosition)
		local w = math.min(track.WeightCurrent, lastW)
		if w <= 0.01 or os.clock() - stoppedAt > 2 then
			finish()
			return
		end
		moveTo(held - at(lastT) * w)
	end)
	return finish
end

function AnimgenPlayer:play(character: Model, clip: string, opts: any?): AnimationTrack?
	local o = opts or {}
	local track, entry = self:load(character, clip)
	if not track then
		return nil
	end
	-- 同一个动作连着放用的是同一条 track：先收掉上一次的绑定，不然特效、锁脚都会叠成两份
	local previous = self.playing[track]
	if previous then
		previous.release()
	end
	local deps = self.deps
	local fade = entry.fade or {}
	local releaseFx, handle, finishCarry = nil, nil, nil
	if deps.VfxRuntime and entry.effects and #entry.effects > 0 then
		local _
		_, releaseFx = deps.VfxRuntime.bind(track, character, entry, o.aura, deps.templates or {}, deps.elements or {},
			o.onMarker, deps.kit)
	end
	local scale = 1
	if deps.ProceduralLayers and entry.procedural and #entry.procedural > 0 and o.procedural ~= false then
		-- 先 bind 再 Play，淡入段也能锁脚
		handle = deps.ProceduralLayers.bind(track, character, entry.procedural, {
			targets = o.targets,
			fps = entry.fps,
			markers = entry.markers,
			fadeOut = fade.out,
		})
		for _, L in entry.procedural do
			if L.layer == "root_fit" then -- 它会按腿长放大骨盆位移，挪根也要按同样的比例
				scale = deps.ProceduralLayers.legScale(character)
			end
		end
	end
	local root = character:FindFirstChild("HumanoidRootPart")
	if entry.travel and #entry.travel > 0 and not track.Looped and o.travel ~= false
		and root and root:IsA("BasePart") and mayMove(character) then
		finishCarry = carryRoot(track, character, root, entry.travel, entry.fps or 30, scale)
	end

	local stopConn: RBXScriptConnection
	local record = { entry = entry }
	function record.release()
		if self.playing[track] == record then
			self.playing[track] = nil
		end
		stopConn:Disconnect()
		if releaseFx then
			releaseFx()
		end
		if handle then
			handle.destroy()
		end
		if finishCarry then
			finishCarry()
		end
	end
	stopConn = track.Stopped:Connect(function()
		-- 特效连接留 2 秒，让最后一帧的 marker 放完；锁脚和挪根自己会在淡出后收尾，到时再 release 是空操作
		task.delay(2, function()
			if self.playing[track] == record and not track.IsPlaying then
				record.release()
			end
		end)
	end)
	self.playing[track] = record
	track:Play(fade["in"] or 0.1, o.weight or 1, o.speed or 1)
	return track
end

-- clip 可以不给：播放时已经记下这条 track 是哪个动作
function AnimgenPlayer:stop(track: AnimationTrack?, clip: string?)
	if not track then
		return
	end
	local record = self.playing[track]
	local entry = clip and self.deps.animations[clip] or record and record.entry
	local fade = entry and entry.fade or {}
	track:Stop(fade.out or 0.1)
end

return AnimgenPlayer
