---
name: animgen-vfx
description: 给选定的 R15 动作写特效和程序化修饰：按描述写“特效程序”（弧刃、冰刺、冰壳、拖尾、电弧、粒子、光的关键帧），用 animgen vfx 边看边改（有 Studio 用 Studio，没有就用离线预览），导出后由两位独立评审打分，0.7 过线。动作选定后需要配特效时使用。
---

# 给动作配特效

动作已经选定（`out/<clip>/picked.json`；没有的话用排名第一）。你是特效师：特效长什么样、什么时候出来、怎么动，都由你写；
确定性的活交给 `animgen vfx`。**默认写特效程序（下一节）**，后面第 2 节的配方和模板只用来补后期、镜头、落脚尘土这类小东西。

## 特效程序（`vfx.json` 的 `layers`）
先从原句里圈出**要看见的东西**（“风刃”“冰冻”“火拳”），每样都要有自己的形状。粒子和光只是陪衬，单靠它们在白天的场景里几乎看不见。
原句没提特效的动作（跳、踢），用一两层加强力度就够，例如脚的拖尾加落地的尘环。

### 步骤
1. 看 `out/<clip>/captures/<候选>/sheet.png`，读 `out/<clip>/preview.json` 里 `spec.program` 的 `note` 和 `hit`。用 FK 量关键帧上手脚的位置和朝向（第 1 节），特效要从那里出来。
2. 跑 `animgen vfx-auto <clip>` 拿 marker 和 `procedural` 草稿。把 `auto` 块和 `effects` 删掉，`candidate`、`procedural` 留着，写 `layers`。
3. `animgen vfx <clip> --draft`，**打开返回的 `sheet` 看**（上面几行右前方，下面几行是玩家视角）。最快的一段用 `--shots 24 26 28 30` 逐帧看，看不清就打开 `vfx_draft/` 里的单帧。改 3 到 5 轮，每轮先说清哪一帧哪里不对。
4. 满意后跑 `animgen vfx <clip>`（人物出招、受击等非循环动作加 `--playtest`），它会导出并查 marker 同步。

### 写法
```json
{"candidate": "……", "element": "air", "note": "想让人看到什么，分几拍", "view": {"zoom": 1.2},
 "layers": [
  {"id": "左风刃", "kind": "arc", "frames": [25, 48], "pos": [[25, [0.6, 3.2, 0.3]], [48, [7, 3.2, 3.5], "out"]], "rot": [50, 0, 75],
   "radius": [[25, 1.2], [31, 2.2, "out"]], "span": 130, "width": [[25, 0.5], [30, 1.1, "out"], [48, 0.5]], "color2": "deep"},
  {"id": "手上的风", "kind": "ribbon", "at": "LeftHand", "frames": [20, 32], "life": 0.2, "width": 0.6}],
 "procedural": [{"layer": "foot_plant"}]}
```
坐标 `[左, 上, 前]`、角度 `[转向(向左为正), 前倾, 左倾]`、帧号、缓动都和动作程序一样；不写缓动是匀速。原点在角色脚下，尺寸按 5 stud 高的人写，会随体型放大。
`element` 写死这个动作的元素（fire、water、earth、air、lightning、ice）；跟着玩家光环变的动作不写，会看火和水两种。
`frames` 可以超过动作长度，让余韵飘完。`view.zoom` 大于 1 拉远镜头（特效飞得远时用）；人往前冲、跳得远时用 `view.shift` `[左, 上, 前]` 把镜头平移过去（单位 stud，大约写路程的一半），不用拉得很远。

所有层都有：`frames` `[起, 止]`；`at` 挂点（`root` 或 R15 部件名）；`follow` 跟不跟着走（挂部件默认跟，`root` 默认留在原地）；
`pos` 相对挂点；`rot`；`scale`；`alpha` 0–1（不写就在最后几帧淡出）；`color`、`color2`（`main`、`accent`、`core` 最亮、`deep` 主色压暗，或 `[r, g, b]`，0–255）；`seed`。
下表里**加粗**的字段可以写关键帧，其余写一个值。

