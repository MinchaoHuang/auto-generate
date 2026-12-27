-- AnimgenPlayer / VfxRuntime / FxKit 的运行时测试。由 tests/test_player_runtime.py 拼在真源码后面，用官方 luau 命令行跑。
-- 前半段（到 MODULES 为止）是假的 Roblox 环境：时钟、信号、任务调度、CFrame（只有绕 Y 的旋转）、动画轨道。
local now = 0
local os = { clock = function() return now end }
local warnings = {}
local function warn(m) table.insert(warnings, m) end

local function signal()
	local s = { list = {} }
	function s:Connect(fn)
		local c = { fn = fn, live = true }
		function c:Disconnect() c.live = false end
		table.insert(s.list, c)
		return c
	end
	function s:Once(fn)
		local c; c = s:Connect(function(...) c:Disconnect() fn(...) end)
		return c
	end
	function s:Fire(...)
		for _, c in table.clone(s.list) do
			if c.live then c.fn(...) end
		end
	end
	function s:count()
		local n = 0
		for _, c in s.list do if c.live then n += 1 end end
		return n
	end
	return s
end

local queue = {}
local function resume(co, ...)
	local ok, err = coroutine.resume(co, ...)
	if not ok then error(err) end
end
local task = {
	delay = function(t, fn, ...)
		local args = { ... }
		table.insert(queue, { at = now + t, co = coroutine.create(function() fn(table.unpack(args)) end) })
	end,
	spawn = function(fn) resume(coroutine.create(fn)) end,
	wait = function()
		table.insert(queue, { at = now + 1e-6, co = coroutine.running() })
		coroutine.yield()
	end,
}

local V = {}
V.__index = function(v, k)
	if k == "Magnitude" then return math.sqrt(v.X ^ 2 + v.Y ^ 2 + v.Z ^ 2) end
	return V[k]
end
local Vector3 = {}
function Vector3.new(x, y, z) return setmetatable({ X = x or 0, Y = y or 0, Z = z or 0 }, V) end
V.__add = function(a, b) return Vector3.new(a.X + b.X, a.Y + b.Y, a.Z + b.Z) end
V.__sub = function(a, b) return Vector3.new(a.X - b.X, a.Y - b.Y, a.Z - b.Z) end
V.__mul = function(a, k) return Vector3.new(a.X * k, a.Y * k, a.Z * k) end
Vector3.zero = Vector3.new()
local C = {}
C.__index = C
local function cframe(p, yaw) return setmetatable({ Position = p, yaw = yaw }, C) end
C.__add = function(c, v) return cframe(c.Position + v, c.yaw) end
function C.VectorToWorldSpace(c, v)
	local s, k = math.sin(c.yaw), math.cos(c.yaw)
	return Vector3.new(v.X * k + v.Z * s, v.Y, -v.X * s + v.Z * k)
end

local Enum = setmetatable({}, { __index = function(_, a)
	return setmetatable({}, { __index = function(_, b) return a .. "." .. b end })
end })
local RaycastParams = { new = function() return {} end }
local IS_SERVER = false
local RunService = { PreSimulation = signal(), Heartbeat = signal() }
function RunService:IsServer() return IS_SERVER end
function RunService:IsClient() return not IS_SERVER end
function RunService:IsRunning() return true end
local Players = { LocalPlayer = {} }
local camera = { FieldOfView = 70, kids = {}, GetChildren = function(c) return table.clone(c.kids) end }
local wall = nil -- 离起点多远有障碍
local workspace = { CurrentCamera = camera }
function workspace:Spherecast(_, _, dir) return wall and wall < dir.Magnitude and { Distance = wall } or nil end
local game = { GetService = function(_, n)
	return ({ RunService = RunService, Players = Players })[n] or { FindFirstChildOfClass = function() return nil end }
end }
local Instance = { new = function(cls)
	return { ClassName = cls, Destroy = function(e)
		local i = table.find(camera.kids, e)
		if i then table.remove(camera.kids, i) end
	end }
end }
local Color3 = {}
function Color3.new() return { Lerp = function() return Color3.new() end } end

