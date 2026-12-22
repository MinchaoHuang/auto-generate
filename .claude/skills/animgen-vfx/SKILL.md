---
name: animgen-vfx
description: 给选定的 R15 动作配特效和程序化修饰：在关键帧放 KeyframeMarker，选特效模板写 vfx.json，用 animgen vfx 在 Studio 里看特效截帧、查 marker 同步和锁脚/看向效果，导出给游戏用的特效计划。人挑完动作（或排名出来后）需要配特效时使用。
---

# 给动作配特效

动作已经选定（`out/<clip>/picked.json`；没有的话用排名第一）。你是特效师：判断放在哪一帧、用什么效果，
确定性的活交给 `animgen vfx`。

## 0. 先让工具出草稿：`animgen vfx-auto <clip>`
- 读 `out/<clip>/selected.json`（全流程写的；没有就按 picked.json → ranking.json 找选定候选），用 FK 找节拍
  （windup 蓄力、release 出手、impact 受击、peak 高潮、hold_start/hold_end 定格、airborne 离地、land 落地），
  按动作类型（strike / jump / cheer / aura / hit / sad / gesture，从需求原句关键词和 category 判断）选配方，
  写 `library/vfx_plans/<clip>.json` 和 `out/<clip>/vfx.json`。草稿里的 `auto` 块写了每个 marker 的来由。
- 已有定稿计划（没有 `auto` 块）时不覆盖，草稿另存 `out/<clip>/vfx.auto.json`；要替换加 `--force`。
- 你的工作是**审草稿**：对照截帧和下面第 1 节的 FK 方法确认帧对不对、配方合不合动作的意思，按 design.md 的规则改，
  改完把 `auto` 块删掉（表示已定稿），再跑第 3 步。草稿明显对的话可以直接用。
- 同时审多个 clip 时，每个 clip 派一个子代理（只改计划，不碰 Studio），Studio 步骤由主会话串行跑。

- 草稿里的 `look` 是从描述（和 clip 名）里读出来的：`element` 元素、`colors` 点名的颜色、`art` 点名的特殊图案。先核对它，再看第 0.5 节。

## 0.5 贴图：先选，没有就自己画
贴图是我们自己用代码画的灰度图（`library/vfx_textures/`），颜色由元素上。每个元素默认用哪几张写在 `Elements.luau` 的 `art`，不用管。
只有描述里提到库里没有的东西（音符、蝙蝠、齿轮……）时，你来画：
1. 在 `library/vfx_textures/textures.json` 加一条。能用现成画法就改参数（`kind`: flame、burst、ring、bolt、shard、rock、splash、smoke、swirl、glint、needle、trail）；
   否则用 `kind: "shape"`，直接写轮廓点（坐标 -1..1，y 向上，留在 0.88 以内，照 `petal`、`rune` 的写法）。`words` 写触发词，下次描述里出现就自动选它。
2. `animgen textures <名字> --sheet` 画出来，**看 `out/vfx_textures/sheet.png`**：先不看描述，说出画的像什么，说不对就改；`problems` 要是空的。
3. 在计划里用：整段都换写 `"look": {"art": {"ember": "名字"}}`，只换一个效果写 `"params": {"art": {...}}`。
   角色：`trail` 拖尾、`core` 拖尾白芯、`flash` 命中爆开、`spark` 火花、`ember` 余烬、`ring` 冲击环、`mist` 烟。拖尾贴图和粒子贴图不通用。
4. 离线看效果（不用 Studio）：`<blender 的 python> scripts/vfx_offline.py out/<clip> <元素> out/<clip>/vfx/offline.png`。看命中那几帧拳脚露不露得出来。
5. 上传后游戏里才看得到（粒子和 Beam 不认本地图片）；没上传时自动退回内置贴图。`animgen textures --upload` 是对外操作，**没得到人同意不要跑**。

## 1. 找关键帧
- 看 `out/<clip>/captures/<候选>/sheet.png` 和 `out/<clip>/candidates/<候选>.json`。
- 用 FK 量手、脚的轨迹最准（正面截图看不出前后）：
  `PYTHONPATH=src python3 -c "from animgen.tools.motion_ops import fk_frame; ..."`，`fk_frame(cand, f)["RightHand"][1]` 是手在根坐标系里的位置（y 向上，-z 向前）。
- 常见放法：蓄力 = 手举到最高或收到最近；释放 / 命中 = 手推到最远的那一帧；庆祝高潮 = 双手到顶。