| kind | 画什么 | 字段 |
|---|---|---|
| `arc` | 弧刃、斩击、冲击环、风环。默认平躺在水平面，圆心在 `pos`，弧的中点朝前；`rot` 左倾 90 就立起来 | **`radius`** **`span`**（度，360 是整圈） **`width`**；**`head`** **`tail`**（0–1，画到哪、从哪开始，用来“划出来”和“擦掉”）；`taper` `both` 两头尖、`tail` 只有尾尖、`none`；**`spin`** 绕自己的轴转多少度；`tilt` 90 时带子立着像一圈墙，30–60 是张开的喇叭口（整圈加 `rot` 前倾 +90 就是往前张开的锥形气浪，-90 朝后）；`strands` 4–10 时画成很多细丝（风、速度线、水流），和实心的叠着用最像风，`thin` 0.3 让每根更细而整束照样散开。整圈时 `color2` 是靠里的颜色 |
| `ribbon` | 跟着部位走过的路线留下的拖尾 | **`width`**；`life` 拖多久（秒） |
| `shards` | 一堆尖刺或碎块：冰刺、岩石、碎片 | `count`、`size` `[粗, 长]`；`area` `ring` 脚下一圈、`disc`、`ball`、`body` 长在身上（可配 `parts`）；`r`、`lean` 往外倒多少度；`shape` `spike` 或 `chunk`；**`grow`** 0–1 长出来；`stagger` 先后错开；`fly` 从哪一帧炸开，`speed`、`gravity`、`fly_dir` |
| `shell` | 贴着身体的硬壳，动作时跟着动 | `parts`（不写就是全身）、`pad` 多厚、`chunks`、**`grow`**、`fly` 同上 |
| `solid` | 光球、光柱、方块 | `shape` `ball`、`cylinder`（竖着）、`box`；**`size`** `[左右, 高, 前后]` |
| `bolt` | `pos` 到 **`to`** 的电弧（`to_at` 另一头的挂点） | **`width`**、`jag` 多曲折、`rate` 每秒跳几次 |
| `particles` | 陪衬的火星、烟、雾 | `rate` 或 `burst`；`size` `[起, 止]`、`life` `[短, 长]` 秒、`speed` `[慢, 快]`；`texture` sparkle、spark、fire、smoke、flash、glow、square，或 `element`（跟元素换：火是火苗，水、冰是闪点，土是碎块）、`element_spark`（跟元素换的火星）；`dir`、`spread`、`accel`、`drag`、`stretch`、`area_size` `[宽, 高, 深]`、`opacity`；`outward: 1` 从 `area_size` 那么大的一圈边上贴地往外喷（尘浪） |
| `light` | 把颜色打到角色和地面上 | **`range`** 6–10、**`power`** 1–2.5，再高角色就被染成一片 |

`shards`、`shell`、`solid` 用 `material`：Neon（发光，默认）、Ice、Glass、ForceField、Slate、Rock、CrackedLava……实体感强的东西别用 Neon。
`arc`、`ribbon`、`bolt` 用 `glow` 0–1，越高越像光，但在亮天空上会化掉；白天的场景 0.2–0.5 配 `color2: "deep"` 最清楚。

### 现成的画笔不够用时，自己造一支
上表 8 种是现成的画笔，不是能画的全部。动手前先问：原句里的主体，用它们画出来，不看文字的人认得出吗？
- **认得出**：直接用，不要为了新鲜去造。
- **认不出，或要几十层小零件硬拼**：用 Luau 写一种新的层，`kind` 写它的名字，照样写 `frames`、`pos`、`color` 和关键帧。写法、能用的东西和例子见 [brush.md](brush.md)。
- 先看 `library/vfx_brushes/` 里以前造的（每个文件开头写了画什么、有哪些字段），合适就直接用。

预览、导出、部件数和手机负担检查对自造画笔都一样生效。

### 什么样算好
- **动作先到，特效才出**：蓄力时手边只有一点点，出手那一帧才爆出主体，1–3 帧内到最大，之后慢慢散。
- **一个主角**：最大最亮的只有原句说的那样东西，其他层都比它小、比它淡、比它短。
- 飞出去的东西要真的离开身体，边飞边变薄变淡，不要在原地消失。
- 物体的“前后”要合理：冰先长出来、停住、再炸开，碎块落地后留一会儿再淡掉。
- 人不能被挡住，除非原句就是要盖住（冰封），那也要看得出里面的人。
- 没固定元素的特效要在火和水上都看得出是火、是水：至少一层用 `element` 贴图，不能只换颜色。普通的跳、落地用细环加尘，环别又宽又实。
- 命中后动作停多久，主特效就要陪多久（可以变淡），不要人还停着特效已经没了。玩家视角常被身体挡住，主体要大到能从背后露出来。
- 贴地的烟尘 `pos` 抬高到粒子半径左右，不然会被地面切出一条直边。
- 层数 4–9 层够了。同时存在的部件和粒子有上限，超了命令会报错。
- 看返回的 `cost`：`phone.beams` 是手机上最忙那一帧同时有多少条光带。一道弧光、一条拖尾在手机上就是 48–144 条，电脑上 128–384 条。
  `--draft --phone` 按手机画质出图，看减过数量后还像不像。
  有 `warning` 就照着减：合并弧光，缩短重叠，陪衬层写 `min_quality` 0.6 让手机跳过。只数个数，不代表实测帧率。

