-- 内联的演示客户端。信号只从服务器流向操作者，所有测量留在本地。
local run = game:GetService("RunService")
local user = game:GetService("Players").LocalPlayer
local signal = game:GetService("ReplicatedStorage"):WaitForChild("GeodeSignal")
local anim = Instance.new("Animation")
local sequence, temporaryId = buildSequence(clip)
anim.AnimationId = temporaryId
sequence.Parent = script

-- 只调整独立演示首次入场的取景，玩家之后仍可自由转动和缩放。
task.spawn(function()
	local char = user.Character or user.CharacterAdded:Wait()
	local root = char:WaitForChild("HumanoidRootPart", 10)
	if not root or not workspace:FindFirstChild("Starcourt") then return end
	run.RenderStepped:Wait()
	local camera = workspace.CurrentCamera
	local focus = root.Position + Vector3.new(0, .9, 0)
	camera.CFrame = CFrame.lookAt(focus + Vector3.new(5.8, 2.6, 5.6), focus)
end)

local active
local function cleanup()
	local a = active
	if not a then return end
	active = nil
	for _, c in a.connections do c:Disconnect() end
	if a.reach then a.reach.destroy() end
	if a.feet then a.feet.destroy() end
	if a.track then
		a.track:Stop(.12)
		a.track:Destroy()
	end
	for _, cancel in a.tweens do cancel() end
	for _, instance in a.effects do instance:Destroy() end
	script:SetAttribute("Playing", false)
end

local function reach(id, character, touch, side)
	cleanup()
	local hand = character:FindFirstChild(side.."Hand")
	if not hand or not touch then return end
	local a = {id=id, character=character, connections={}, effects={}, tweens={}}
	active = a
	script:SetAttribute("Run", id)
	script:SetAttribute("Playing", true)
	script:SetAttribute("Hand", side)
	script:SetAttribute("PalmSource", if hand:FindFirstChild("Palm") then "attachment" else "box")
	for _, name in {"MaxError", "MaxAngle", "Slip", "Samples", "Effects", "windup", "peak"} do
		script:SetAttribute(name, nil)
	end
	local palm = layers.palmFrame(hand, side)
	a.reach = layers.create(character, {{layer="hand_reach", params={
		target="pad", palm=true, side=side, smooth=0,
		window={start=0, peak=7, release=15, finish=24},
	}}}, {targets={pad=touch}, fps=30})
	local time, count, worst, angle, slip = 0, 0, 0, 0, 0
	local first
	local connection
	connection = run.PreSimulation:Connect(function(dt)
		if active ~= a then return end
		if not touch.Parent then cleanup() return end
		time += dt
		a.reach.update(dt, {t=time,w=1,alive=true})
		if time >= .85 then
			connection:Disconnect()
			a.reach.destroy()
			a.reach = nil
		end
	end)
	table.insert(a.connections, connection)
	-- 只在完全到位窗口，读取物理更新后的实际手部变换。
	table.insert(a.connections, run.PostSimulation:Connect(function()
		if active ~= a or time < .29 or time > .49 or not touch.Parent then return end
		local relative = touch.WorldCFrame:ToObjectSpace(hand.CFrame * palm)
		first = first or relative.Position
		worst = math.max(worst, relative.Position.Magnitude)
		angle = math.max(angle, math.deg(math.acos(math.clamp(relative.LookVector.Z, -1, 1))))
		slip = math.max(slip, (relative.Position-first).Magnitude)
		count += 1
		script:SetAttribute("MaxError", worst)
		script:SetAttribute("MaxAngle", angle)
		script:SetAttribute("Slip", slip)
		script:SetAttribute("Samples", count)
	end))
end

local function cheer(a)
	if a.track then return end
	local animator = a.character.Humanoid:FindFirstChildOfClass("Animator")
	if not animator then return end
	local track = animator:LoadAnimation(anim)
	a.track = track
	track.Looped, track.Priority = false, Enum.AnimationPriority.Action
	-- 演示只启用角色身上的两类效果，取消时只回收这一轮的实例。
	local kit = table.clone(fxKit)
	kit.restoreAll = function() end
	kit.animate = function(...)
		local cancel = fxKit.animate(...)
		table.insert(a.tweens, cancel)
		return cancel
	end
	local owned = {}
	for key, template in templates do
		owned[key] = {play=function(...)
			if active ~= a then return end
			local effect = template.play(...)
			if effect then
				table.insert(a.effects, effect)
				script:SetAttribute("Effects", #a.effects)
			end
		end}
	end
	local conns = vfx.bind(track, a.character, plan, {element=element}, owned, elements,
		function(marker, seconds)
			if active == a then
				script:SetAttribute(marker, seconds)
				script:SetAttribute(marker.."Count", (script:GetAttribute(marker.."Count") or 0)+1)
			end
		end, kit)
	for _, c in conns do table.insert(a.connections, c) end
	a.feet = layers.bind(track, a.character, plan.procedural, {fps=clip.fps, markers=clip.markers, fadeOut=.18})
	track:Play(.16)
end

user.CharacterRemoving:Connect(cleanup)
signal.OnClientEvent:Connect(function(event, id, character, touch, side)
	if event == "reset" then
		if active and active.id == id then cleanup() end
		return
	end
	if not character or user.Character ~= character then return end
	if event == "reach" then
		reach(id, character, touch, side)
	elseif event == "cheer" and active and active.id == id then
		cheer(active)
	end
end)
script:SetAttribute("Ready", true)
