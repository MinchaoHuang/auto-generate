-- Sunken Orrery. Everything here belongs to the temporary, single-player Studio scene.
assert(game.PlaceId == 0 and game:GetService("RunService"):IsStudio(), "local trial only")
local style = require(game.ReplicatedStorage:WaitForChild("FormKit")).style
local L = game:GetService("Lighting")
L.ClockTime, L.Brightness, L.ExposureCompensation = 14.7, 2.55, -.05
L.GeographicLatitude, L.GlobalShadows, L.ShadowSoftness = -27, true, .32
L.ColorShift_Top = Color3.fromRGB(43,22,3)
L.Ambient, L.OutdoorAmbient = Color3.fromRGB(62,80,112), Color3.fromRGB(104,128,158)
L.FogColor, L.FogStart, L.FogEnd = Color3.fromRGB(188,210,216), 44, 146
local bloom = Instance.new("BloomEffect")
bloom.Intensity, bloom.Threshold, bloom.Size, bloom.Parent = .22, 1.45, 18, L

local V, T, A, pi = Vector3.new, CFrame.new, CFrame.Angles, math.pi
local rgb, mat = Color3.fromRGB, Enum.Material
local navy, slate, iron = style.metal, rgb(54,87,107), rgb(26,55,73)
local bronze, gold, brass = rgb(152,78,32), style.trim, rgb(213,154,79)
local sun, tide, ice = style.ember, rgb(18,109,129), style.glow
local jade, teal, foam = rgb(27,136,126), rgb(18,80,89), rgb(162,240,214)
local metal, neon = mat.Metal, mat.Neon
local rng = Random.new(17019)
local stage = Instance.new("Model")
stage.Name = "SunkenOrrery"
local function part(name, size, cf, color, material, class)
	local p = Instance.new(class or "Part")
	p.Name, p.Size, p.CFrame = name, size, cf
	p.Color, p.Material = color, material or mat.SmoothPlastic
	p.Anchored, p.CanCollide = true, false
	p.CanTouch, p.CanQuery = false, false
	p.CastShadow = size.Y > .45 and material ~= neon and class ~= "WedgePart"
	p.TopSurface, p.BottomSurface = Enum.SurfaceType.Smooth, Enum.SurfaceType.Smooth
	p.Parent = stage
	return p
end
local function disc(name, cf, radius, height, color, material)
	local p = part(name, V(height, 2*radius, 2*radius), cf*A(0,0,pi/2), color, material)
	p.Shape, p.CastShadow = Enum.PartType.Cylinder, height > .45
	return p
end
local function light(p, color, range, power)
	local l = Instance.new("PointLight")
	l.Color, l.Brightness, l.Range, l.Parent = color, power, range, p
end

-- Keep collision independent of inlaid metal, shallow relief and the ornamental rim.
local walk = disc("Dais", T(0,-.6,0), 17, 1.2, navy)
walk.CanCollide, walk.CanQuery, walk.Transparency, walk.CastShadow = true, true, 1, false
for i = 0, 31 do
	local wall = part("Limit", V(3.4,28,.8), A(0,pi*i/16,0)*T(0,12,-16.4), navy)
	wall.CanCollide, wall.CanQuery, wall.Transparency, wall.CastShadow = true, true, 1, false