## 2. 写 `out/<clip>/vfx.json`
先读 [design.md](design.md)（特效设计分册：动作节点 → 配方、光影分层、元素风格、性能预算、自检清单）。
优先用**配方**（`library/vfx_recipes/`：`windup` 蓄力、`swing` 挥动、`impact` 释放/命中、`peak` 高潮/定格、
`aura_reveal` 光环亮相），一个节点一条；需要微调时直接写模板条目，两种可以混用。
```json
{
  "candidate": "<候选 id，可省略>",
  "note": "为什么这么放",
  "markers": [{"name": "raise", "frame": 9}, {"name": "cast", "frame": 34}],
  "effects": [
    {"marker": "raise", "recipe": "swing", "attach": "$hands"},
    {"marker": "cast", "recipe": "impact", "attach": "RightHand", "intensity": 1.2, "skip": ["post_fx"]},
    {"marker": "cast", "template": "shockwave", "params": {"parts": ["ring"], "radius": 6}, "delay": 0.05, "min_quality": 0.5}
  ],
  "procedural": [
    {"layer": "foot_plant"},
    {"layer": "look_at", "params": {"target": "enemy", "offset": [-3, 1.8, -5], "weight": 0.5}},
    {"layer": "hand_reach", "params": {"side": "Right", "target": "enemy", "offset": [0.6, 2.0, -2.2],
                                       "window": {"start": "raise", "peak": "cast", "release": 36, "finish": 42}}}
  ]
}
```
- 配方条目：`recipe`、`attach`（替换配方里的 `$attach`；`$hands`、`$feet` 展开成左右两个）、`intensity`（乘到每层）、
  `params`（`{模板名: {参数: 值}}` 覆盖）、`skip`（不要的模板）、`delay`。`animgen vfx` 先展开配方再验证、导出。
- 模板条目通用字段：`delay`（marker 后再等几秒，同节点错开层次）、`min_quality`（画质低于它跳过）。
- 模板在 `library/vfx_templates/`（小写文件名；参数写在每个文件开头）：
  - 高级层：`particle_burst`（多层粒子：闪光、火花、余烬、冲击环、烟雾）、`trail_layers`（平滑光带 + 火花）、
    `light_rig`（动态打光：主光、顶部勾边、脚下打光，带包络和闪烁）、`post_fx`（Bloom / 调色 / 白闪 / SunRays / 景深，
    拉起后复原）、`highlight`（全身轮廓光）、`camera_impulse`（震动 + FOV 冲击，复原）、`shockwave`（地面冲击环、光柱、尘浪）、
    `aura_field`（持续光环场）。
  - 基础层（老计划还在用）：`element_burst`、`glow`、`trail`、`camera_shake`、`sound`（Audio API，需要音频资产 id，没有就别加）。
- 首字母大写的是共享模块：`Elements.luau`（元素风格表）、`FxKit.luau`（画质、包络、借用复原、内置贴图）。
- 颜色不要写死：元素由运行时传入（玩家当前光环）。
- 挂点用 R15 部件名（RightHand、LeftHand、Head、UpperTorso、HumanoidRootPart……）；省略 = HumanoidRootPart。
- 程序化修饰（运行时代码 `studio/src/ProceduralLayers.luau`，游戏里用 `ProceduralLayers.bind` 挂到动作轨道上）：
  - `foot_plant` 基本都加：踩实的脚不滑；淡入淡出时站姿宽窄不同，脚被拖开超过 0.35 stud 就补一小步（不再直接滑过去）；
    脚不穿地；地面高低不平时脚落在实际地面上，地面比角色站的地低时骨盆下沉。参数一般不用改，见模块开头。
  - 按体型对齐接触（`contact_fit`）不用写：`animgen vfx` 把每帧手相对胸和头的位置、手和膝离地的高度一起导出，
    运行时换算到当前体型（拳头贴地、手贴胸口在高个子身上也对得上）。改过动作或换过候选要重新跑 `animgen vfx`。
  - `look_at`：头和上身转向目标，只在动作有朝向对象时加。目标偏到身后（超过 `max_angle`，默认 110°）自动淡出。
  - `hand_reach`：命中类动作在 `window`（`start` 起拉、`peak` 到位、`release` 开始松、`finish` 松完；marker 名或帧号）里
    把手拉到目标，打中游戏里的敌人。`peak` 放在命中 marker 上。
  - `target` 是游戏运行时传进来的目标名（`enemy`、`focus`……），没传就跳过这一层；`offset` 是以角色根为原点（-Z 前方）
    的点，只给预览和 playtest 检查用。hand_reach 的 offset 要放在动画手的位置附近（差 0.3–0.6 stud），检查时才看得出 IK 在拉。
  - `vfx-auto` 草稿会自动写：都有 foot_plant；出招类加 `look_at enemy` 和出手那只手的 `hand_reach enemy`
    （offset 是动画里命中帧的手位置）；手势类加 `look_at focus`。

  - 审草稿时核对命中：`release` 要等于评审任务里的命中帧，`impact`、`swing` 只挂出招的那只手或脚（踢腿挂 `RightFoot`/`LeftFoot`）；
    庆祝、跳跃的高潮在最高点，不是落地。命中帧整屏发白就降 `intensity`。

