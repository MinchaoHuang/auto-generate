--!strict
-- 游戏里播放 animgen 产出的动作：一次调用完成 加载动画 → 绑特效（VfxRuntime）→ 绑程序化修饰（ProceduralLayers）→ 淡入播放。
--
-- 依赖由游戏传入（都在 `animgen game-kit` 生成的 Animgen 文件夹里）：
--   local Animgen = ReplicatedStorage.Animgen
--   local AnimgenPlayer = require(Animgen.AnimgenPlayer)
--   local player = AnimgenPlayer.new({
--     animations = require(Animgen.AnimgenAnimations),   -- clip 名 → { animationId, fps, fade, markers, effects, procedural }
--     VfxRuntime = require(Animgen.VfxRuntime),
--     ProceduralLayers = require(Animgen.ProceduralLayers),
--     elements = require(Animgen.Elements),
--     kit = require(Animgen.FxKit),
--     textures = require(Animgen.FxTextures),           -- 自己画的特效贴图（资产 id）；不传就用内置贴图
--     templates = { [模板名] = require(Animgen.Templates[模板名]), ... },
--   })
--   local track = player:play(character, "auto2_fire_uppercut", {
--     targets = { enemy = enemyHumanoidRootPart },   -- 给 look_at / hand_reach 用；不给就跳过这些层
--     aura = { element = "fire" },                   -- 特效元素跟随玩家当前光环
--   })
--   player:stop(track)   -- 提前打断时用，按 bundle 的淡出时间停
--
-- 谁来调：玩家角色在拥有它的客户端上调（纯表现，不影响物理和判定），NPC 可以在服务器或每个客户端上调。
-- 动画资产的归属：资产要和游戏同一个所有者（同一个用户或同一个群组），否则要给游戏授权 Use（见 `animgen grant`）。
local AnimgenPlayer = {}
AnimgenPlayer.__index = AnimgenPlayer

export type Deps = {
	animations: { [string]: any },
	VfxRuntime: any?,
	ProceduralLayers: any?,
	elements: any?,
	kit: any?,
	textures: any?,
	templates: { [string]: any }?,
}

function AnimgenPlayer.new(deps: Deps)
	local self = setmetatable({}, AnimgenPlayer)
	self.deps = deps
	if deps.kit and deps.textures then
		deps.kit.art = deps.textures
	end
	self.cache = setmetatable({}, { __mode = "k" }) -- animator → { clip → AnimationTrack }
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
	end
	local track = byClip[clip]
	if not track then
		local anim = Instance.new("Animation")
		anim.AnimationId = entry.animationId
		track = animator:LoadAnimation(anim)
		track.Priority = Enum.AnimationPriority.Action
		track.Looped = entry.loop == true
		byClip[clip] = track
	end
	return track, entry
end

function AnimgenPlayer:play(character: Model, clip: string, opts: any?): AnimationTrack?
	local o = opts or {}
	local track, entry = self:load(character, clip)
	if not track then
		return nil
	end
	local deps = self.deps
	local fade = entry.fade or {}
	local conns = {}
	if deps.VfxRuntime and entry.effects and #entry.effects > 0 then
		conns = deps.VfxRuntime.bind(track, character, entry, o.aura, deps.templates or {}, deps.elements or {},
			o.onMarker, deps.kit)
	end
	local handle = nil
	if deps.ProceduralLayers and entry.procedural and #entry.procedural > 0 and o.procedural ~= false then
		-- 先 bind 再 Play，淡入段也能锁脚
		handle = deps.ProceduralLayers.bind(track, character, entry.procedural, {
			targets = o.targets,
			fps = entry.fps,
			markers = entry.markers,
			fadeOut = fade.out,
		})
	end
	-- 特效连接跟这一次播放走：停了（包括被打断）就断开，下次 play 重新绑
	local stopConn
	stopConn = track.Stopped:Connect(function()
		stopConn:Disconnect()
		task.delay(2, function()
			for _, c in conns do
				c:Disconnect()
			end
		end)
	end)
	track:Play(fade["in"] or 0.1, o.weight or 1, o.speed or 1)
	return track
end

function AnimgenPlayer:stop(track: AnimationTrack?, clip: string?)
	if not track then
		return
	end
	local entry = clip and self.deps.animations[clip]
	local fade = entry and entry.fade or {}
	track:Stop(fade.out or 0.1)
end

return AnimgenPlayer