end
disc("Pedestal", T(0,-1.65,0), 17.3, 2.98, navy, mat.Slate)
disc("Tidemark", T(0,-.67,0), 17.36, .11, ice, neon)
local rings = {
	{17.45,brass,metal}, {17.2,navy}, {16.38,gold,metal}, {16.08,iron},
	{15.1,brass}, {15,teal}, {12.5,iron}, {12.37,slate},
	{8.2,brass}, {8.11,iron}, {7.7,brass}, {7.62,slate},
	{4.45,navy}, {4.32,brass}, {4.15,iron}, {2.6,brass}, {2.49,navy},
}
for i, ring in ipairs(rings) do
	disc("Inlay", T(0,-.095-(#rings-i)*.008,0), ring[1], .15, ring[2], ring[3])
end
-- Cut each narrow lance from two differently lit triangular facets. The right
-- axis of a WedgePart is its thickness, with the tall edge toward local +Z.
local function lance(cf, halfWidth, length, color, shadow)
	for _, side in {-1,1} do
		local basis = CFrame.fromMatrix(V(side*halfWidth*.5,0,-length*.5),
			-V(0,side,0),V(side,0,0),V(0,0,1))
		part("Chasing",V(.025,halfWidth,length),cf*basis,
			if side<0 then color else shadow, mat.SmoothPlastic,"WedgePart")
	end
end
for i = 0, 63 do
	local ray = A(0,i*pi/32,0)
	local major = i%8 == 0
	local length = if major then .76 elseif i%2 == 0 then .44 else .22
	part("Minute", V(if major then .19 else .08,.024,length),ray*T(0,-.107,-15.52),if major then ice else brass,
		if major then neon else metal)
	if i%4 == 0 then
		part("Seam", V(.06,.027,6.77),ray*T(0,-.066,-11.61),navy)
		part("Stud", V(.39,.045,.39),ray*T(0,-.04,-12.44)*A(0,pi/4,0),brass,metal)
		part("Arc", V(.85,.037,.13),ray*T(0,-.039,-7.89),gold,metal)
		local panel = ray*A(0,pi/16,0)
		lance(panel*T(0,-.073,-14.67)*A(0,pi,0),1.37,2.02,iron,navy)
		lance(panel*T(0,-.06,-14.65)*A(0,pi,0),1.03,1.51,brass,bronze)
		lance(panel*T(0,-.044,-14.72)*A(0,pi,0),.86,1.17,jade,teal)
		lance(panel*T(0,-.054,-8.3),.93,if major then 3.5 else 2.3,rgb(42,77,98),iron)
		lance(panel*T(0,-.037,-8.29),.43,if major then 2.44 else 1.55,slate,teal)
		part("Clasp",V(.38,.07,.38),panel*T(0,-.025,-8.28)*A(0,pi/4,0),brass,metal)
		part("Coping",V(6.45,.36,.52),ray*T(0,.035,-16.94),iron,mat.Slate)
		part("Lip",V(6.4,.07,.13),ray*T(0,.22,-16.78),brass,metal)
	end
	if major then
		lance(ray*T(0,-.036,-12.39)*A(0,pi,0),.24,2.56,brass,bronze)
		lance(ray*T(0,-.036,-12.5),.24,1.39,gold,brass)
		part("Jewel",V(.19,.065,.19),ray*T(0,-.013,-12.44)*A(0,pi/4,0),ice,neon)
		local long = i%16 == 0
		local r = if long then 6 else 5.35
		part("Bearing", V(.095,.036,2*(r-4.25)),ray*T(0,-.02,-r),brass,metal)
		part("Point", V(.43,.046,.43),ray*T(0,-.013,-r)*A(0,pi/4,0),brass,metal)
		part("Pin", V(.22,.047,.22),ray*T(0,-.003,-r)*A(0,pi/4,0),navy)
	end
end
disc("Day", T(0,-.067,0), 1.74, .12, brass,metal)
disc("Night", T(.42,-.054,-.22), 1.57, .12, navy)
for i = 0, 11 do
	part("Hour",V(.08,.03,.36),A(0,i*pi/6,0)*T(0,-.011,-2.17),brass)
end

-- The solar iris sits between two temple wings, clear of the combat silhouettes.
local axis = T(0,7,-32)
local function face(name, z, r, color, material)
	return disc(name, axis*T(0,0,z)*A(pi/2,0,0), r, .35, color, material)
end
face("Casing",0,4.92,bronze,metal)
face("Corona",.21,4.7,sun,neon)
face("Photosphere",.26,4.44,rgb(255,213,114),neon)
face("Umbra",.31,4.28,navy)
face("InnerDialect",.35,2.81,brass,metal)
face("InnerNight",.39,2.74,navy)
part("Zenith",V(1.13,1.13,.29),axis*T(0,0,.63)*A(0,0,pi/4),brass,metal)
light(face("Hub",.71,.33,sun,neon),sun,12,1.55)
for i = 0,31 do
	local spoke = axis*A(0,0,i*pi/16)
	local orbit = axis*A(0,.61,-.34)*A(0,0,i*pi/16)
	part("Orbit",V(1.33,.18,.25),orbit*T(0,6.36,.93),gold,metal)
	local major = i%4 == 0
	local len = if i%8 == 0 then 2.1 elseif major then 1.53 else .52
	part("Flare",V(.15,len,.23),spoke*T(0,4.92+len/2,0),if major then sun else gold,
		if major then neon else metal)
	if major then
		part("Planet",V(.53,.53,.53),orbit*T(0,6.36,.93)*A(0,0,pi/4),sun,neon)
		part("InnerRay",V(.078,1.26,.1),spoke*T(0,1.63,.61),brass)
	end
end

-- All roofs share a turned-up copper edge with a dark reveal underneath.
local signs = {-1,1}
local roofGreen, vermilion = rgb(17,90,95),rgb(163,55,30)
local function roof(cf, w, d)
	part("Entablature",V(w-1.8,.69,d-1),cf*T(0,-.45,0),bronze)
	part("Eaves",V(w,.47,d),cf,navy)
	part("Drip",V(w,.12,d+.09),cf*T(0,.15,0),gold,metal)
	for i = 1,3 do
		part("Tile",V(w*(1-i*.16),.64,d*(1-i*.19)),cf*T(0,.53*i,0),if i==1 then teal else roofGreen)
	end
	part("Ridge",V(.46*w,.27,d*.3),cf*T(0,2,0),brass,metal)
	for _, sign in signs do
		local wing = cf*T(w*.505*sign,.31,0)*A(0,0,.44*sign)
		part("Wing",V(w*.19,.42,d),wing,teal)
		part("WingEdge",V(w*.19,.1,d+.09),wing*T(0,-.16,0),gold,metal)
		part("Finial",V(.26,.95,.35),wing*T(w*.09*sign,.52,d*.46),gold,metal)
	end
end
local function pillar(cf, h)
	disc("Post",cf*T(0,h/2,0),.74,h,vermilion)
	disc("Foot",cf*T(0,.58,0),1.03,1.16,iron,mat.Slate)
	for _, y in {1.17,h-1.06} do
		disc("Cincture",cf*T(0,y,0),.92,.29,brass,metal)
	end
	part("Capital",V(2.09,.78,2.07),cf*T(0,h-.42,0),iron)
	part("Reed",V(.12,h-2.6,.15),cf*T(0,h/2,.7),gold,metal)
end
local function lantern(cf)
	local core = disc("Lamp",cf,.4,.97,rgb(255,149,61),neon)
	for _, s in signs do
		disc("Fitting",cf*T(0,s*.53,0),.5,.15,bronze,metal)
	end
	return core
end
local function plinth(cf, width, depth)
	part("Wharf",V(width,5.4,depth),cf*T(0,-2.95,0),iron,mat.Slate)
	part("Cap",V(width+.43,.51,depth+.46),cf*T(0,-.28,0),slate,mat.Slate)
	part("Fret",V(width+.18,.15,depth+.27),cf*T(0,-.71,0),brass)
end
plinth(T(0,1.87,-36),34,12)
roof(T(0,13.45,-35),19.3,7.3)
for i = 1,12 do
	local y = .46 + .12*i
	part("Stair",V(8.1,y+3.4,1.16),T(0,(y-3.4)*.5,-16.9-i*1.1),if i%2==1 then iron else slate,mat.Slate)
end
for _, s in signs do
	pillar(T(7.35*s,1.87,-32),11.54)
	local stairs = T(4.28*s,1.14,-24.2)*A(.109,0,0)
	part("Parapet",V(.7,.79,13.36),stairs,iron,mat.Slate)
	part("Banister",V(.79,.13,13.5),stairs*T(0,.38,0),brass,metal)
	for i = 0,3 do
		local endCap = T(4.33*s,.5+.46*i,-18.33-3.76*i)
		part("Baluster",V(.85,.98,.87),endCap,slate,mat.Slate)
		if i%3 == 0 then
			light(lantern(endCap*T(0,1.02,0)),sun,8,.98)
		else
			disc("Boss",endCap*T(0,.57,0),.6,.23,brass)
		end
	end
	-- Side galleries are built into the cliff. Glowing screens sit behind the colonnade.
	local wing = T(15.8*s,0,-31)*A(0,-s*.24,0)
	plinth(wing*T(0,1.82,0),15,11)
	roof(wing*T(0,10.82,0),16,10.6)
	part("Wall",V(14,8.33,1.12),wing*T(0,5.94,-1.7),navy)
	for j = -1,1 do
		local bay = wing*T(5.38*j,1.82,3.44)
		pillar(bay,8.73)
		lantern(bay*T(0,6.11,1))
		part("Suspension",V(.05,1.65,.05),bay*T(0,7.48,1),brass)
		for _, k in signs do
			part("Lattice",V(.45,4.42,.29),bay*T(k*.69,3.83,-4.51),rgb(245,123,49),neon)
		end
	end
	local walk = T(20*s,-.13,-13)*A(0,-s*1.22,0)
	plinth(walk,22.6,6.7)
	for j = -2,2 do
		local rail = walk*T(j*5.25,0,2.73)
		part("Post",V(.71,1.44,.71),rail*T(0,.72,0),iron)
		if j%2==0 then lantern(rail*T(0,1.88,0)) end
	end
	part("Rail",V(21.5,.22,.41),walk*T(0,1.17,2.73),brass)
end

-- Islands of overlapping, sharply pointed karst. A corner wedge has its apex
-- at local +X,-Z. The four quadrants share that apex, never a flat box top.
local function peak(cf, radius, h, color, alt)
	for i = 0,3 do
		part("Escarpment",V(radius,h,radius),cf*A(0,i*pi/2,0)*T(-radius/2,h/2,radius/2),
			if i%2==0 then color else alt,mat.Slate,"CornerWedgePart")
	end
end
for i = 1, 29 do
	local angle = -2.03+i*.141
	local d = rng:NextNumber(72,106)
	local h = rng:NextNumber(11,23)
	local cf = A(0,angle,0)*T(0,-7,-d)*A(0,.51,0)
	peak(cf,rng:NextNumber(9,22),h,iron,teal)
end
local foliage = {rgb(23,88,81),rgb(31,126,92),rgb(92,164,82)}
local autumn = {rgb(157,50,23),rgb(222,85,32),rgb(252,160,53)}
local function maple(cf, scale, colors)
	-- Low layered canopies, shaped like windswept clouds.
	local bark = rgb(66,44,42)
	part("Trunk",V(.42,3.4,.45)*scale,cf*T(-.39*scale,1.54*scale,0)*A(0,0,.26),bark,mat.Wood)
	for _, s in signs do
		part("Bough",V(.29,2.78,.3)*scale,cf*T((s-.42)*scale,(2.33+s*.34)*scale,0)*A(0,0,-s*1.09),bark,mat.Wood)
	end
	for i = 1,6 do
		local t = i*2.4
		local r = (6-i)*.47
		local offset = V(r*math.cos(t)-.41,2.75+i*.32,r*.63*math.sin(t))*scale
		local crown = cf*T(offset)*A(.08*math.cos(t),t,.12*math.sin(t))
		local width = (1.82-.08*i)*scale
		disc("Canopy",crown,width,scale*.92,colors[math.ceil(i/2)],mat.Grass)
        local leaf = colors[math.min(3,math.ceil(i/2)+1)]
        disc("LeafLight",crown*T(.13*scale,.42*scale,0),width*.79,scale*.28,leaf,mat.Grass)
        if i%2 == 0 then
            for _,side in signs do
                disc("Sprig",crown*T(side*width*.72,.36*scale,-.57*width)*A(.18,0,side*.14),
                    width*.47,.39*scale,leaf,mat.Grass)
            end
        end
	end
end
local function ridge(cf, r, h)
	local rock = cf*T(0,h*.5-4,0)
	disc("Shelf",rock,r,h,iron,mat.Slate)
	disc("Stratum",rock*T(0,h*.37,0),r*1.05,h*.12,slate,mat.Slate)
	disc("Turf",rock*T(0,h*.5,0),r*1.025,.57,foliage[2],mat.Grass)
end
for _, s in signs do
	for i = 1,7 do
		local cf = A(0,s*(.38+i*.24),0)*T(0,0,-rng:NextNumber(45,56))
		local h = rng:NextNumber(3,8)
		ridge(cf,8,h+4)
		peak(cf*T(0,h-.31,0),6,rng:NextNumber(3,13),iron,teal)
	end
	-- Two levels of falls. Narrow bright streaks catch the light on the water curtains.
	local bank = T(32*s,0,-15)*A(0,-1.02*s,0)
	for i = 0,1 do
		local shore = bank*T(8*i*s,0,-8*i)
		local y = 5.4+i*3.7
		ridge(shore*T(0,0,-3.65),5.8,y+4)
		maple(shore*T(-1.23*s,y+.1,-3),1.32,if i==0 then foliage else autumn)
		local falls = shore*T(0,-1.81,2.51)
		part("Cascade",V(6.66,y+2,.78),falls*T(0,(y+2)*.5,0),tide)
		for j = 1,9 do
			local length = (y+2)*rng:NextNumber(.55,1)
			local w = rng:NextNumber(.36,.99)
			local sheet = part("Ribbon", V(w,length,.14),falls*T((j-5)*.76,y+2-length/2,.42+.04*(j%2)),if j%3==0 then foam else ice,mat.SmoothPlastic)
			sheet.Transparency = if j%3 == 0 then .48 else .68
            local low = (y+2)*(.24+.11*(j%4))
            local splay = falls*T((j-5)*.78,low*.5,.53)*A(-.045,0,.012*math.cos(j))
            part("Runoff",V(w*.36,low,.10),splay,foam).Transparency = .48
		end
		for j = 1,6 do
			disc("Spray",falls*T((j-3.5)*1.27,0,rng:NextNumber(.26,1.5)),rng:NextNumber(.81,1.62),.42,foam).Transparency = .23
		end
	end
	for i = 1,3 do
		local island = T((13.41+4.73*i)*s,0,-25+i*7)
		ridge(island,4.01,4.72)
		maple(island*T(.34,.75,-.16)*A(0,s*i,0),if i==2 then 1.58 else 1.25,if i==2 then autumn else foliage)
	end
end

-- Opaque lagoon with submerged dark shelves and luminous shallows. The three
-- layers are separate to keep the transparent plane from obscuring the foam.
part("Lagoon",V(380,.61,380),T(0,-2.83,0),rgb(12,63,84))
disc("Shallows",T(0,-2.4,0),29,.19,rgb(17,135,143))
disc("Shadow",T(0,-2.18,0),19.2,.14,teal)
local water = part("Water",V(380,.07,380),T(0,-1.93,0),tide)
water.Transparency,water.Reflectance = .44,.12
for i = 1,50 do
	local t = rng:NextNumber(-2.3,2.3)
	local d = rng:NextNumber(17.9,41)
	local cf = T(d*math.sin(t),-1.856,-d*math.cos(t))
	local w = rng:NextNumber(1.09,4.8)
	for j = 0,1 do
		local p = part("Ripple",V(w/(j+1),.027,.13),cf*T(j*.76,0,j*.47),if i%4==0 then foam else ice)
		p.Transparency = if i%4==0 then .46 else .72
	end
end
stage:SetAttribute("Ready",true)
stage.Parent = workspace
