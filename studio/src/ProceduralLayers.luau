--!strict
-- 程序化修饰：在运行时叠在生成的 R15 动作上，只用引擎自带的 IKControl 和关节 Transform（不引第三方库）。
--
-- 四层，写在 out/<clip>/vfx.json 的 "procedural" 里，导出后由游戏用 bind() 挂到 AnimationTrack 上：
--   root_fit    按体型贴地：腿长的体型下蹲、跪地时不悬空（animgen vfx 导出时自动加，不用手写）
--   contact_fit 按体型对齐接触：手按胸口、抱臂、膝盖和拳头着地在别的体型上也对得上（animgen vfx 导出时自动加）
--   foot_plant  脚贴地：站着的脚不滑（淡入淡出也不滑），偏得太远就补一小步，脚不穿地，地面高低不平时骨盆下沉
--   look_at     看向目标：上身到头转向目标，目标转到身后时自动淡出
--   hand_reach  手部到位：在 marker 定的时间窗里把手拉到目标（打中敌人、碰到物体）
--
-- 关键事实（2026-12-21 在 Studio 0.751 playtest 实测）：
--   - 任何时候读部件的 CFrame，拿到的都是上一帧 IK 之后的结果，不能拿来判断“动画本来想让脚在哪”。
--   - PreSimulation 里关节的 Transform 是这一帧动画（IK 之前）的姿势，从 HumanoidRootPart 顺着关节正向算出来
--     就是动画本来的脚位置（误差 < 0.002 stud）。锁脚靠这个判断落地、抬脚和被拖。
--   - Position 类型的 IKControl 会按引擎自己的“腿/手臂”模型重解整条链，即使 Weight 为 0 也会把脚尖往下压约 15°、
--     脚底穿地 0.2 stud。所以脚和手都用 Transform 类型，目标旋转取动画本来的旋转；权重为 0 时把 Enabled 关掉。
--   - IKControl 遵守关节上的 BallSocketConstraint 限制，生成的动作常超限，所以手脚 IK 生效时临时放开（见 relaxWhileActive）。
--   - IKControl 在编辑模式的 StepAnimations 里不生效，只能在 playtest / 游戏里检查。
-- 玩家角色在拥有它的客户端上调 bind（纯表现，不影响物理和判定）；NPC 可以在服务器或每个客户端上调。
local RunService = game:GetService("RunService")
local ProceduralLayers = {}

type Opts = {
	targets: { [string]: any }?, -- 目标名 → BasePart / Attachment / Vector3（游戏传入，如 enemy）
	fps: number?,
	markers: { { name: string, frame: number } }?,
	fadeOut: number?, -- 动作的淡出时间（track:Stop 的参数），默认 0.3 秒；锁脚会多保持 0.15 秒
}

-- ------------------------------------------------------------------ 工具

local function jointToPart(character: Model, part: BasePart): (Instance?, BasePart?)
	for _, j in character:GetDescendants() do
		if j:IsA("AnimationConstraint") then
			local a1 = j.Attachment1
			if a1 and a1.Parent == part and j.Attachment0 then
				return j, j.Attachment0.Parent :: BasePart
			end
		elseif j:IsA("Motor6D") and j.Part1 == part then
			return j, j.Part0
		end
	end
	return nil, nil
end

-- 从 HumanoidRootPart 到 part 的关节链（根在前）
local function chainTo(character: Model, part: BasePart): { Instance }
	local root = character:FindFirstChild("HumanoidRootPart")
	local chain = {}
	local p: BasePart? = part
	while p and p ~= root do
		local j, parent = jointToPart(character, p)
		if not j then
			break
		end
		table.insert(chain, 1, j)
		p = parent
	end
	return chain
end

-- 动画本来的部件 CFrame：只在 PreSimulation 里调用才是 IK 之前的姿势
local function animatedCFrame(root: BasePart, chain: { Instance }): CFrame
	local cf = root.CFrame
	for _, j in chain do
		if j:IsA("AnimationConstraint") then
			cf = cf * (j.Attachment0 :: Attachment).CFrame * j.Transform * (j.Attachment1 :: Attachment).CFrame:Inverse()
		elseif j:IsA("Motor6D") then
			cf = cf * j.C0 * j.Transform * j.C1:Inverse()
		end
	end
	return cf
end

-- 同上，但返回链上每一节的 CFrame（最后一个是 part 本身）
local function animatedChain(root: BasePart, chain: { Instance }): { CFrame }
	local out = {}
	local cf = root.CFrame
	for _, j in chain do
		if j:IsA("AnimationConstraint") then
			cf = cf * (j.Attachment0 :: Attachment).CFrame * j.Transform * (j.Attachment1 :: Attachment).CFrame:Inverse()
		elseif j:IsA("Motor6D") then
			cf = cf * j.C0 * j.Transform * j.C1:Inverse()
		end
		table.insert(out, cf)
	end
	return out
end

-- 极向量：放在动画本来的膝盖（肘）弯曲方向上，让求解器按动画的弯法解，而不是按它自己的默认弯法
-- （不给极向量时，深蹲这类膝盖大弯的姿势 Transform 类型会差 0.2 stud 以上，脚被压进地里）
local function poleFrom(upper: CFrame, mid: CFrame, tip: CFrame): Vector3
	local a, b, m = upper.Position, tip.Position, mid.Position
	local ab = b - a
	local t = ab.Magnitude > 1e-4 and math.clamp((m - a):Dot(ab) / ab:Dot(ab), 0, 1) or 0
	local off = m - (a + ab * t)
	local dir = off.Magnitude > 0.02 and off.Unit or mid.LookVector
	return m + dir * 2
end

-- 旋转后的包围盒最低点（不用 Position - Size.Y/2，那样脚尖点地或脚倾斜时会算错）
local function lowestY(cf: CFrame, size: Vector3): number
	return cf.Y - (math.abs(cf.RightVector.Y) * size.X + math.abs(cf.UpVector.Y) * size.Y
		+ math.abs(cf.LookVector.Y) * size.Z) / 2
end

-- 向下找地面：打到别的角色（有 Humanoid 的模型）就把它加进排除表再打一次，不把旁边的人当成地
local function groundCast(origin: Vector3, dir: Vector3, params: RaycastParams): RaycastResult?
	for _ = 1, 4 do
		local hit = workspace:Raycast(origin, dir, params)
		if not hit then
			return nil
		end
		local m = hit.Instance:FindFirstAncestorOfClass("Model")
		while m and not m:FindFirstChildOfClass("Humanoid") do
			m = m:FindFirstAncestorOfClass("Model")
		end
		if not m then
			return hit
		end
		local list = params.FilterDescendantsInstances
		table.insert(list, m)
		params.FilterDescendantsInstances = list
	end
	return nil
end

local function smoothstep(x: number): number
	x = math.clamp(x, 0, 1)
	return x * x * (3 - 2 * x)
end

local function approach(cur: number, goal: number, rate: number): number
	return cur + math.clamp(goal - cur, -rate, rate)
end

-- marker 名或帧号 → 秒
local function toTime(v: any, opts: Opts): number?
	local fps = opts.fps or 30
	if type(v) == "number" then
		return v / fps
	end
	for _, m in opts.markers or {} do
		if m.name == v then
			return m.frame / fps
		end
	end
	return nil
