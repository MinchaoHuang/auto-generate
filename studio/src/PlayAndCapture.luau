--!strict
-- 在测试角色上播放临时动画，编辑模式下逐帧推进，供 MCP screen_capture 截帧。
-- 2026-12-17 已在 Studio 0.751 空 place 里实测：编辑模式下 StepAnimations 能推进到任意时间点，
-- Motor6D.Transform 立即更新，screen_capture（Edit）截得到中间姿势。
-- 计划流程（每个截帧点由 Python 依次调用）：
--   1. setup(tempId, rig) ：放好 Masculine / Feminine 测试角色（rig 的 HumanoidRootPart 要 Anchored）、加载动画
--   2. seek(t)            ：Animator:StepAnimations 推进到时间 t
--   3. Python 侧调用 MCP screen_capture（必须带 capture_id，可带 camera_position / look_at_position）
-- 注意：
--   - 不同 execute_luau 调用之间 _G 会保留，状态存在 _G 里才能跨调用。
--   - KeyframeMarker 在编辑模式下也会触发，但信号是延迟派发的：一次调用里连续 Step 完再统一派发，
--     回调里读到的 TimePosition 是最后的时间。需要准确时间时每步之后 task.wait()（见 stepAll）。
--   - 临时 ID 是内容哈希（同一段 KeyframeSequence 重复注册得到同一个 ID），不带 rbxassetid:// 前缀。
local Module = {}

type State = { animator: Animator?, track: AnimationTrack?, t: number }
local state: State = (_G.AnimgenPlayState :: State?) or { t = 0 }
_G.AnimgenPlayState = state

-- 每次 StepAnimations 之后按体型修根位移（ProceduralLayers.rootFit），截到的才是游戏里的样子。
-- 编辑模式下改关节 Transform 不会带动部件（2026-12-22 实测），所以这里平移整个 rig，效果一样。
function Module.fit()
	local st = state :: any
	if state.track and not st.fit then
		st.rig:PivotTo(st.base)
	elseif st.fit and state.track then
		st.rig:PivotTo(st.base * CFrame.new(st.fit(state.track.TimePosition, 1)))
	end
end

function Module.setup(tempId: string, rig: Model, fit: any)
	local humanoid = rig:FindFirstChildOfClass("Humanoid") :: Humanoid
	local animator = humanoid:FindFirstChildOfClass("Animator") or Instance.new("Animator", humanoid)
	local anim = Instance.new("Animation")
	anim.AnimationId = tempId
	local track = (animator :: Animator):LoadAnimation(anim)
	track:Play(0)
	state.animator = animator :: Animator
	state.track = track
	state.t = 0
	local st = state :: any
	st.fit, st.rig, st.base = fit, rig, rig:GetPivot()
	-- TODO: 相机位置按体型和动作范围算好，传给 screen_capture 的 camera_position / look_at_position
end

-- 逐帧算出运行时修饰（贴地 + 接触对齐）之后的关节姿势，写成一份这个体型专用的 KeyframeSequence，返回它的临时 ID。
-- 和运行时用的是同一段代码（ProceduralLayers），截到的就是游戏里的样子。marker 原样保留。
function Module.bake(rig: Model, name: string, body: string, fit: any, contact: any): string
	assert(state.animator and state.track, "先调用 setup")
	local folder = game:GetService("ServerStorage"):FindFirstChild("AnimgenKS") :: Instance
	local newName = name .. "@" .. body
	local old = folder:FindFirstChild(newName)
	if old then
		old:Destroy()
	end
	local ks = (folder:FindFirstChild(name) :: Instance):Clone() :: KeyframeSequence
	ks.Name = newName
	local joints: { [string]: any } = {}
	for _, d in rig:GetDescendants() do
		if d:IsA("Motor6D") and d.Part1 then
			joints[d.Part1.Name] = d
		elseif d:IsA("AnimationConstraint") and d.Attachment1 and d.Attachment1.Parent then
			joints[d.Attachment1.Parent.Name] = d
		end
	end
	local len = state.track.Length
	for _, kf in ks:GetKeyframes() do
		local t = math.min((kf :: Keyframe).Time, len - 1e-3)
		state.track.TimePosition = t
		state.animator:StepAnimations(0)
		local lt = joints.LowerTorso
		lt.Transform = CFrame.new(fit(t, 1)) * lt.Transform
		contact(t, 1)
		for _, p in kf:GetDescendants() do
			if p:IsA("Pose") and joints[p.Name] then
				p.CFrame = joints[p.Name].Transform
			end
		end
	end
	ks.Parent = folder
	return game:GetService("KeyframeSequenceProvider"):RegisterKeyframeSequence(ks)
end

function Module.seek(t: number)
	assert(state.animator and state.track, "先调用 setup")
	local dt = t - state.track.TimePosition
	if dt < 0 then
		state.track.TimePosition = 0
		dt = t
	end
	state.animator:StepAnimations(dt)
	Module.fit()
	state.t = t
end

-- 按 fps 逐帧推进到 t1，每帧让出一次，KeyframeMarker 回调拿到的时间才准确
function Module.stepAll(t1: number, fps: number)
	assert(state.animator and state.track, "先调用 setup")
	while state.track.TimePosition < t1 and state.track.IsPlaying do
		state.animator:StepAnimations(1 / fps)
		Module.fit()
		task.wait()
	end
end

return Module
