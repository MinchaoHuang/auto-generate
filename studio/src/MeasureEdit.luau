-- 在 Edit 的临时克隆上回读实际轨道与关节位置，不改共享角色、_G 或 ServerStorage。
local http = game:GetService("HttpService")
local folder = Instance.new("Folder")
folder.Name = "AnimgenMeasure_"..http:GenerateGUID(false)
folder.Parent = workspace
local function read()
	local sequence, id = build(clip)
	sequence.Parent = folder
	local rows = {}
	for i, name in ipairs(probe.bodies) do
		local template = assert(workspace.AnimgenTestRigs:FindFirstChild(name), name)
		local rig = template:Clone()
		rig:PivotTo(CFrame.new(-80, 12, 160 + 25*i))
		rig.HumanoidRootPart.Anchored = true
		rig.Parent = folder
		local animator = rig.Humanoid:FindFirstChildOfClass("Animator") or Instance.new("Animator", rig.Humanoid)
		local animation = Instance.new("Animation")
		animation.AnimationId = id
		local track = animator:LoadAnimation(animation)
		track.Looped = false
		track:Play(0)
		local start = os.clock()
		while track.Length == 0 and os.clock()-start < 8 do task.wait() end
		assert(track.Length > 0, "track load failed")
		local samples, offsets = {}, {}
		local root = rig.HumanoidRootPart
		for _, j in rig:GetDescendants() do
			local child, a0, a1
			if j:IsA("AnimationConstraint") and j.Attachment0 and j.Attachment1 then
				child, a0, a1 = j.Attachment1.Parent, j.Attachment0.CFrame, j.Attachment1.CFrame
			elseif j:IsA("Motor6D") and j.Part1 then
				child, a0, a1 = j.Part1, j.C0, j.C1
			end
			if child and table.find(probe.chain,child.Name) then
				assert(a0.Rotation:FuzzyEq(CFrame.identity,.0001) and a1.Rotation:FuzzyEq(CFrame.identity,.0001),
					"non-identity joint axes: "..child.Name)
				offsets[child.Name] = {{a0.X,a0.Y,a0.Z},{a1.X,a1.Y,a1.Z}}
			end
		end
		for f = probe.first, probe.last do
			local t = math.min(f/clip.fps, track.Length-.001)
			animator:StepAnimations(math.max(0,t-track.TimePosition))
			task.wait()
			task.wait()
			assert(track.IsPlaying and math.abs(track.TimePosition-f/clip.fps) <= .002, "seek failed")
			local parts = {}
			for _, part in probe.parts do
				parts[part] = {root.CFrame:ToObjectSpace(rig[part].CFrame):GetComponents()}
			end
			table.insert(samples, {frame=f, time=track.TimePosition, parts=parts})
		end
		track:Stop(0)
		track:Destroy()
		animation:Destroy()
		rig:Destroy()
		rows[name] = {samples=samples, offsets=offsets}
	end
	return http:JSONEncode(rows)
end
local ok, result = pcall(read)
folder:Destroy()
assert(ok, result)
return result