end

-- 时间窗 {start, peak, release?, finish}（marker 名或帧号）→ 权重 0–1 的包络；没有时间窗就恒为 1
local function makeEnvelope(win: any, opts: Opts): (number) -> number
	if not win then
		return function()
			return 1
		end
	end
	local s, pk = toTime(win.start, opts), toTime(win.peak, opts)
	local rl = toTime(win.release or win.peak, opts)
	local f = toTime(win.finish, opts)
	if not (s and pk and rl and f) then
		warn("程序化修饰的时间窗里有找不到的 marker：", win)
		return function()
			return 0
		end
	end
	return function(t: number)
		if t <= s or t >= f then
			return 0
		elseif t < pk then
			return smoothstep((t - s) / math.max(pk - s, 1e-3))
		elseif t <= rl then
			return 1
		end
		return 1 - smoothstep((t - rl) / math.max(f - rl, 1e-3))
	end
end

-- 目标：层里写了 target 名（如 "enemy"）就只用游戏传进来的同名目标，没传就跳过这一层（这次没有敌人就不拉手、不转头）；
-- 没写 target 名才用 offset（以角色根为原点，-Z 是前方）放一个固定点。检查脚本会把 offset 处的点当同名目标传进来。
local function resolveTarget(character: Model, p: any, opts: Opts, made: { any }): Instance?
	local root = character:FindFirstChild("HumanoidRootPart") :: BasePart
	local t = p.target and opts.targets and opts.targets[p.target]
	if typeof(t) == "Instance" then
		return t
	end
	if p.target and t == nil then
		return nil
	end
	local pos: Vector3? = nil
	if typeof(t) == "Vector3" then
		pos = t
	elseif p.offset then
		local o = p.offset
		pos = root.CFrame:PointToWorldSpace(Vector3.new(o[1], o[2], o[3]))
	end
	if not pos then
		warn("程序化修饰找不到目标：", p.target)
		return nil
	end
	local a = Instance.new("Attachment")
	a.Name = "Animgen_target"
	a.WorldPosition = pos
	a.Parent = workspace.Terrain
	table.insert(made, a)
	return a
end

-- IKControl 会遵守 Avatar Joint Upgrade 加在关节上的 BallSocketConstraint 角度限制（脚踝只有 10°，髋 40°），
-- 而生成的动作经常超出这些限制。限制开着时，只要 IK 目标和动画姿势差一点，求解器就会把关节夹回限制内，
-- 脚整体掉下去 0.2–0.35 stud（2026-12-21 实测；关掉限制后误差 < 0.001 stud）。
-- 所以手脚 IK 生效期间临时关掉这条链上的限制，权重回到 0 或清理时恢复原值。看向不关（转头转腰本来就该有限度）。
-- 这些限制平时只在布娃娃（死亡）时起作用，bind 会在 Humanoid.Died 时立即清理恢复。
local relaxSets: { [IKControl]: { any } } = setmetatable({}, { __mode = "k" }) :: any
local relaxed: { [IKControl]: boolean } = setmetatable({}, { __mode = "k" }) :: any

local function setRelaxed(ik: IKControl, on: boolean)
	local set = relaxSets[ik]
	if not set or (relaxed[ik] or false) == on then
		return
	end
	relaxed[ik] = on
	for _, e in set do
		e.s.LimitsEnabled = if on then false else e.l
		e.s.TwistLimitsEnabled = if on then false else e.t
	end
end

local function setWeight(ik: IKControl, w: number)
	local on = w > 1e-3
	setRelaxed(ik, on)
	ik.Weight = w
	ik.Enabled = on
end

local function relaxWhileActive(ik: IKControl, parts: { Instance? }, made: { any })
	local set = {}
	for _, part in parts do
		if part then
			for _, c in part:GetChildren() do
				if c:IsA("BallSocketConstraint") then
					table.insert(set, { s = c, l = c.LimitsEnabled, t = c.TwistLimitsEnabled })
				end
			end
		end
	end
	relaxSets[ik] = set
	table.insert(made, { Destroy = function()
		setRelaxed(ik, false)
	end })
end

local function newIK(humanoid: Humanoid, name: string, kind: Enum.IKControlType, chainRoot: Instance,
	effector: Instance, target: Instance, smooth: number, made: { any }): IKControl
	local ik = Instance.new("IKControl")
	ik.Name = name
	ik.Type = kind
	ik.ChainRoot = chainRoot
	ik.EndEffector = effector
	ik.Target = target
	ik.Weight = 0
	ik.Enabled = false
	ik.SmoothTime = smooth
	ik.Parent = humanoid
	table.insert(made, ik)
	return ik
end

-- ------------------------------------------------------------------ 按体型贴地
-- 动画里的根位移是按参考体型（HipHeight 2，髋到踝 1.9305 stud）写的，引擎按 stud 原样加到每个体型上、不缩放
-- （2026-12-22 实测：Masculine HipHeight 3.11、Feminine 2.86，Root 关节的 Transform 和 Block 一样），腿长的体型下蹲、跪地时会悬空。
-- clearance 是每帧身体最低点的离地高度（参考体型，Python 侧算好导出）：0 就把这个角色的最低点放到地上，腾空按腿长放大。
-- 水平位移也按腿长放大，步幅才对得上。没给 clearance 就只按腿长缩放。要在锁脚读关节之前调。
-- air 是腾空的帧段 { {起, 止}, ... }：人在空中时只按腿长缩放高度，不看最低点。空翻时最低点会从头换成脚，按最低点贴地的话
-- 腿长的体型会在下落途中被往上抬一下（2026-12-26 实测）。起跳、落地各用 AIR_BLEND 帧过渡。
local REF_LEG = 1.9305
local AIR_BLEND = 4
local BODY = { "LowerTorso", "UpperTorso", "Head", "LeftUpperLeg", "LeftLowerLeg", "LeftFoot",
	"RightUpperLeg", "RightLowerLeg", "RightFoot" }

-- 腿按胶囊算：方块体型的小腿一斜，盒子的角会比脚底还低，按盒子算会把人抬起来
local function capsuleLowestY(cf: CFrame, size: Vector3): number
	local r = math.min(size.X, size.Z, size.Y) / 2
	return cf.Position.Y - math.abs(cf.UpVector.Y) * (size.Y / 2 - r) - r
end

local function jointPair(j: any): (CFrame, CFrame)
	if j:IsA("AnimationConstraint") then
		return j.Attachment0.CFrame, j.Attachment1.CFrame
	end
	return j.C0, j.C1
end

-- 贴地的权重：地上是 1，腾空中段是 0
local function onGround(air: { { number } }?, x: number): number
	for _, s in air or {} do
		local a, b = s[1], s[2]
		local e = math.min(x - a + 1, b + 1 - x) / math.min(AIR_BLEND, (b - a + 2) / 2)
		if e > 0 then
			e = math.min(e, 1)
			return 1 - e * e * (3 - 2 * e)
		end
	end
	return 1
end