local tracks = {}
local LENGTH = 2
local function newTrack(markers)
	local t = { IsPlaying = false, TimePosition = 0, WeightCurrent = 0, Length = LENGTH, Looped = false, Stopped = signal(),
		sig = {}, markers = markers, target = 0, rate = 0 }
	function t:GetMarkerReachedSignal(n) t.sig[n] = t.sig[n] or signal() return t.sig[n] end
	function t:Play(fade) t.IsPlaying, t.TimePosition, t.target, t.rate = true, 0, 1, 1 / math.max(fade, 1e-3) end
	function t:Stop(fade)
		if not t.IsPlaying then return end
		t.IsPlaying, t.target, t.rate = false, 0, 1 / math.max(fade, 1e-3)
		t.Stopped:Fire()
	end
	table.insert(tracks, t)
	return t
end

local function newCharacter(yaw)
	local root = { CFrame = cframe(Vector3.new(10, 3, -4), yaw or 0), Anchored = false }
	setmetatable(root, { __index = function(r, k) return k == "Position" and rawget(r, "CFrame").Position or nil end })
	function root:IsA() return true end
	local animator = { Destroying = signal(), loads = 0 }
	function animator:LoadAnimation() animator.loads += 1 return newTrack({ hit = 1 }) end
	local hum = { FindFirstChildOfClass = function() return animator end }
	local ch = { Parent = {}, root = root, animator = animator }
	function ch:FindFirstChildOfClass() return hum end
	function ch:FindFirstChild(n) return n == "HumanoidRootPart" and root or nil end
	function ch:GetFullName() return "rig" end
	Players.LocalPlayer.Character = ch
	return ch
end

-- 一帧：任务 → 动画（时间、权重、marker、自然结束）→ PreSimulation
local DT = 1 / 60
local function step()
	now += DT
	local due, rest = {}, {}
	for _, q in queue do table.insert(q.at <= now and due or rest, q) end
	queue = rest
	for _, q in due do resume(q.co) end
	for _, t in tracks do
		if t.IsPlaying then
			local a, b = t.TimePosition, t.TimePosition + DT
			for n, at in t.markers do
				if a < at and b >= at and t.sig[n] then t.sig[n]:Fire() end
			end
			t.TimePosition = b
			if b >= t.Length then
				if t.Looped then t.TimePosition = b - t.Length else t.TimePosition = t.Length t:Stop(0.2) end
			end
		end
		local d = t.target - t.WeightCurrent
		t.WeightCurrent += math.clamp(d, -t.rate * DT, t.rate * DT)
	end
	RunService.PreSimulation:Fire(DT)
	RunService.Heartbeat:Fire(DT)
end
local function run(s, each)
	for _ = 1, math.floor(s / DT + 0.5) do
		step()
		if each then each() end
	end
end

--MODULES--

local TRAVEL = {}
for f = 0, 60 do TRAVEL[f + 1] = { 0, -5.8 * f / 60 } end
local handles = 0
local Procedural = {
	legScale = function() return 1.2 end,
	bind = function()
		handles += 1
		local gone = false
		return { destroy = function() if not gone then gone = true handles -= 1 end end }
	end,
}
local fired = 0
local impulses = 0
local templates = {
	burst = { play = function() fired += 1 end },
	-- 和 camera_impulse 同样的借用方式
	fov = { play = function(ctx, p)
		impulses += 1
		CameraImpulse.play(ctx, p)
	end },
	post = { play = function(ctx, p)
		local e = PostFx.play(ctx, p) -- 假环境里 Parent 不会自动进子级列表，这里补上
		table.insert(camera.kids, e)
	end },
}
local function make(entry)
	entry.animationId, entry.fps, entry.fade = "x", 30, { ["in"] = 0.1, out = 0.2 }
	return AnimgenPlayer.new({ animations = { a = entry, b = entry.other }, VfxRuntime = VfxRuntime,
		ProceduralLayers = Procedural, elements = { neutral = {} }, kit = FxKit, templates = templates })
