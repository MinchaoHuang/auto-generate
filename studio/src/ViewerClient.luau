-- animgen 候选查看器（LocalScript，由 `animgen viewer <clip>` 装进 StarterPlayerScripts）。
-- 在 playtest 里：点左上角按钮或按数字键 1–N，在自己的角色和面前三个测试体型上同时播放对应候选；
-- 按 E 切换元素、Q 切换特效画质（只影响配了特效的候选）。动画只在本地播放，临时 ID 来自 RegisterKeyframeSequence，不产生线上资产。
local Players = game:GetService("Players")
local RS = game:GetService("ReplicatedStorage")
local KSP = game:GetService("KeyframeSequenceProvider")
local UIS = game:GetService("UserInputService")

local root = RS:WaitForChild("AnimgenViewer")
local cfg = require(root:WaitForChild("Config"))
local VfxRuntime = require(root:WaitForChild("VfxRuntime"))
local Elements = require(root:WaitForChild("Elements"))
local FxKit = root:FindFirstChild("FxKit") and require(root.FxKit) or nil
if FxKit and root:FindFirstChild("FxTextures") then
	FxKit.art = require(root.FxTextures)
end
local templates = {}
for _, m in root:WaitForChild("Templates"):GetChildren() do
	templates[m.Name] = require(m)
end
local plan = root:FindFirstChild("Plan") and require(root.Plan) or nil
local player = Players.LocalPlayer

local elementNames = { "fire", "water", "earth", "air", "lightning", "ice" }
local elementIdx = 1
-- 画质档位：nil = 按设备自动；0.5 ≈ 手机；0.3 = 极简（看降级效果用）
local qualityLevels: { number? } = { nil, 0.5, 0.3 }
local qualityNames = { "自动", "手机 0.5", "极简 0.3" }
local qualityIdx = 1

-- 临时动画 ID（本地注册）
local animIds = {}
for _, c in cfg.candidates do
	local ks = root.KS:FindFirstChild(c.id)
	if ks then
		animIds[c.id] = KSP:RegisterKeyframeSequence(ks)
	else
		warn("[animgen viewer] 缺少 KeyframeSequence：" .. c.id)
	end
end

-- 测试体型：本地克隆，排在玩家角色前方 12 stud，面朝玩家
local dummies = {}
local stage = workspace:WaitForChild("AnimgenStage", 10)
local function placeDummies()
	local char = player.Character or player.CharacterAdded:Wait()
	local hrp0 = char:WaitForChild("HumanoidRootPart") :: BasePart
	local groundY = hrp0.Position.Y - (char:FindFirstChildOfClass("Humanoid") :: Humanoid).HipHeight - hrp0.Size.Y / 2
	local base = CFrame.lookAt(hrp0.Position, hrp0.Position + hrp0.CFrame.LookVector * Vector3.new(1, 0, 1))
	for i, m in dummies do
		local cf, size = m:GetBoundingBox()
		local pivotToBottom = m:GetPivot().Position.Y - (cf.Position.Y - size.Y / 2)
		local pos = (base * CFrame.new((i - 2) * 6, 0, -12)).Position
		pos = Vector3.new(pos.X, groundY + pivotToBottom, pos.Z)
		m:PivotTo(CFrame.lookAt(pos, Vector3.new(hrp0.Position.X, pos.Y, hrp0.Position.Z)))
	end
end
if stage then
	for _, name in { "Masculine", "Feminine", "Block" } do
		-- 测试 place 开着 StreamingEnabled：安装时已把测试体型设成 Persistent，这里再等它整个到达
		local src = stage:WaitForChild("Test_" .. name, 2) or stage:WaitForChild("Proxy_" .. name, 10)
		if src then
			src:WaitForChild("HumanoidRootPart", 10)
			src:WaitForChild("RightHand", 10)
		end
		if src and src:FindFirstChildOfClass("Humanoid") then
			src.Archivable = true
			local m = src:Clone()
			m.Name = "Viewer_" .. name
			local hrp = m:FindFirstChild("HumanoidRootPart")
			if hrp then
				hrp.Anchored = true
			end
			m.Parent = workspace
			local _, size = m:GetBoundingBox()
			local bb = Instance.new("BillboardGui")
			bb.Size = UDim2.fromOffset(120, 24)
			bb.StudsOffset = Vector3.new(0, size.Y / 2 + 1, 0)
			bb.AlwaysOnTop = true
			local t = Instance.new("TextLabel")
			t.Size = UDim2.fromScale(1, 1)
			t.BackgroundTransparency = 1
			t.TextColor3 = Color3.new(1, 1, 1)
			t.TextStrokeTransparency = 0.3
			t.Font = Enum.Font.GothamBold
			t.TextScaled = true
			t.Text = name
			t.Parent = bb
			bb.Adornee = hrp
			bb.Parent = m
			table.insert(dummies, m)
		end
	end
	placeDummies()
end

local active = {} -- { track, conns }
local function stopAll()
	for _, a in active do
		a.track:Stop(cfg.fade.out)
		for _, c in a.conns do
			c:Disconnect()
		end
	end
	table.clear(active)
	if FxKit then
		FxKit.restoreAll()
	end
end

local status -- TextLabel

