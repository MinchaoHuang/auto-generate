-- 只随空演示场景生成。道具自身的坐标与材质不依赖舞台。
local lighting = game:GetService("Lighting")
lighting.ClockTime = 18.65
lighting.Brightness = 1.8
lighting.ExposureCompensation = -.25
lighting.Ambient = Color3.fromRGB(111, 125, 167)
lighting.OutdoorAmbient = Color3.fromRGB(120, 137, 169)
lighting.FogColor = Color3.fromRGB(64, 77, 127)
lighting.FogStart, lighting.FogEnd = 18, 82
local bloom = Instance.new("BloomEffect")
bloom.Intensity, bloom.Threshold, bloom.Size, bloom.Parent = .19, 1.45, 18, lighting
local terrace = Instance.new("Model")
terrace.Name, terrace.Parent = "Starcourt", workspace
local T, A, V = CFrame.new, CFrame.Angles, Vector3.new
local pi, rgb = math.pi, Color3.fromRGB
local metal, glow = Enum.Material.Metal, Enum.Material.Neon
local dark, blue, gold, cyan = rgb(22,29,59),rgb(51,72,111),rgb(219,176,100),rgb(102,225,251)
local function block(name, size, cf, color, material)
	local part = Instance.new("Part")
	part.Anchored, part.CanCollide, part.CanTouch, part.CanQuery = true,false,false,false
	part.Name,part.Size,part.CFrame,part.Color = name,size,cf,color
	part.Material,part.Parent = material or Enum.Material.SmoothPlastic,terrace
	return part
end
local center = T(0,0,-10)
local function disk(cf, radius, height, color, material)
	local p = block("Disc", V(height,2*radius,2*radius), cf*A(0,0,pi/2),color,material)
	p.Shape = Enum.PartType.Cylinder
	return p
end
local function lamp(part, color, range, brightness)
	local light = Instance.new("PointLight")
	light.Range,light.Brightness,light.Color,light.Parent = range,brightness,color,part
end
disk(center*T(0,-.36,0), 13, .68, dark)
for i, r in ipairs({11,10.86,8,7.94,5.02,4.99,2.55,2.44}) do
	disk(center*T(0,-.04+i*.008,0),r,.065,if i%2==1 then gold elseif i==4 then blue else dark)
end
for i=0,47 do
	local ray = center*A(0,i*pi/24,0)
	local big = i%4==0
	block("Dial",V(if big then .085 else .042,.025,if big then .58 else .23),
		ray*T(0,.045,7.53),if big then cyan else gold,if big then glow else metal)
	if big then
		block("Star",V(.33,.025,.33),ray*T(0,.044,5.5)*A(0,pi/4,0),gold,metal)
		block("Ray",V(.035,.025,1.4),ray*T(0,.042,6.32),gold,metal)
	end
end
-- 固定底座抬高到可触距离。
disk(center*T(0,.13,0),1.77,.26,blue)
disk(center*T(0,.29,0),1.64,.06,gold,metal)
disk(center*T(0,.65,0),1.51,.66,dark)
disk(center*T(0,1.01,0),1.41,.06,cyan,glow)
disk(center*T(0,1.07,0),1.41,.06,blue)
for i=0,11 do
	if i >= 5 and i <= 7 then continue end -- 出生镜头和进场通道
	local pole = center*A(0,i*pi/6,0)*T(0,0,-10.24)
	local height = if i%3==0 then 5.7 else 2.8
	disk(pole*T(0,.22,0),.85,.44,dark)
	disk(pole*T(0,height/2,0),.54,height,blue)
	disk(pole*T(0,height,0),.67,.14,gold,metal)
	disk(pole*T(0,height+.16,0),.58,.18,dark)
	lamp(block("Prism",V(.64,.64,.64),pole*T(0,height+1,0)*A(0,.7,pi/4),cyan,glow),cyan,7,1.4)
end
local rng = Random.new(733)
for i=1,72 do
	local ray = center*A(0,i*pi/36,0)*T(0,0,-rng:NextNumber(23,58))
	local w = rng:NextNumber(3,10)
	local h = rng:NextNumber(9,32)
	block("Spire",V(w,h,w),ray*T(0,h/2-11,0)*A(rng:NextNumber(-.27,.27),.65,0),if i%2==1 then blue else dark)
	local size = rng:NextNumber(.04,.14)
	block("Dust",V(size,size,size),ray*T(0,rng:NextNumber(3,24),12)*A(0,0,.8),if i%3==0 then gold else cyan,glow)
end
lamp(block("Well", V(.24,.24,.24),center*T(0,3.55,0),cyan,glow),cyan,8,.48)
