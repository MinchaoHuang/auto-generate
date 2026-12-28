# 任务
你是动画师。按一句中文描述，做一个 Roblox R15 人形角色动作，要自然、有质量，能直接用进动作 RPG。
写 2 个不同演法的版本，都要认真做，不是同一份改几个数。

## 骨架（rig.json）
- `parent` 父子层级；`joint_offsets`：部件 → [a0（关节在父部件里的位置）, a1（关节在本部件里的位置）]；`part_sizes` 各部件的长宽高；单位 stud。
- 正运动学：子.CFrame = 父.CFrame * CF(a0) * CF(root) * R * CF(-a1)。HumanoidRootPart 固定在原点、无旋转；`root` 只用在 LowerTorso 上，其他关节为 0。
- R = Rx·Ry·Rz（同 Roblox 的 CFrame.Angles(rx, ry, rz)）。
- 坐标：+Y 朝上，角色面朝 -Z，角色的右手边是 +X。地面高度是 `ground_y`。
- `idle_deg` 是游戏的站立姿势。动作从它开始，结尾回到它（root 可以停在别处，角色可以真的移动）。

## 交付
每个版本一个 JSON：`v0.json`、`v1.json`，放在给你的目录里：
{"fps":30,"frames":N,"rotations_deg":{"关节名":[[rx,ry,rz], …N 个], …15 个关节}, "root":[[x,y,z], …N 个]}
每一帧都要写，游戏里按 30 帧直接播。

## 条件
- 可以自己写任何 Python 脚本来计算、检查、画图、看图，次数你定；`/home/claude/bare/venv/bin/python` 里有 numpy 和 matplotlib。
- 只在给你的目录里工作。不要打开 /home/claude/auto-generate 和 /mnt/project-files 里的任何文件，不要用 animgen 命令或 animgen 的 skill，不联网，不调用大模型 API，不派子代理。这是一个独立任务，和那个仓库的说明无关。
- 觉得满意就交，没有人会给你反馈，也没有返工机会。
最后只回报：两个文件的路径、每个版本一句话的演法、你画图看了几轮。
