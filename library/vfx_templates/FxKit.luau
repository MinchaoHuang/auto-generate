--!strict
-- 特效公共工具（不是模板）：画质分级、强度、时间包络、借用并复原全局属性、贴图表、找地面。
-- 文件名首字母大写的是共享模块（FxKit、Elements），小写的才是模板。VfxRuntime 把它放进 ctx.kit 传给模板。
-- 贴图只用 Roblox 客户端自带的 rbxasset://textures/particles/（随引擎分发，所有平台都有，不涉及第三方授权）。
local RunService = game:GetService("RunService")
local Players = game:GetService("Players")
local UserInputService = game:GetService("UserInputService")

local Kit = {}

Kit.textures = {
	sparkle = "rbxasset://textures/particles/sparkles_main.dds",
	spark = "rbxasset://textures/particles/fire_sparks_main.dds",
	fire = "rbxasset://textures/particles/fire_main.dds",
	smoke = "rbxasset://textures/particles/smoke_main.dds",
	flash = "rbxasset://textures/particles/explosion01_core_main.dds",
	shockwave = "rbxasset://textures/particles/explosion01_shockwave_main.dds",
	glow = "rbxasset://textures/particles/forcefield_glow_main.dds",
	vortex = "rbxasset://textures/particles/forcefield_vortex_main.dds",
	square = "rbxasset://textures/particles/SquareParticle.png",
}

-- 画质 0..1：1 = 全开（PC 高画质），0.5 左右 = 手机，<0.35 = 极简。
-- 顺序：ctx.quality（调用方指定）> 触屏设备上限 0.5 > 图形质量设置。
function Kit.quality(ctx): number
	if ctx.quality then
		return ctx.quality
	end
	if not RunService:IsRunning() then
		return 1 -- 编辑模式预览：全开
	end
	local q = 1
	local ok, level = pcall(function()
		return UserSettings().GameSettings.SavedQualityLevel.Value
	end)
	if ok and level and level > 0 then
		q = math.clamp(level / 10, 0.2, 1)
	end
	local okIn, pref = pcall(function()
		return UserInputService.PreferredInput
	end)
	if okIn and pref == Enum.PreferredInput.Touch then
		q = math.min(q, 0.5)
	end
	return q
end

-- 数量随画质和强度缩放，至少 1
function Kit.count(ctx, params, n: number): number
	local i = (params and params.intensity) or 1
	return math.max(1, math.floor(n * i * (0.35 + 0.65 * Kit.quality(ctx)) + 0.5))
end

function Kit.intensity(params): number
	return (params and params.intensity) or 1
end

-- 预览慢放：真实秒数 = 动画秒数 / timeScale
function Kit.secs(ctx, t: number): number
	return t / (ctx.timeScale or 1)
end

-- 包络：attack 内 0→1（ease-out），hold 保持，release 内 1→0（ease-in）
function Kit.envelope(t: number, attack: number, hold: number, release: number): number
	if t < 0 then
		return 0
	end
	if t < attack then
		local x = t / math.max(attack, 1e-3)
		return 1 - (1 - x) * (1 - x)
	end
	t -= attack
	if t < hold then
		return 1
	end
	t -= hold
	if t < release then
		local x = 1 - t / math.max(release, 1e-3)
		return x * x
	end
	return 0
end

-- 按动画时间驱动 fn(k, t)，k 是包络值；结束后调用 done。返回取消函数。
function Kit.animate(ctx, attack: number, hold: number, release: number, fn: (number, number) -> (), done: (() -> ())?)
	local ts = ctx.timeScale or 1
	local total = attack + hold + release
	local t0 = os.clock()
	local alive = true
	task.spawn(function()
		while alive do
			local t = (os.clock() - t0) * ts
			if t >= total then
				break
			end
			-- 出错也要走到 done，不然借来的镜头和后期属性没人还
			local ok, err = pcall(fn, Kit.envelope(t, attack, hold, release), t)
			if not ok then
				warn("特效包络出错：" .. tostring(err))
				break
			end
			task.wait()
		end
		if alive then
			pcall(fn, 0, total)
		end
		alive = false
		if done then
			done()
		end
	end)
	return function()
		alive = false
	end
end

-- 每帧调 fn(t)，t 是开始以来的动画秒数；到 total 或动作被打断时调 done。
-- 预览时 ctx.stage = {now = 秒, steps = {}}，由截图脚本推进，停住就真的停住。
function Kit.run(ctx, total: number, fn: (number) -> (), done: () -> ())
	local stage, state = ctx.stage, ctx.state
	local t0 = if stage then stage.now else os.clock()
	local conn: RBXScriptConnection?
	local alive = true
	local function step()
		if not alive then
			return
		end
		local t = if stage then stage.now - t0 else (os.clock() - t0) * (ctx.timeScale or 1)
		local ok, err = true, nil
		if t <= total and not (state and state.cancelled) then
			ok, err = pcall(fn, t)
			if ok then
				return
			end
			warn("特效层出错：" .. tostring(err))
			if stage then
				stage.error = tostring(err)
			end
		end
		alive = false
		if conn then
			conn:Disconnect()
		end
		done()
	end
	if stage then
		table.insert(stage.steps, step)
	else
		conn = RunService.Heartbeat:Connect(step)
	end
	step()
end

