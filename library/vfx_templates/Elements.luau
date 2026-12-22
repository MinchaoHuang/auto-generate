--!strict
-- 元素风格表：模板按元素名取颜色和“手感”。游戏里实际的元素和配色以 ADAMmrkeks 的 VFX 规范为准，这里是占位。
-- 不在表里的元素名会退回 "neutral"。加新元素只要在这里加一行，所有模板自动适配。
--   main / accent：主色、副色；core：最亮的芯（拖尾内芯、闪光），默认白色
--   speed / drag：粒子初速度和阻力
--   rise：余烬的加速度（stud/s²，正数往上飘：火、风；负数往下落：水、土）
--   spark / ember：火花层、余烬层用的贴图（FxKit.textures 里的名字）
--   emission：粒子和拖尾的 LightEmission（土这种“实体”元素低一点，看着不像发光）
--   flicker：灯光闪烁幅度（0 = 稳定，火和雷电高）
--   tint / bloom / rays：后期拉起时的调色、Bloom 强度、SunRays 强度（相对值，post_fx 模板会乘 intensity）
--   mist：是否加一层烟雾 / 水汽 / 尘土（贴图 smoke，颜色用 accent）
--   art：自己画的贴图，角色 → library/vfx_textures/textures.json 里的名字；没上传时退回上面的内置贴图
return {
	neutral = { main = Color3.fromRGB(235, 235, 255), accent = Color3.fromRGB(150, 170, 255), speed = 8, drag = 3,
		rise = 2, spark = "sparkle", ember = "sparkle", emission = 1, flicker = 0, tint = Color3.fromRGB(230, 235, 255),
		bloom = 1, rays = 0.6, mist = false,
		art = { trail = "trail_plain", core = "trail_plain", flash = "burst_needle", ember = "glint", spark = "glint", ring = "ring_energy", mist = "smoke" } },
	fire = { main = Color3.fromRGB(255, 110, 25), accent = Color3.fromRGB(255, 215, 80), core = Color3.fromRGB(255, 250, 220),
		speed = 9, drag = 2, rise = 6, spark = "spark", ember = "fire", emission = 1, flicker = 0.35,
		tint = Color3.fromRGB(255, 220, 190), bloom = 1.2, rays = 1, mist = true,
		art = { trail = "trail_fire", core = "trail_plain", flash = "burst_fire", ember = "flame", spark = "needle", ring = "ring_rough", mist = "smoke" } },
	water = { main = Color3.fromRGB(30, 140, 255), accent = Color3.fromRGB(160, 230, 255), core = Color3.fromRGB(230, 250, 255),
		speed = 6, drag = 4, rise = -6, spark = "sparkle", ember = "sparkle", emission = 0.8, flicker = 0.05,
		tint = Color3.fromRGB(205, 230, 255), bloom = 0.9, rays = 0.5, mist = true,
		art = { trail = "trail_water", flash = "splash", ember = "glint", spark = "glint", ring = "ring_energy", mist = "smoke" } },
	earth = { main = Color3.fromRGB(165, 115, 60), accent = Color3.fromRGB(225, 190, 120), core = Color3.fromRGB(255, 235, 190),
		speed = 5, drag = 6, rise = -12, spark = "square", ember = "square", emission = 0.35, flicker = 0,
		tint = Color3.fromRGB(245, 225, 200), bloom = 0.6, rays = 0.4, mist = true,
		art = { trail = "trail_earth", flash = "burst_dust", ember = "rock", spark = "rock", ring = "ring_rough", mist = "smoke" } },
	air = { main = Color3.fromRGB(190, 255, 235), accent = Color3.fromRGB(255, 255, 255), core = Color3.fromRGB(255, 255, 255),
		speed = 12, drag = 5, rise = 3, spark = "sparkle", ember = "glow", emission = 0.9, flicker = 0,
		tint = Color3.fromRGB(225, 255, 245), bloom = 0.8, rays = 0.7, mist = false,
		art = { trail = "trail_air", flash = "swirl", ember = "needle", spark = "needle", ring = "ring_rough", mist = "smoke" } },
	lightning = { main = Color3.fromRGB(255, 240, 80), accent = Color3.fromRGB(160, 120, 255), core = Color3.fromRGB(255, 255, 255),
		speed = 14, drag = 1, rise = 0, spark = "spark", ember = "sparkle", emission = 1, flicker = 0.8,
		tint = Color3.fromRGB(235, 225, 255), bloom = 1.4, rays = 0.9, mist = false,
		art = { trail = "trail_lightning", core = "trail_plain", flash = "burst_needle", ember = "bolt", spark = "needle", ring = "ring_energy", mist = "smoke" } },
	ice = { main = Color3.fromRGB(140, 225, 255), accent = Color3.fromRGB(255, 255, 255), core = Color3.fromRGB(255, 255, 255),
		speed = 4, drag = 5, rise = -2, spark = "sparkle", ember = "sparkle", emission = 0.9, flicker = 0.05,
		tint = Color3.fromRGB(215, 240, 255), bloom = 1, rays = 0.6, mist = true,
		art = { trail = "trail_ice", flash = "burst_crystal", ember = "shard", spark = "glint", ring = "ring_energy", mist = "smoke" } },
}
