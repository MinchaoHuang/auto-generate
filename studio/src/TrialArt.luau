-- The Cinder Warden and the Sun Shard share the same hollow gold bezel.
-- Forward is -Z. The local origin is also the gameplay position used by TrialServer.
local Kit = require(game.ReplicatedStorage:WaitForChild("FormKit"))
local Art = {}
local V, T, A, pi = Vector3.new, CFrame.new, CFrame.Angles, math.pi
local rgb = Color3.fromRGB
local metal, neon = Enum.Material.Metal, Enum.Material.Neon
local plate, gold, fire = Kit.style.metal, Kit.style.trim, Kit.style.ember
local void, blue, ridge = rgb(13,16,31), rgb(51,68,96), rgb(85,104,139)
local bronze, copper, ivory = rgb(155,74,31), rgb(212,124,53), rgb(255,225,135)
local front, side = A(pi/2,0,0), A(0,0,pi/2)
local diamond = A(0,0,pi/4)

local function start(name)
	local model = Instance.new("Model")
	model.Name = name
	local b = Kit.new(model)
	local pivot = b:part("Pivot", V(.2,.2,.2), T(), void)
	pivot.Transparency, model.PrimaryPart = 1, pivot
	return model, b
end

local function lamp(part, color, range, power)
	local light = Instance.new("PointLight")
	light.Color, light.Brightness, light.Range, light.Parent = color, power, range, part
end

-- A pair of sloping facets with a shared apex along +Y. Local Z is the blade thickness.
local function blade(b, name, cf, w, h, depth, light, dark)
	for _, s in {-1,1} do
		b:part(name, V(depth,h,w/2), cf*T(s*w/4,0,0)*A(0,-s*pi/2,0),
			if s < 0 then light else dark, metal, "Wedge")
	end
end

local function furnace(b)
	-- The torso is a tapered stack around a vertical spindle. A second glowing port
	-- on its back keeps the same weak-point silhouette when the player circles it.
	b:plate("Cuirass", T(0,.27,0), V(2.84,1.79,1.33), .49, plate, metal)
	b:disc("Exhaust", T(0,.25,.7)*front, .72, .28, bronze, metal)
	b:disc("Coals", T(0,.25,.85)*front, .56, .07, fire, neon)
	b:disc("Baffle", T(0,.25,.92)*front, .4, .11, void, metal)
	b:disc("Gorget", T(0,1.12,0), .9, .32, bronze, metal)
	b:disc("Neck", T(0,1.3,0), .75, .13, void, metal)

	local breast = T(0,.17,-.76)*A(.17,0,0)
	b:disc("Socket", breast*front, .93, .33, void, metal)
	b:disc("SunDial", breast*T(0,0,-.18)*front, .82, .16, copper, metal)
	b:disc("Bezel", breast*T(0,0,-.27)*front, .74, .09, gold, metal)
	b:disc("Recess", breast*T(0,0,-.33)*front, .65, .11, void, metal)
	b:disc("Reactor", breast*T(0,0,-.4)*front, .53, .11, fire, neon)
	b:disc("Eclipse", breast*T(0,.07,-.47)*front, .38, .08, bronze, metal)
	lamp(b:part("Heart", V(.41,.41,.15), breast*T(0,.04,-.55)*diamond, ivory, neon), fire, 5, 1.4)
	for i = 0, 7 do
		local ray = breast*A(0,0,i*pi/4)
		b:part("Hour", V(.1,.18,.09), ray*T(0,.76,-.33), if i%2 == 0 then ivory else bronze, metal)
	end

	-- Leave an open glowing joint before the suspended skirt. The jet clears the ground
	-- even at the lowest part of the slam.
	b:disc("Axle", T(0,-.77,0), .62, .64, void, metal)
	b:disc("Vent", T(0,-.8,0), .71, .17, fire, neon)
	b:disc("Sash", T(0,-1.12,0), .93, .38, plate, metal)
	b:disc("Belt", T(0,-1,0), .95, .11, bronze, metal)
	b:disc("Nozzle", T(0,-1.38,0), .6, .22, copper, metal)
	b:disc("Ignition", T(0,-1.51,0), .5, .12, ivory, neon)
	b:gem("Jet", T(0,-1.64,0), V(.82,1.34,.82), fire, neon)
	blade(b,"Keel",T(0,-1.45,-.85)*A(0,0,pi),.93,1.04,.27,blue,plate)
	b:part("Clasp", V(.31,.31,.12), T(0,-1.2,-1)*diamond, gold, metal)