-- 只在“看这个角色的本地玩家”的屏幕上生效的效果（后期、镜头）用它判断。
-- 编辑模式预览（没在运行）也返回 true，这样 animgen vfx 的截图里能看到。
-- nearby（stud）> 0 时，别人的角色离本地玩家这么近也生效（比如旁观别人开光环）。
function Kit.isViewer(ctx, nearby: number?): boolean
	if not RunService:IsRunning() then
		return true
	end
	if not RunService:IsClient() then
		return false
	end
	local player = Players.LocalPlayer
	if not player then
		return false
	end
	if player.Character == ctx.character then
		return true
	end
	if nearby and nearby > 0 and player.Character and ctx.part then
		local root = player.Character:FindFirstChild("HumanoidRootPart")
		if root and root:IsA("BasePart") then
			return (root.Position - ctx.part.Position).Magnitude <= nearby
		end
	end
	return false
end

-- 借用全局属性（镜头 FOV、已有的 Bloom 等）：第一次借时记下原值，最后一个归还时复原。
-- 多个效果叠加时各自写“增量”，Kit 把增量加在原值上，不会互相覆盖，也不会复原成别人的中间值。
local borrowed: { [Instance]: { [string]: { base: any, deltas: { [any]: any } } } } = {}

local function apply(inst: Instance, prop: string)
	local rec = borrowed[inst] and borrowed[inst][prop]
	if not rec then
		return
	end
	local v = rec.base
	for _, d in rec.deltas do
		v = v + d
	end
	(inst :: any)[prop] = v
end

function Kit.borrow(inst: Instance, prop: string, key: any, delta: any)
	borrowed[inst] = borrowed[inst] or {}
	local rec = borrowed[inst][prop]
	if not rec then
		rec = { base = (inst :: any)[prop], deltas = {} }
		borrowed[inst][prop] = rec
	end
	rec.deltas[key] = delta
	apply(inst, prop)
end

function Kit.giveBack(inst: Instance, prop: string, key: any)
	local byProp = borrowed[inst]
	local rec = byProp and byProp[prop]
	if not rec then
		return
	end
	rec.deltas[key] = nil
	if next(rec.deltas) == nil then
		(inst :: any)[prop] = rec.base
		byProp[prop] = nil
		if next(byProp) == nil then
			borrowed[inst] = nil
		end
	else
		apply(inst, prop)
	end
end

-- 改镜头或后期的效果登记到这一次播放（ctx.state）名下，结束时注销。动作停止后只收这一次播放登记过的，
-- 不会碰到紧接着的下一招，或旁边别人正在放的效果。cancel 是 Kit.animate 返回的取消函数。
function Kit.holdScreen(ctx, key: any, cancel: () -> ())
	local state = ctx.state
	if state then
		state.screen = state.screen or {}
		state.screen[key] = cancel
	end
end

function Kit.freeScreen(ctx, key: any)
	local screen = ctx.state and ctx.state.screen
	if screen then
		screen[key] = nil
	end
end

-- 收掉一次播放还没结束的镜头和后期效果，各效果自己归还借用的属性
function Kit.restore(state)
	local screen = state.screen
	state.screen = nil
	for _, cancel in screen or {} do
		cancel()
	end
end

-- 全部清场：把所有借用的属性复原，并删掉挂在镜头上的临时后期。会连别的动作的效果一起收掉，
-- 只给查看器切换候选这类场合用；单个动作停止用 Kit.restore。
function Kit.restoreAll()
	for inst, byProp in borrowed do
		for prop, rec in byProp do
			pcall(function()
				(inst :: any)[prop] = rec.base
			end)
		end
	end
	table.clear(borrowed)
	local cam = workspace.CurrentCamera
	if cam then
		for _, c in cam:GetChildren() do
			if c.Name:sub(1, 10) == "AnimgenFx_" then
				c:Destroy()
			end
		end
	end
end

-- 角色脚下的地面点（向下射线，找不到就用 HumanoidRootPart 往下 3 stud）
function Kit.ground(ctx): Vector3
	local root = ctx.character and ctx.character:FindFirstChild("HumanoidRootPart")
	local origin = (root and (root :: BasePart).Position) or ctx.part.Position
	local params = RaycastParams.new()
	params.FilterType = Enum.RaycastFilterType.Exclude
	params.FilterDescendantsInstances = { ctx.character }
	local hit = workspace:Raycast(origin, Vector3.new(0, -12, 0), params)
	return hit and hit.Position or (origin - Vector3.new(0, 3, 0))
end

-- 调色板里取颜色：名字是 main / accent / core / deep（主色压暗，亮背景上勾边用）/ [r, g, b] / Color3
function Kit.color(ctx, which: any): Color3
	if typeof(which) == "Color3" then
		return which
	end
	if type(which) == "table" then
		return Color3.fromRGB(which[1], which[2], which[3])
	end
	local pal = ctx.palette
	if which == "deep" then
		return pal.main:Lerp(Color3.new(0, 0, 0), 0.45)
	end
	if which == "core" then
		return pal.core or Color3.new(1, 1, 1)
	end
	return pal[which or "main"] or pal.main
end

function Kit.attachment(parent: Instance, name: string, offset: Vector3?): Attachment
	local a = Instance.new("Attachment")
	a.Name = "AnimgenFx_" .. name
	if offset then
		a.Position = offset
	end
	a.Parent = parent
	return a
end

function Kit.later(ctx, t: number, fn: () -> ())
	task.delay(Kit.secs(ctx, t), fn)
end

return Kit