end
local BURST = { { marker = "hit", template = "burst" } }
local PROC = { { layer = "root_fit" } }

local tests = {}

function tests.replay_soon_fires_effects_once()
	local ch = newCharacter()
	local p = make({ effects = BURST, procedural = PROC })
	for i = 1, 3 do
		fired = 0
		local t = p:play(ch, "a")
		assert(handles == 1, "锁脚叠了 " .. handles .. " 份")
		run(1.5)
		assert(fired == 1, "第 " .. i .. " 次播放放了 " .. fired .. " 份特效")
		p:stop(t)
		run(0.3)
	end
	-- 没停就重播也一样
	p:play(ch, "a")
	run(0.5)
	fired = 0
	p:play(ch, "a")
	run(1.5)
	assert(fired == 1, "没停就重播放了 " .. fired .. " 份特效")
	run(6)
	assert(next(p.playing) == nil and handles == 0, "播完没清理")
	assert(tracks[#tracks].sig.hit:count() == 0, "播完还有特效连接")
	assert(ch.animator.loads == 1)
end

function tests.interrupted_play_drops_delayed_effects()
	local ch = newCharacter()
	local p = make({ effects = { { marker = "hit", template = "burst", delay = 0.5 } } })
	fired = 0
	local t = p:play(ch, "a")
	run(1.2)
	p:stop(t)
	run(1)
	assert(fired == 0, "打断后还放了延后的特效")
end

function tests.stop_does_not_cut_next_moves_camera()
	local ch = newCharacter()
	local long = { fov_kick = 10, fov_attack = 0.1, fov_release = 3, amplitude = 0 }
	local p = make({ effects = {}, other = {} })
	p.deps.animations = {
		a = { fps = 30, fade = { out = 0.2 }, effects = { { marker = "hit", template = "fov", params = long } } },
		b = { fps = 30, fade = { out = 0.2 }, effects = { { marker = "hit", template = "fov", params = long } } },
	}
	local a = p:play(ch, "a")
	run(1.1)
	assert(camera.FieldOfView > 75)
	p:stop(a)
	p:play(ch, "b") -- 第 1 秒开始自己的镜头冲击；a 的兜底复原在第 1.5 秒
	run(1.4)
	local before = camera.FieldOfView
	run(0.2) -- 跨过 a 的复原点：只去掉 a 的那一份
	assert(camera.FieldOfView > 74, "下一招的镜头被切断：" .. before .. " → " .. camera.FieldOfView)
	run(6)
	assert(math.abs(camera.FieldOfView - 70) < 1e-6, "FOV 没复原：" .. camera.FieldOfView)
end

function tests.stop_does_not_cut_next_moves_post()
	local ch = newCharacter()
	local p = make({ effects = {} })
	local fx = { { marker = "hit", template = "post", params = { effects = { "color" }, hold = 3 } } }
	p.deps.animations = { a = { fps = 30, effects = fx }, b = { fps = 30, effects = fx } }
	local a = p:play(ch, "a")
	run(1.1)
	p:stop(a)
	p:play(ch, "b")
	run(1.2)
	assert(#camera.kids == 2)
	run(0.5) -- 跨过 a 的复原点
	assert(#camera.kids == 1, "a 停下后应该只剩下一招的后期，现在有 " .. #camera.kids)
	run(6)
	assert(#camera.kids == 0, "后期没清理")
end

function tests.failing_effect_still_gives_back()
	local ctx = { state = {} }
	local n, done = 0, false
	FxKit.animate(ctx, 0, 1, 0, function() n += 1 if n == 3 then error("x") end end, function() done = true end)
	run(0.2)
	assert(done, "效果出错后没有归还")
end

function tests.loops_keep_looping()
	local ch = newCharacter()
	local function play(loop)
		local p = make({ loop = loop, effects = BURST, travel = nil })
		local t = p:play(ch, "a")
		fired = 0
		run(LENGTH * 2.6)
		return t, p
	end
	local walk, p = play({ period_s = 2, natural_speed = 3.7, in_place = true })
	assert(walk.IsPlaying, "走路没循环")
	assert(fired == 3, "循环 3 圈放了 " .. fired .. " 次特效")
	assert(walk.Priority == "AnimationPriority.Movement", walk.Priority)
	p:stop(walk)
	run(3)
	assert(not walk.IsPlaying and walk.sig.hit:count() == 0)
	local idle = play({ period_s = 2, natural_speed = 0, in_place = true })
	assert(idle.IsPlaying and idle.Priority == "AnimationPriority.Idle")
	idle:Stop(0)
	local once = play(false)
	assert(not once.IsPlaying and once.Priority == "AnimationPriority.Action")
end

-- 画面上身体的水平位置 = 根 + 权重 × 骨盆位移（按腿长放大）
local function body(ch, t, scale)
	local x = math.clamp(t.TimePosition * 30, 0, 60)
	return ch.root.Position + ch.root.CFrame:VectorToWorldSpace(Vector3.new(0, 0, -5.8 * x / 60 * scale * t.WeightCurrent))
end

local function travelCase(yaw, stopAt, proc)
	local ch = newCharacter(yaw)
	local p = make({ travel = TRAVEL, procedural = proc, effects = {} })
	local scale = proc and 1.2 or 1
	local from = ch.root.Position
	local t = p:play(ch, "a")
	run(stopAt or LENGTH - 0.02)
	assert((ch.root.Position - from).Magnitude == 0, "播放中根不该动")
	local at = body(ch, t, scale)
	if stopAt then p:stop(t) end
	local worst = 0
	run(1, function() worst = math.max(worst, (body(ch, t, scale) - at).Magnitude) end)
	return ch, worst, (ch.root.Position - from).Magnitude, scale
end

function tests.travel_ends_where_the_body_is()
	for _, yaw in { 0, 1.1, math.pi } do
		for _, proc in { false, PROC } do
			local _, slip, dist, scale = travelCase(yaw, nil, proc or nil)
			assert(slip < 0.15, "播完身体滑了 " .. slip)
			assert(math.abs(dist - 5.8 * scale) < 0.15, "根挪了 " .. dist)
		end
	end
end

function tests.interrupted_travel_stays_too()
	local _, slip, dist = travelCase(0.4, 1)
	assert(slip < 0.15 and math.abs(dist - 2.9) < 0.15, slip .. " " .. dist)
end

function tests.travel_stops_at_walls()
	wall = 2
	local _, _, dist = travelCase(0)
	wall = nil
	assert(math.abs(dist - 2) < 0.05, "穿墙：" .. dist)
end

function tests.travel_replay_accumulates()
	local ch = newCharacter()
	local p = make({ travel = TRAVEL, effects = {} })
	local from = ch.root.Position
	p:play(ch, "a")
	run(LENGTH + 0.05) -- 刚进淡出就接着再来一次
	local t = p:play(ch, "a")
	assert(math.abs((ch.root.Position - from).Magnitude - 5.8) < 0.15)
	run(LENGTH + 1)
	assert(math.abs((ch.root.Position - from).Magnitude - 11.6) < 0.3)
	assert(not t.IsPlaying)
end

function tests.travel_only_moves_own_character()
	local function dist(server, opts)
		local ch = newCharacter()
		Players.LocalPlayer.Character = nil
		IS_SERVER = server
		local from = ch.root.Position
		make({ travel = TRAVEL, effects = {} }):play(ch, "a", opts)
		run(LENGTH + 1)
		IS_SERVER = false
		return (ch.root.Position - from).Magnitude
	end
	assert(dist(false) == 0, "客户端挪了别人的角色")
	assert(dist(true) > 5, "服务器没挪 NPC")
	assert(dist(true, { travel = false }) == 0)
end

local names = {}
for n in tests do table.insert(names, n) end
table.sort(names)
for _, n in names do
	queue, tracks, handles = {}, {}, 0
	RunService.PreSimulation, RunService.Heartbeat = signal(), signal()
	local ok, err = pcall(tests[n])
	print((ok and "ok " or "FAIL ") .. n .. (ok and "" or " " .. tostring(err)))
end
