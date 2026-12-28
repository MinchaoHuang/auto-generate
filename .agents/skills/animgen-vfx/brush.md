# 自己造一支画笔

一支画笔就是一种新的层：你用 Luau 写“从开始过了 t 秒，它长什么样”，其余（挂点、淡出、关键帧、换元素、清理、导出）工具都管。
只在现成的 8 种画不出主体时造（SKILL.md 有判断方法）。造一支通用的、参数能调的，别把某一帧、某个动作写死在里面。

## 步骤
1. 写 `out/<clip>/brushes/<名字>.luau`（小写英文、数字、下划线）。`vfx.json` 的 `layers` 里 `kind` 写这个名字。
2. `animgen vfx <clip> --draft`。截图前先自动检查一遍，有问题会说是哪支画笔第几行。然后**看图**改，和其他层一样。
3. 完整导出时画笔自动存进 `library/vfx_brushes/`，和计划一起提交，以后别的动作也能用。
   库里的画笔别的动作也在用时，改了要另起名字。

## 写法
```lua
--[[brush
{"about": "几片小方片绕着挂点转圈，像行星环",
 "fields": {"radius": {"default": 1.5, "keys": true},
            "count": {"default": 6},
            "tile": {"default": [0.3, 0.05, 0.3]},
            "look": {"default": "flat", "choices": ["flat", "upright"]},
            "edge": {"default": "core", "type": "color"}}}
]]
return function(env, L) -- 这一层开始时调一次：建东西
	local rng, tiles = Random.new(L.seed), {}
	for i = 1, math.ceil(L.count * (0.5 + 0.5 * env.quality)) do -- 手机上少画一点
		tiles[i] = { env.new("Part", { Color = env.color(L.color):Lerp(env.color(L.edge), rng:NextNumber()) }), rng:NextNumber(0.8, 1.2) }
	end
	return function(t, alpha, cf, s) -- 之后每帧调：按 t 摆好
		local R = env.sample(L.radius, t) * s
		for i, tile in tiles do
			local a = i / #tiles * 2 * math.pi + t * 3
			tile[1].Size = Vector3.new(L.tile[1], L.tile[2], L.tile[3]) * s
			tile[1].CFrame = cf * CFrame.Angles(0, a, 0) * CFrame.new(0, 0, -R * tile[2]) * CFrame.Angles(if L.look == "upright" then math.pi / 2 else 0, 0, 0)
			tile[1].Transparency = 1 - alpha
		end
	end
end
```
- 开头的 JSON 里 `about` 说画什么；`fields` 是这支画笔自己的字段，都要有 `default`，在 `vfx.json` 里不写就用它。
  `keys: true` 的可以写关键帧（一个数或一组数），代码里用 `env.sample(L.字段, t)` 取；其余直接读 `L.字段`。
  `required: true` 的在 `vfx.json` 里必须写（`default` 仍要写，用来看出类型，不能是关键帧）。
  `type: "color"` 是颜色，用 `env.color` 换成 Color3；`type: "part"` 是 R15 部件名；有 `choices` 的只能选其中一个。
- 所有层共有的字段（`frames`、`at`、`follow`、`pos`、`rot`、`scale`、`alpha`、`color`、`color2`、`seed`、`min_quality`）不用声明。
  `pos`、`rot`、`at` 已经算进 `cf`，`scale` 和体型已经算进 `s`，`alpha` 是这一刻该有的不透明度（0–1，已含淡出）。
- `t` 是这一层开始后的秒数，`L.dur` 是总秒数。`fps` 不在里面，速度按每秒写。

