--!strict
-- 特效公共工具（不是模板）：画质分级、强度、时间包络、借用并复原全局属性、贴图表、找地面。
-- 文件名首字母大写的是共享模块（FxKit、Elements），小写的才是模板。VfxRuntime 把它放进 ctx.kit 传给模板。
-- 贴图有两套：自己画的（Kit.art = FxTextures，由 animgen textures 生成，上传后才有资产 id）优先；
-- 没有 id 时退回客户端自带的 rbxasset://textures/particles/。两套都没有第三方授权问题。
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

-- 自己画的贴图表：名字 → { id, layout, mode, fps?, scale }。由调用方赋值（Kit.art = require(FxTextures)），不赋就全用内置贴图。
Kit.art = {} :: { [string]: any }

-- 取某个角色（trail / flash / ember / spark / ring / mist）该用的贴图。
-- 顺序：params.art[role]（计划里点名）> 元素表 pal.art[role] > 内置贴图 fallback。返回 { id, custom, layout, mode, fps, scale }
function Kit.look(ctx, params, role: string, fallback: string?)
	local name = (params and params.art and params.art[role]) or (ctx.palette.art and ctx.palette.art[role])
	local t = name and Kit.art[name]
	if t and t.id and t.id ~= "" then
		return { id = t.id, custom = true, layout = t.layout, mode = t.mode, fps = t.fps, scale = t.scale or 1 }
	end
	local builtin = fallback or ctx.palette[role] or "sparkle"
	return { id = Kit.textures[builtin] or Kit.textures.sparkle, custom = false, scale = 1 }
end

-- 把贴图和序列帧设置穿到发射器上，返回尺寸倍数（贴图在格子里没画满，放大回来）
function Kit.dress(pe: ParticleEmitter, look): number
	pe.Texture = look.id
	if look.layout and look.layout ~= "None" then
		pe.FlipbookLayout = (Enum.ParticleFlipbookLayout :: any)[look.layout]
		pe.FlipbookMode = (Enum.ParticleFlipbookMode :: any)[look.mode or "OneShot"]
		if look.fps then
			pe.FlipbookFramerate = NumberRange.new(look.fps)
			pe.FlipbookStartRandom = true
		end
	end
	return look.scale or 1
end

-- 颜色越浅，同样亮度越容易烧成一片白（冰、雷、风），按明度往下调
function Kit.tame(c: Color3): number
	return math.clamp(1.25 - 0.6 * (0.3 * c.R + 0.59 * c.G + 0.11 * c.B), 0.6, 1)
end

-- 特效用的时钟（动画秒）。预览逐帧推进动画时跟着动画时间走，截图才和动作对得上；平时就是真实时间。
function Kit.clock(ctx): () -> number
	local track = ctx.track
	if ctx.timeScale and track then
		return function()
			return track.TimePosition
		end
	end
	return os.clock
end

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
			fn(Kit.envelope(t, attack, hold, release), t)
			task.wait()
		end
		if alive then
			fn(0, total)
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

-- 安全网：动作被打断或停止时把所有借用的属性复原，并删掉挂在镜头上的临时后期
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

-- 调色板里取颜色：名字是 main / accent / core / 或者直接给 Color3
function Kit.color(ctx, which: any): Color3
	if typeof(which) == "Color3" then
		return which
	end
	local pal = ctx.palette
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