-- 这个体型的腿长是参考体型的几倍。root_fit 按它放大骨盆位移
function ProceduralLayers.legScale(character: Model): number
	local leg = 0
	for _, name in { "LeftUpperLeg", "LeftLowerLeg", "LeftFoot" } do
		local part = character:FindFirstChild(name) :: BasePart
		local j = part and jointToPart(character, part)
		if j then
			local c0, c1 = jointPair(j)
			leg += (name ~= "LeftFoot" and c1.Y or 0) - (name ~= "LeftUpperLeg" and c0.Y or 0)
		end
	end
	return leg > 0.1 and leg / REF_LEG or 1
end

function ProceduralLayers.rootFit(character: Model, clearance: { number }?, fps: number?, air: { { number } }?): ((number, number) -> Vector3, any)
	local root = character:FindFirstChild("HumanoidRootPart") :: BasePart
	local list = {}
	local rootJoint = nil :: any
	for _, name in BODY do
		local part = character:FindFirstChild(name) :: BasePart
		local j, parent = nil, nil
		if part then
			j, parent = jointToPart(character, part)
		end
		if j and parent then
			local c0, c1 = jointPair(j)
			table.insert(list, { j = j, name = name, parent = parent.Name, c0 = c0, c1i = c1:Inverse(), size = part.Size })
			if name == "LowerTorso" then
				rootJoint = j
			end
		end
	end
	if not rootJoint or not root then
		return function()
			return Vector3.zero
		end, nil
	end
	local k = ProceduralLayers.legScale(character)
	local function lowest(useTransform: boolean): number
		local cfs: { [string]: CFrame } = { HumanoidRootPart = CFrame.identity }
		local lo = math.huge
		for _, e in list do
			local base = cfs[e.parent]
			if base then
				local cf = base * e.c0 * (useTransform and (e.j :: any).Transform or CFrame.identity) * e.c1i
				cfs[e.name] = cf
				lo = math.min(lo, e.name:find("Leg") and capsuleLowestY(cf, e.size) or lowestY(cf, e.size))
			end
		end
		return lo
	end
	local rest = lowest(false)
	local rate = fps or 30
	-- 返回这一刻要给骨盆补多少位移（HumanoidRootPart 坐标系），w 是动作当前权重
	return function(t: number, w: number): Vector3
		if w <= 0 then
			return Vector3.zero
		end
		local p = rootJoint.Transform.Position
		-- p 已经是按 w 混合过的，水平方向再乘 w 会让淡入淡出时身体偏离直线
		local d = Vector3.new(p.X, p.Y * w, p.Z) * (k - 1)
		if clearance and #clearance > 0 then
			local x = math.clamp(t * rate, 0, #clearance - 1)
			local i = math.floor(x)
			local a, b = clearance[i + 1], clearance[math.min(i + 2, #clearance)]
			local want = rest + k * w * (a + (b - a) * (x - i))
			local g = onGround(air, x)
			if g > 0 then
				d = Vector3.new(d.X, d.Y * (1 - g) + (want - lowest(true)) * w * g, d.Z)
			end
		end
		return d
	end, rootJoint
end

-- ------------------------------------------------------------------ 按体型对齐接触
-- 动画只存关节角。同一套角度换到肩窄、腿长、手臂细的体型上，参考体型里“手按胸口、抱臂、拳头停在下巴前、单膝跪地、
-- 拳头砸地”都会错位：手悬在身前或伸过头，膝盖和拳头悬空（2026-12-22 三种体型盲评里最常见的扣分点）。
-- 这里按导出时记下的参考位置，用两段骨骼的解析 IK 把手、膝盖放回同样的接触关系。不用 IKControl，编辑模式截图也能看到。
--   data.hands[side].rows[i] = { 手在胸坐标系 xyz, 权重, 手在头坐标系 xyz, 权重, 手底离地, 权重, 手相对骨盆的 x, z }，帧号从 data.hands[side].start 起
--   data.knees[side].rows[i] = { 膝盖离地, 权重 }
--   data.feet[side].rows[i] = { 脚底离地, 权重 }：只在另一条腿跪着时有
--   data.back.rows[i] = { 躯干离地, 权重, 左脚, 右脚, 左手, 右手离地 }：躺着的帧按躯干贴地，手脚落到同样的离地高度
--   data.strike = { side, start, rows[i] = { 手在正前方伸到多远（stud）, 权重 } }：够不到时骨盆前送、上身前倾、手臂伸直
-- 参考体型（Block）上映射是恒等的，不会改动原动作。rootFit、contactFit 有一份 Python 版在 src/animgen/tools/bodies.py，改这里要一起改。
local REF_SIZE = { UpperTorso = Vector3.new(1.9432, 1.698, 1.004), Head = Vector3.new(1.159, 1.182, 1.1606) }
local REF_HAND = Vector3.new(0.9843, 0.3158, 1.0283)

-- 旋转 r 的盒子在各轴上的半宽
local function halfExtents(r: CFrame, size: Vector3): Vector3
	local x, y, z = r.XVector * size.X / 2, r.YVector * size.Y / 2, r.ZVector * size.Z / 2
	return Vector3.new(math.abs(x.X) + math.abs(y.X) + math.abs(z.X), math.abs(x.Y) + math.abs(y.Y) + math.abs(z.Y),
		math.abs(x.Z) + math.abs(y.Z) + math.abs(z.Z))
end

-- 一个轴上的映射：部件宽度以内按比例，外面先换成新的手半宽，再加同样的间隙
local function mapAxis(c: number, t: number, t2: number, h: number, h2: number): number
	local a = math.abs(c)
	local out
	if a <= t then
		out = a * t2 / t
	elseif a <= t + h then
		out = t2 + (a - t) * h2 / h
	else
		out = t2 + h2 + (a - t - h)
	end
	return c < 0 and -out or out
end

local function alignRotation(a: Vector3, b: Vector3): CFrame
	if a.Magnitude < 1e-5 or b.Magnitude < 1e-5 then
		return CFrame.identity
	end
	local u, v = a.Unit, b.Unit
	local axis = u:Cross(v)
	if axis.Magnitude < 1e-6 then
		return CFrame.identity
	end
	return CFrame.fromAxisAngle(axis.Unit, math.atan2(axis.Magnitude, u:Dot(v)))
end

local BALL = 0.4 -- 前脚掌离脚块中心多远，占脚长的比例

function ProceduralLayers.contactFit(character: Model, data: any): (number, number, { [string]: Vector3 }?) -> ()
	local root = character:FindFirstChild("HumanoidRootPart") :: BasePart
	local info: { [string]: any } = {}
	for _, name in { "LowerTorso", "UpperTorso", "Head", "LeftUpperArm", "LeftLowerArm", "LeftHand", "RightUpperArm", "RightLowerArm",
		"RightHand", "LeftUpperLeg", "LeftLowerLeg", "LeftFoot", "RightUpperLeg", "RightLowerLeg", "RightFoot" } do
		local part = character:FindFirstChild(name) :: BasePart
		local j, parent = nil, nil
		if part then
			j, parent = jointToPart(character, part)
		end
		if not (j and parent) then
			return function() end
		end
		local c0, c1 = jointPair(j)
		info[name] = { j = j, parent = parent.Name, c0 = c0, c1 = c1, size = part.Size }
	end
	-- 都在 HumanoidRootPart 坐标系里算
	local function cf(name: string): CFrame
		if name == "HumanoidRootPart" then
			return CFrame.identity
		end
		local e = info[name]
		return cf(e.parent) * e.c0 * e.j.Transform * e.c1:Inverse()
	end
	local function put(name: string, parentCf: CFrame, want: CFrame)
		local e = info[name]
		e.j.Transform = (parentCf * e.c0):ToObjectSpace(want * e.c1)
	end
	-- 上臂 / 大腿 → 前臂 / 小腿 → 手 / 脚：末端部件移到 goal（位置），末端朝向不变，弯曲方向不变
	local function reach(names: { string }, goal: Vector3)
		local P = cf(info[names[1]].parent)
		local A, B, C = cf(names[1]), cf(names[2]), cf(names[3])
		local S = (A * info[names[1]].c1).Position
		local E = (B * info[names[2]].c1).Position
		local W = (C * info[names[3]].c1).Position
		local W2 = W + (goal - C.Position)
		local a, b = (E - S).Magnitude, (W - E).Magnitude
		local to = W2 - S
		local d = math.clamp(to.Magnitude, math.abs(a - b) + 0.02, (a + b) * 0.998)
		if to.Magnitude < 1e-4 then
			return
		end
		local dir = to.Unit
		W2 = S + dir * d
		local Q = alignRotation(W - S, to)
		local e1 = Q * (E - S)
		local perp = e1 - dir * e1:Dot(dir)
		if perp.Magnitude < 1e-3 then
			local z = Q * A.ZVector
			perp = z - dir * z:Dot(dir)
		end
		local cosA = math.clamp((a * a + d * d - b * b) / (2 * a * d), -1, 1)
		local E2 = S + dir * (a * cosA) + perp.Unit * (a * math.sqrt(1 - cosA * cosA))
		local R1 = alignRotation(e1, E2 - S) * Q
		local R2 = alignRotation(R1 * (W - E), W2 - E2) * R1
		local A2 = CFrame.new(S) * R1 * CFrame.new(-S) * A
		local B2 = CFrame.new(E2) * R2 * CFrame.new(-E) * B
		put(names[1], P, A2)
		put(names[2], A2, B2)
		put(names[3], B2, CFrame.new(W2 - W) * C)
	end
	local legRatio = (info.LeftUpperLeg.c1.Y - info.LeftLowerLeg.c0.Y + info.LeftLowerLeg.c1.Y - info.LeftFoot.c0.Y) / REF_LEG
	-- 手撑地够不着时上身往下俯，头保持原来的朝向
	local function lean(side: string, goal: Vector3, w: number)
		local arm, hand = info[side .. "UpperArm"], cf(side .. "Hand")
		local S = (cf(side .. "UpperArm") * arm.c1).Position
		local E = (cf(side .. "LowerArm") * info[side .. "LowerArm"].c1).Position
		local wrist = (hand * info[side .. "Hand"].c1).Position
		local W2 = wrist + goal - hand.Position
		local short = (W2 - S).Magnitude - ((E - S).Magnitude + (wrist - E).Magnitude) * 0.995
		if short <= 0 then
			return
		end
		local e = info.UpperTorso
		local T, H, P = cf("UpperTorso"), cf("Head"), cf(e.parent)
		local waist = (T * e.c1).Position
		local axis = (S - waist):Cross((W2 - S).Unit)
		if axis.Magnitude < 0.05 then
			return
		end
		local R = CFrame.fromAxisAngle(axis.Unit, math.min(short / axis.Magnitude, math.rad(30)) * w)
		local T2 = CFrame.new(waist) * R * CFrame.new(-waist) * T
		put("UpperTorso", P, T2)
		local h = info.Head
		local neck = (T2 * h.c0).Position
		local H2 = H.Rotation
		put("Head", T2, CFrame.new(neck - H2 * h.c1.Position) * H2)
	end
	-- 地面：没有动作时最低的脚底
	local ground = math.huge
	for _, side in { "Left", "Right" } do
		local c = CFrame.identity
		for _, name in { "LowerTorso", side .. "UpperLeg", side .. "LowerLeg", side .. "Foot" } do
			c = c * info[name].c0 * info[name].c1:Inverse()
		end
		ground = math.min(ground, lowestY(c, info[side .. "Foot"].size))
	end
	local rate = data.fps or 30
	local function sample(track: any, t: number): { number }?
		if not track then
			return nil
		end
		local x = t * rate - track.start
		local n = #track.rows
		if x <= -1 or x >= n then
			return nil
		end
		x = math.clamp(x, 0, n - 1)
		local i = math.floor(x)
		local a, b = track.rows[i + 1], track.rows[math.min(i + 2, n)]
		local out = {}
		for k = 1, #a do
			out[k] = a[k] + (b[k] - a[k]) * (x - i)
		end
		return out
	end
	local hands, knees, pivots = data.hands or {}, data.knees or {}, data.pivots or {}
	return function(t: number, w: number, shift: { [string]: Vector3 }?)
		if w <= 0 then
			return
		end
		-- 躺着：骨盆升降到躯干贴地，手脚跟着落到地面
		local backRow = sample(data.back, t)
		local flat = backRow and backRow[2] * w or 0
		if backRow and flat > 0 then
			local y = math.min(lowestY(cf("UpperTorso"), info.UpperTorso.size), lowestY(cf("LowerTorso"), info.LowerTorso.size)) - ground
			info.LowerTorso.j.Transform = CFrame.new(0, (backRow[1] - y) * flat, 0) * info.LowerTorso.j.Transform
			for i, side in { "Left", "Right" } do
				local name = side .. "Foot"
				if backRow[2 + i] then -- 脚小、腿细的体型躺下时脚会悬着，落到参考体型的高度
					local d = lowestY(cf(name), info[name].size) - ground - backRow[2 + i]
					if d > 1e-3 then
						reach({ side .. "UpperLeg", side .. "LowerLeg", name }, cf(name).Position - Vector3.new(0, d * flat, 0))
					end
				end
				for _ = 1, 2 do -- 抬脚会带着小腿转，小腿也可能还压在地里，再来一次
					local low = math.min(lowestY(cf(name), info[name].size), capsuleLowestY(cf(side .. "LowerLeg"), info[side .. "LowerLeg"].size))
					if low < ground - 1e-3 then
						reach({ side .. "UpperLeg", side .. "LowerLeg", name }, cf(name).Position + Vector3.new(0, (ground - low) * flat, 0))
					end
				end
			end
		end
		-- 膝盖：骨盆降到该着地的膝盖着地，另一条腿的脚留在原处
		local drop, kneeW = 0, { Left = 0, Right = 0 }
		for _, side in { "Left", "Right" } do
			local r = sample(knees[side], t)
			if r then
				local size = info[side .. "LowerLeg"].size
				local rad = math.min(size.X, size.Y, size.Z) / 2
				local y = (cf(side .. "LowerLeg") * Vector3.new(0, size.Y / 2 - rad, 0)).Y - rad - ground
				kneeW[side] = r[2] * (1 - flat)
				drop = math.max(drop, (y - r[1]) * kneeW[side] * w)
			end
		end
		if drop > 1e-3 then
			local feet = { Left = cf("LeftFoot").Position, Right = cf("RightFoot").Position }
			info.LowerTorso.j.Transform = CFrame.new(0, -drop, 0) * info.LowerTorso.j.Transform
			for _, side in { "Left", "Right" } do
				local name = side .. "Foot"
				local now = cf(name)
				-- 跪着的那条腿跟着骨盆下去，只是不让脚穿地
				local up = math.max(0, ground - lowestY(now, info[name].size))
				local goal = feet[side]:Lerp(now.Position + Vector3.new(0, up, 0), kneeW[side])
				reach({ side .. "UpperLeg", side .. "LowerLeg", name }, goal)
			end
		end
		-- 单膝跪地时另一只踩地的脚：贴地时跪着的腿先碰地，会把它带离地面，这里放回去
		for _, side in { "Left", "Right" } do
			local r = data.feet and sample(data.feet[side], t)
			if r and r[2] > 0 then
				local name = side .. "Foot"
				local d = lowestY(cf(name), info[name].size) - ground - r[1]
				if math.abs(d) > 1e-3 then
					reach({ side .. "UpperLeg", side .. "LowerLeg", name }, cf(name).Position - Vector3.new(0, d * r[2] * (1 - flat) * w, 0))
				end
			end
		end
		for _, side in { "Left", "Right" } do
			local r = sample(hands[side], t)
			if r then
				local name = side .. "Hand"
				local H = cf(name)
				local size = info[name].size
				local sum, acc = 0, Vector3.zero
				for i, anchor in { "UpperTorso", "Head" } do
					local k = (i - 1) * 4
					local wt = r[k + 4]
					if wt > 0 then
						local A = cf(anchor)
						local rel = A.Rotation:ToObjectSpace(H.Rotation)
						local h, h2 = halfExtents(rel, REF_HAND), halfExtents(rel, size)
						local s, s2 = REF_SIZE[anchor] / 2, info[anchor].size / 2
						acc += wt * (A * Vector3.new(mapAxis(r[k + 1], s.X, s2.X, h.X, h2.X), mapAxis(r[k + 2], s.Y, s2.Y, h.Y, h2.Y),
							mapAxis(r[k + 3], s.Z, s2.Z, h.Z, h2.Z)))
						sum += wt
					end
				end
				if r[10] > 0 then
					local hip = cf("LowerTorso").Position
					local goal = Vector3.new(hip.X + r[11] * legRatio, H.Y + ground + r[9] - lowestY(H, size), hip.Z + r[12] * legRatio)
					lean(side, goal, r[10] * w)
					acc += r[10] * goal
					sum += r[10]
				end
				if sum > 1e-3 then
					reach({ side .. "UpperArm", side .. "LowerArm", name }, H.Position:Lerp(acc / sum, math.min(1, sum) * w))
				end
			end
			if flat > 0 then
				local name = side .. "Hand"
				for _ = 1, 2 do -- 手臂一转手掌也跟着歪，再来一次
					local up = ground + (backRow[side == "Left" and 5 or 6] or 0) - lowestY(cf(name), info[name].size)
					if math.abs(up) > 1e-3 then
						reach({ side .. "UpperArm", side .. "LowerArm", name }, cf(name).Position + Vector3.new(0, up * flat, 0))
					end
				end
			end
		end
		-- 出手：手臂短的体型够不到参考体型的距离时，先骨盆前送（脚留在原处），再上身前倾，剩下的靠手臂伸直
		local st = sample(data.strike, t)
		if st and st[2] > 0 then
			local side = data.strike.side
			local name = side .. "Hand"
			local short = math.min(0.9, st[1] + cf(name).Position.Z) * st[2] * w
			if short > 0.02 then
				local goal = cf(name).Position + Vector3.new(0, 0, -short)
				local push = math.min(short * 0.5, 0.3)
				local feet = { Left = cf("LeftFoot").Position, Right = cf("RightFoot").Position }
				info.LowerTorso.j.Transform = CFrame.new(0, 0, -push) * info.LowerTorso.j.Transform
				for _, s in { "Left", "Right" } do
					reach({ s .. "UpperLeg", s .. "LowerLeg", s .. "Foot" }, feet[s])
				end
				lean(side, goal, 1)
				reach({ side .. "UpperArm", side .. "LowerArm", name }, goal)
			end
		end
		-- 以前脚掌为轴拧脚：前脚掌钉在一个点上（位置按腿长缩放），脚的朝向不变，只动腿。BALL 和 motion_ops.py 一致
		for _, side in { "Left", "Right" } do
			local r = sample(pivots[side], t)
			if r and r[3] > 0 then
				local name = side .. "Foot"
				local F, size = cf(name), info[name].size
				local ball = F * Vector3.new(0, -size.Y / 2, -size.Z * BALL)
				local off = Vector3.new(r[1] * legRatio - ball.X, 0, r[2] * legRatio - ball.Z)
				reach({ side .. "UpperLeg", side .. "LowerLeg", name }, F.Position + off * (r[3] * w))
			end
			local s = shift and shift[side] -- 锁脚层给的：拧脚前脚锁在哪，就绕哪里转
			if s and s.Magnitude > 1e-3 then
				local name = side .. "Foot"
				reach({ side .. "UpperLeg", side .. "LowerLeg", name }, cf(name).Position + s * w)
			end
		end
	end
end

-- ------------------------------------------------------------------ 各层
-- 每层返回 update(dt, ctx)；ctx = { t = 动作时间, w = 动作当前权重, alive = 动作还在播或在淡出尾巴里 }

-- 脚贴地。参数（都可省）：
--   snap 0.1       动画里脚底离地多近算落地（Rthro 默认 idle 左脚就离地 0.05）
--   release 0.15   动画里脚底抬到多高算抬脚（松开）；蓄力时踮脚、小抬脚这类动作本身要保留
--   step 0.35      锁住的脚被动画拖开多远就补一步（淡入淡出时宽窄站姿不同，原来是直接滑过去）
--   step_time 0.14 / step_height 0.18  补步的时长和抬脚高度
--   fast 8         动画里脚贴地横扫超过这个速度（stud/s，比如扫堂腿）就不锁
--   blend 0.08     权重渐变秒数
--   contacts       { fps, Left = {{起, 止}, ...}, Right = ... }：参考体型上脚踩着地的帧段（导出时自动加）。
--                  在这些帧里脚离地 0.35 以内都拉回地面，拖开不到 0.8 不补步；腿够不着就让骨盆下沉（和 hip 共用上限）
--   pivots         { fps, Left = {{起, 止}, ...}, Right = ... }：以前脚掌为轴拧脚的帧段（导出时自动加），这几帧绕前脚掌转，不锁脚中心
--   hip true       地面低于动画的落脚高度时骨盆下沉（最多 hip_max 0.6 stud），让脚够得着地
local PIVOT_LEAD = 8 / 30 -- 秒，和 motion_ops.PIVOT_RAMP 一致
local function footPlant(character: Model, humanoid: Humanoid, p: any, made: { any }, stats: any, shift: { [string]: Vector3 })
	local snap, release = p.snap or 0.1, p.release or 0.15
	local stepDist, stepTime, stepHeight = p.step or 0.35, p.step_time or 0.14, p.step_height or 0.18
	local fast, blend = p.fast or 8, p.blend or 0.08
	local hipOn, hipMax = p.hip ~= false, p.hip_max or 0.6
	local root = character:FindFirstChild("HumanoidRootPart") :: BasePart
	local rootJoint = jointToPart(character, character:FindFirstChild("LowerTorso") :: BasePart)
	local animator = humanoid:FindFirstChildOfClass("Animator")
	local rayParams = RaycastParams.new()
	rayParams.FilterDescendantsInstances = { character }
	rayParams.FilterType = Enum.RaycastFilterType.Exclude
	rayParams.RespectCanCollide = true
	local function scheduled(plan: any, side: string, t: number): boolean
		local spans = plan and plan[side]
		if spans then
			local f = t * (plan.fps or 30)
			for _, s in spans do
				if f >= s[1] - 0.5 and f <= s[2] + 0.5 then
					return true
				end
			end
		end
		return false
	end
	local legs = {}
	for _, side in { "Left", "Right" } do
		local foot = character:FindFirstChild(side .. "Foot") :: BasePart
		local target = Instance.new("Attachment")
		target.Name = "Animgen_footTarget_" .. side
		target.Parent = workspace.Terrain
		table.insert(made, target)
		local ik = newIK(humanoid, "Animgen_footPlant_" .. side, Enum.IKControlType.Transform,
			character:FindFirstChild(side .. "UpperLeg") :: Instance, foot, target, 0, made)
		local pole = Instance.new("Attachment")
		pole.Name = "Animgen_footPole_" .. side
		pole.Parent = workspace.Terrain
		table.insert(made, pole)
		ik.Pole = pole
		relaxWhileActive(ik, { character:FindFirstChild(side .. "UpperLeg"), character:FindFirstChild(side .. "LowerLeg"), foot }, made)
		local chain = chainTo(character, foot)
		-- 髋、膝、踝在各自部件里的位置，和腿的全长，用来判断腿够不够得着地
		local inPart = {}
		for i = #chain - 2, #chain do
			local _, c1 = jointPair(chain[i])
			table.insert(inPart, c1.Position)
		end
		local kneeC0 = jointPair(chain[#chain - 1])
		local ankleC0 = jointPair(chain[#chain])
		local reach = (inPart[1] - kneeC0.Position).Magnitude + (inPart[2] - ankleC0.Position).Magnitude
		table.insert(legs, { side = side, foot = foot, chain = chain, hipIn = inPart[1], ankleIn = inPart[3], reach = reach, target = target, ik = ik, pole = pole,
			mode = "free", lock = Vector3.zero, groundY = 0, w = 0, prev = nil :: Vector3?,
			from = Vector3.zero, s = 0, off = Vector3.zero, offW = 0 })
	end
	local drop = 0
	local first = true
	stats.steps = 0
	return function(dt: number, ctx)
		-- 动作切入时站着不动的脚：锁在它现在的位置，权重直接给满（目标就是当前姿势，不会跳）。
		-- 权重慢慢加的话，前 3 帧脚会被新动作拖走 0.1 stud 再拉回来（2026-12-26 逐帧量到）
		local v0 = root.AssemblyLinearVelocity
		local standing = first and Vector3.new(v0.X, 0, v0.Z).Magnitude < 1
		first = false
		local wantDrop = 0
		local refHit = groundCast(root.Position, Vector3.new(0, -(humanoid.HipHeight + root.Size.Y) * 1.5 - 1, 0), rayParams)
		local refY = refHit and refHit.Position.Y or -math.huge
		for _, leg in legs do
			local cfs = animatedChain(root, leg.chain)
			local A = cfs[#cfs]
			local pos = A.Position
			leg.pole.WorldPosition = poleFrom(cfs[#cfs - 2], cfs[#cfs - 1], A)
			local pivotAboveSole = pos.Y - lowestY(A, leg.foot.Size)
			local hit = groundCast(pos + Vector3.new(0, 1.5, 0), Vector3.new(0, -4, 0), rayParams)
			local h = hit and (pos.Y - pivotAboveSole - hit.Position.Y) or math.huge
			-- 参考体型上这一刻脚是踩着的：放宽落地和抬脚的判断
			local held = ctx.alive and scheduled(p.contacts, leg.side, ctx.t)
			local snapNow, releaseNow = snap, release
			if held then
				snapNow, releaseNow = math.max(snap, 0.35), math.max(release, 0.4)
			elseif ctx.alive and scheduled(p.pivots, leg.side, ctx.t + PIVOT_LEAD) then
				releaseNow = math.max(release, 0.4) -- 马上要拧脚：换体型后脚会浮起来一点，不当成抬脚
			end
			local v = leg.prev and Vector3.new(pos.X - leg.prev.X, 0, pos.Z - leg.prev.Z).Magnitude / math.max(dt, 1e-3) or 0
			leg.prev = pos
			if standing and hit and h < snapNow then
				local now = leg.foot.Position
				if lowestY(leg.foot.CFrame, leg.foot.Size) - hit.Position.Y < snapNow then
					leg.mode, leg.w, leg.groundY = "locked", 1, hit.Position.Y
					leg.lock = Vector3.new(now.X, leg.groundY + pivotAboveSole, now.Z)
				end
			end
			local grounded = Vector3.new(pos.X, leg.groundY + pivotAboveSole, pos.Z)
			local turning = ctx.alive and scheduled(p.pivots, leg.side, ctx.t)
			local entering = false
			if turning then
				if hit then
					leg.groundY = hit.Position.Y
					grounded = Vector3.new(pos.X, leg.groundY + pivotAboveSole, pos.Z)
				end
				-- 拧脚：前脚掌由 contactFit 钉住，锁脚中心反而会让它绕圈。进来时脚多半锁在离动画位置 0.2–0.3 stud 的地方，
				-- 直接松开会跳过去（2026-12-27 实测），所以把这段差交给 contactFit，整段绕锁住的位置转。
				-- 不用 IKControl 带着转：蹲低时它会晃 0.06–0.09 stud
				if leg.mode == "locked" or leg.mode == "stepping" then
					leg.mode, entering = "pivot", true
					local now = leg.foot.Position -- 用脚实际所在处：IK 锁脚有几厘米误差，按锁点算还会跳 0.1
					leg.lock = Vector3.new(now.X, leg.lock.Y, now.Z)
					shift[leg.side] += leg.lock - pos
				elseif leg.mode == "pivot" then
					shift[leg.side] += Vector3.new(0, grounded.Y - pos.Y, 0) -- 脚底一直贴着地
				else
					leg.mode = "free"
				end
			elseif shift[leg.side] ~= Vector3.zero and (leg.w >= 1 or leg.mode ~= "locked") and leg.mode ~= "pivot" then
				-- 转完：等锁脚接稳了再把这段差收回去
				local s = shift[leg.side]
				shift[leg.side] = s * math.max(0, 1 - dt * 2 / s.Magnitude)
			end
			if turning then
				-- 上面处理过了
			elseif leg.mode == "pivot" and ctx.alive then
				leg.mode, leg.lock = "locked", grounded
			elseif not ctx.alive and leg.mode ~= "stepping" then
				leg.mode = "free" -- 正在补的那一步走完再松开
			elseif leg.mode == "free" then
				if hit and h < snapNow and v < fast * 0.5 then
					leg.mode = "locked"
					leg.groundY = hit.Position.Y
					leg.lock = Vector3.new(pos.X, leg.groundY + pivotAboveSole, pos.Z)
				end
			elseif h > releaseNow or v > fast then
				leg.mode = "free"
			else
				if hit then
					leg.groundY = hit.Position.Y
				end
				local planted = Vector3.new(pos.X, leg.groundY + pivotAboveSole, pos.Z)
				if leg.mode == "locked" then
					leg.lock = Vector3.new(leg.lock.X, planted.Y, leg.lock.Z)
					local drift = Vector3.new(planted.X - leg.lock.X, 0, planted.Z - leg.lock.Z).Magnitude
					-- 该踩着的帧里不补步，不然发力那一下脚会跳起来；拖开太远才补
					if drift > (held and math.max(stepDist, 0.8) or stepDist) then
						leg.mode, leg.from, leg.s = "stepping", leg.lock, 0
						stats.steps += 1
					end
				end
				if leg.mode == "stepping" then
					-- 补步：落点跟着动画当前的落脚点走，抬脚走一个正弦弧
					leg.s = math.min(leg.s + dt / stepTime, 1)
					local e = smoothstep(leg.s)
					leg.lock = leg.from:Lerp(planted, e) + Vector3.new(0, stepHeight * math.sin(math.pi * leg.s), 0)
					if leg.s >= 1 then
						leg.mode, leg.lock = "locked", planted
					end
				end
			end
			local goal = 0
			local tgt = pos
			if entering or (leg.mode ~= "free" and leg.mode ~= "pivot") then
				goal, tgt = 1, leg.lock
				leg.off, leg.offW = Vector3.new(tgt.X - pos.X, 0, tgt.Z - pos.Z), 1
				-- 脚下的地比角色站的地低（台阶、坡）时下沉骨盆
				wantDrop = math.max(wantDrop, refY - leg.groundY - 0.02)
				if held and leg.mode == "locked" then
					-- 腿伸直也够不着落脚点：骨盆降到够得着为止，留 1% 的弯，膝盖不锁死
					local hipPos = cfs[#cfs - 2] * leg.hipIn
					local ankle = tgt + A.Rotation * leg.ankleIn
					local flat = Vector3.new(hipPos.X - ankle.X, 0, hipPos.Z - ankle.Z).Magnitude
					local r = leg.reach * 0.99
					if flat < r then
						wantDrop = math.max(wantDrop, hipPos.Y - ankle.Y - math.sqrt(r * r - flat * flat))
					end
				end
			else
				if leg.mode == "pivot" then
					leg.offW = 0 -- 这段差已经交给 contactFit 了
				end
				-- 刚松开：脚锁在离动画位置有一段距离的地方，这段差在 blend 秒里收完。
				-- 目标直接换成动画位置的话，权重渐变不起作用，脚一帧就跳过去（侧翻蹬地时量到约 0.5 stud）
				leg.offW = approach(leg.offW, 0, dt / blend)
				tgt = pos + leg.off * leg.offW
				if hit and h < 0 then
					-- 没锁也不让动画把脚踩进地里
					goal, tgt = 1, tgt + Vector3.new(0, -h, 0)
				end
			end
			stats[leg.side] = leg.mode
			leg.target.WorldCFrame = CFrame.new(tgt) * A.Rotation
			leg.w = approach(leg.w, goal, dt / blend)
			setWeight(leg.ik, leg.w)
		end
		-- 骨盆下沉：关节 Transform 每帧被动画重写，所以每帧在 PreSimulation 里乘一次偏移
		if hipOn and rootJoint and rootJoint:IsA("AnimationConstraint") then
			local throttled = false
			if animator then
				local ok, val = pcall(function()
					return (animator :: any).EvaluationThrottled
				end)
				throttled = ok and val == true
			end
			drop = approach(drop, math.clamp(wantDrop, 0, hipMax), dt / 0.15 * hipMax)
			stats.drop = drop
			if drop > 1e-3 and not throttled then
				rootJoint.Transform = CFrame.new(0, -drop, 0) * rootJoint.Transform
			end
		end
	end
end

-- 看向目标。参数：target / offset、weight 0.6、smooth 0.12、chain_root "UpperTorso"、
--   max_angle 110（目标偏离身体正前方超过这个角度就淡出，避免扭头扭到身后）、window（可选时间窗）
local function lookAt(character: Model, humanoid: Humanoid, p: any, opts: Opts, made: { any })
	local target = resolveTarget(character, p, opts, made)
	if not target then
		return nil
	end
	local root = character:FindFirstChild("HumanoidRootPart") :: BasePart
	local head = character:FindFirstChild("Head") :: BasePart
	local ik = newIK(humanoid, "Animgen_lookAt", Enum.IKControlType.LookAt,
		character:FindFirstChild(p.chain_root or "UpperTorso") :: Instance, head, target, p.smooth or 0.12, made)
	local env = makeEnvelope(p.window, opts)
	local base, maxAngle = p.weight or 0.6, math.rad(p.max_angle or 110)
	local w = 0
	return function(dt: number, ctx)
		local tpos = target:IsA("Attachment") and target.WorldPosition or (target :: BasePart).Position
		local d = tpos - head.Position
		local flat = Vector3.new(d.X, 0, d.Z)
		local fwd = Vector3.new(root.CFrame.LookVector.X, 0, root.CFrame.LookVector.Z)
		local ang = (flat.Magnitude > 1e-3 and fwd.Magnitude > 1e-3) and math.acos(math.clamp(flat.Unit:Dot(fwd.Unit), -1, 1)) or 0
		local cone = 1 - smoothstep((ang - (maxAngle - math.rad(25))) / math.rad(25))
		local goal = ctx.alive and base * cone * env(ctx.t) * ctx.w or 0
		w = approach(w, goal, dt / 0.15)
		setWeight(ik, w)
	end
end

-- 触点的 -Z 朝外，掌面的 -Z 朝向触点。专用 Palm Attachment 优先，否则用 R15 手部包围盒内侧估算。
function ProceduralLayers.palmFrame(hand: BasePart, side: string): CFrame
	local custom = hand:FindFirstChild("Palm")
	if custom and custom:IsA("Attachment") then return custom.CFrame end
	local sign = if side == "Right" then -1 else 1
	return CFrame.new(sign * hand.Size.X/2, 0, 0) * CFrame.Angles(0, -sign * math.pi/2, 0)
end

-- 手部到位。参数：side "Right"、target / offset、window {start, peak, release?, finish}（必填，marker 名或帧号）、
--   weight 1、smooth 0.04、pole（可选，肘部朝向，以角色根为原点的 offset）
local function handReach(character: Model, humanoid: Humanoid, p: any, opts: Opts, made: { any })
	local target = resolveTarget(character, p, opts, made)
	if not target then
		return nil
	end
	local side = p.side or "Right"
	local root = character:FindFirstChild("HumanoidRootPart") :: BasePart
	local hand = character:FindFirstChild(side .. "Hand") :: BasePart
	local chain = chainTo(character, hand)
	-- IK 的目标是一个跟着走的点：位置取游戏给的目标，旋转取动画本来的手部旋转（Position 类型会把手腕掰歪）
	local palm = if p.palm then ProceduralLayers.palmFrame(hand, side) else nil
	if palm then assert(target:IsA("Attachment"), "palm needs an oriented attachment") end
	local goalAtt = Instance.new("Attachment")
	goalAtt.Name = "Animgen_handGoal_" .. side
	goalAtt.Parent = workspace.Terrain
	table.insert(made, goalAtt)
	local ik = newIK(humanoid, "Animgen_handReach_" .. side, Enum.IKControlType.Transform,
		character:FindFirstChild(side .. "UpperArm") :: Instance, hand, goalAtt, p.smooth or 0.04, made)
	relaxWhileActive(ik, { character:FindFirstChild(side .. "UpperArm"), character:FindFirstChild(side .. "LowerArm"), hand }, made)
	if p.pole then
		ik.Pole = resolveTarget(character, { offset = p.pole }, opts, made)
	end
	local env = makeEnvelope(p.window, opts)
	local base = p.weight or 1
	return function(_dt: number, ctx)
		local tpos = target:IsA("Attachment") and (target :: Attachment).WorldPosition or (target :: BasePart).Position
		if palm then
			goalAtt.WorldCFrame = (target :: Attachment).WorldCFrame * CFrame.Angles(0, math.pi, 0) * palm:Inverse()
		else
			goalAtt.WorldCFrame = CFrame.new(tpos) * animatedCFrame(root, chain).Rotation
		end
		setWeight(ik, ctx.alive and base * env(ctx.t) * ctx.w or 0)
	end
end

-- ------------------------------------------------------------------ 对外接口

-- 按 layers 搭好各层，返回 { update(dt, ctx), destroy(), stats }。一般用 bind，不直接调这个。
function ProceduralLayers.create(character: Model, layers: { any }, opts: Opts?)
	local o: Opts = opts or {}
	local humanoid = character:FindFirstChildOfClass("Humanoid") :: Humanoid
	local made: { any } = {}
	local updates = {}
	local stats = {}
	local fit, fitJoint = nil, nil
	local contact = nil
	local root = character:FindFirstChild("HumanoidRootPart") :: BasePart
	local shift = { Left = Vector3.zero, Right = Vector3.zero } -- 拧脚时脚离动画位置多远，锁脚层写、contactFit 用
	for _, L in layers do
		local p = L.params or {}
		local u
		if L.layer == "root_fit" then
			fit, fitJoint = ProceduralLayers.rootFit(character, p.clearance, p.fps, p.air)
		elseif L.layer == "contact_fit" then
			contact = ProceduralLayers.contactFit(character, p)
		elseif L.layer == "foot_plant" then
			u = footPlant(character, humanoid, p, made, stats, shift)
		elseif L.layer == "look_at" then
			u = lookAt(character, humanoid, p, o, made)
		elseif L.layer == "hand_reach" then
			u = handReach(character, humanoid, p, o, made)
		else
			warn("不认识的程序化修饰：", L.layer)
		end
		if u then
			-- 锁脚要先读关节（动画原始姿势），再由它改骨盆；看向和手部只设权重，放后面
			table.insert(updates, L.layer == "foot_plant" and 1 or #updates + 1, u)
		end
	end
	local self = { stats = stats }
	function self.update(dt: number, ctx)
		if fit and fitJoint then -- 先按体型贴地，后面的层都在这个姿势上做
			fitJoint.Transform = CFrame.new(fit(ctx.t or 0, ctx.w or 1)) * fitJoint.Transform
		end
		if contact then
			local cf = root.CFrame -- shift 是世界方向，contactFit 在 HumanoidRootPart 坐标系里算
			contact(ctx.t or 0, ctx.w or 1, { Left = cf:VectorToObjectSpace(shift.Left), Right = cf:VectorToObjectSpace(shift.Right) })
		end
		for _, u in updates do
			u(dt, ctx)
		end
	end
	function self.destroy()
		for _, x in made do
			x:Destroy()
		end
		table.clear(made)
	end
	return self
end

-- 把程序化修饰挂到一个 AnimationTrack 上：动作开始就生效（包括淡入），停止后锁脚再保持 fadeOut 秒覆盖淡出，
-- 然后各层权重渐出并清理。look_at / hand_reach 的权重乘以动作当前权重，跟着淡入淡出走。
-- 用法（导出的 <clip>.vfx.luau 就是 bundle）：
--   local h = ProceduralLayers.bind(track, character, bundle.procedural,
--       { targets = { enemy = enemyHRP }, fps = bundle.fps, markers = bundle.markers })
--   track:Play(bundle.fade["in"])     -- 先 bind 再 Play，淡入段也能锁脚
-- 返回的 handle 有 destroy()（提前取消）和 stats（比如 stats.steps 补了几步）。
function ProceduralLayers.bind(track: AnimationTrack, character: Model, layers: { any }, opts: Opts?)
	local o: Opts = opts or {}
	local inst = ProceduralLayers.create(character, layers, o)
	local fadeOut = (o.fadeOut or 0.3) + 0.15 -- 多留一点，让淡出段最后补的那一步走完
	local stoppedAt: number? = nil
	local done = false
	local conns: { RBXScriptConnection } = {}
	local handle = { stats = inst.stats }
	function handle.destroy()
		if done then
			return
		end
		done = true
		for _, c in conns do
			c:Disconnect()
		end
		inst.destroy()
	end
	local humanoid = character:FindFirstChildOfClass("Humanoid")
	if humanoid then
		table.insert(conns, humanoid.Died:Connect(function()
			handle.destroy() -- 恢复关节限制，布娃娃照常
		end))
	end
	table.insert(conns, track.Stopped:Connect(function()
		stoppedAt = os.clock()
	end))
	table.insert(conns, RunService.PreSimulation:Connect(function(dt)
		if not character.Parent then
			handle.destroy()
			return
		end
		local tail = stoppedAt and (os.clock() - stoppedAt) or 0
		local alive = tail < fadeOut
		inst.update(dt, { t = track.TimePosition, w = track.WeightCurrent, alive = alive })
		if tail > fadeOut + 0.3 then
			handle.destroy()
		end
	end))
	return handle
end

-- 旧接口（兼容）：不跟动作轨道，一直生效，用 remove 清理
function ProceduralLayers.lookAt(character: Model, target: Instance, params)
	local pp = table.clone(params or {})
	pp.target = "target"
	local inst = ProceduralLayers.create(character, { { layer = "look_at", params = pp } },
		{ targets = { target = target } })
	return ProceduralLayers._loop(inst)
end

function ProceduralLayers.footPlant(character: Model, params)
	return ProceduralLayers._loop(ProceduralLayers.create(character, { { layer = "foot_plant", params = params } }))
end

function ProceduralLayers._loop(inst)
	local conn = RunService.PreSimulation:Connect(function(dt)
		inst.update(dt, { t = 0, w = 1, alive = true })
	end)
	return { conn, inst }
end

function ProceduralLayers.remove(made)
	for _, x in made do
		if typeof(x) == "RBXScriptConnection" then
			x:Disconnect()
		elseif type(x) == "table" and x.destroy then
			x.destroy()
		else
			x:Destroy()
		end
	end
end

return ProceduralLayers
