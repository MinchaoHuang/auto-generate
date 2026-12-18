--!strict
-- 关节数据 → KeyframeSequence → 临时动画 ID。未实测。
-- 输入（由 Python 序列化成 JSON 拼进 execute_luau 的脚本）：
-- {
--   id = "clip_r0_c1", fps = 30, frames = 60, priority = "Action", loop = false,
--   rotations = { [joint] = { {rx, ry, rz}, ... } },   -- 弧度
--   root = { {x, y, z}, ... },                           -- 根位移，写到 LowerTorso 的 Pose 平移上
--   markers = { { name = "fists_up", frame = 20 } },
-- }
local KeyframeSequenceProvider = game:GetService("KeyframeSequenceProvider")
local Hierarchy = require(script.Parent.R15Hierarchy)

local function buildPoseTree(): ({ [string]: Pose }, Pose)
	local poses: { [string]: Pose } = {}
	local root = Instance.new("Pose")
	root.Name = "HumanoidRootPart"
	poses.HumanoidRootPart = root
	local function get(name: string): Pose
		if poses[name] then
			return poses[name]
		end
		local p = Instance.new("Pose")
		p.Name = name
		p.Parent = get(Hierarchy[name])
		poses[name] = p
		return p
	end
	for joint in Hierarchy do
		get(joint)
	end
	return poses, root
end

local function build(data): (KeyframeSequence, string)
	local kfs = Instance.new("KeyframeSequence")
	kfs.Name = data.id
	kfs.Loop = data.loop
	kfs.Priority = Enum.AnimationPriority[data.priority or "Action"]

	local markersByFrame: { [number]: { string } } = {}
	for _, m in data.markers or {} do
		markersByFrame[m.frame] = markersByFrame[m.frame] or {}
		table.insert(markersByFrame[m.frame], m.name)
	end

	for f = 0, data.frames - 1 do
		local kf = Instance.new("Keyframe")
		kf.Time = f / data.fps
		local poses, root = buildPoseTree()
		for joint, track in data.rotations do
			local r = track[f + 1]
			local cf = CFrame.Angles(r[1], r[2], r[3])
			if joint == "LowerTorso" and data.root then
				local t = data.root[f + 1]
				cf = CFrame.new(t[1], t[2], t[3]) * cf
			end
			poses[joint].CFrame = cf
		end
		root.Parent = kf
		for _, name in markersByFrame[f] or {} do
			local marker = Instance.new("KeyframeMarker")
			marker.Name = name
			kf:AddMarker(marker)
		end
		kf.Parent = kfs
	end

	-- 临时 ID 只在 Studio 内有效
	local tempId = KeyframeSequenceProvider:RegisterKeyframeSequence(kfs)
	return kfs, tempId
end

return build
