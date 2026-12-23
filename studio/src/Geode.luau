-- 试验用晶石台。单位 stud，局部 -Z 面向玩家。侧晶始终共用一个刚体变换。
local Geode = {}
Geode.__index = Geode
local V, T, A = Vector3.new, CFrame.new, CFrame.Angles
local pi = math.pi
local metal, stone, light = Enum.Material.Metal, Enum.Material.SmoothPlastic, Enum.Material.Neon
local navy, blue = Color3.fromRGB(22, 29, 54), Color3.fromRGB(43, 64, 93)
local gold = Color3.fromRGB(226, 166, 79)

local function group(parent, name)
	local m = Instance.new("Model")
	m.Name, m.Parent = name, parent
	return m
end

local function part(parent, name, size, pose, color, material, shape)
	local p = Instance.new(shape or "Part")
	p.Name, p.Size, p.CFrame = name, size, pose
	p.Anchored, p.CanCollide, p.CanTouch, p.CanQuery = true, false, false, false
	p.Color, p.Material = color, material
	p.TopSurface, p.BottomSurface = Enum.SurfaceType.Smooth, Enum.SurfaceType.Smooth
	p.Parent = parent
	return p
end

local function anchor(p, name, cf)
	local a = Instance.new("Attachment")
	a.Name, a.CFrame, a.Parent = name, p.CFrame:ToObjectSpace(cf), p
	return a
end