### 没有 Studio 时（云端）
同一条 `animgen vfx <clip> --draft` 自动改用离线预览：跑的是同一份特效模板，机位、体型、时刻和 Studio 一样，返回里写 `mode: offline`。
- **可以照着改**：每一层的位置、大小、朝向、先后、起止帧、谁挡住谁、玩家视角看不看得见、颜色搭配。
- **只看个大概**：粒子的贴图是替身，火和烟的浓淡、形状别照离线图细调；冰、玻璃、玻璃泡的质感和发光强弱也是近似的。
- **看不到**：轮廓光、后期、镜头冲击、声音。用了会写在返回的 `warnings` 里。
- 离线图不拿去打分。改满意后不带 `--draft` 跑一次，计划存进 `library/vfx_plans/<clip>.json`，提交后到 Mac 上用 Studio 截图评审（`animgen-auto` 的“换到 Mac”）。
  回报里说清只在离线预览里看过。

### 按 edit_task.md 改
打开评审看的那张图，对着每条意见找到是哪一层、哪几帧，改完重新 `--draft` 看图，再完整导出一次。评审说好的层不要动。

## 0. 工具草稿：`animgen vfx-auto <clip>`
- 读 `out/<clip>/selected.json`（全流程写的；没有就按 picked.json → ranking.json 找选定候选），用 FK 找节拍
  （windup 蓄力、release 出手、impact 受击、peak 高潮、hold_start/hold_end 定格、airborne 离地、land 落地），
  按动作类型（strike / jump / cheer / aura / hit / sad / gesture，从需求原句关键词和 category 判断）选配方，
  写 `library/vfx_plans/<clip>.json` 和 `out/<clip>/vfx.json`。草稿里的 `auto` 块写了每个 marker 的来由。
- 已有定稿计划（没有 `auto` 块）时不覆盖，草稿另存 `out/<clip>/vfx.auto.json`；要替换加 `--force`。
- 你的工作是**审草稿**：对照截帧和下面第 1 节的 FK 方法确认帧对不对、配方合不合动作的意思，按 design.md 的规则改，
  改完把 `auto` 块删掉（表示已定稿），再跑第 3 步。草稿明显对的话可以直接用。
- 同时审多个 clip 时，每个 clip 派一个子代理（只改计划，不碰 Studio），Studio 步骤由主会话串行跑。

## 1. 找关键帧
- 看 `out/<clip>/captures/<候选>/sheet.png` 和 `out/<clip>/candidates/<候选>.json`。
- 用 FK 量手、脚的轨迹最准（正面截图看不出前后）：
  `PYTHONPATH=src python3 -c "from animgen.tools.motion_ops import fk_frame; ..."`，`fk_frame(cand, f)["RightHand"][1]` 是手在根坐标系里的位置（y 向上，-z 向前，x 向右；换成特效程序的 `[左, 上, 前]` 是 `[-x, y - 地面高度, -z]`，地面高度用 `motion_ops.ground_y()`）。
  `cand = Candidate(**json.load(open(候选文件)))`，`from animgen.datatypes import Candidate`。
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
  - 高级层：`particle_burst`（多层粒子：闪光、火花、余烬、冲击环、烟雾）、`trail_layers`（三层拖尾 + 火花）、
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
    默认的 `smooth` 0.04 会让手晚到约 2–3 帧：要和命中特效同时到位就写 `"smooth": 0`；`release` 放到停顿结束，不要一碰就松。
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
  （不加 / 用 `ProceduralLayers.bind` 加），比较：`*_planted_slide`（踩实的脚滑了多少，应 ≤ 0.15）、`*_fade_out_slide`（只有会位移的动作有：检查里角色的根不动，淡出时身体被拖回起点；游戏里由 AnimgenPlayer 挪根，不算脚滑）、`*_min_y`（穿地，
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