## 3. 运行
`PYTHONPATH=src python3 -m animgen vfx <clip> --playtest`
- 编辑模式下挂特效逐帧播放，每个 marker 截 3 张（当帧、+3、+8 帧），火和水两种元素 × Masculine 和 Block，
  拼成 `out/<clip>/vfx/sheet.png`。特效按 0.2 倍慢放截图，和动画时间对得上（编辑模式下粒子不到 1 秒就不画了）。
- 记录每个 marker 实际触发的时间，`max_sync_error_frames` 应 ≤ 1。
- `--playtest` 会启动并停止 playtest（只在测试 place 里），从默认 idle 淡入播放、结尾淡出回 idle，跑两遍
  （不加 / 用 `ProceduralLayers.bind` 加），比较：`*_planted_slide`（踩实的脚滑了多少，应 ≤ 0.15）、`*_min_y`（穿地，
  不应比不加时更低）、`*_max_y`（抬脚高度，应和不加时一样，说明没把踢腿、跳跃锁住）、`look_dot_mean`、
  `hand_min_dist`（手离目标最近距离，应 ≤ 0.05）、`steps`（补了几步）。IKControl 在编辑模式下不生效，所以这一步必须在 playtest 里。
  `--ground step` 在右脚下垫 0.4 stud 台阶，查地面不平时的贴地。
- 看 sheet：按 design.md 第 6 节的自检清单过。不满意就改 vfx.json 再跑。
- 编辑模式截图里看得到后期（挂在 Studio 镜头上），看不到镜头冲击（只在 playtest 生效）。镜头冲击、复原和画质降级
  用 `animgen viewer <clip>` 在 playtest 里看：按 1–N 播放，E 换元素，Q 切画质（自动 / 手机 0.5 / 极简 0.3）。

## 4. 交付
`out/<clip>/export/` 里有 `<clip>.vfx.luau`（特效计划 + marker + 建议淡入淡出时间，游戏里交给
`studio/src/VfxRuntime.luau` 的 `bind(track, character, plan, aura, templates, Elements, onFire, FxKit)`；
游戏里把 `library/vfx_templates/` 的模板、Elements、FxKit 都放成 ReplicatedStorage 下的 ModuleScript，在客户端绑定）和 `<clip>.keyframes.json`（带 marker 的动作数据）。
连同 sheet 一起给人审核。程序化修饰在游戏里这样挂（先 bind 再 Play，淡入段也能锁脚；玩家角色在自己的客户端上挂）：
```lua
local h = ProceduralLayers.bind(track, character, bundle.procedural,
    { targets = { enemy = enemyHRP }, fps = bundle.fps, markers = bundle.markers, fadeOut = bundle.fade.out })
track:Play(bundle.fade["in"])
```

## 5. 发布进游戏（对外操作）

`animgen publish <clip>...` 先列计划（新发 / 发新版本 / 没变跳过），**不会上传**。真的上传要加 `--upload`，
而且第一次上传前必须问人：发到哪个账号或群组（要和游戏所有者一致，写在配置 `[publish] creator` 或 `--creator`），
发哪些动作。上传后跑 `animgen game-kit` 生成 `out/game_kit/Animgen/`，交给游戏放进 ReplicatedStorage，
用 `AnimgenPlayer:play(character, clip, {targets = ..., aura = ...})` 播放。动画和游戏不同所有者时用
`animgen grant <clip> --universe <ID>`（要人自己在环境变量里设 API key，不要让人把 key 发到聊天里）。

## 规矩
- 只在测试 place 里跑（命令会检查 PlaceId）。不发布、不上传资产。
- 特效风格最终要和游戏现有 VFX 对齐（负责人 ADAMmrkeks），现在的模板和调色板是占位。

## 循环动作（走、跑、待机）
`animgen vfx-auto` 对循环动作不找出招节拍：走跑在每个落脚帧放 `step_L` / `step_R` marker，配 `footstep` 配方（脚下几粒元素火花 + 脚步声挂点，
asset 留空由游戏按地面材质填）；待机不放 marker。程序化只加 `foot_plant`。循环每圈都会触发，所以不要加重的特效、镜头或后期。
`animgen vfx <clip> --playtest` 对走跑循环改成让测试角色真的走起来量锁脚（`locomotion_check`）：三种情况——速度对上、WalkSpeed 16 并按比例加快播放、
WalkSpeed 16 但没调播放速度——各跑不加 / 加 `foot_plant` 两遍，报踩实时脚每秒在世界里滑多少 stud。
锁脚测量单次波动很大（同一设置三轮能差 10 倍，2026-12-22），要比较改动或报数字时用 `animgen loco-check <clip> --repeats 3`：每次重建动画，报各轮范围，原始采样存在 `out/<clip>/locomotion/`，换口径用 `--recompute <目录>` 离线重算。
