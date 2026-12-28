--!nonstrict
-- 不耐烦点脚：每次脚尖落地，头顶冒一股红色怒气（越来越急、越来越大），
-- 摇头时先憋一下，再“噗”地喷出一大团，随后碎成小团散掉。
local TAPS = { 0.65, 1.20, 1.60, 2.00, 2.40, 2.80, 3.13, 3.47, 3.73, 4.00, 4.27 }
local BURST = 3.73
local FINISH = 5.6

-- birth, 大小, 上升高度, 侧甩（角色右手为正）, 球的数量
local STRANDS = {
	{ 0.67, 0.92, 1.70, 0.10, 8 },
	{ 1.21, 0.96, 1.80, -0.15, 8 },
	{ 1.61, 1.00, 1.90, 0.15, 8 },
	{ 2.01, 1.02, 1.95, -0.15, 8 },
	{ 2.41, 1.00, 2.05, 0.18, 8 },
	{ 2.81, 1.10, 2.15, -0.18, 8 },
	{ 3.14, 1.18, 2.20, 0.20, 8 },
	{ 3.88, 1.00, 1.05, 2.10, 8 }, -- 摇头甩向右
	{ 4.14, 0.92, 1.00, -2.10, 8 }, -- 摇头甩向左
}
local SLOTS, PER = 5, 8
local STEP, LIFE = 0.045, 0.95

local DEEP = Color3.fromRGB(150, 8, 22)
local RED = Color3.fromRGB(226, 26, 30)
local HOT = Color3.fromRGB(255, 92, 48)
local FLASH = Color3.fromRGB(255, 196, 92)
local DUST = Color3.fromRGB(214, 196, 168)
local SMOKE = "rbxasset://textures/particles/smoke_main.dds"

local HIDE = CFrame.new(0, -400, 0)

local function clamp01(x) return math.clamp(x, 0, 1) end
local function outCubic(x) x = 1 - clamp01(x) return 1 - x * x * x end
local function smooth(x) x = clamp01(x) return x * x * (3 - 2 * x) end
local function hash(i, k)
	local v = math.sin(i * 127.1 + k * 311.7) * 43758.5453
	return v - math.floor(v)
end
local function ramp(h) -- 0 底部暗红，1 顶部亮红橙
	h = clamp01(h)
	if h < 0.5 then return DEEP:Lerp(RED, h * 2) end
	return RED:Lerp(HOT, (h - 0.5) * 2 * 0.75)
end

