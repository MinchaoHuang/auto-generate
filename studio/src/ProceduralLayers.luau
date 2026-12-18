--!strict
-- 程序化修饰：叠在动画上的 IKControl。适用于 AnimationConstraint 关节的 R15（2027-02-18 起所有 R15 都是）。
-- 2026-12-17 实测：IKControl 在编辑模式的 StepAnimations 里不生效，playtest 里生效（LookAt 能把头转向目标）。
-- 所以程序化修饰的检查要在 playtest 里跑；特效截帧在编辑模式就行。
local RunService = game:GetService("RunService")
local ProceduralLayers = {}

-- 看向目标：上半身到头的 LookAt。weight 0–1，smooth 秒。
function ProceduralLayers.lookAt(character: Model, target: Instance, params)
	local p = params or {}
	local humanoid = character:FindFirstChildOfClass("Humanoid") :: Humanoid
	local ik = Instance.new("IKControl")
	ik.Name = "Animgen_lookAt"
	ik.Type = Enum.IKControlType.LookAt
	ik.ChainRoot = character:FindFirstChild(p.chainRoot or "UpperTorso") :: Instance
	ik.EndEffector = character:FindFirstChild("Head") :: Instance
	ik.Target = target
	ik.Weight = p.weight or 0.7
	ik.SmoothTime = p.smooth or 0.1
	ik.Parent = humanoid
	return { ik }
end

-- 脚贴地（锁脚）：每只脚一个 Position 类型的 IKControl（大腿 → 脚）。
-- 脚底落到离地 snap 以内时，记下落脚点并把 IK 目标钉在那里，权重渐入；
-- 脚抬高超过 release，或动画把脚拉离落脚点超过 maxStretch 时松开（权重渐出），下次落地重新钉。
-- 这样站着的脚在淡入淡出和原地动作里不会被拖着滑，抬脚、踢腿、跳跃不受影响。
function ProceduralLayers.footPlant(character: Model, params)
	local p = params or {}
	local snap, release = p.snap or 0.12, p.release or 0.3
	local maxStretch = p.maxStretch or 0.8
	local blend = p.blend or 0.08 -- 权重渐入渐出的秒数
	local humanoid = character:FindFirstChildOfClass("Humanoid") :: Humanoid
	local rayParams = RaycastParams.new()
	rayParams.FilterDescendantsInstances = { character }
	rayParams.FilterType = Enum.RaycastFilterType.Exclude
	local made = {}
	local legs = {}
	for _, side in { "Left", "Right" } do
		local foot = character:FindFirstChild(side .. "Foot") :: BasePart
		local upper = character:FindFirstChild(side .. "UpperLeg") :: BasePart
		local target = Instance.new("Attachment")
		target.Name = "Animgen_footTarget_" .. side
		target.Parent = workspace.Terrain
		local ik = Instance.new("IKControl")
		ik.Name = "Animgen_footPlant_" .. side
		ik.Type = Enum.IKControlType.Transform
		ik.ChainRoot = upper
		ik.EndEffector = foot
		ik.Target = target
		ik.Weight = 0
		ik.SmoothTime = 0
		ik.Parent = humanoid
		table.insert(legs, { foot = foot, target = target, ik = ik, locked = false, w = 0 })
		table.insert(made, ik)
		table.insert(made, target)
	end
	local conn = RunService.PreSimulation:Connect(function(dt)
		for _, leg in legs do
			local foot = leg.foot
			-- IK 生效前的动画姿势：用 IK 目标没拉之前的脚位置判断（权重为 0 时就是动画本身）
			local sole = foot.Position - Vector3.new(0, foot.Size.Y / 2, 0)
			local hit = workspace:Raycast(sole + Vector3.new(0, 1, 0), Vector3.new(0, -1 - release * 2, 0), rayParams)
			local height = hit and (sole.Y - hit.Position.Y) or math.huge
			if not leg.locked and hit and height < snap then
				leg.locked = true
				-- 落脚点：把当前脚整体往下挪到脚底贴地（保持脚的朝向和脚心到脚底的偏移）
				leg.target.WorldCFrame = foot.CFrame - Vector3.new(0, height, 0)
			elseif leg.locked then
				local d = Vector3.new(foot.Position.X - leg.target.WorldPosition.X, 0, foot.Position.Z - leg.target.WorldPosition.Z)
				if height > release or d.Magnitude > maxStretch then
					leg.locked = false
				end
			end
			local goal = leg.locked and 1 or 0
			leg.w = leg.w + math.clamp(goal - leg.w, -dt / blend, dt / blend)
			leg.ik.Weight = leg.w
		end
	end)
	table.insert(made, conn)
	return made
end

function ProceduralLayers.remove(made)
	for _, x in made do
		if typeof(x) == "RBXScriptConnection" then
			x:Disconnect()
		else
			x:Destroy()
		end
	end
end

return ProceduralLayers
