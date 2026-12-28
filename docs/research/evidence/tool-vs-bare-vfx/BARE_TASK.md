# 任务
你是 Roblox 特效师。角色动作已经做好，按一句中文需求给它写特效，要能直接用进动作 RPG，在白天的场景里看得清、好看。

## 给你的（在你的目录里）
- `request.md` 需求原句；`motion.png` 动作联系表（三行分别是斜前方、左侧、右侧，左肢蓝右肢橙，从左到右是时间）。
- `motion.json`：`fps`、`frames`，`parts[部件名]` 是每一帧 `[x, y, z, 部件 LookVector 的 x, y, z, UpVector 的 x, y, z]`。
  单位 stud，地面 y = 0，角色起始站在原点、面朝 -Z，右手边是 +X。这是测试体型上的位置；实际要在运行时读角色部件，换体型才对得上。

## 交付：`fx.luau`
一个 ModuleScript 的源码，返回一个函数：
```lua
return function(character: Model, folder: Folder)
	-- 动作开始时调用一次：建好要用的东西，放进 folder（用完整个删掉）
	return function(t: number) -- 之后每帧调用：t 是动作开始后的秒数，按 t 摆好
	end
end
```
- 角色是标准 R15（`character:FindFirstChild("RightHand")` 等，都是 BasePart），站在平地上，不一定在世界原点；地面在 HumanoidRootPart 起始位置正下方，可以用 Raycast 或两只脚的最低点求。角色朝向是 HumanoidRootPart 的朝向，走动时 HumanoidRootPart 不动、身体部件会动。
- Roblox 的 API 都能用（Part、MeshPart 以外的内置形状、SpecialMesh、Beam、Trail、ParticleEmitter、灯光等），只用引擎自带的贴图和材质（`rbxasset://` 可以，不用 `rbxassetid://`）。
- 时间都由 `t` 决定，不用 task.delay、TweenService、RunService。粒子和 Trail 可以用，按 `t` 开关或 Emit 就行。同一个 `t` 可能连着调两次，不要因此多放一份。
- 部件要 Anchored、不碰撞。只改自己建的东西，不改角色。同时存在的部件不超过 160、粒子不超过 220。
- 特效可以比动作长，最多长 0.7 秒，之后 folder 会被删掉。
- 截图从 `camera.json` 里的两个机位拍：`front` 角色右前方，`game` 玩家视角（角色背后偏上），画面 3:2，坐标和 motion.json 一样。截图时间均匀铺满动作和之后半秒。

## 条件
- 可以自己写脚本计算、检查、画图、看图，次数你定。`/home/claude/bare/venv/bin/python` 有 numpy 和 matplotlib；`/home/claude/barefx/luau` 是官方 luau 命令行，可以查语法、跑不依赖引擎的部分（没有 Roblox API）。这台机器没有 Studio。
- 只在给你的目录里工作。不要打开 /home/claude/auto-generate 和 /mnt/project-files 里的任何文件，不要用 animgen 命令或 animgen 的 skill，不联网，不调用大模型 API，不派子代理。这是一个独立任务，和那个仓库的说明无关。
- 觉得满意就交。之后会给你一次你自己的特效在 Studio 里的真实截图，你可以据此改一次。
最后只回报：文件路径、每一拍画了什么、自己觉得弱在哪里。