function Geode.build(spec, elements, origin)
	local self = setmetatable({}, Geode)
	local colors = elements[spec.element]
	local model = group(nil, "Geode")
	self.model, self.origin = model, origin
	local base = group(model, "base")
	local function disk(name, y, h, radius, color, material)
		local p = part(base, name, V(h, radius*2, radius*2), origin*T(0,y,0)*A(0,0,pi/2), color, material)
		p.Shape = Enum.PartType.Cylinder
		return p
	end
	local collider = disk("collider", 1.13, 2.26, 1.15, navy, stone)
	collider.Transparency, collider.CanCollide, collider.CanQuery = 1, true, true
	disk("foot", .13, .26, 1.32, navy, stone)
	disk("inlay", .285, .05, 1.28, gold, metal)
	disk("step", .435, .25, 1.19, blue, stone)
	disk("shaft", 1.18, 1.24, .91, navy, stone)
	disk("pool", 1.85, .10, 1.04, colors.main, light)
	disk("crown", 2.045, .29, 1.22, blue, stone)
	disk("rim", 2.215, .05, 1.23, gold, metal)
	disk("slate", 2.28, .08, 1.15, navy, stone)
	disk("seal", 2.33, .02, .58, colors.main, light)
	disk("well", 2.35, .02, .51, navy, stone)
	for i = 0, 11 do
		local radial = origin*A(0, i*pi/6, 0)
		part(base, "flute"..i, V(.32, 1.20, .13), radial*T(0,1.18,-.9), blue, metal)
		part(base, "key"..i, V(.09, .72, .03), radial*T(0,1.3,-.975), gold, metal)
		part(base, "rune"..i, V(.13,.13,.045), radial*T(0,2.04,-1.22)*A(0,0,pi/4), colors.accent, light)
	end
	local pad = origin*T(0,1.75,-1.24)
	part(base, "bezel", V(.56,.56,.14), pad*A(0,0,pi/4), gold, metal)
	part(base, "switch", V(.41,.41,.06), pad*T(0,0,-.095)*A(0,0,pi/4), navy, stone)
	part(base, "sigil", V(.26,.26,.04), pad*T(0,0,-.145)*A(0,0,pi/4), colors.main, light)
	self.touch = anchor(collider, "touch", pad*T(0,0,-.165))

	-- 两片带金边的弧形外壳围住主晶，按底部各自的铰点向外翻。
	self.leaves = {}
	for _, side in ipairs({-1, 1}) do
		local suffix = if side < 0 then "L" else "R"
		local shell = group(model, "shell_"..suffix)
		local pivot = origin*T(side*1.16,2.34,0)
		local hinge = anchor(collider, "hinge_"..suffix, pivot)
		local da = pi/16
		for j = 0, 7 do
			local a = (j+.5)*da
			local cf = origin*T(side*1.16*math.cos(a),2.34+1.16*math.sin(a),0)*A(0,0,side*a)
			part(shell, "plate"..j, V(.13,.236,.54), cf, navy, metal)
			part(shell, "trim"..j, V(.105,.236,.035), cf*T(0,0,-.28), gold, metal)
			part(shell, "line"..j, V(.025,.237,.036), cf*T(0,0,-.30), colors.main, light)
		end
		shell.WorldPivot = pivot
		table.insert(self.leaves, {shell=shell, hinge=hinge, side=side})
	end

	local orbit = group(model, "orbit")
	local r = spec.orbit.bound_radius
	for i, pos in ipairs(spec.centers) do
		-- 半对角线 0.87r，旋转后仍包在解算球内。
		local cf = origin*T(table.unpack(pos))*A(0, 2*pi*(i-1)/#spec.centers, pi/4)
		part(orbit, "shard"..i, V(1.13*r,1.13*r,.68*r), cf,
			if i%2 == 1 then colors.main else colors.accent, stone)
	end
	orbit.WorldPivot = origin
	self.orbit = orbit
	local core = group(model, "core")
	local c = spec.core_radius
	local center = origin*T(0,2.84,0)
	-- CornerWedgePart 的顶点在局部 +X/-Z。四片共顶、上下镜像，共用一条发光腰线。
	local a = .66*c
	for i = 0, 3 do
		local face = center*A(0,i*pi/2,0)
		local tint = colors.main:Lerp(colors.accent, if i%2 == 0 then .18 else .52)
		part(core, "tip"..i, V(a,.93*c,a), face*T(-a/2,.465*c+.014,a/2), tint, stone, "CornerWedgePart")
		part(core, "cut"..i, V(a,.67*c,a), face*A(pi,0,0)*T(-a/2,.335*c+.014,a/2),
			colors.main:Lerp(navy, .18), stone, "CornerWedgePart")
	end
	local gem = part(core, "gem", V(a*2,.028,a*2), center, colors.main, light)
	self.reveal = anchor(gem, "reveal", center)
	self.stars = {}
	for i = 1, 7 do
		local angle = (i-1)*2*pi/7
		local star = group(model, "star"..i)
		local pose = origin*T(.74*math.sin(angle),3.83+.63*math.cos(angle),0)
		local scale = if i%2 == 0 then .72 else 1
		part(star, "ray", V(.028,.19,.028)*scale, pose, colors.accent, light)
		part(star, "cross", V(.13,.028,.028)*scale, pose, gold, light)
		star.WorldPivot = pose
		table.insert(self.stars, {model=star, pose=pose})
	end
	self.glow = Instance.new("PointLight")
	self.glow.Color, self.glow.Range, self.glow.Parent = colors.main, 5, self.reveal
	core.WorldPivot = center
	self.core = core
	self.prompt = Instance.new("ProximityPrompt")
	self.prompt.ActionText, self.prompt.ObjectText = "Open", "Geode"
	self.prompt.MaxActivationDistance, self.prompt.Parent = 6, self.touch
	self.prompt.RequiresLineOfSight = false
	self.prompt.UIOffset = Vector2.new(0,-68)
	self.runs, self.reveals = 0, 0
	self:reset()
	return self
end

local function ease(x)
	x = math.clamp(x, 0, 1)
	return x*x*(3-2*x)
end

function Geode:pose(t)
	local opening = ease((t-.3)/.65) * ease((3-t)/.6)
	local rise = ease((t-.82)/.53) * ease((2.42-t)/.48)
	for _, leaf in ipairs(self.leaves) do
		leaf.shell:PivotTo(leaf.hinge.WorldCFrame*A(0,0,-leaf.side*opening*1.05))
	end
	self.core:PivotTo(self.origin*T(0,2.84+rise,0)*A(0,-.3+rise*.66,0))
	self.orbit:PivotTo(self.origin*T(0,.22*rise,0)*A(0,opening*pi/3,0))
	self.glow.Brightness = .18 + .95*rise
	for _, star in ipairs(self.stars) do
		star.model:PivotTo(star.pose*T(0,-.38*(1-rise),0)*A(0,0,pi*(1-rise)))
		local fade = 1-ease((rise-.6)*2.5)
		star.model.ray.Transparency, star.model.cross.Transparency = fade, fade
	end
end

function Geode:setPhase(name)
	self.phase = name
	self.model:SetAttribute("Phase", name)
end

function Geode:reset()
	self.time = 0
	self:setPhase("idle")
	self.prompt.Enabled = true
	self:pose(0)
end

function Geode:begin()
	if self.phase ~= "idle" then return false end
	self.prompt.Enabled = false
	self.runs += 1
	self.model:SetAttribute("Run", self.runs)
	self:setPhase("start")
	return true
end

function Geode:advance(dt)
	if self.phase == "idle" then return end
	self.time += dt
	if self.time >= .25 and self.phase == "start" then self:setPhase("touch") end
	if self.time >= .30 and self.phase == "touch" then self:setPhase("opening") end
	if self.time >= .95 and self.phase == "opening" then
		self.reveals += 1
		self.model:SetAttribute("Reveals", self.reveals)
		self:setPhase("reveal")
	end
	-- 演示时将高点保持到庆祝动作结束。离线开合检查仍使用原本的三秒时间轴。
	local hold = self.hold or 0
	local t = self.time - math.clamp(self.time-1.55, 0, hold)
	if t >= 3 then self:reset() else self:pose(t) end
end

-- 服务器只允许一个操作者。靠近后自动走到开关前，仍可通过移动退出。
function Geode:bind()
	assert(not self.connection)
	local signal = Instance.new("RemoteEvent")
	signal.Name, signal.Parent = "GeodeSignal", game:GetService("ReplicatedStorage")
	local heartbeat = game:GetService("RunService").Heartbeat
	self.hold = 2.2
	self.connection = self.prompt.Triggered:Connect(function(player)
		local character = player.Character
		local root = character and character:FindFirstChild("HumanoidRootPart")
		local hum = character and character:FindFirstChildOfClass("Humanoid")
		local touch = self.touch.WorldCFrame
		local function valid()
			return player.Parent and character == player.Character and root and root.Parent and hum and hum.Health > 0
				and (root.Position-touch.Position).Magnitude <= self.prompt.MaxActivationDistance
		end
		if not valid() or self.phase ~= "idle" or hum.Sit then return end
		local side = self.model:GetAttribute("Hand") or "Right"
		local hand = character:FindFirstChild(side.."Hand")
		if not hand or not self:begin() then return end
		local turn = hum.AutoRotate
		local function tell(event)
			if player.Parent then signal:FireClient(player, event, self.runs, character, self.touch, side) end
		end
		local function play()
			self.model:SetAttribute("Owner", player.UserId)
			self.model:SetAttribute("Result", "active")
			self:setPhase("approach")
			local x = math.clamp(root.Size.X*.42, .6, 1.05) * (if side == "Right" then 1 else -1)
			local stand = touch:PointToWorldSpace(V(x,0,-1.17))
			local function offset()
				return ((root.Position-stand)*V(1,0,1)).Magnitude
			end
			local elapsed = 0
			hum:MoveTo(stand)
			while offset() > 1.05 do
				elapsed += heartbeat:Wait()
				if not valid() or elapsed > 2 then return "approach_canceled" end
			end
			hum:Move(Vector3.zero)
			hum.AutoRotate = false
			local spot = V(stand.X,root.Position.Y,stand.Z)
			root.CFrame = CFrame.lookAt(spot, spot-touch.LookVector)
			root.AssemblyLinearVelocity = Vector3.zero
			self:setPhase("start")
			tell("reach")
			local shown = false
			while self.phase ~= "idle" do
				local dt = heartbeat:Wait()
				if not valid() or offset() > 1.15 then return "canceled" end
				self:advance(dt)
				if self.phase == "reveal" and not shown then
					shown = true
					tell("cheer")
				end
			end
			return "complete"
		end
		local ok, result = pcall(play)
		if not ok then warn(result) end
		if hum.Parent then
			hum.AutoRotate = turn
			if self.phase == "approach" then hum:Move(Vector3.zero) end
		end
		if self.phase ~= "idle" then self:reset() end
		self.model:SetAttribute("Owner", nil)
		self.model:SetAttribute("Result", if ok then result else "error")
		tell("reset")
	end)
end

return Geode
