-- 离线特效预览的时间轴：和 MCPStudio.preview_vfx 一样逐帧推进动作和特效，在指定的帧、机位交出快照（每行一段 JSON）。
-- 传入的 JOB 由 src/animgen/tools/offline_fx.py 生成：
--   {fps, frames, ground, element, sizes = {部件 = {x,y,z}}, poses = {[帧+1] = {部件 = 12 个数}}, markers, shots = {帧号}, views = {{name, eye, look}}}
-- 给了 check = {sub = 每帧走几小步} 时不出图，改成检查自造画笔：每帧每层数一遍有多少东西，同一时刻重画两次要一样，放完要收干净。quality 是画质。
return function(Shim, V, JOB)
	Shim.groundY = JOB.ground
	local char = Instance.new("Model")
	char.Name, char.Parent = "Rig", workspace
	local parts = {}
	for name, s in JOB.sizes do
		local p = Instance.new("Part")
		p.Name, p.Size, p.Parent = name, Vector3.new(s[1], s[2], s[3]), char
		parts[name] = p
		Shim.markBody(p, name)
	end
	local function pose(f)
		Shim.locked = nil
		local a, b = math.clamp(math.floor(f), 0, #JOB.poses - 1), math.clamp(math.ceil(f), 0, #JOB.poses - 1)
		for name, c in JOB.poses[a + 1] do
			local cf = CFrame.new(table.unpack(c))
			parts[name].CFrame = if a == b then cf else cf:Lerp(CFrame.new(table.unpack(JOB.poses[b + 1][name])), f % 1)
		end
		Shim.locked = if JOB.check then char else nil -- 画笔不许动角色；老模板会往部件上挂东西，平时不拦
	end
	pose(0)

	local reached = {}
	local fps = JOB.fps
	local track = { TimePosition = 0, Length = (JOB.frames - 1) / fps, Looped = false, Stopped = Shim.signal(),
		GetMarkerReachedSignal = function(_, name)
			reached[name] = reached[name] or Shim.signal()
			return reached[name]
		end }
	local stage = { now = 0, steps = {} }
	local fired = {}
	V.R.bind(track, char, V.plan, { element = JOB.element, stage = stage, quality = JOB.quality or V.plan.quality }, V.T, V.E, function(m, t)
		table.insert(fired, { marker = m, time = t })
	end, V.K)

	local function markers(f)
		for _, m in JOB.markers do
			if m.frame == f and reached[m.name] then
				reached[m.name].fire()
			end
		end
	end
	local function redraw()
		for _, s in table.clone(stage.steps) do s() end
	end
	markers(0)
	if JOB.check then
		local sub, again = JOB.check.sub, ""
		local function look()
			local x = Shim.snapshot(char)
			x.particles = {} -- 粒子由引擎自己推进，重画不影响
			return Shim.json(x)
		end
		for f = 0, JOB.check.last do
			for k = 1, if f == 0 then 0 else sub do
				local now = f - 1 + k / sub
				stage.now, Shim.now = now / fps, now / fps
				pose(math.min(now, JOB.frames - 1))
				track.TimePosition = math.min(now, JOB.frames - 1) / fps
				if k == sub then markers(f) end
				Shim.timers()
				redraw()
				Shim.simulate(1 / fps / sub)
			end
			if stage.error then break end
			local a = look()
			redraw()
			if again == "" and look() ~= a then again = tostring(f) end
			print("@" .. Shim.json({ f = f, n = Shim.count() }))
		end
		print("#" .. Shim.json({ fired = fired, warnings = Shim.warnings, not_drawn = {}, error = stage.error or "", again = again, left = Shim.left(char) }))
		return
	end
	local want = {}
	for _, f in JOB.shots do want[f] = true end
	local last = JOB.shots[#JOB.shots]
	for f = 0, last do
		if f > 0 then
			stage.now, Shim.now = f / fps, f / fps
			-- Studio 预览里动作停在末帧前一点，特效比动作长时角色保持最后的姿势
			local at = math.min(f, JOB.frames - 1)
			track.TimePosition = at / fps
			pose(at)
			markers(f)
			Shim.timers()
			redraw()
			Shim.simulate(1 / fps)
		end
		if want[f] then
			for _, v in JOB.views do
				workspace.CurrentCamera.CFrame = CFrame.lookAt(Vector3.new(table.unpack(v.eye)), Vector3.new(table.unpack(v.look)))
				redraw() -- 拖尾、电弧要朝着这个机位
				local s = Shim.snapshot(char)
				s.frame, s.view = f, v.name
				print("@" .. Shim.json(s))
			end
		end
	end
	local skipped = {}
	for k in Shim.notDrawn do table.insert(skipped, k) end
	print("#" .. Shim.json({ fired = fired, warnings = Shim.warnings, not_drawn = skipped, error = stage.error or "" }))
end
