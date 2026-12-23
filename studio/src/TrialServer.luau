-- 本地单人关卡。客户端只发动作名，位置、时序、命中和奖励全部在本脚本结算。
local Run = game:GetService("RunService")
assert(game.PlaceId == 0 and Run:IsStudio(), "unpublished Studio trial only")
local Players = game:GetService("Players")
local Storage = game:GetService("ReplicatedStorage")
local input = Storage:WaitForChild("TrialInput")
local event = Storage:WaitForChild("TrialEvent")
local state = Storage:WaitForChild("TrialState")
local config = require(Storage:WaitForChild("TrialConfig"))
local art = require(script.Parent:WaitForChild("TrialArt"))

local V = Vector3.new
local origin, home = V(0,3,10), V(0,3,-9)
local function flat(p)
	return V(p.X, 0, p.Z)
end

local owner, character, hum, root, facing
local function alive()
	return owner and owner.Parent and character and character.Parent and character == owner.Character and root and root.Parent == character
		and hum and hum.Parent == character and hum.Health > 0
end

local round, phase, mode = 0, "Ready", "Idle"
local enemy, shard, enemyPos, direction
local cast, danger, deadline, hurtUntil
local function setPhase(value)
	phase = value
	state:SetAttribute("Phase", value)
end

local function setMode(value)
	mode = value
	state:SetAttribute("EnemyMode", value)
end

local function count(name)
	state:SetAttribute(name, state:GetAttribute(name) + 1)
end

local function tell(kind, pos, damage, key, target)
	event:FireAllClients({kind=kind, pos=pos, damage=damage, key=key, target=target, round=round})
end

local function orient(enabled)
	if hum then hum.AutoRotate = not enabled end
	if facing then facing.Enabled = enabled end
end

-- 用约束改变朝向，不在每个心跳覆盖角色的水平移动或碰撞结果。
local function align(part)
	local attachment = Instance.new("Attachment")
	attachment.Name, attachment.Parent = "TrialFace", part
	local drive = Instance.new("AlignOrientation")
	drive.Name, drive.Enabled = "TrialAim", false
	drive.Mode = Enum.OrientationAlignmentMode.OneAttachment
	drive.Attachment0 = attachment
	drive.MaxTorque, drive.Responsiveness = 65000, 55
	drive.Parent = part
	return drive
end

local function clearActors()
	if enemy then enemy:Destroy() enemy = nil end
	if shard then shard:Destroy() shard = nil end
	cast, danger, deadline, hurtUntil = nil, nil, 0, 0
end

local function reset()
	clearActors()
	round += 1
	orient(false)
	hum.MaxHealth, hum.WalkSpeed = config.PlayerHP, 12
	hum.Health = config.PlayerHP
	root.AssemblyLinearVelocity, root.AssemblyAngularVelocity = Vector3.zero, Vector3.zero
	root.CFrame = CFrame.new(origin)
	enemyPos, direction = home, Vector3.zAxis
	enemy = art.enemy()
	enemy.Name = "Warden"
	enemy:PivotTo(CFrame.lookAt(home, origin))
	enemy.Parent = workspace
	for _, name in {"Attacks","Hurt","Rejected","Reward","BusyUntil"} do state:SetAttribute(name, 0) end
	for key in config.Skills do
		for _, prefix in {"Ready","Cast","Hit"} do state:SetAttribute(prefix..key, 0) end
	end
	state:SetAttribute("EnemyHP", config.EnemyHP)
	state:SetAttribute("PlayerHP", config.PlayerHP)
	state:SetAttribute("Round", round)
	setMode("Idle")
	setPhase("Ready")
	tell("Reset")
end

local function lose()
	if phase ~= "Battle" and phase ~= "Loot" then return end
	cast, danger = nil, nil
	if shard then shard:Destroy() shard = nil end
	state:SetAttribute("BusyUntil", 0)
	state:SetAttribute("PlayerHP", 0)
	orient(false)
	setMode(if enemy then "Idle" else "Dead")
	setPhase("Lost")
end

local function drop()
	danger = nil
	state:SetAttribute("BusyUntil", 0)
	orient(false)
	enemy:Destroy()
	enemy = nil
	shard = art.loot()
	shard.Name = "SunShard"
	local pos = flat(enemyPos) + V(0,1.5,0)
	shard:PivotTo(CFrame.new(pos))
	shard.Parent = workspace
	setMode("Dead")
	setPhase("Loot")
	tell("Drop", pos)
end

-- 技能在命中帧复测范围。挥空仍消耗冷却，但不会结算伤害。
local function resolve(now)
	local key = cast.key
	cast = nil
	local skill = config.Skills[key]
	if (root.Position-enemyPos).Magnitude > skill.range then return end
	local hp = state:GetAttribute("EnemyHP")
	local damage = math.min(hp, skill.damage)
	state:SetAttribute("EnemyHP", hp - damage)
	hurtUntil = now + .22
	count("Hit"..key)
	tell("Hit", enemyPos, damage, key)
	if hp == damage then drop() end
end

