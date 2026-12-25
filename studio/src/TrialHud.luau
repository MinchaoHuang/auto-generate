-- Local, keyboard-first overlay. Insets respect Studio's play viewport.
local Players = game:GetService("Players")
local U, P, V = UDim2.fromOffset, UDim2.fromScale, Vector2.new
local rgb = Color3.fromRGB
local ink, gold, pearl = rgb(9,21,34), rgb(246,201,130), rgb(249,246,232)
local mint, ember, soft = rgb(99,240,220), rgb(255,113,68), rgb(185,207,218)
local C, L, R = Enum.TextXAlignment.Center, Enum.TextXAlignment.Left, Enum.TextXAlignment.Right
local bold, book, title = Enum.Font.GothamBold, Enum.Font.GothamMedium, Enum.Font.Antique

local function box(parent, name, position, size, tint, alpha)
    local f = Instance.new("Frame")
    f.Name, f.Position, f.Size, f.BorderSizePixel = name, position, size, 0
    f.BackgroundColor3, f.BackgroundTransparency = tint, alpha or 0
    f.Parent = parent
    return f
end

local function text(parent, name, x, y, w, h, s, face, px, color, align)
    local t = Instance.new("TextLabel")
    t.Name, t.Position, t.Size = name, U(x,y), U(w,h)
    t.Text, t.TextColor3, t.BackgroundTransparency = s, color, 1
    t.Font, t.TextSize, t.TextXAlignment = face, px, align or C
    t.Parent = parent
    return t
end

local function panel(parent, name, position, anchor, w, h, edge)
    local f = box(parent, name, position, U(w,h), ink, .08)
    f.AnchorPoint = anchor
    local line = Instance.new("UIStroke")
    line.Thickness, line.Color, line.Transparency, line.Parent = 1, edge, .47, f
    local corner = Instance.new("UICorner")
    corner.CornerRadius, corner.Parent = UDim.new(0,6), f
    return f
end

local function meter(f, x, y, w, color)
    local track = box(f,"Track",U(x,y),U(w,7),rgb(52,66,74))
    local fill = box(track,"Fill",U(0,0),P(1,1),color)
    box(fill,"Sheen",U(0,0),UDim2.new(1,0,0,2),pearl,.54)
    for i=1,3 do box(track,"Tick",P(i/4,0),U(2,7),ink,.4) end
    return fill
end

local rs = game:GetService("ReplicatedStorage")
local config = require(rs:WaitForChild("TrialConfig"))
local state = rs:WaitForChild("TrialState")
local player = Players.LocalPlayer

local function distance(model)
    local root = player.Character and player.Character:FindFirstChild("HumanoidRootPart")
    local target = workspace:FindFirstChild(model)
    if not (root and target) then return math.huge end
    return (root.Position - target:GetPivot().Position).Magnitude
end