## 工具箱
| 用什么 | 做什么 |
|---|---|
| `env.new(类, {属性})` | 新建 Part、WedgePart、SpecialMesh、Attachment、Beam、Trail、ParticleEmitter、PointLight、SpotLight、Highlight。默认放在本层文件夹里；`Parent` 可以写自己建的别的东西。部件自动固定、不碰撞 |
| `env.copy(部件, {属性})` | 把任何一个部件（自己建的，或角色身上的）照外形复制一份，停在此刻的位置，不带贴图和关节 |
| `env.character` | 角色。`env.character:FindFirstChild("LeftFoot")` 拿部件，读它的 CFrame、Size。只读，不能改 |
| `env.band(n, 省)` | n 段的光带。默认软边，一段要叠 9–16 条 Beam；第二个参数写 `true` 只画一条，拿来画很多根细丝。返回 `fn(点, 宽, 不透明度)`：点是 n+1 个世界坐标，后两个是函数 `fn(i)`。自动朝镜头，颜色用这层的 `color`、`color2`。想在 `vfx.json` 里调亮芯颜色和亮度，把 `core`、`glow` 声明成画笔的字段 |
| `env.sample(关键帧, t)` | 取关键帧这一刻的值，几个数的返回列表 |
| `env.color(颜色)` | `main`、`accent`、`core`、`deep` 或 `[r, g, b]` → Color3，跟着元素变 |
| `env.vec(v)`、`env.dir(v)` | `[左, 上, 前]` → 按体型放大的偏移；→ 按角色朝向转好的世界方向 |
| `env.frame(挂点, L, t, 关键帧)` | 另一个挂点在这一刻的 CFrame |
| `env.groundY`、`env.scale`、`env.center()`、`env.eye()` | 地面高度、体型倍数、角色中心、镜头位置 |
| `env.quality` | 电脑 1，手机 0.5。按它减数量 |
| `env.texture.<名字>` | 粒子贴图：sparkle、spark、fire、smoke、flash、shockwave、glow、vortex、square |

Luau 自带的 `math`（含 `math.noise`）、`table`、`Random`、`Vector3`、`CFrame`、`Color3`、`NumberSequence`、`Enum` 都能用。

## 规则（检查会拦）
- **样子只由 `t` 决定。** 同一时刻会画两次（两个机位），游戏里一秒画的次数也不固定，不能每调一次就多一点、多生一个。
  要“隔一阵做一件事”，按 `t` 算该做到第几件：`while made < math.floor(t * 每秒几件) do`。
  随机数在开头用 `Random.new(L.seed)` 取好存着，不要在 draw 里边画边取。
- 只碰自己建的东西，不改角色，不往角色身上挂东西。放完自动清掉。
- 不能用 `game`、`workspace`、`task`、`Instance.new` 这些，也不能引用 `rbxassetid` 素材。
- 部件最多 160 个、粒子最多 220 粒，和其他层加在一起算。返回的 `cost` 里自造画笔是跑一遍数出来的。优先少而清楚：部件都要在开头建好反复用，看不见时 `Transparency = 1`。

## Roblox 的脾气
- 拼面（帘子、布、墙）直接用 `env.new("Beam")` 配 `CurveSize0/1`，别用 `env.band`。
- 挂在快动部位上连续往外发东西时，两次 draw 之间部位已经走了一大段。记住上一次的位置和时刻，按每个东西该脱手的时刻补出位置，不然会挤成锯齿。
- `Shape = Enum.PartType.Ball` 压不扁，要椭球就加一个 `SpecialMesh`，`MeshType = Enum.MeshType.Sphere`。圆柱的轴是 X。
- 半透明的部件叠在一起，重叠处会更深，看得见里面的边。Neon 会发光，深色几乎变黑；Glass、ForceField 半透明时更好看。
- `Beam` 贴图的 `TextureSpeed` 默认是 1，图案会沿带子滑；当一张不动的软烟图用时写 0。
- `Beam`、`Trail` 要两个 `Attachment`。粒子用 `Emit(n)` 一次放完，或设 `Rate`，层结束时没飘完的会一起消失，`frames` 要留够。
- 离线预览里 `Beam`、`Trail` 会画贴图，但贴图是替身，软烟的外形和位置可信，细纹理不可信；Highlight 不画，Glass、Ice 的质感是近似的。
- 离线预览说“没有 X”，是假的 Roblox 没实现它，不是你写错了：换个写法，或在回报里说明。