local function playOn(rig: Model, id: string, withVfx: boolean)
	local hum = rig:FindFirstChildOfClass("Humanoid")
	if not hum then
		return
	end
	local animator = hum:FindFirstChildOfClass("Animator") or Instance.new("Animator", hum)
	local a = Instance.new("Animation")
	a.AnimationId = animIds[id]
	local track = animator:LoadAnimation(a)
	track.Priority = Enum.AnimationPriority.Action
	track.Looped = false
	local conns = {}
	if withVfx and plan then
		conns = VfxRuntime.bind(track, rig, plan, { element = elementNames[elementIdx], quality = qualityLevels[qualityIdx] },
			templates, Elements, nil, FxKit)
	end
	track:Play(cfg.fade["in"])
	table.insert(active, { track = track, conns = conns })
	task.delay(math.max(0, cfg.duration - cfg.fade.out), function()
		if track.IsPlaying then
			track:Stop(cfg.fade.out)
		end
	end)
end

local function play(index: number)
	local c = cfg.candidates[index]
	if not (c and animIds[c.id]) then
		return
	end
	stopAll()
	local withVfx = plan ~= nil and plan.candidate == c.id
	local rigs = { table.unpack(dummies) }
	if player.Character then
		table.insert(rigs, player.Character)
	end
	for _, rig in rigs do
		playOn(rig, c.id, withVfx)
	end
	if status then
		status.Text = string.format("正在播放 %s（第 %d 名，%.2f）%s", c.label, c.rank, c.score,
			withVfx and ("，特效元素 " .. elementNames[elementIdx]) or "，这个候选没配特效")
	end
end

-- 界面
local gui = Instance.new("ScreenGui")
gui.Name = "AnimgenViewer"
gui.ResetOnSpawn = false
local frame = Instance.new("Frame")
frame.Position = UDim2.fromOffset(12, 60)
frame.Size = UDim2.fromOffset(300, 0)
frame.AutomaticSize = Enum.AutomaticSize.Y
frame.BackgroundColor3 = Color3.fromRGB(20, 22, 30)
frame.BackgroundTransparency = 0.25
frame.Parent = gui
local pad = Instance.new("UIPadding")
pad.PaddingTop, pad.PaddingBottom, pad.PaddingLeft, pad.PaddingRight =
	UDim.new(0, 8), UDim.new(0, 8), UDim.new(0, 8), UDim.new(0, 8)
pad.Parent = frame
local list = Instance.new("UIListLayout")
list.Padding = UDim.new(0, 6)
list.SortOrder = Enum.SortOrder.LayoutOrder
list.Parent = frame

local function label(text: string, order: number, h: number?)
	local t = Instance.new("TextLabel")
	t.Size = UDim2.new(1, 0, 0, h or 20)
	t.BackgroundTransparency = 1
	t.TextColor3 = Color3.new(1, 1, 1)
	t.TextXAlignment = Enum.TextXAlignment.Left
	t.TextWrapped = true
	t.Font = Enum.Font.Gotham
	t.TextSize = 14
	t.Text = text
	t.LayoutOrder = order
	t.Parent = frame
	return t
end
local function button(text: string, order: number, onClick)
	local b = Instance.new("TextButton")
	b.Size = UDim2.new(1, 0, 0, 30)
	b.BackgroundColor3 = Color3.fromRGB(60, 70, 110)
	b.TextColor3 = Color3.new(1, 1, 1)
	b.Font = Enum.Font.GothamMedium
	b.TextSize = 14
	b.Text = text
	b.LayoutOrder = order
	b.Activated:Connect(onClick)
	b.Parent = frame
	return b
end

label("animgen 候选查看器\n" .. cfg.clip, 0, 36)
for i, c in cfg.candidates do
	local vfxMark = (plan and plan.candidate == c.id) and "  [带特效]" or ""
	button(string.format("[%d] %s  第 %d 名  %.2f%s", i, c.label, c.rank, c.score, vfxMark), i, function()
		play(i)
	end)
end
local elemBtn
elemBtn = button("[E] 特效元素：" .. elementNames[elementIdx], 100, function()
	elementIdx = elementIdx % #elementNames + 1
	elemBtn.Text = "[E] 特效元素：" .. elementNames[elementIdx]
end)
local qBtn
qBtn = button("[Q] 特效画质：" .. qualityNames[qualityIdx], 102, function()
	qualityIdx = qualityIdx % #qualityNames + 1
	qBtn.Text = "[Q] 特效画质：" .. qualityNames[qualityIdx]
end)
status = label("按数字键或点按钮播放。前方三个是测试体型（Masculine、Feminine、Block），你自己的角色也会一起播。按 R 把测试体型重新摆到面前。", 101, 56)
gui.Parent = player:WaitForChild("PlayerGui")

UIS.InputBegan:Connect(function(input, processed)
	if processed then
		return
	end
	local n = input.KeyCode.Value - Enum.KeyCode.One.Value + 1
	if n >= 1 and n <= #cfg.candidates and n <= 9 then
		play(n)
	elseif input.KeyCode == Enum.KeyCode.R then
		placeDummies()
	elseif input.KeyCode == Enum.KeyCode.E then
		elementIdx = elementIdx % #elementNames + 1
		elemBtn.Text = "[E] 特效元素：" .. elementNames[elementIdx]
	elseif input.KeyCode == Enum.KeyCode.Q then
		qualityIdx = qualityIdx % #qualityNames + 1
		qBtn.Text = "[Q] 特效画质：" .. qualityNames[qualityIdx]
	end
end)