local function mount()
    local gui = Instance.new("ScreenGui")
    gui.Name, gui.ResetOnSpawn = "TrialHud", false
    gui.ZIndexBehavior = Enum.ZIndexBehavior.Sibling
    gui.Parent = player:WaitForChild("PlayerGui")
    local screen = box(gui,"Canvas",U(0,0),P(1,1),ink,1)
    local root = box(screen,"Layout",U(0,0),P(1,1),ink,1)
    local scale = Instance.new("UIScale",root)
    local function fit()
        local size = screen.AbsoluteSize
        local k = math.clamp(math.min(size.X/1050,size.Y/565),.53,1.28)
        scale.Scale = k
        root.Size = U(size.X/k,size.Y/k)
    end
    screen:GetPropertyChangedSignal("AbsoluteSize"):Connect(fit)
    fit()

    local boss = panel(root,"Warden",UDim2.new(.5,0,0,8),V(.5,0),416,62,gold)
    text(boss,"Title",20,7,300,30,"Cinder Warden",title,27,pearl,L)
    local count = text(boss,"Value",281,11,115,23,"",bold,16,gold,R)
    local bossBar = meter(boss,20,42,376,ember)
    local warning = panel(root,"Warning",UDim2.new(.5,0,0,78),V(.5,0),208,32,ember)
    text(warning,"Hint",0,0,208,32,"DODGE THE RING",bold,15,rgb(255,161,119))

    local banner = panel(root,"Objective",U(22,12),V(0,0),402,98,gold)
    local intro = text(banner,"Label",0,8,402,19,"",bold,13,gold)
    for _,dir in {-1,1} do
        local ornament = box(banner,"Star",U(201 + dir*118,17),U(7,7),gold)
        ornament.AnchorPoint, ornament.Rotation = V(.5,.5),45
        box(banner,"Filigree",U(if dir < 0 then 24 else 330,17),U(48,1),gold,.25)
    end
    local heading = text(banner,"Title",0,25,402,40,"",title,34,pearl)
    local command = text(banner,"Control",0,68,402,20,"",bold,15,mint)

    local playerBox = panel(root,"Player",UDim2.new(0,22,1,-22),V(0,1),290,72,mint)
    local crest = box(playerBox,"Crest",U(36,36),U(30,30),gold)
    crest.AnchorPoint, crest.Rotation = V(.5,.5),45
    box(crest,"Inner",U(2,2),U(26,26),ink)
    box(crest,"Jewel",U(9,9),U(12,12),mint)
    text(playerBox,"Title",68,10,110,23,"VITALITY",bold,15,pearl,L)
    local vitals = text(playerBox,"Value",160,10,111,23,"",book,16,mint,R)
    local hpBar = meter(playerBox,68,42,203,mint)
    local skills = {}
    for i,key in {"Q","F","X"} do
        local data = config.Skills[key]
        local card = panel(root,key,UDim2.new(1,-22-(3-i)*172,1,-22),V(1,1),162,72,data.color)
        local keycap = box(card,"Keycap",U(11,12),U(36,38),data.color)
        Instance.new("UICorner",keycap).CornerRadius = UDim.new(0,4)
        text(keycap,"Key",0,0,36,38,key,bold,21,ink)
        text(card,"Name",56,9,104,23,data.name,bold,16,pearl,L)
        local status = text(card,"Status",56,31,104,20,"",book,14,data.color,L)
        local track = box(card,"Track",U(11,58),U(140,3),soft,.78)
        local fill = box(track,"Charge",U(0,0),P(1,1),data.color)
        skills[key] = {status=status, fill=fill, keycap=keycap}
    end

    local function update()
        local phase = state:GetAttribute("Phase") or "Ready"
        local battle = phase == "Battle"
        local hp = state:GetAttribute("PlayerHP") or config.PlayerHP
        local enemy = state:GetAttribute("EnemyHP") or config.EnemyHP
        boss.Visible, banner.Visible = battle, not battle
        warning.Visible = battle and state:GetAttribute("EnemyMode") == "Windup"
        hpBar.Size = P(math.clamp(hp/config.PlayerHP,0,1),1)
        hpBar.BackgroundColor3 = if hp/config.PlayerHP <= .3 then ember else mint
        vitals.Text = ("%d / %d"):format(hp,config.PlayerHP)
        bossBar.Size = P(math.clamp(enemy/config.EnemyHP,0,1),1)
        count.Text = ("%d / %d"):format(enemy,config.EnemyHP)

        if phase == "Ready" then
            intro.Text, heading.Text, command.Text = "E M B E R F A L L", "The Sunken Orrery", "ENTER   Begin trial     /     WASD   Move"
        elseif phase == "Loot" then
            intro.Text, heading.Text = "WARDEN DEFEATED", "Claim the Sun Shard"
            command.Text = if distance("SunShard") <= config.PickupRange then "E   Collect" else "WASD   Approach the crystal"
        elseif phase == "Won" then
            intro.Text, heading.Text, command.Text = "TRIAL COMPLETE", "+1 Sun Shard", "R   Play again"
        elseif phase == "Lost" then
            intro.Text, heading.Text, command.Text = "TRIAL FAILED", "The Warden Stands", "R   Try again"
        end
        local now = workspace:GetServerTimeNow()
        local busy = battle and (state:GetAttribute("BusyUntil") or 0)>now
        local dist = if battle then distance("Warden") else 0
        for key,ui in skills do
            local data = config.Skills[key]
            local left = if battle then math.max(0,(state:GetAttribute("Ready"..key) or 0)-now) else 0
            local far = dist > data.range
            ui.fill.Size = P(math.clamp(1-left/data.cooldown,0,1),1)
            ui.status.TextColor3 = if (busy or far) and left == 0 then soft else data.color
            ui.keycap.BackgroundTransparency = if left > 0 then .56 elseif busy or far then .33 else 0
            ui.status.Text = if left > 0 then ("%.1f s"):format(math.ceil(left*10)/10)
                elseif busy then "Recovering"
                elseif far then "Get closer"
                elseif battle then "Ready"
                else ("%d stud range"):format(data.range)
        end
    end
    update()
    return {update=update,destroy=function() gui:Destroy() end}
end

return {mount=mount}