end

local function helm(b)
	-- The upward cant keeps the visor readable from the elevated encounter camera.
	local head = T(0,1.98,-.15)*A(.18,0,0)
	b:plate("Sallet",head,V(1.68,1.48,1.25),.38,void,metal)
	b:part("Cowl",V(1.54,1.19,1.63),head*T(0,.27,.1),blue,metal,"Ball")
	blade(b,"Beak",head*T(0,-.35,-.79)*A(0,0,pi),.89,.85,.43,blue,plate)
	blade(b,"Crest",head*T(0,.76,-.52),.55,1.03,.5,gold,bronze)
	b:part("Seal",V(.32,.32,.24),head*T(0,.29,-.86)*diamond,gold,metal)
	b:part("Flare",V(.16,.16,.15),head*T(0,.29,-1)*diamond,ivory,neon)
	for _,s in {-1,1} do
		local brow = head*T(.41*s,.17,-.76)*A(0,-s*.13,s*.31)
		b:part("Brow",V(.94,.27,.41),brow,blue,metal)
		b:part("BrowLine",V(.94,.072,.44),brow*T(0,-.1,0),gold,metal)
		b:part("Visor",V(.57,.16,.14),brow*T(-.065*s,-.23,-.08),fire,neon)
		b:part("Eye",V(.27,.089,.06),brow*T(-.12*s,-.216,-.16),ivory,neon)
		local cheek = head*T(.61*s,-.33,-.57)*A(0,-.3*s,-.24*s)
		blade(b,"Cheek",cheek*A(0,0,pi),.49,.97,.44,copper,bronze)
		b:disc("Temple",head*T(.81*s,0,.03)*side,.47,.17,bronze,metal)
		-- Splayed horns sweep up and then back in, leaving a notch beside the tall crest.
		local horn = head*T(.97*s,.5,.02)*A(.22,0,-.76*s)
		b:part("Antler", V(.39,.96,.51), horn, copper, metal)
		b:part("Ferrule",V(.46,.17,.56), horn*T(0,-.25,0), gold, metal)
		blade(b,"Horn",head*T(1.29*s,1.16,.21)*A(.18,0,s*.17),.5,1.18,.49,gold,copper)
	end
end

local function gauntlet(b,s)
	local elbow = T(2.22*s,.12,-.01)*A(.32,0,.17*s)
	b:disc("Elbow",elbow,.52,.84,void,metal)
	b:disc("Joint",elbow*T(0,-.18,0),.59,.17,fire,neon)
	-- The clenched hand folds toward the core; its silhouette breaks into three claws.
	local arm = T(2.19*s,-.50,-.43)*A(.68,-.21*s,-.19*s)
	b:plate("Vambrace", arm, V(1.42,1.14,1.29), .28, plate, metal)
	b:disc("Cuff",arm*T(0,-.47,0),.79,.21,copper,metal)
	b:disc("CuffEdge",arm*T(0,-.59,0),.75,.086,gold,metal)
	b:disc("Rivet",arm*T(.7*s,.04,0)*side,.46,.15,bronze,metal)
	b:disc("RivetCore",arm*T(.77*s,.04,0)*side,.29,.12,fire,neon)
	blade(b,"Bracer",arm*T(0,0,-.69),.92,1.05,.17,blue,ridge)
	b:part("ArmRune",V(.26,.26,.1),arm*T(0,-.2,-.82)*diamond,fire,neon)
	b:part("Palm",V(1.14,.67,.95),arm*T(0,-.9,0),void,metal)
	b:part("Thumb",V(.42,.58,.8),arm*T(-s*.54,-.82,-.18)*A(.26,0,s*.35),copper,metal)
	for k = -1, 1 do
		local digit = arm*T(k*.36,-1,-.46)*A(-.21,0,.09*k)
		b:part("Knuckle",V(.315,.48,.46),digit,blue,metal)
		blade(b,"Talon",digit*T(0,-.43,.13)*A(-.43,0,pi),.32,.5,.42,gold,bronze)
	end