local function updateEnemy(now, dt)
	local delta = flat(root.Position - enemyPos)
	local distance = delta.Magnitude
	if mode == "Chase" then
		if distance > .01 then direction = delta.Unit end
		local stop = config.AttackRange * .75
		if distance > stop then
			enemyPos += direction * math.min(distance-stop, config.ChaseSpeed * dt)
		else
			-- 记录锁定时的地面点。预警和落地使用同一个圆心，玩家可以走出。
			danger = flat(root.Position)
			deadline = now + config.Windup
			setMode("Windup")
			tell("Warn", danger)
		end
	elseif mode == "Windup" and now >= deadline then
		local damage = 0
		if (flat(root.Position)-danger).Magnitude <= config.AttackRange then
			damage = math.min(hum.Health, config.EnemyDamage)
			count("Hurt")
		end
		count("Attacks")
		tell("Slam", danger, damage)
		danger = nil
		deadline = now + 1.6
		setMode("Recover")
		if damage > 0 then
			hum.Health -= damage
			state:SetAttribute("PlayerHP", hum.Health)
			if hum.Health <= 0 then lose() return end
		end
	elseif mode == "Recover" and now >= deadline then
		setMode("Chase")
	end

	local face = flat(enemyPos - root.Position)
	if face.Magnitude > .01 then facing.CFrame = CFrame.lookAt(Vector3.zero, face) end
end

local function pose(now)
	if shard then
		local pos = flat(enemyPos) + V(0, 1.5 + .17*math.sin(3*now), 0)
		shard:PivotTo(CFrame.new(pos)*CFrame.Angles(0, now*1.7, 0))
	elseif enemy then
		local charge = if mode == "Windup" then math.clamp(1-(deadline-now)/config.Windup, 0, 1) else 0
		local slam = if mode == "Recover" then math.max(0, (deadline-now-1.23)/.37) else 0
		local stagger = math.max(0, (hurtUntil-now)/.22)
		local lift = .13*math.sin(2.4*now) + charge*.85 - slam*.48
		local poseCF = CFrame.lookAt(enemyPos, enemyPos + direction)
			* CFrame.new(0, lift, .42*stagger - .55*slam)
			* CFrame.Angles(.34*stagger + .23*charge - .36*slam, 0, 0)
		enemy:PivotTo(poseCF)
	end
end

local function inArena()
	return alive() and flat(root.Position).Magnitude <= config.Radius + 1
		and root.Position.Y >= 0 and root.Position.Y < 14
end

local lastReset, queuedReset = -math.huge, false
local function accept(action, now)
	if action == "Reset" and now-lastReset >= .4 then
		if phase == "Lost" and not alive() and not queuedReset then
			-- 角色死亡到重生的间隔内只接收一次重开请求，避免吞掉结算页按键。
			lastReset, queuedReset = now, true
			return true
		end
		if not alive() then return false end
		lastReset = now
		reset()
		return true
	end
	if not inArena() then return false end
	if action == "Start" and phase == "Ready" then
		setMode("Chase")
		setPhase("Battle")
		orient(true)
		return true
	end
	if action == "Pickup" and phase == "Loot" and shard then
		local pos = shard:GetPivot().Position
		if (root.Position-pos).Magnitude > config.PickupRange then return false end
		shard:Destroy()
		shard = nil
		state:SetAttribute("Reward", 1)
		setPhase("Won")
		tell("Pickup", pos)
		return true
	end
	local skill = config.Skills[action]
	if not skill or phase ~= "Battle" or cast or now < state:GetAttribute("BusyUntil")
		or now < state:GetAttribute("Ready"..action) then return false end
	state:SetAttribute("Ready"..action, now + skill.cooldown)
	state:SetAttribute("BusyUntil", now + skill.duration)
	cast = {key=action, at=now + skill.impact}
	count("Cast"..action)
	tell("Cast", root.Position, nil, action, enemyPos)
	return true
end

input.OnServerEvent:Connect(function(player, action, ...)
	if player ~= owner or round == 0 then return end
	if type(action) ~= "string" or #action > 6 or select("#", ...) ~= 0
		or not accept(action, workspace:GetServerTimeNow()) then
		count("Rejected")
	end
end)

Run.Heartbeat:Connect(function(dt)
	local now = workspace:GetServerTimeNow()
	if phase == "Battle" then
		if not inArena() then lose() return end
		if cast and now >= cast.at then resolve(now) end
		if phase == "Battle" then updateEnemy(now, math.min(dt,.1)) end
	elseif phase == "Loot" and not alive() then
		lose()
	end
	pose(now)
end)

local function bind(player)
	if owner then return end
	owner = player
	local function attach(char)
		local body = char:WaitForChild("Humanoid", 10)
		local part = char:WaitForChild("HumanoidRootPart", 10)
		if player ~= owner or char ~= player.Character or not body or not part or character == char then return end
		character, hum, root, facing = char, body, part, align(part)
		body.WalkSpeed = 12
		body.Died:Connect(function()
			if character == char then lose() end
		end)
		if queuedReset or (phase ~= "Lost" and phase ~= "Won") then
			queuedReset = false
			reset()
		end
	end
	player.CharacterAdded:Connect(attach)
	player.CharacterRemoving:Connect(function(char)
		if player ~= owner or char ~= character then return end
		lose()
		character, hum, root, facing = nil, nil, nil, nil
	end)
	if player.Character then task.spawn(attach, player.Character) end
end

Players.PlayerRemoving:Connect(function(player)
	if owner ~= player then return end
	clearActors()
	owner, character, hum, root, facing = nil, nil, nil, nil, nil
	phase, round, lastReset, queuedReset = "Ready", 0, -math.huge, false
	for name in state:GetAttributes() do state:SetAttribute(name, nil) end
end)
Players.PlayerAdded:Connect(bind)
for _, player in Players:GetPlayers() do bind(player) end