return function(character, folder)
	local root = character:FindFirstChild("HumanoidRootPart")
	local head = character:FindFirstChild("Head")
	local tapFoot = character:FindFirstChild("LeftFoot")
	local restFoot = character:FindFirstChild("RightFoot")

	local look = root.CFrame.LookVector
	local fwd = Vector3.new(look.X, 0, look.Z).Unit
	local right = Vector3.new(-fwd.Z, 0, fwd.X)
	local UP = Vector3.new(0, 1, 0)
	local groundY = math.min(tapFoot.Position.Y - tapFoot.Size.Y / 2, restFoot.Position.Y - restFoot.Size.Y / 2)
	local S = math.clamp((head.Position.Y - groundY) / 5.76, 0.4, 4)

	local function newPart(parent, neon)
		local p = Instance.new("Part")
		p.Anchored = true
		p.CanCollide = false
		p.CanTouch = false
		p.CanQuery = false
		p.CastShadow = false
		p.Material = neon and Enum.Material.Neon or Enum.Material.Plaster -- 哑光，不要气球那种反光
		p.TopSurface = Enum.SurfaceType.Smooth
		p.BottomSurface = Enum.SurfaceType.Smooth
		p.Transparency = 1
		p.Size = Vector3.new(0.05, 0.05, 0.05)
		p.CFrame = HIDE
		local m = Instance.new("SpecialMesh")
		m.MeshType = Enum.MeshType.Sphere
		m.Parent = p
		p.Parent = parent
		return p
	end
	local function pool(n, parent, neon)
		local list = {}
		for i = 1, n do list[i] = newPart(parent, neon) end
		return list
	end
	local function hide(p)
		if p.Transparency ~= 1 then
			p.Transparency = 1
			p.CFrame = HIDE
		end
	end
	-- 椭球：axis 方向长 long，横向粗 wide（直径，stud，已含体型缩放）
	local function put(p, pos, axis, long, wide, color, tr)
		if long < 0.03 or wide < 0.02 then hide(p) return end
		p.Size = Vector3.new(wide, wide, long)
		local up = math.abs(axis.Y) > 0.95 and fwd or UP
		p.CFrame = CFrame.lookAt(pos, pos + axis, up)
		p.Color = color
		p.Transparency = tr or 0
	end

	-- 一团烟 = 哑光小实心核（给体积和明暗）+ 朝向镜头的软烟片（给毛边），烟片用 Beam 画，完全由 t 决定
	local sprites = {}
	local function gasPool(n, parent)
		local list = {}
		for i = 1, n do
			local p = newPart(parent)
			local a0, a1 = Instance.new("Attachment"), Instance.new("Attachment")
			a0.Parent = p
			a1.Parent = p
			local b = Instance.new("Beam")
			b.Attachment0 = a0
			b.Attachment1 = a1
			b.FaceCamera = true
			b.Segments = 1
			b.CurveSize0 = 0
			b.CurveSize1 = 0
			b.Texture = SMOKE
			b.TextureMode = Enum.TextureMode.Stretch
			b.TextureLength = 1
			b.TextureSpeed = 0
			b.LightEmission = 0
			b.LightInfluence = 0.35
			b.Enabled = false
			b.Parent = p
			sprites[p] = { beam = b, a0 = a0, a1 = a1 }
			list[i] = p
		end
		return list
	end
	local function hideGas(p)
		sprites[p].beam.Enabled = false
		hide(p)
	end
	-- r 半径，st 沿 axis 的拉伸，gone 0→1：核先缩没，烟片继续胀开、变淡
	-- core 核占半径的比例（0 = 只有软烟），tilt 烟片的转角
	local function gas(p, pos, axis, st, r, color, gone, core, tilt)
		if r < 0.02 or gone >= 0.995 then hideGas(p) return end
		local c = 2 * r * core * (1 - smooth(gone / 0.45)) * S
		if c > 0.03 then
			put(p, pos, axis, c * st, c / math.sqrt(st), color, 0)
		else
			p.Transparency = 1
			p.CFrame = CFrame.new(pos)
		end
		local sp = sprites[p]
		local d = 3.1 * r * (1 + 0.45 * gone) * S
		local dir = right * math.sin(tilt) + UP * math.cos(tilt)
		if st > 1.02 then dir = (axis + dir * 0.25).Unit end
		local half = dir * (d * math.sqrt(st) / 2)
		sp.a0.WorldPosition = pos - half
		sp.a1.WorldPosition = pos + half
		local b = sp.beam
		b.Width0 = d
		b.Width1 = d
		b.ZOffset = r * core * S * 1.15
		b.Color = ColorSequence.new(color)
		b.Transparency = NumberSequence.new(clamp01(0.08 + 0.92 * gone ^ 1.3))
		b.Enabled = true
	end

	local slots = {}
	for i = 1, SLOTS do slots[i] = gasPool(PER, folder) end
	local mound = gasPool(5, folder)
	local cloud = gasPool(42, folder)
	local stem = gasPool(10, folder)
	local bits = gasPool(10, folder)
	local streaks = pool(11, folder, true)
	local dust = gasPool(6, folder)
	local dashes = pool(5, folder, true)

	-- 红光跟着头顶
	local holder = newPart(folder)
	local att = Instance.new("Attachment")
	att.Parent = holder
	local light = Instance.new("PointLight")
	light.Color = Color3.fromRGB(255, 50, 30)
	light.Range = 9 * S
	light.Brightness = 0
	light.Shadows = false
	light.Parent = att

	local memo = {} -- 每股气出口的位置，第一次用到时记下，之后不再跟头走

	local function crown()
		return head.Position + head.CFrame.UpVector * (head.Size.Y * 0.42)
	end
	local function remember(key, value)
		if memo[key] == nil then memo[key] = value() end
		return memo[key]
	end

	local function strand(i, t, list)
		local d = STRANDS[i]
		local size, rise, side = d[2], d[3], d[4]
		for k = 1, #list do
			local age = t - d[1] - (k - 1) * STEP
			local life = LIFE + 0.22 * (1 - k / PER)
			if k > d[5] or age < 0 or age >= life then
				hideGas(list[k])
			else
				local from = remember(i * 100 + k, crown)
				local function at(a)
					local q = outCubic(a / 0.75)
					local h = rise * q + 0.45 * a
					local swirl = math.sin(h * 2.3 + i * 1.9) * 0.24 * q
					local curl = math.cos(h * 2.0 + i) * 0.14 * q
					return from + (UP * h + right * (side * q + swirl) + fwd * curl
						+ (right * (hash(i, k) - 0.5) + fwd * (hash(k, i) - 0.5)) * 0.42 * q) * S
				end
				local pos = at(age)
				local vel = at(age + 0.02) - pos
				local speed = vel.Magnitude / 0.02 / S
				local r = size * (0.54 - 0.038 * (k - 1)) * (0.85 + 0.3 * hash(k, i + 7))
				r *= 0.42 + 0.58 * smooth(age / 0.20)
				local gone = smooth((age - life * 0.45) / (life * 0.55))
				r *= 1 - 0.35 * gone
				local st = 1 + clamp01(speed / 7) * 0.7
				local axis = vel.Magnitude > 1e-4 and vel.Unit or UP
				gas(list[k], pos, axis, st, r,
					HOT:Lerp(ramp(0.9 - (k - 1) / 9), smooth(age / 0.16)), gone, 0.72, (hash(i, k) - 0.5) * 2)
			end
		end
	end

	return function(t)
		local top = crown()

		-- 1. 一股一股的怒气
		for s = 1, SLOTS do
			local active
			for i = 1, #STRANDS do
				local a = t - STRANDS[i][1]
				if (i - 1) % SLOTS == s - 1 and a >= 0 and a < 1.6 then active = i end
			end
			if active then
				strand(active, t, slots[s])
			else
				for _, p in slots[s] do hideGas(p) end
			end
		end

		-- 2. 憋气：头顶鼓起一小堆，抖，喷之前压扁
		local w = (t - 3.36) / (BURST - 3.36)
		for k, p in mound do
			if w <= 0 or w >= 1 then
				hideGas(p)
			else
				local grow = smooth(w / 0.75) * (1 - 0.35 * smooth((w - 0.78) / 0.22))
				local ang = k * math.pi * 2 / 4
				local off = k == 5 and UP * (0.36 * grow)
					or (right * math.cos(ang) + fwd * math.sin(ang)) * (0.38 * grow)
				local jit = right * (math.sin(t * 70 + k * 2) * 0.04 * grow)
				local r = (k == 5 and 0.44 or 0.32) * grow
				gas(p, top + (off + jit + UP * 0.08) * S, UP, 1, r,
					ramp(k == 5 and 0.95 or 0.5):Lerp(FLASH, 0.45 * smooth((w - 0.6) / 0.4)), 0, 0.75, k * 1.3)
			end
		end

		-- 3. 噗！一大团
		local e = t - BURST
		if e >= 0 and e < FINISH - BURST then
			local from = remember("burst", crown)
			local pop = outCubic(e / 0.26)
			local over = 1 + 0.13 * math.sin(clamp01((e - 0.06) / 0.34) * math.pi)
			local center = from + UP * ((0.35 + 1.22 * outCubic(e / 0.32) + 0.16 * e) * S)
			local n = #cloud
			for j, p in cloud do
				local inner = j <= 8
				local m = inner and 8 or n - 8
				local idx = inner and j or j - 8
				local y = 1 - 2 * (idx - 0.5) / m
				local ring = math.sqrt(1 - y * y)
				local ang = idx * 2.39996 + 0.35 * e -- 慢慢翻滚
				local spread = (inner and 0.58 or 0.84 + 0.30 * hash(j, 3)) * pop * over
				-- 散的时候外圈先散，从下往上
				local die = 0.42 + 0.50 * hash(j, 5) + 0.18 * (y + 1) / 2 + (inner and 0.12 or 0)
				local gone = smooth((e - die) / 0.75)
				local drift = smooth((e - 0.45) / 1.2)
				local reach = spread * (1 + 0.35 * drift)
				local wob = math.sin(e * 5 + j * 1.7) * 0.07
				local bottom = y < 0 and 0.72 or 1 -- 底部平一点，更像蘑菇云的帽子
				local off = right * (math.cos(ang) * ring * 1.60 * reach + wob)
					+ UP * (y * 0.98 * bottom * reach + 0.35 * drift * hash(j, 8))
					+ fwd * (math.sin(ang) * ring * 1.35 * reach)
				local r = (inner and 0.98 or 0.34 + 0.44 * hash(j, 11)) * (1 + 0.09 * math.sin(e * 9 + j * 2.4)) * (0.30 + 0.70 * pop) * (1 - 0.3 * gone)
				local tint = ramp(0.46 + 0.46 * y + 0.30 * (hash(j, 13) - 0.5) - 0.25 * drift)
				-- 上半圈拉成往外往上舔的火苗状，不然像一串葡萄
				local lick = inner and 1 or 1 + (0.12 + 0.34 * hash(j, 17)) * clamp01(y + 0.55)
				local axis = (off + UP * 0.7).Unit
				gas(p, center + off * S, axis, lick, r,
					HOT:Lerp(FLASH, 0.5):Lerp(tint, smooth(e / 0.13)), gone, inner and 0.85 or 0.68, j * 1.7 + 0.5 * e)
			end
			-- 连着头顶的烟柱，出口跟着摇头走，所以会扭
			for k, p in stem do
				local a = e - (k - 1) * 0.045
				if a < 0 or a > 0.62 then
					hideGas(p)
				else
					local o = remember("stem" .. k, crown)
					local q = outCubic(a / 0.5)
					local pos = o:Lerp(center, 0.25 * q) + UP * (1.25 * q * S)
					local r = 0.24 + 0.24 * q
					gas(p, pos, UP, 1.3, r, HOT:Lerp(RED, smooth(a / 0.25)), smooth((a - 0.25) / 0.37), 0.72, k)
				end
			end
			-- 崩出去的小团
			for k, p in bits do
				local a = e - 0.03
				local life = 0.5 + 0.35 * hash(k, 21)
				if a < 0 or a > life then
					hideGas(p)
				else
					local ang = (k - 0.5) / #bits * math.pi * 2
					local dir = (right * math.cos(ang) + fwd * (math.sin(ang) * 0.85) + UP * (0.05 + 0.55 * hash(k, 23))).Unit
					local dist = (1.9 + 1.0 * hash(k, 25)) * outCubic(a / 0.5)
					local pos = from + UP * (1.45 * S) + (dir * dist + UP * (0.5 * a - 0.5 * a * a)) * S
					local r = 0.24 + 0.14 * hash(k, 27)
					local st = 1 + 1.4 * (1 - clamp01(a / 0.22))
					gas(p, pos, dir, st, r, HOT:Lerp(RED, clamp01(a / 0.3)), smooth((a - life * 0.3) / (life * 0.7)), 0.55, k)
				end
			end
			-- 喷发瞬间的放射短线
			local sa = e / 0.24
			for k, p in streaks do
				if sa >= 1 then
					hide(p)
				else
					local ang = (k - 1) / (#streaks - 1) * math.pi * 1.24 - math.pi * 0.12
					local dir = right * math.cos(ang) + UP * math.sin(ang)
					local base = 1.2 + 2.0 * outCubic(sa)
					local len = (0.95 + 0.4 * (k % 2)) * (1 - sa * sa)
					put(p, from + (UP * 1.3 + dir * (base + len / 2)) * S, dir, len * S, 0.15 * (1 - sa) * S,
						FLASH:Lerp(HOT, sa), 0)
				end
			end
		else
			for _, list in { cloud, stem, bits } do
				for _, p in list do hideGas(p) end
			end
			for _, p in streaks do hide(p) end
		end

		-- 4. 脚尖落地：小小一圈尘土，加几道火气的短划
		local tap, ta
		for i, at in TAPS do
			if t >= at and t - at < 0.36 then tap, ta = i, t - at end
		end
		if tap then
			local toe = remember("toe" .. tap, function()
				local c = tapFoot.CFrame
				local p = c.Position + c.LookVector * (tapFoot.Size.Z * 0.42)
				return Vector3.new(p.X, groundY, p.Z)
			end)
			local power = 0.75 + 0.05 * tap
			local q = outCubic(ta / 0.28)
			for k, p in dust do
				local ang = (k - 1) / 5 * math.pi * 1.5 - math.pi * 0.25
				local dir = right * math.cos(ang) + fwd * math.sin(ang)
				local r = (0.21 + 0.08 * hash(k, tap)) * power * (0.6 + 0.6 * q)
				gas(p, toe + (dir * (0.22 + 0.55 * q * power) + UP * (0.16 + 0.14 * q)) * S, UP, 1, r,
					DUST, 0.25 + 0.75 * smooth(ta / 0.36), 0, k * 1.9)
			end
			local da = ta / 0.17
			for k, p in dashes do
				if da >= 1 then
					hide(p)
				else
					local ang = (k - 1) / 4 * math.pi * 1.1 - math.pi * 0.05
					local dir = (right * math.cos(ang) + fwd * math.sin(ang) + UP * 0.35).Unit
					local len = 0.55 * power * (1 - da * da)
					put(p, toe + (dir * (0.35 + 0.65 * outCubic(da) + len / 2) + UP * 0.06) * S, dir,
						len * S, 0.10 * (1 - da) * S, HOT, 0)
				end
			end
		else
			for _, p in dust do hideGas(p) end
			for _, p in dashes do hide(p) end
		end

		-- 5. 红光
		holder.CFrame = CFrame.new(top)
		local glow = 0
		for _, d in STRANDS do
			local a = t - d[1]
			if a >= 0 and a < 0.4 then glow = math.max(glow, 0.3 * d[2] * (1 - a / 0.4)) end
		end
		if e >= 0 and e < 0.9 then glow = math.max(glow, 1.3 * (1 - e / 0.9)) end
		light.Brightness = glow
	end
end