end

local function mantle(b,s)
	local shoulder = T(1.96*s,1.09,.08)*A(.04,-s*.17,s*.24)
	b:plate("Pauldron",shoulder,V(1.81,1.35,1.7),.38,blue,metal)
	b:disc("Cap",shoulder*T(.85*s,0,.07)*side,.58,.21,bronze,metal)
	b:disc("Wheel",shoulder*T(.94*s,0,.07)*side,.4,.17,void,metal)
	for j = 0,1 do
		local leaf = shoulder*T((.12+.24*j)*s,.32-.4*j,-.09-.04*j)*A(.12,0,-.09*s)
		b:part("Scale", V(1.79,.34,1.77),leaf,if j==0 then plate else blue,metal)
		b:part("Lip",V(1.82,.093,1.82),leaf*T(0,-.14,0),if j==0 then gold else bronze,metal)
	end
	-- Sloped, raised vanes extend the outline above the pauldrons.
	blade(b,"Wing",shoulder*T(.49*s,.82,.04)*A(.3,0,-.92*s),.64,1.66,1.16,copper,bronze)
	blade(b,"Spur",shoulder*T(.11*s,.83,.53)*A(.41,0,-.61*s),.48,1.39,.72,blue,plate)
	local seal = shoulder*T(0,-.02,-1.06)*diamond
	b:part("Badge", V(.65,.65,.18), seal, gold,metal)
	b:part("Inset", V(.52,.52,.12), seal*T(0,0,-.12),void,metal)
	b:part("Ember", V(.34,.34,.11), seal*T(0,0,-.2),fire,neon)

	local rib = T(1.05*s,.58,-.66)*A(.1,-.12*s,.43*s)
	b:part("Collar",V(1.04,.29,.55),rib,blue,metal)
	b:part("Seam",V(1.05,.08,.56),rib*T(0,.13,0),gold,metal)
	local skirt = T(.92*s,-1.35,-.04)*A(.1,0,.45*s)
	b:part("Tasset", V(.61,.79,1.08), skirt, blue, metal)
	b:part("Hem",V(.65,.14,1.12),skirt*T(0,-.29,0),copper,metal)
	blade(b,"Skirt",skirt*T(0,-.62,0)*A(0,0,pi),.61,.63,1.06,plate,blue)
end

function Art.enemy()
	local model,b = start("CinderWarden")
	furnace(b)
	helm(b)
	for _,s in {-1,1} do
		mantle(b,s)
		gauntlet(b,s)
	end
	return model
end

function Art.loot()
	local model,b = start("Sunstone")
	local cyan = Kit.style.glow
	local azure = rgb(20,104,220)
	local cut = b:gem("SunShard", A(0,.3,0), V(1.22,2.22,1.22), cyan, Enum.Material.SmoothPlastic)
	for i,p in ipairs(cut) do
		p.Color = azure:Lerp(cyan, ({.21,.85,.48,1,.1,.63,.16,.44})[i])
	end
	local orbit = A(.39,0,.16)
	b:ring("Orbit",orbit,1.11,.063,.085,20,gold,metal)
	for i = 0,3 do
		local mark = orbit*A(0,0,i*pi/2)*T(1.105,0,0)
		b:part("Compass",V(.22,.22,.19),mark*diamond,copper,metal)
		b:part("Star",V(.12,.12,.25),mark*diamond,ivory,neon)
		local seat = A(0,i*pi/2+.3,0)
		b:part("Clasp",V(.32,.32,.16),seat*T(0,0,-.62)*diamond,gold,metal)
		b:part("Fire",V(.17,.17,.14),seat*T(0,0,-.72)*diamond,fire,neon)
		blade(b,"Prong",seat*T(0,.28,-.565)*A(.43,0,0),.24,.57,.095,gold,copper)
	end
	local seam = b:part("Girdle", V(1.24,.074,1.24), A(0,.3,0), cyan,neon)
	lamp(seam,cyan,6,1.45)
	b:disc("Seat", T(0,-.96,0), .23,.16,bronze,metal)
	b:disc("Finial",T(0,-1.06,0),.14,.11,ivory,neon)
	return model
end

return Art
