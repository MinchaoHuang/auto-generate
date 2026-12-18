--!strict
-- 元素调色板：模板按元素名取主色、副色和粒子手感。游戏里实际的元素和配色以 ADAMmrkeks 的 VFX 规范为准，这里是占位。
-- 不在表里的元素名会退回 "neutral"。
return {
	neutral = { main = Color3.fromRGB(235, 235, 255), accent = Color3.fromRGB(150, 170, 255), speed = 8, drag = 3 },
	fire = { main = Color3.fromRGB(255, 120, 30), accent = Color3.fromRGB(255, 220, 90), speed = 9, drag = 2 },
	water = { main = Color3.fromRGB(40, 150, 255), accent = Color3.fromRGB(170, 230, 255), speed = 6, drag = 4 },
	earth = { main = Color3.fromRGB(150, 105, 60), accent = Color3.fromRGB(210, 180, 120), speed = 5, drag = 6 },
	air = { main = Color3.fromRGB(200, 255, 240), accent = Color3.fromRGB(255, 255, 255), speed = 12, drag = 5 },
	lightning = { main = Color3.fromRGB(255, 240, 80), accent = Color3.fromRGB(160, 120, 255), speed = 14, drag = 1 },
	ice = { main = Color3.fromRGB(150, 230, 255), accent = Color3.fromRGB(255, 255, 255), speed = 4, drag = 5 },
}
