# Infinity Elements 动作量产 Agent 系统立项书

Dec 16, 2026 · @Max Huang · 最后更新 Dec 22, 2026

## 项目概述

本项目为 Roblox 游戏 Infinity Elements Incremental 搭一个不训练模型的 agentic 动作生产系统：用现成的人体动作生成模型批量出候选，自动重定向到 Roblox R15 骨架并自动质检，动画师审核通过后上传为 Roblox Animation 资产。运行本仓库的 agent 会话（Claude Code、Codex 或 Antigravity）负责所有判断，同时用 Luau 给动作配上绑定特效和程序化修饰，让一个动作成为完整的“技能”或“展示”。第一期只做人形角色，怪物放到后续。

**游戏现状**（2026-12-16 查看 [Roblox 游戏页](https://www.roblox.com/games/90203655609942/Infinity-Elements-Incremental)）：

| 项目 | 数据 |
| --- | --- |
| 开发方 | BooMooBlox 社区；主程 optiotical，联合负责人兼建模 FallenInTheStar，VFX 与数值 ADAMmrkeks，作曲 zSeerified |
| 类型 | Simulation / Incremental Simulator，服务器容量 12 人 |
| 玩法 | 买升级、刷属性、开晶石（geode）、收集光环（aura）；Update 3 加入糖果活动岛 |
| 热度 | 在线 1 人，访问 499.0K+，收藏 7,098，点赞 4,720 / 点踩 452 |
| 最近更新 | 2026-12-15 |

**为什么做**：团队名单里没有专职动画师，而游戏里需要动作的地方不少：开出稀有晶石时的庆祝动作、光环展示姿态、活动岛 NPC、展示台表情动作（具体需求待和团队确认）。目前游戏在线人数很低，所以这个项目的价值主要在于做出一个可复用的工具，而不是只为这一款游戏的回报。

## 当前进展（2026-12-20）

**结论**：MVP 前 4 步都已跑通（2026-12-19）。第 4 步：3090 上的 Kimodo 按姿势约束生成光环展示动作，34 秒出 4 个候选，重定向到 R15 后通过硬指标；在 Mac 的 Studio 里三种体型截帧评审，c2 排第一（0.78），配好特效后 Masculine 和 Block 两种体型都在 playtest 里播放，marker 偏差 1 帧，锁脚把站立脚滑动从 0.7–1.0 stud 降到 0.07–0.10 stud。下一步是第 5 步。

| 步骤 | 结果 | 详情 |
| --- | --- | --- |
| 第 1 步：跑通流程 | 3 个动作（出拳连击、双手施法、胜利庆祝）各出 3 个候选，完成重定向、Studio 截帧、排序、等人挑 | 见“平台约束”下的第 1 步实测 |
| 第 2 步：硬指标 | 裁剪变速、脚穿地修正、关节翻转检查、官方测试体型；不合格候选不截帧 | 见“第 2 步结果” |
| 第 3 步：特效和程序化修饰 | 施法、庆祝配好特效，marker 触发偏差 ≤ 1 帧；锁脚把淡入时站立脚的滑动从 1.2–1.4 stud 降到 0.15–0.26 stud | 见“第 3 步结果” |
| 一句话出动作 + 批量（2026-12-20，PC 端） | 8 句中文需求由 agent 写成 spec 和变体，PC 上一个进程 134 秒生成 8 个动作 48 个候选，42 个通过硬指标 | 见“一句话出动作和批量生成” |
| 第 5 步：局部修复（2026-12-20） | `animgen repair` 只重生成一段帧，段外逐帧不变（误差 0），接缝无跳变 | 见“局部修复” |
| 一条命令全自动（2026-12-20） | `animgen auto` 状态机 + git 任务队列：Mac 一条命令就能让 PC 生成和修复；新句子“双手蓄力推出冰浪”实测走完生成、自动修复、两轮评审修复、自动选定、写特效交接文件，约 6 分钟，人没跑任何命令 | 见“一条命令全自动” |
| 错误标签 + 自动修复（2026-12-20） | 固定 15 个错误标签，每个对应修复、淘汰或只记录；batch1 硬指标不过的 6 个候选全部 1 轮修好，48 个候选全部通过 | 见“错误标签和自动修复” |
| 第 4 步：接 Kimodo | 光环展示动作（V 字高举）4 个候选，姿势约束全部命中，硬指标通过；Studio 评审 c2 第一，特效同步 ≤ 1 帧，两种体型 playtest 播放正常 | 见“第 4 步结果” |
| 高级特效层（2026-12-20） | 8 个新模板（多层粒子、多层拖尾、动态打光、后期拉起并复原、轮廓光、镜头 FOV 冲击、地面冲击波、持续光环场）+ 5 个按动作节点的配方 + skill 里的特效设计分册；后期和镜头只改本人画面、结束复原，手机自动降级 | 见“高级特效层” |
| 程序化修饰层（2026-12-21） | 脚贴地、看向、手部到位三层在 Roblox 运行时叠到动作上，`bind` 挂到动作轨道。batch1 八个动作加上勾拳，从 idle 淡入淡出时站立脚滑动从 0.3–1.8 stud 降到 0.03–0.23 stud，不增加穿地，跳和踢的抬脚高度不变；手打到目标的距离从 0.50–0.65 降到 0.03 stud | 见“程序化修饰层” |
| 特效自动配 + Mac 整段联调（2026-12-21） | `animgen vfx-auto` 从动作节拍自动选配方写特效草稿；batch1 的 8 个动作全部自动选定、配好特效并导出，marker 偏差 ≤ 1 帧。Mac 上 queue 模式用新句子“向前跨一步，右手猛地打出一记火焰上勾拳”走完生成到特效导出，状态 done，人没跑命令 | 见“特效自动配和 Mac 整段联调” |
| 循环动作自动找接缝（2026-12-21） | spec 写 `loop: true`，自动在生成的长动作里找最顺的一个周期，做成首尾无缝的原地循环，给出自然速度和落脚帧。走路 6 个候选全部找到 1.1–1.23 秒的周期，首尾差 1.7–3.7°，接缝比原动作多出的角加速度 ≤ 2.2°/帧²，按自然速度推着走时站立脚滑 0.08–0.18 stud，全部过硬指标；一句话跑到自动选定和脚步特效。Studio 里角色真的走起来，速度对上并加锁脚时站立脚约 0.02 stud/s。Max 选定降低游戏走路速度来配合。2026-12-22 跑步 6 个里 4 个、待机 6 个全部过硬指标，都跑到自动选定和导出；锁脚测量改成可重复（每次重建动画、跑 3 轮报范围），数字暂定：走路加锁脚站立脚 0.00–0.11 stud/s，跑步 0.01–0.39，轮与轮之间波动大 | 见“循环动作自动找接缝” |
| 自动上传进游戏（2026-12-21） | 找到不需要 API key 的发布路径：Studio 里 `AssetService:CreatePlatformContentAsync` 直接把带 marker 的 KeyframeSequence 发成 Animation 资产，改动后发新版本、ID 不变。`animgen publish`（默认只列计划）、`animgen game-kit`、`animgen grant` 和游戏侧 `AnimgenPlayer` 已写好；火焰上勾拳已发到 Max 个人账号（`rbxassetid://76158330559068`），playtest 里用真实资产 ID 播放，marker 偏差 ≤ 0.5 帧，锁脚 IK 生效、播完清理干净 | 见“自动上传进游戏” |
| 多段描述时间轴（2026-12-22） | Kimodo 原生支持按时间分段写 prompt，`kimodo.segments` 接进生成、局部修复和评审，agent 自己把一句话拆成 2–4 段。直拳、上勾拳 A/B（每组 12 个候选）：分段后双手贴头从 17–33% 降到 0%，上勾拳出手落在出手段从 33% 升到 83%、看图最高分 0.45 → 0.65；直拳要再加出手姿势约束才能打直（看图最高 0.5，像伸手、力度弱）；第 4 版加收招护胸约束后收招都回到胸前，但写转胯反而让出手提前，最高仍 0.5 | 见“多段描述时间轴” |

**今天定下的几件事**

- **第 1 步改用 Mixamo**：Studio 0.751 的 MCP 和 Studio 内的 Assistant 都没有 `generate_animation`，基线生成器接不上。Max 选了先用 Mixamo 现成动作跑通流程、Kimodo 后接。Mixamo 可商用、不用署名，但原始文件不再分发，所以只放本地、不进 git（[Mixamo FAQ](https://helpx.adobe.com/creative-cloud/faq/mixamo-faq.html)）。
- **不调用任何大模型 API**（Max 决定）：写 spec、编排、看图评审、写特效、整理 rubric 都由运行本仓库的 agent 会话自己做，Python 只提供确定性的 `animgen` 命令。说明文件只维护一份（`AGENTS.md`、`.agents/skills/`、`agents/`），同步脚本生成 Claude Code、Codex、Antigravity 各自的格式。目前只在 Claude Code 里实测过。
- **不统计模型和人的一致率**（Max 决定）：要统计就得人逐个复核，人工成本太高。人本来就要从前几名里挑，排序只决定先看哪个。
- **clip 里不做过渡**（Max 决定）：烘焙过渡会占掉 2 秒 clip 的一半。改成由游戏播放时用 `AnimationTrack:Play(fadeTime)` / `Stop(fadeTime)` 和 idle 混合，系统给出建议淡入淡出时间，随导出文件一起交付（[AnimationTrack](https://create.roblox.com/docs/reference/engine/classes/AnimationTrack)）。

**已知限制**

| 限制 | 影响 | 计划 |
| --- | --- | --- |
| 动作来源只有 9 个 Mixamo 动作 | 出拳（0.55）和施法（0.58）没有合格候选，只有庆祝（0.82）达标 | Kimodo 已接通（第 4 步），可以用它重做出拳和施法 |
| R15 没有手指关节 | 出拳时手是张开的，靠动作改不了 | 换手部网格，或接受张手 |
| 编辑模式里 IKControl 不生效、粒子不到 1 秒就消失 | 程序化修饰只能在 playtest 里检查；特效预览要慢放截图 | 已在 `animgen vfx` 里处理 |
| 锁脚（2026-12-21 已重做） | 旧版的左脚没改善、脚陷地 0.1–0.18 stud 都已解决。还剩：动画本身在地上拖着脚走（直拳的弓步，右脚 2.9 stud）只能降到约 1 stud；骨盆下沉只在代码里，没在“地面比站立处低”的场景实测 | 拖脚走的动作交给评审和局部修复；以后加一个坑洼地面的检查 |
| 同一批候选之间差异太小（2026-12-20 已改进） | 第 4 步的 4 个候选高潮姿势几乎一样，Max 在 playtest 里看觉得都差不多。原因是 4 帧全身姿势约束把节奏和姿势都钉死了，4 个样本又用同一句 prompt | spec 加 `kimodo.variants`：3 种说法 × 3 种约束松紧（起始 idle + 高潮帧全身 / 高潮帧只约束双手 / 不加约束），每种自己一个 seed。新加候选差异度量（`tools/diversity.py`）：手轨迹两两平均差从 0.27 升到 0.82 stud，关节平均差从 6.9° 升到 22.3°。代价是生成时间从 34 秒到 89 秒（每种说法要重新加载一次文本编码器），不加约束的 2 个里有 1 个、只约束手的 2 个里有 1 个被关节翻转挡掉 |
| 特效风格和调色板是占位 | 可能和游戏现有 VFX 不一致。2026-12-20 加了高级特效层后，效果强度和颜色更显眼，风格偏差也更明显 | 和 ADAMmrkeks 对齐；元素风格集中在 `Elements.luau`，配方强度集中在 `library/vfx_recipes/`，对齐时只改这两处 |
| 截帧画面偏小、角色全黑 | 4 个候选的高潮姿势被约束成几乎一样，评审只能靠起势和收势区分；细节（仰头、穿模）要裁图近看 | 截帧相机拉近、给 proxy 换浅色或描边 |
| 截帧舞台不干净 | 三个体型的 proxy 停在相距 40 stud 内（Feminine 和 Block 在同一位置），画面边缘会露出别的角色；第一次截帧时 Masculine 首帧外观还没加载（灰白） | proxy 停到镜头外，截帧前等外观加载 |
| 关节翻转阈值 45° 未标定 | 正常出拳单帧也能到 43°，可能误挡 | 拿前 50 个 clip 标定 |
| Codex 和 Antigravity 没实测 | 跨 agent 兼容只是按文档设计 | 装好后各跑一遍第 1 步 |
| `generate_animation` 不可用 | 缺少 Roblox 原生基线 | Studio 每次更新后重测 |

**下一步**：在 Mac 上对 batch1 的 8 个动作跑 Studio 截帧和评审，排名第一的自动选定（Max 2026-12-20：现阶段不考虑人的偏好，流程里不设人工挑选），再按 `animgen-vfx` 配特效。光环展示动作按 Max 选的新一批 r1_c2 重定了特效帧（第 18 / 27 / 40 帧）。之后：让评审结论自动触发局部修复（现在要 agent 手动调用 `animgen repair`），以及 run 数据变大后压缩存储（batch1 的样本数据约 22 MB）。

### 一句话出动作和批量生成（2026-12-20，PC 端）

**结论**：输入只有一句话，中间不需要人写 JSON。agent 按 `animgen-produce-clip` skill 当 planner，把每句需求写成 spec（英文 prompt、时长、3 个变体、约束放在哪几帧），PC 上一个进程批量生成，模型和文本编码器只加载一次。

| 项目 | 结果 | 说明 |
| --- | --- | --- |
| 输入 | 8 句中文：直拳、火球施法、正面受击踉跄、蓄力跳、开稀有晶石欢呼、开晶石失望、挥手、NPC 摊主招手 | spec 在 `library/specs/batch1_*.json`，原句记在 `request` 字段 |
| planner 的判断 | 约束只放在原地站立的帧：约束会把髋钉在原点、腿按直立算，所以受击后退、腾空、下蹲的帧都不约束；受击和跳跃只约束起始 idle（跳跃的 A 变体也约束落地后的结尾），挥手只约束手 | 写进 skill |
| 批量生成 | `kimodo_tools.py batch`：第一个 spec 约 40 秒（含加载），之后每个 6 样本约 10–15 秒，8 个共 134 秒。之前每个变体都要单独起一次 `kimodo_gen`，一个 spec 要 89 秒 | 已有的 run 自动跳过；GPU 用 `flock ~/ml/gpu.lock` 排队 |
| 硬指标 | 48 个候选里 42 个通过，挡掉的 6 个都是关节单帧翻转超过 45°（其中 1 个同时有脚滑提醒） | 每个动作至少 4 个候选进 Studio |
| 候选差异（手轨迹两两平均差） | 受击 1.42、火球 1.17、跳跃 1.02、招手 1.00、欢呼 1.00、直拳 0.79、挥手 0.69、失望 0.28 stud | 失望本来手就动得少，0.28 正常 |
| 草图自查 | 直拳右手出拳后收回护脸；火球双掌前推并定格；跳跃有下蹲、腾空、落地缓冲；方向和左右手都对 | 只靠文字的变体开头常常已经摆好架势，淡入要 0.6 秒，skill 里建议也约束第 0 帧 idle |

### 局部修复（2026-12-20，MVP 第 5 步的第一部分）

`animgen repair <clip> <候选> --frames A B [--prompt "..."]`：用原样本的 npz 把 A–B 以外的帧写成 Kimodo 的 fullbody 约束（修复段两侧各 8 帧全取，更远处每 3 帧取 1 帧），重新生成 3 个样本，再把段外的帧整段换回原样本，按接缝最平滑选一个作为新候选（id 带 `_fix<A>_<B>`，其余样本记在 meta 里）。实现：`scripts/kimodo_repair.py`、`KimodoGenerator.repair`。在光环展示的 r1_c0 上实测：

| 修复段 | 段外误差 | 段内和原样本的平均差 | 接缝角速度（修复后 / 原样本） | 耗时 |
| --- | --- | --- | --- | --- |
| 60–89 帧，原说法 | 0 | 2.0 cm | 2.4–2.6 / 1.3 °/帧 | 33 秒 |
| 30–59 帧，换说法 | 0 | 1.4–1.6 cm | 0.4–1.6 / 0.5–1.3 °/帧 | 24 秒 |
| 20–69 帧，换说法 | 0 | 11–13 cm | 1.0–5.9 / 0.7–2.9 °/帧 | 26 秒 |

接缝跳变都没有超过整段动作自身的 95 分位（3.8–16 °/帧）。**限制**：修复段短于约 50 帧时，模型几乎重出原样，换说法、调高文本权重也一样；要改得明显，就把段放长并换说法，新说法也只是部分被遵循。

### 错误标签和自动修复（2026-12-20，MVP 第 5 步的第二部分）

**结论**：评审和硬指标都只能从一张固定的错误标签表里选标签，每个标签对应一种确定的处理，`animgen` 按表自动修复，最多 3 轮，修不好就淘汰。在 batch1 的 8 个动作上，硬指标不过的 6 个候选（都是关节翻转，其中 1 个另有脚滑提醒）全部在第 1 轮修好，48 个候选全部通过硬指标；每次修复约 27 秒（3090）。做法参考 ArtiMo 的“问题标签 + 修复提示”（[arXiv 2608.20699](https://arxiv.org/pdf/2608.20699)），但不训练，修复动作全靠 Kimodo 的局部重生成。

- **标签表** `library/rubric/error_tags.json`，15 个标签：
  - 修复（9 个）：脚滑、脚穿地、关节翻转、循环接缝、抖动、穿模、关键姿势不到位、重心不稳、僵硬。每个带一句英文修复提示，接在原 prompt 后面。
  - 淘汰（3 个）：动作和描述不符、节奏不对、骨架不是 R15。局部修复救不了，要换说法重出。
  - 只记录（3 个）：开头或结尾离 idle 远、时长不符。由播放时的淡入淡出处理。
- **一轮的流程**：
  1. 把所有修复类标签的帧段合并成一段，不足 50 帧时以问题为中心补到 50 帧（短段模型会重出原样，见上节）。
  2. 用“原 prompt + 修复提示”调 `animgen repair`。
  3. 重新套姿势、跑硬指标，剩下的硬指标标签进入下一轮。
  4. 评审标签只用于第 1 轮，修复后的画面要评审重新看。
- **命令**：
  - `animgen preview ... --autofix` 在出候选后马上修硬指标问题。
  - `animgen autofix <clip>` 在评审写了标签之后修评审发现的问题。修好的候选截帧后加进 preview.json，原候选移到 `eliminated`。日志在 `out/<clip>/autofix.json`。
- **评审格式**：`reviews.json` 每个候选加 `tags`（标签、帧段、一句话），`animgen rank` 会拒绝表外标签。critic skill 已更新。
- **batch1 实测**（seed 0，PC，`config/animgen.pc.toml`）：

| 候选 | 问题 | 修复段 | 结果 |
| --- | --- | --- | --- |
| fireball_cast c2 | 关节翻转 | 0–49 | 1 轮通过 |
| fireball_cast c3 | 关节翻转 | 25–74 | 1 轮通过 |
| geode_rare_cheer c3 | 关节翻转（脚滑是 warn） | 0–49 | 1 轮通过 |
| jump_charged c0 | 关节翻转 | 18–67 | 1 轮通过 |
| wave_hello c2 | 关节翻转 | 0–49 | 1 轮通过 |
| wave_hello c3 | 关节翻转 | 0–49 | 1 轮通过 |

**还没验证的**：评审看图给的标签（穿模、僵硬等）在真实截帧上的修复效果，要等 Mac 上 Studio 截帧评审后跑 `animgen autofix`；修复后的动作在 Studio 里的观感也还没看。

### 一条命令全自动（2026-12-20）

**结论**：一句话进去，agent 写 spec 后只用 `animgen auto start` 和 `animgen auto next` 两条命令推进，生成、修复、截帧、评审、选定、交给特效都自动接上，人不用跑命令、不用挑。Kimodo 的生成和修复通过 git 任务队列交给 PC，Mac 上直接用。在 PC 上模拟 Mac（一份独立克隆，`mode = "queue"`，假 Studio）实测一句新需求“双手蓄力，然后向前推出一道冰浪”：

| 步骤 | 结果 | 耗时 |
| --- | --- | --- |
| `auto start`：经队列生成 6 个候选，1 个关节翻转自动修好，截帧 | 6 个候选全部通过硬指标 | 2 分钟（PC 生成 47 秒，修复 40 秒，其余是 git 往返） |
| 第 1 轮评审 | 给 2 个候选打了标签（重心不稳、姿势不到位） | 评审由 agent 做 |
| `auto next`：按标签修复，只把新候选交给评审 | 重心不稳修好（结尾不再扭身下蹲）；姿势不到位修了 2 轮仍没推出 | 每轮约 1 分钟 |
| `auto next`：自动选定 | 选中 c5（0.80），写 `out/<clip>/selected.json`，状态 needs_vfx | 即时 |

- **状态机** `src/animgen/auto.py`，状态记在 `out/<clip>/auto.json`：
  - needs_review：等评审。
  - needs_vfx：已选定，等特效。
  - done：特效已导出，且导出用的是选定的候选。
  - failed：候选全被淘汰，或最高分低于 0.5。agent 换说法、换 seed 重来，最多 2 次。

  评审按候选累积。修复轮只评审新候选，被淘汰的候选的旧评审保留但不参与排序。如果已经有不带问题标签的候选，分数够、也不低于任何带标签的候选，就直接选它，不再花时间修分数低的。主入口 skill 是 `animgen-auto`。
- **git 任务队列** `src/animgen/jobqueue.py`：
  - 队列放在 GitHub 上单独的 `animgen-queue` 分支，本地检出在 `.animgen-queue/`。
  - Mac 端 Kimodo 设成 `mode = "queue"` 时，缺 run 或修复结果就提交任务并等待。PC 上的 `animgen worker` 处理完后把 json 结果推回，Mac 拷进 `library/kimodo_runs/`。
  - 两台机器之间不需要直连网络。npz 只留在 PC 上，所以修复只能在生成它的那台 PC 上做。
  - 已知限制：worker 中途被杀的任务会一直停在 running，要手动删掉它的 status.json；队列分支只增不减，要定期清理。
- **和特效步骤的接口**：交接文件 `out/<clip>/selected.json`，包括：
  - 选定的候选、分数、评审意见和标签；
  - 建议的淡入淡出时间；
  - 节奏点：蓄力、出手、命中、高点、定格、腾空、落地，各带帧号、关节和强度；
  - 逐帧手速和根高度曲线。

  节奏点由 `src/animgen/tools/beats.py` 用 FK 算手速和根高度得到。在 batch1 上检出的结果符合描述：直拳是蓄力→出拳→命中，蓄力跳是腾空→落地，欢呼是举手高点加定格。特效线程据此写 `animgen vfx-auto`（分支 claude/vfx-auto），草稿计划写好后在 Mac 上用 `animgen vfx` 检查并导出。
- **还没验证的**：
  - 真 Studio 截帧下的评审。这次 PC 上的评审看的是 `scripts/r15_sketch.py` 的线框图。
  - 和 `vfx-auto` 接起来的整段流程，要等两个分支合并后在 Mac 上跑。
  - 冰浪选中的 c5 推掌速度偏慢（手速峰值只有 4–5 stud/s），节奏点里只检出起手。说明出手偏软的候选也能拿高分，评审要更看重力度。


### 特效自动配和 Mac 整段联调（2026-12-21）

**结论**：特效这一步也自动了。`animgen vfx-auto <clip>` 读选定动作的节拍（`selected.json` 的 beats，没有就自己用 FK 测），判断动作类型，按 `library/vfx_recipes/` 的配方写出特效计划草稿；agent 审一遍，在 Mac 上 `animgen vfx` 导出。两条分支合进 `claude/integration-auto-vfx`（未进 main）后，在 Mac 的真 Studio 上跑通了一句话到特效导出的整段流程。

- **规则**：
  - 动作类型分 7 种：出招、跳、欢呼、光环、受击、沮丧、手势，从原句关键词和 category 判断。
  - 每种类型有固定的节拍到配方对应：
    - 蓄力 → windup，出手 → swing 拖尾加 impact，落地 → land；
    - 高点 → peak，受击 → hit_react，沮丧 → deflate（调色压暗），手势 → sparkle（轻量光点）。
    - 新增 4 个配方：land、hit_react、deflate、sparkle，`post_fx` 加了 `mood` 参数。
  - 只有一个最重的节拍；marker 至少间隔 9 帧。拖尾离上一个节点太近时，不单独放 marker，挂到上一个节点上加 delay。
  - 已定稿的计划（没有 `auto` 块）不覆盖，草稿另存 `vfx.auto.json`。
- **batch1 的 8 个动作**：
  - 截帧后，每个 clip 派一个评审子代理排序，第一名自动选定。
  - vfx-auto 出草稿，每个 clip 再派一个子代理审稿定稿，然后在 Studio 里串行导出。8 个全部导出，marker 和动作的最大偏差 1 帧。playtest 里播完后，后期（Bloom 1.00/24/2.00、SunRays 0.010）和 FOV 70 都恢复原值，没有残留特效。
  - 审稿改得最多的有三类：两个 marker 挨得太近、蓄力帧放晚、手势光带把抬手和放手也拖上了。这三类已经改回 vfx-auto，改完后自动草稿和审定稿多数只差 1–5 帧，比如受击 1 对 2、挥手 22 对 21、跳 20/29/42 对 12/28/43。
  - 直拳这条质量低（第一名 0.45）。6 个候选的护架都成了手搭额头。
- **评审更看重出手力度**：rubric 加第 7 条（蓄力 → 加速 → 急停，意图同样清楚时力度强的排前面），`critic_task.md` 里每个候选多一行 FK 参考：手速峰值、出手后有没有急停、有没有蓄力。上勾拳第 1 批里，手速 13 左右但没有急停的两个候选因此被压到后面。
- **Mac 整段联调**（Mac 配置 `[generators.kimodo] mode = "queue"`，PC worker 在跑）：
  - 第 1 次：生成、硬指标修复、截帧、4 轮评审和自动修复全部自动跑完，每个队列任务约 1 分钟。但候选多是双手抱头，状态 failed。最好的 c5_fix11_60（0.55）只带一个“需近看”的标签，而它的修复版越修越差。一句话流水线随后加了退路规则：修复版都比原版低时，回退选带 repair 标签的原版，并标注“需近看”。
  - 第 2 次：改写 prompt 后最高 0.45，仍是 failed。
  - 第 3 次：prompt 改成 punch upward / rising punch，选中 r2_c2（0.72），能看到下蹲蓄力后右臂冲过头顶。vfx-auto 直接从 `selected.json` 的节拍出草稿：蓄力第 11 帧、拖尾第 21 帧、命中第 29 帧。和 FK 核对一致（下沉第 10–16 帧，手第 29–30 帧打到顶），草稿原样采用。导出后 `animgen auto next` 判 done。
  - 经验：Kimodo 对 fist、chin 这类词常生成双手抱头，prompt 要写手臂的运动轨迹。已写进 skill。
- **还没做的**：
  - 选定的上勾拳出手后没有急停，打出的也是张开的手掌（R15 没有手指）。
  - vfx-auto 的规则只在 batch1 和这一句上校过。
  - 集成分支还没开 PR。

### 程序化修饰层（2026-12-21）

**结论**：程序化修饰做成了一个运行时模块 `studio/src/ProceduralLayers.luau`，只用 Roblox 自带的 IKControl 和关节 Transform，没有第三方库，不涉及模型训练、场景或物理。游戏里在播放动作前调用 `ProceduralLayers.bind(track, character, bundle.procedural, {targets = {enemy = ...}})`，三层随动作的淡入淡出生效和收起。在 Mac 的 Studio playtest 里用 batch1 的 8 个动作和上勾拳验证，每个动作都从默认 idle 淡入、结尾淡出回 idle，各跑一遍不加修饰和加修饰做对比。

- **三层**：
  - `foot_plant` 脚贴地：踩实的脚钉在原地；淡入淡出时站姿宽窄不同，脚被拖开超过 0.35 stud 就补一小步（0.14 秒、抬脚 0.18 stud），不再直接滑过去。动画里脚抬高超过 0.15 stud 就松开，所以踮脚、踢腿、跳跃照常。脚不穿地，地面高低不平时脚落在实际地面上，地面比站立处低时骨盆下沉（最多 0.6 stud）。
  - `look_at` 看向：上身到头转向目标，目标偏到身后超过 110° 时自动淡出。
  - `hand_reach` 手部到位：在 marker 定的时间窗里（起拉、到位、开始松、松完）把手拉到目标，比如打中敌人。
  - 层里写的 `target`（`enemy`、`focus`）由游戏运行时传入，没传就跳过这一层；`offset` 只给预览和检查用。
- **旧锁脚失效的三个原因**（都在 playtest 里实测确认）：
  - 任何时候读部件位置，读到的都是上一帧 IK 之后的结果。旧版拿它判断落地和被拖，脚一锁上就再也松不开。改成在 `PreSimulation` 里从 HumanoidRootPart 顺着关节 Transform 正向计算，得到动画本来的脚位置，误差小于 0.002 stud。
  - Position 类型的 IKControl 会按引擎自己的腿模型重解整条腿，即使权重为 0 也会把脚尖压下约 15°、脚底穿地 0.2 stud。改用 Transform 类型，目标旋转取动画本来的旋转；权重为 0 时关掉 Enabled。
  - IKControl 会遵守 Avatar Joint Upgrade 加在关节上的 BallSocketConstraint 限制（脚踝 10°、髋 40°）。生成的动作常超出这些限制，目标只要偏一点，求解器就把关节夹回限制内，脚整体掉下 0.2–0.35 stud。手脚 IK 生效时临时关掉这条链的限制，误差降到 0.001 stud 以下；权重回到 0、动作结束或角色死亡时恢复原值，不影响布娃娃。看向不关，转头转腰本来就该有限度。
- **对比结果**（Masculine 体型；滑动是脚底离地 0.1 stud 以内时的水平移动，和第 3 步同一口径）：

| 动作 | 站立脚滑动，左 / 右（stud） | 穿地 | 其他 |
| --- | --- | --- | --- |
| 火球施法 | 0.97 / 1.52 → 0.08 / 0.20 | 不增加 | 补了 4 步 |
| 晶石失望 | 0.68 / 1.68 → 0.06 / 0.22 | 不增加 | |
| 稀有晶石欢呼 | 1.64 / 1.77 → 0.23 / 0.21 | 原来 -0.21 / -0.13，现在 -0.01 / -0.03 | |
| 正面受击 | 0.43 / 1.39 → 0.09 / 0.22 | 不增加 | 后退的抬脚高度不变 |
| 蓄力跳 | 1.23 / 1.49 → 0.15 / 0.21 | 原来 -0.12 / -0.17，现在 -0.05 / -0.16（落地那帧动画本身就穿） | 离地 2.2 / 1.7 stud 不变 |
| NPC 招手 / 挥手 | 0.97 / 1.38 → 0.08 / 0.14；0.98 / 1.39 → 0.14 / 0.17 | 不增加 | |
| 直拳 | 0.31 / 2.89 → 0.03 / 0.97 | 不增加 | 右脚是源动作里拖着地走的弓步，只能减一部分；加 `hand_reach` 后手到目标 0.65 → 0.03 stud |
| 火焰上勾拳（三层全开） | 1.37 / 1.58 → 0.14 / 0.16 | 不增加 | 目标放在左前方 45°，头朝目标的点积 0.57 → 0.88；手到目标 0.50 → 0.03 stud |

  - 体型：上勾拳在 Feminine 和 Block 上也一样（1.18 / 1.44 → 0.10 / 0.18，1.13 / 1.64 → 0.21 / 0.15）。
  - 不平地面：右脚下垫 0.4 stud 台阶（`animgen vfx --playtest --ground step`），不加修饰时右脚整个陷在台阶里（-0.43），加了以后右脚落在台阶面上（0.00），整段两只脚都不滑。
  - 代价：补步时脚会离地 0.17 stud 左右，所以“最高离地”比不加时高一点；稀有晶石欢呼这类原本就站得稳的动作，补步带来 0.1 stud 左右的移动。
- **跑步实测**（2026-12-22，`library/specs/loop_run.json`，普通跑 / 慢跑 / 冲刺 × 2，PC 生成 56 秒）：

| 候选 | 说法 | 周期 | 首尾差 | 接缝多出的角加速度 | 自然速度 | 硬指标 | 评审 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| c4（选定） | 冲刺 | 0.77 s | 4.6° | 2.4°/帧² | 7.55 stud/s | 通过 | 0.80，步幅最大、有腾空段 |
| c5 | 冲刺 | 0.77 s | 4.7° | 2.2 | 8.23 | 通过 | 0.78 |
| c2 | 慢跑 | 0.70 s | 4.6° | 0.9 | 7.81 | 通过 | 0.76，接缝最顺但速度感弱 |
| c0 | 普通跑 | 0.73 s | 3.7° | 1.1 | 7.66 | 通过 | 0.72，步幅偏小 |
| c1 | 普通跑 | 0.73 s | 10.7° | 7.2 | 7.75 | `loop_seam` | 淘汰 |
| c3 | 慢跑 | 0.77 s | 8.1° | 3.1 | 8.32 | `loop_seam` | 淘汰 |

  6 秒的跑步里只有约 3 秒是匀速段，一圈只有 21–23 帧，可选的切点比走路少，首尾差普遍比走路大（3.7–4.7° 对 1.7–3.7°）。c1、c3 的自动局部修复没跑：Mac 的默认配置没开队列模式，修复只读现成结果（`config/animgen.toml` 里 `mode = "queue"` 是注释掉的）。
- **跑步在 Studio 里的锁脚**（选定的 c4，Masculine，口径同走路；**这张表的口径对跑步不对，数字作废，见下面的更正**）：

| 情况 | 实际速度 | 不加修饰：站立脚速度（左 / 右） | 加 foot_plant | 踩实时间占比（加修饰） | 补步 |
| --- | --- | --- | --- | --- | --- |
| WalkSpeed = 自然速度 7.55，原速播放 | 6.63 stud/s | 1.37 / 1.60 stud/s | 0.65 / 0.42 | 23% / 25% | 3 秒 1 步 |
| WalkSpeed 16，播放加快 2.1 倍 | 14.1 | 2.8 / 3.2 | 2.0 / 1.25 | 8% / 11% | 8 |
| WalkSpeed 16，没调播放速度 | 12.8 | 6.5 / 5.4 | 7.0 / 5.9 | 1% / 2% | 1 |

  - 当时的解读（实际速度只有设定的 88%、着地太短锁不上）只对了后一半，见下。
  - 加测了 `matched_actual`（`locomotion_check` 新情况：每帧按角色实际水平速度 / 自然速度调播放速度，导出说明推荐游戏这么做），没有改善，所以不是速度没对上。
  - **口径问题（2026-12-22 更正）**：“站立脚速度”取每只脚最慢 30% 帧的平均，但跑步一只脚只有约 17% 的时间着地（Kimodo 触地标记，c4 每只脚 23 帧里 4 帧），30% 会把摆腿的帧算进去。上面表里的跑步数字和 `matched_actual` 的 0.7–1.5 stud/s 都被放大了，作废。现在取的比例跟着动作的触地占比走（`0.8 × 触地占比`，限制在 8%–30%）。
  - **可重复测量（2026-12-22，`animgen loco-check <clip> --repeats 3`）**：每次先按选定候选重建 KeyframeSequence，在一个 playtest 里跑 3 轮（每轮重新克隆角色、空跑一遍再记），每轮不加 / 加 `foot_plant` 各一遍；报各轮的值，原始采样存在 `out/<clip>/locomotion/<时间>/`，可以 `--recompute` 换口径离线重算。每轮记诊断：物理帧率（三轮都约 60）、place、关键帧数、起点附近的部件（只有 Baseplate）。Masculine，速度对上、原速播放：

| 动作（口径） | 实际速度 | 不加修饰：站立脚速度，3 轮（左 / 右） | 加 foot_plant，3 轮（左 / 右） | 踩实时间占比（加修饰） | 补步 |
| --- | --- | --- | --- | --- | --- |
| 走路 c3（14%） | 3.0–3.3 stud/s | 0.29–0.40 / 0.22–0.28 | **0.00–0.09 / 0.00–0.11** | 48–54% | 8–11 |
| 走路 c3（30%） | 同上 | 0.58–0.75 / 0.51–0.52 | 0.01–0.18 / 0.01–0.23 | 同上 | 同上 |
| 跑步 c4（14%） | 6.0–6.7 | 0.64–0.89 / 0.52–1.08 | **0.15–0.39 / 0.01–0.30** | 18–24% | 2–3 |

  - **数字都是暂定的**：同一条动作、同一设置，三轮之间加修饰的值能差 10 倍以上（走路 0.01 到 0.2），单次测量不能当结论。12-21 走路的 0.018 / 0.014 落在这个范围的低端。
  - 12-22 那次走路加修饰后踩实只有 16%–21%（这次三轮都在 48%–54%），离线排查到的差别：不加修饰的结果和这次接近，脚的高度范围完全一样，所以动画没变；`ProceduralLayers` 代码也没改过。那次是直接用 Studio 里现成的 KeyframeSequence，没有重建；Max 重开过 Studio，那份可能不是当时的版本。没能直接证实，但从这次起每次测量都先重建，那种情况没再出现。
  - 同口径比较：走路加 `foot_plant` 后站立脚基本踩实，跑步还剩约 0.1–0.4 stud/s、踩实约 20%，3 秒补 2–3 步。跑步确实比走路差，但没有之前报的那么严重。
  - 离线钉脚（`conform.loop.pin_feet`，2026-12-22，默认关）：按 Kimodo 触地标记，把每个触地段的脚踝在世界里钉在一点，两段 IK 只改大腿、小腿，脚保持原朝向，根和上身不动。离线指标上世界里的站立段脚滑降到约 1/10；但跑步本身每次着地只滑 0.02–0.03 stud，收益小；走路的膝盖单帧变化从约 14° 增到最多 20°，6 个里 2 个接缝变差（多出 8.1、14.6°/帧²）。所以先不开。
  - 下一步：跑步踩实时间只有约 20%（着地约 0.13 秒），可以试放宽 `foot_plant` 在跑步时的触发条件，用 `loco-check --repeats` 看多轮范围有没有整体下移。
- **待机实测**（2026-12-22，`library/specs/loop_idle.json`，呼吸 / 重心转换 / 看手 × 2，第 0 帧放 idle 姿势）：6 个全部过接缝检查，周期 1.5–3.5 秒，首尾差 0.3–1.4°，接缝多出的角加速度 ≤ 0.6°/帧²。按整圈动得最多的关节评审：选定 c3（重心转换，手和上臂起伏 13–18°，0.78），其次 c5（看手，头转 11°，周期 3.5 秒重复感最弱，0.76）；c1、c4 只动 1.3°，报 `stiff` 淘汰。待机不放特效 marker，加 `foot_plant` 后脚在 playtest 里滑 0.04–0.13 stud（这个数包含从默认 idle 淡入时的移动，只作参考）。
- **接进流水线**：
  - `animgen vfx --playtest` 改用 `bind` 检查，多报几项：踩实脚滑动、去掉开头 0.15 秒的最低离地高度、最高离地（确认没把踢腿锁死）、手离目标最近距离、补了几步。
  - `vfx.json` 的 `procedural` 有参数校验（层名、参数名、时间窗里的 marker 和帧号、目标）。
  - `vfx-auto` 起草时自动写：都有 `foot_plant`；出招类加 `look_at enemy` 和出手那只手的 `hand_reach enemy`，时间窗是命中帧前 8 帧到后 8 帧；手势类加 `look_at focus`。上勾拳、直拳、招手、挥手四个已定稿计划也补上了这些层。
  - 导出的 `<clip>.vfx.luau` 开头写了 `bind` 的用法。
- **还没做的**：
  - 骨盆下沉只在代码里，没测“地面比站立处低”的场景；也没在坑洼地形、斜坡上测。
  - 只测了升级后的 AnimationConstraint 关节。老的 Motor6D 关节代码里有分支，但没测。
  - 游戏里角色在移动时的锁脚：2026-12-21 测了直线匀速走路（见“循环动作自动找接缝”），速度对上时站立脚约 0.02 stud/s；2026-12-22 改成可重复测量（3 轮报范围，暂定）：走路加锁脚 0.00–0.11 stud/s，跑步 0.01–0.39；转弯和变速没测。
  - 多人时由每个客户端各自给看得见的角色挂修饰，没实测性能。

### 循环动作自动找接缝（2026-12-21）

**结论**：走、跑、待机这类循环动作也能一句话生成。做法参考 Altercode Text To Anim 的“自动检测循环周期”（[UE 论坛](https://forums.unrealengine.com/t/altercode-text-to-anim-local-ai-text-to-animation/2838544)）和 Motion Graphs 用一小段窗口比较姿势找过渡点的做法（[Kovar et al. 2002](https://research.cs.wisc.edu/graphics/Papers/Gleicher/Mocap/mograph.pdf)），不训练模型：让 Kimodo 出 6 秒的长动作，在里面找首尾最接上的一段切出来。实现在 `src/animgen/tools/loop.py`，spec 写 `"loop": true` 后 `conform` 自动走这条路，`animgen auto` 的状态和命令都不变。

- **找周期**：对所有长度在 `[min_s, max_s]` 内的首尾帧对 (a, b)，比较 a、b 前后各 3 帧的关节旋转（平均值加上差得最多的那个关节）、根高度和根水平速度，取代价最小的。开头 0.6 秒（从站立起步）和结尾 0.2 秒跳过。
- **做成循环**：切出 a..b，第 b 帧相对第 a 帧的残差按时间线性摊到整段，最后补一帧和第 0 帧完全相同，Roblox 循环播放时首尾无跳变。默认原地：去掉根的匀速水平平移，记成“自然速度”（stud/s），游戏里由 Humanoid 推着走，按 `当前速度 / 自然速度` 调播放速度。
- **实测中发现并处理的问题**：
  - 生成的长动作整体上下漂：走 6 秒根高度漂了将近 1 stud，切出来的周期整段悬空或陷地。改成整段平移根高度，让站立脚放平时贴地。
  - R15 的脚是一整块、没有脚趾关节：照搬源骨架的脚部旋转，脚跟着地和蹬地时脚跟角或脚尖角会插进地里 0.1–0.23 stud。新加 `foot_roll_clamp`：逐帧把穿地的脚往“放平”方向转到正好贴地，转多少做了时间平滑，不会在着地那一帧折一下。
  - 走路常常正好在脚跟落地那一帧最顺，而落地那一帧脚本来就有 10° 以上的角加速度，只看接缝的绝对值会误判。接缝指标改成“比原动作在切点多出的角加速度”。
  - （2026-12-22，跑步）Kimodo 的跑步是“起步加速、匀速、最后一秒减速停下”。停下那段首尾也对得上（几乎不动），6 个候选里有 3 个被切成了原地踏步（自然速度 0.05–0.33 stud/s）。找周期时加了速度筛选：走跑的周期平均速度和首尾两帧的速度都要到巡航速度（1 秒平滑速度的 80 百分位）的 75%；待机不筛。
  - （2026-12-22，跑步）跑步摆腿时脚尖几乎朝下，`foot_roll_clamp` 按脚尖的水平投影定“放平”的朝向，朝向会乱跳，接缝处脚抽一下（多出 6.6–8.2°/帧²）。朝向改成脚尖投影和右轴推出的前方相加，走路的接缝也从 ≤ 2.2 降到 ≤ 1.7°/帧²。
  - （2026-12-22，待机）有 2 个待机候选整圈动得最多的关节只转了 1.3°，首尾当然对得上，但放进游戏像雕像。新加 warn：周期里动得最多的关节转不到 `loop_min_motion_deg`（3°）报 `stiff`。
- **硬指标**（循环部分）：找到的周期首尾差 > `loop_seam_tol`（0.1 rad）、接缝多出的角加速度 > `loop_seam_jerk_deg`（6°/帧²）报 `loop_seam`；把去掉的匀速平移加回来（等于游戏里按自然速度推着走），站立段里脚在世界里滑 > `loop_foot_slide_tol`（0.2 stud）报 `foot_slide`，站立段用 Kimodo 自带的触地标记（R15 的脚太长，摆动腿脚尖也几乎擦地，按几何高度判断不准）；方向偏离正前方 > 20° 报 warn。
- **走路实测**（`library/specs/loop_walk.json`，3 种说法 × 2，seed 0，PC 生成 45 秒；找周期每个候选约 0.1 秒）：

| 候选 | 周期 | 首尾差 | 接缝多出的角加速度 | 自然速度 | 站立脚滑（按自然速度推着走） | 评审 |
| --- | --- | --- | --- | --- | --- | --- |
| c3（选定） | 1.17 s | 2.2° | 1.5°/帧² | 3.72 stud/s | ≤ 0.11 stud | 0.82，步幅大、手脚反向摆动清楚 |
| c0 | 1.10 s | 2.5° | 1.7 | 3.56 | ≤ 0.16 | 0.80 |
| c4 | 1.10 s | 1.8° | 0.8 | 3.77 | ≤ 0.09 | 0.78 |
| c1 | 1.23 s | 3.7° | 2.2 | 3.22 | ≤ 0.18 | 0.74，偏散步 |
| c2 | 1.17 s | 1.7° | 2.0 | 3.40 | ≤ 0.12 | 0.62，前臂端在胸前 |
| c5 | 1.10 s | 3.1° | 1.0 | 4.13 | ≤ 0.16 | 0.60，小碎步 |

  原地化之前，同样的站立段里脚相对身体滑 0.8–2.0 stud，这是正常的“跑步机”效果，加回自然速度后降到 0.2 stud 以内，说明按自然速度推着走时脚基本踩实。
- **自然速度只有 3.2–4.1 stud/s**：Kimodo 按真人步速（约 1.3 m/s）走，换算到 R15 约 3.7 stud/s；Roblox 默认 WalkSpeed 是 16，保持 16 就要把播放加快约 4.3 倍，步子很碎。**Max 2026-12-21 选定：降低游戏里的走路速度，贴近动作的自然速度**，不改生成快走、慢跑。社区普遍做法也是按 `速度 / 制作时的速度` 调播放速度（[DevForum](https://devforum.roblox.com/t/animation-speed-changes-according-to-humanoid-walkspeed/847421)）。
- **Studio 里移动中的锁脚**（`animgen vfx loop_walk --playtest`，Masculine，选定的 c3，测试角色真的用 Humanoid:Move 往前走 3 秒，每种情况不加 / 加 `foot_plant` 各一遍）。口径：每只脚最慢 30% 帧的世界水平速度（踩实时应接近 0），和速度低于 1 stud/s 的时间占比：

| 情况 | 实际速度 | 不加修饰：站立脚速度（左 / 右） | 加 foot_plant | 踩实时间占比（加修饰） | 补步 |
| --- | --- | --- | --- | --- | --- |
| WalkSpeed = 自然速度 3.72，原速播放（Max 选的方案） | 3.28 stud/s | 0.88 / 0.67 stud/s | **0.018 / 0.014** | 53% / 47% | 3 秒 9 步 |
| WalkSpeed 16，播放加快 4.3 倍 | 14.1 | 3.5 / 2.6 | 1.2 / 1.1 | 14% / 16% | 3 秒 20 步 |
| WalkSpeed 16，没调播放速度 | 14.1 | 10.9 / 10.9 | 8.3 / 7.1 | 4% / 4% | 2 |

  - 速度对上时加 `foot_plant`，站立脚基本钉死（约 0.02 stud/s），踩实时间约一半，和走路的支撑相一致；不穿地（最低 -0.02 stud）、抬脚高度不变（最高 0.14–0.17 stud）。
  - 不加修饰也有 0.7–0.9 stud/s 的滑动，主要原因是 **WalkSpeed 3.72 时角色实际只走 3.28 stud/s**（Humanoid 达不到设定速度）。所以游戏调播放速度时要用实际速度（`Humanoid.Running` 的 speed 或根的水平速度），不要用 WalkSpeed；导出文件的说明已改。
  - WalkSpeed 16 加快 4.3 倍时，锁脚能把滑动降到约 1/3，但踩实只剩 15% 左右、3 秒补 20 步，看起来会碎步乱跳，印证了降低走路速度的选择。忘了调播放速度时锁脚救不回来。
  - 克隆的测试角色第一次放下会摔倒，检查里先空跑一遍再记录。
- **接进流水线**：
  - 截帧：循环动作从正侧面拍，6 帧均匀取在一圈里；`critic_task.md` 多一行循环信息；新 rubric `library/rubric/locomotion.md`、`idle.md`。
  - `selected.json` 多一个 `loop` 块（周期、自然速度、方向、落脚帧），不再找出招节拍。
  - `vfx-auto`：走跑在每个落脚帧放 `step_L` / `step_R` marker，配新配方 `footstep`（脚下几粒元素火花 + 脚步声挂点，asset 留空由游戏按地面材质填）；待机不放 marker；程序化只加 `foot_plant`。
  - KeyframeSequence 按循环设 `Loop = true`、优先级 Movement（待机 Idle）；导出的 `<clip>.vfx.luau` 带 `loop.natural_speed` 和用法说明。
  - 局部修复的帧号现在会换算回原样本（`autofix.to_source_frames`）：循环只取了原样本的一段，裁剪和变速的普通动作也一样，之前修复段会差几帧。
  - `animgen vfx --playtest` 对走跑循环改成让测试角色真的走起来量锁脚（`locomotion_check`）：速度对上、WalkSpeed 16 并按比例加快播放、WalkSpeed 16 但没调播放速度三种情况，各跑不加 / 加 `foot_plant` 两遍。
- **还没做的**：
  - 锁脚测量轮与轮之间波动大（同一设置差 10 倍），比较改动要看多轮的范围；跑步踩实约 20%，放宽 `foot_plant` 触发条件可以试，但要用 `loco-check` 多轮对比。离线钉脚已做但默认关。
  - 移动中的锁脚只测了 Masculine 和直线匀速；转弯、加减速、坡地和其它体型还没测。
  - 起步、停步和走跑之间的过渡不在 clip 里，靠游戏的淡入淡出（Animate 脚本的做法）；转弯时的倾斜没做。

### 自动上传进游戏（2026-12-21）

**结论**：发布不需要 API key，也不用人点 Save to Roblox。在开着的 Studio 里通过 StudioMCP 的 `execute_luau` 调 `AssetService:CreatePlatformContentAsync(kfs, Enum.AssetType.Animation, opts)`，直接把搭好的 KeyframeSequence（带 KeyframeMarker）发布成 Animation 资产，返回 `rbxassetid://<id>&version=<n>`（[AssetService](https://create.roblox.com/docs/reference/engine/classes/AssetService)）。同一个动作改了以后用 `UpdateTarget` 发新版本，资产 ID 不变，游戏里不用改引用。代码和游戏侧接线已写好并在 playtest 里验证；2026-12-21 第一次真上传完成：火焰上勾拳发到 Max 个人账号，在 playtest 里用真实资产 ID 播放正常。

- **三条路径对比**：

| 路径 | 认证和权限 | 能否全自动 | 结论 |
| --- | --- | --- | --- |
| Studio 里 `CreatePlatformContentAsync`（MCP 调用） | Studio 登录的账号；MCP 调用受 Assistant 权限里的 Open Cloud `asset:write` 控制（默认的 Balanced 预设包含）；资产所有者用 `CreatorId` + `CreatorType` 指定用户或群组 | 能，要开着 Studio。2026-12-21 在 Studio 0.751 上确认这个方法存在、选项会校验（故意传错键得到 `InvalidArgument`，没有上传） | **主路径**。上传的是 Studio 自己序列化的对象，避开了 Open Cloud 对“Studio 外编辑过的 .rbxm 可能传不上或不能播”的警告 |
| Open Cloud Assets API（`POST /assets/v1/assets`，assetType Animation） | API key，scope `asset:read`、`asset:write`；`creationContext.creator` 填 userId 或 groupId | 能，不需要 Studio | 备用。只收 .rbxm / .rbxmx，官方注明 Studio 外编辑过的文件可能失败，Animation 也不支持用这个接口更新内容（[Assets 使用指南](https://create.roblox.com/docs/cloud/guides/usage-assets)）。我们没有在 Studio 外写 .rbxm 的工具，不走这条 |
| `Plugin:SaveSelectedToRoblox` | 弹出发布对话框，要人点 | 不能 | 只适合人工发布，不用 |

  - 另一个无 Studio 的选项：Open Cloud Luau Execution 任务里也能调 `CreatePlatformContentAsync`（要 `CreatorId`，任务用自己的凭据），但要先有一个已发布的 place，以后需要放到服务器上无人值守时再考虑。
- **资产归属（决定性约束）**：动画只能在同一个所有者的游戏里直接播放；游戏在群组名下，动画就要发到群组名下，否则要给游戏单独授权（[转移动画](https://create.roblox.com/docs/projects/transfer-animations)，[资产权限](https://create.roblox.com/docs/projects/assets/privacy)）。授权可以在 Creator Dashboard 的资产 Permissions 页面加 Universe ID，也可以用 Open Cloud 的 `PATCH /asset-permissions-api/v1/assets/permissions`（scope `asset-permissions:write`，Animation 支持 Universe / User / Group 的 Use 授权，每次最多 50 个），授权后不能撤回。DevForum 上有群组动画在群组其他游戏里加载失败、要逐个授权的报告（[讨论](https://devforum.roblox.com/t/group-animations-no-longer-automatically-accessible-across-group-experiences-causing-critical-production-failures/4079089)），所以最稳的是直接发到游戏所有者名下。
- **做了什么**：
  - `animgen publish <clip>... [--creator user:ID|group:ID] [--upload]`：读 `animgen vfx` 的导出，在 Studio 里搭带 marker 的 KeyframeSequence 后发布。默认只列计划（新发、发新版本、没变跳过），加 `--upload` 才真的上传。内容指纹没变就跳过；已发布的动作不能换所有者。发布记录写在 `library/published/animations.json`（资产 ID、版本、所有者、候选、指纹、特效计划），每发一个写一次。
  - `animgen game-kit`：生成 `out/game_kit/Animgen/`，游戏里整个放到 ReplicatedStorage：`AnimgenAnimations`（clip 名 → 资产 ID、淡入淡出、marker、特效、程序化修饰）、`AnimgenPlayer`、`VfxRuntime`、`ProceduralLayers`、`FxKit`、`Elements` 和特效模板。
  - `studio/src/AnimgenPlayer.luau`：游戏里一行 `player:play(character, clip, {targets = {enemy = ...}, aura = {element = "fire"}})`，内部依次加载动画、`VfxRuntime.bind`、`ProceduralLayers.bind`（先 bind 再 Play）、按建议淡入时间播放，停止时断开特效连接。
  - `animgen grant <clip>... --universe ID [--upload]`：动画和游戏不同所有者时，走 Asset Permissions API 给游戏授权 Use。API key 由 Max 自己设在环境变量 `ROBLOX_OPEN_CLOUD_KEY`，不经过聊天。这条没实测。
  - `animgen vfx` 导出时多写一份 `<clip>.bundle.json`；老的导出没有它时，publish 按 `vfx.json` 重建。
- **验证（不上传）**：在测试 place 的 playtest 服务器上装好 game kit，把 `animationId` 换成临时 ID，用 `AnimgenPlayer` 在 Masculine 体型上播放火焰上勾拳：三个 marker 在第 11 / 21.5 / 29.5 帧触发（计划 11 / 21 / 29），播放中 2 个锁脚 IKControl 生效，播完 IK 和特效实例都清理干净。假数据测试覆盖了只列计划、内容不变跳过、改 marker 发新版本、不能换所有者、game kit 内容和授权请求。
- **还没做的**：
  - **第一次真上传（2026-12-21，已完成）**：Max 定了发到个人账号、先只传火焰上勾拳。第一次在未发布的测试 place 里调用被拒（`NotAllowed / Declined`，缺 `asset:write`），而且未发布的 place 不能设 MCP 权限（设置页提示先 Save to Roblox）。Max 把测试 place 存成个人名下的私有 experience“auto test”（PlaceId 73307446451168，已加进 `allowed_place_ids`），开了 `asset:write` 后重跑：`IE_auto2_fire_uppercut` 发布成 `rbxassetid://76158330559068`（v1），记录在 `library/published/animations.json`。在 auto test 的 playtest 里用 game kit 加载这个真实资产 ID 播放：marker 照样在第 11 / 21.5 / 29.5 帧触发，说明 KeyframeMarker 随资产一起上传；锁脚 IK 生效、播完清理干净。
  - 经验：MCP 发布资产的前提是 place 已经存到 Roblox，并在这个 experience 的 Assistant 权限里开 Publish & manage assets。测试 experience 和正式游戏分开，权限只开在测试 experience 上。
  - 上传后在真实游戏里播放：资产 ID 在线上加载、marker 触发、多人下的表现。
  - 新上传的动画要过 Roblox 审核，审核期间能否立即在游戏里播放没测。

### 多段描述时间轴（2026-12-22）

**结论**：Kimodo 原生支持多段 prompt 时间轴，不用自己分段生成再接缝。spec 里写 `kimodo.segments`，由 agent 从一句话自动拆段，人不用写。分段能解决“双手抱头”，也让上勾拳的节奏变准：出手落在出手段的比例从 33% 升到 83%，看图最高分从 0.45 升到 0.65。直拳单靠分段仍打不直，要在出手段加姿势约束；带 fist、chin、guard 的拳击说法分段后照样出捂脸。

- **Kimodo 怎么做的**（读源码 [kimodo_model.py](https://github.com/nv-tlabs/kimodo/blob/main/kimodo/model/kimodo_model.py) 的 `_multiprompt`，文档见 [CLI](https://research.nvidia.com/labs/sil/projects/kimodo/docs/user_guide/cli.html) 和 [API](https://research.nvidia.com/labs/sil/projects/kimodo/docs/api_reference/model.html)）：
  - `model(prompts=[...], num_frames=[...], multi_prompt=True, num_transition_frames=5)`，每段单独做一次扩散生成；
  - 从第 2 段起，每段前 5 帧用上一段末尾 5 帧做全身和手脚约束，再线性混合，所以段间是连续的；
  - 总长是各段之和；姿势约束的帧号是整段的全局帧号，按段裁剪后交给各段；
  - 代码 Apache-2.0，SOMA 权重 NVIDIA Open Model License，可以商用（[README](https://github.com/nv-tlabs/kimodo)、[模型卡](https://huggingface.co/nvidia/Kimodo-SOMA-RP-v1.2)）。几个 UE 插件的时间轴功能也是包装这个接口。
- **踩到的上游 bug**：约束只放在第 0 帧时，后面几段裁剪出来是 0 帧的空约束，Kimodo 建条件时 reshape 报错。`scripts/kimodo_tools.py` 在建条件和每段后处理前把空约束去掉。另外源码里 `num_frames` 给整数、`num_samples` 不给的分支也有 bug，我们总是传列表和整数。
- **接进流水线**：
  - spec 写 `kimodo.segments: [{label, duration, prompt}]`，variant 也可以各自写分段或一句话。`tools/timeline.py` 校验：每段至少 0.3 秒，总长等于 `frames / fps`、不超过 10 秒。
  - 局部修复：源样本是分段生成的、又没给新说法时，修复也按原来的分段生成。
  - 评审任务（`critic_task.md`）每个候选多三行 FK 参考：分段和手速峰落在哪段；双手贴头的帧占比；每只手肩高最远前伸和最高上举。`selected.json` 带上段界，特效可以按段对齐。
  - skill：出招、连招、蓄力后释放这类有先后阶段的动作由 agent 拆段；待机、循环、单一姿态的展示仍用一句话。
- **A/B 实验**（`library/specs/ms_*`，每组 3 种说法 × 2 个样本 × 2 个 seed = 12 个候选，第 0 帧都约束 idle）：一句话组把同样三段内容用 then 连成一句；三种说法里 b_boxing 故意用 fist、chin、guard。分段组做了三版：第 1 版出手段 0.4–0.5 秒，第 2 版拉长到 0.8–0.9 秒，第 3 版（只做直拳）再在出手段第 33 帧加右臂前伸的姿势约束、去掉 b_boxing。

| 指标（FK 算，12 个候选） | 直拳 一句话 | 直拳 分段 v1 | 直拳 分段 v2 | 直拳 v2 + 姿势约束 | 上勾拳 一句话 | 上勾拳 分段 v1 | 上勾拳 分段 v2 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 双手贴头（≥10% 帧） | 33% | 0% | 0% | 0% | 17% | 0% | 0% |
| 手速峰落在出手段 | 25% | 25% | 50% | 50% | 33% | 50% | 83% |
| 出手的是右手 | 92% | 33% | 67% | 83% | 100% | 83% | 100% |
| 手速峰均值（stud/s） | 11.5 | 7.9 | 8.0 | 8.8 | 11.6 | 7.1 | 11.3 |
| 右手肩高打直（前伸 ≥ 1.5 stud） | 42% | 42% | 25% | 67% | — | — | — |
| 右手高过头中心 0.8 stud | — | — | — | — | 8% | 0% | 17% |
| 硬指标通过 | 92% | 92% | 92% | 100% | 92% | 92% | 75% |

- **看图评审**（Mac Studio 截帧，seed 0 的 6 个候选，三种体型）：
  - 一句话组：直拳最高 0.35，上勾拳最高 0.45。12 个里 3 个双手抱头，4 个一只手停在额头或脸侧（像敬礼、挠头），没有一个能看出伸直的直拳；上勾拳有一个在挥手。
  - 分段 v2 上勾拳：c1（0.65）先屈膝下沉，再右臂从下往上冲过头顶，c0（0.6）类似但幅度小；b_boxing 那个仍是手到下巴。
  - 分段直拳：v1 里 c_body 说法出了一个右臂在肩高伸直的候选（0.55）；v2 多数是双手举到脸旁，FK 测双手离头中心 1.2–1.6 stud，没贴头但看上去仍像护脸。
- **两个顺带发现**：
  - **出手段要写长**：第 2 段起每段前 5 帧被过渡约束占掉，0.4 秒的出手段只剩 7 帧能动，手速峰多半落在蓄力段。出手段写 0.7–0.9 秒，已写进 skill。
  - **联系表会漏掉出拳那一瞬**：每行只取 6 帧（2 秒动作每 0.4 秒一帧），直拳伸直常常只有 0.1–0.2 秒，正好落在两帧之间。比如一句话组直拳 c4 在第 28 帧右手前伸到 2.5 stud（手臂伸直再加上身前倾），联系表的第 24、35 帧上都看不到，看图时被我当成了“手停在额头”。所以评审任务加了“手的极限位置”这行 FK 参考；以后出招类可以在手速峰那一帧额外截一张。
- **直拳 v2 + 姿势约束的看图结果**（seed 0 的 6 个候选，每个体型截 12 帧，确保截到伸直那一帧）：
  - c_body 说法的 3 个（c3、c4、c5）在约束帧附近（第 21–24 帧）右臂确实在胸肩高向前打直，最高 0.5。但看上去更像“伸手够东西”：手是张开的，没有转胯，伸直后马上弯臂，双手又举到脸前。
  - a_traj 说法的 3 个没打出来，双手停在脸前（0.25–0.3）。
  - 结论：分段加出手姿势约束能让直拳打直，但力度和收招都不够，还达不到 0.7 的自动选定线。下一步可以试两件事：收招段也加一个回到护胸的姿势约束，压住双手回到脸前；或者把出手段说法换成带转胯的写法。
- **直拳第 4 版：转胯说法 + 收招护胸约束**（`library/specs/ms_punch_straight_seg4.json`，2026-12-22）：在第 3 版基础上，收招段第 46 帧加一个双手在胸前的护架姿势约束；出手段说法改成“先把胯转开、再猛转胯和肩把右臂打直、急停”，和 c_body 说法对照。3 种组合 × 2 个样本 × 2 个 seed = 12 个候选。
  - FK：硬指标 12/12 通过；收招段双手停在脸前（≥30% 帧）从第 3 版的 4/12 降到 0/12；手速峰落在出手段 8/12，出手的是右手 10/12，有急停 6/12，但手速峰均值只有 7.6 stud/s（一句话组 11.5）。
  - 看图（seed 0，每个体型 12 帧）：护架约束有效，6 个候选收招都回到胸前到下巴高度。转胯说法反而变差：4 个里 3 个手速峰落在准备段，2 个把手举过额头，只有 c3 看得出上身转体，但右前臂横在眼前，像格挡。最高仍是 c_body 说法的 c4（0.5）：第 21–24 帧右臂在肩高伸直（前伸 1.83 stud），没有转胯，收拳时手臂从脸前横扫过去。
  - 订正：前几版评语里的“手是张开的”是 R15 手部模型本身的样子（R15 手没有手指骨骼），不是动作问题，以后评审不再扣这一点。
  - 结论：收招护胸约束值得保留，写进直拳类 spec；转胯靠说法加不进去，Kimodo 会把 twist 理解成准备动作。直拳的主要差距是出手速度和身体参与，靠 prompt 和单帧约束已到头，0.5 离 0.7 的自动选定线还远。下一步的候选办法：出手段用两帧约束（第 20 帧拳收在下巴、第 26 帧打直）逼出 0.2 秒内的快速伸直，同时约束胯和胸的朝向；或者对照检索 Mixamo 的直拳，看检索路线能不能直接满足。
- **直拳第 5 版：出手段两帧约束 + 胯胸朝向**（`library/specs/ms_punch_straight_seg5.json`，2026-12-22）：出手段第 24 帧约束“拳收在下巴、胯和胸往后转”，第 30 帧（或第 28 帧）约束“右臂打直、胯和胸往前转”，逼出 0.13–0.2 秒内的快速伸直；收招第 44 帧护胸。原来的姿势写法只能定骨骼指向，定不了绕竖直轴的转动，所以给 keypose 加了 `yaw`（每节骨骼绕竖直轴转多少度，在父骨骼上叠加），生成结果里约束帧的胯和胸转角和 spec 一致（胯 15°/20°，胸合计 30°/35°）。3 种组合（全身约束隔 6 帧 / 全身隔 4 帧 / 只约束手）× 2 × 2 seed = 12 个候选。
  - FK：全身约束的 8 个手速峰 16–21 stud/s，都落在出手段、都有急停（第 4 版均值 7.6）；只约束手的 4 个 11–14 stud/s。
  - **关节翻转误判**：第一次截帧有 3 个候选因“右前臂单帧转了 49–54°”被硬指标挡掉。拆开看是绕肘铰链轴的伸直（转轴和前臂垂直，扭转分量接近 0），不是翻转。职业拳手直拳的肘伸展峰值约 33 rad/s，约 1900°/s，30 fps 下约 63°/帧（[Peak joint angular velocities of the straight punch in professional boxers](https://repositorio.comillas.edu/xmlui/handle/11531/16610)）。所以 `hard_check` 对肘、膝绕铰链轴的转动改用 `joint_flip_hinge_deg`（默认 75°），绕骨骼的扭转仍按 45°。改后 12 个都过硬指标，没有脚滑。
  - 看图（独立子代理盲评，每个体型 12 帧，放大单帧看）：最高 0.66（全身隔 4 帧的一个），前 8 名都在 0.52–0.66，第一次能一眼看出是转肩的右直拳；只约束手的 4 个是 0.25–0.3（手臂斜举过头、低头）。离 0.7 还差三处：下半身完全不动（两脚平行钉住，不蹬地、不转后脚、重心不前移）；蓄力段双手张开举到肩头，像举手而不是上膛；收招时右手停在嘴前。
- **还没做的**：分段组没跑 `animgen auto` 的自动修复（v2 上勾拳有 2 个候选因关节翻转被挡）；“双手贴头”的阈值（离头中心 1.3 stud 内）漏掉了双手举在脸旁的情况；同一张联系表里 Block 那一行的姿势有时和另两种体型差一拍，还没查是截帧时机还是体型差异。

### 出手逐帧评审图（2026-12-22）

**结论**：评审图改成围绕出手瞬间的连续帧后，评审能准确指出哪一帧打到位，也能看见夹在两帧之间的停顿和跳变。候选的排名基本没变，所以它提高的是问题定位，不是选片。

- **新图**（`animgen strike-sheet`，`animgen preview` 会自动出，离线渲染，约 1 秒）：每个候选两张，方块人画法，每格标帧号和秒数。
  - 总览：整段均匀 12 帧，4×3 大格。
  - 出手逐帧图：出手前后连续 8 帧，同样几帧各画斜前方和正侧面，相机放在出手那只手的一侧，带双手和骨盆的轨迹线。
  - 出手帧按“手往前、往上送得最快”找，不用手速峰：第 6 版直拳 12 个候选里有 8 个的手速峰落在第 35–36 帧，那是收拳。
- **对照实验**：10 个旧候选（直拳 7、上勾拳 2、连击 1），再加 3 个人为埋的缺陷。每种图由 2 个没看过的评审盲评，不给 FK 数字。真值由 FK 算。

| 10 个旧候选，两个评审分别的结果 | 旧排法（方块人，一行 12 帧） | Studio 裁切联系表（现行） | 新图 |
| --- | --- | --- | --- |
| 到位帧平均误差（帧） | 4.3 / 4.0 | 2.4 / 2.4 | 1.1 / 1.2 |
| 到位帧误差不超过 1 帧 | 1 / 1 | 4 / 4 | 8 / 8 |
| 肘的弯曲程度判对 | 3 / 4 | 4 / 4 | 8 / 8 |
| 拳的高度判对 | 4 / 4 | 7 / 7 | 6 / 4 |
| 报出的问题总数 | 25 / 25 | 29 / 33 | 26 / 28 |

  - **埋的缺陷**（只测了旧排法和新图）：出手中途停两帧再跳，新图两个评审都抓到，分数 0.20 和 0.25，旧图给 0.55；手臂中途甩过头顶，新图都抓到，给 0.10 和 0.08，旧图给 0.57 和 0.55。这两个缺陷故意放在旧图采样不到的帧上，所以旧图看不见是必然的。
  - **没抓到的**：肘横着折向身体内侧约 80°，新旧图都没人说手臂没打直。斜前方和侧面两个视角都看不出这种折法，所以 `critic_task.md` 加了到位帧的肘弯度数。
  - **排名**：新旧排法的分数排序相关 0.87–0.90，和同一种图换个评审的 0.88–0.94 差不多。
  - 新图让评审说得更具体，例如第 5 版直拳“拳先往下沉再往上跳”，FK 核对属实：右手高度在第 26 帧掉到 0.60 stud，第 28 帧到 1.51。
- **局限**：样本小；到位帧的真值和取窗口用的是同一套 FK 规则，窗口总会包含真值；拳的高度没有变准，Studio 图更好，所以两种图都留。看新图的评审用量约为旧图的 2.2 倍（13 个候选 18.7 万对 8.4 万 token）。

### 力度卡和匿名两两比较（2026-12-22）

**结论**：代码能把力度量准，也指出了直拳现在最大的短板：重心没有前移。匿名两两比较的结果很稳，但和单独打分选出的一样，用量大约是 3 倍，所以只在攻击类动作的前几名分数接近时才用。

- **力度卡**（`src/animgen/tools/force_card.py`，写进 `critic_task.md`，评审不用再从图上估）：手往外送的最高速度、送出时间、急停、出手前回拉、肘弯、上身和胯转了多少、骨盆前移和上升，再合成一个 0–1 的力度分。
  - 力度分的两端是照现有候选定的，只在同一个 clip 里比，不是及格线，也不会自动淘汰候选。
  - 第 5、6、7b 版直拳共 36 个候选，出手时骨盆前移最多 0.01 stud，有 2 个反而后退 0.3 stud 以上。上身转动多在 70–90°，手速多在 15–20 stud/s，这两样已经有了。
- **两两比较**（`animgen pairs`，`animgen auto` 里是 `needs_pairs` 状态）：两个没看过候选的子代理各比一遍，图名只有编号和 X/Y，两份任务里 X/Y 互换。两次都选同一个记 1 分，改口各记 0.5 分；总分相同先看力度分，再看评审分。
- **和及格线怎么配合**：
  1. 评审分决定过不过线，线是 0.7（Max 2026-12-22 定，`auto.py` 的 `MIN_SCORE`；在这之前代码里一直是 0.5，所以更早自动选定的动作可能低于 0.7）。带标签选定的退路也用这条线。
  2. 过线、没有修复或淘汰标签、离最高分不到 0.1 的候选才进两两比较，最多 4 个。
  3. 两两比较只改先后，不改分数。赢了比较也不能让没过线的候选过线；没有候选过线时，照旧重写 spec 重来。
- **实验一，已知好坏**：拿 4 个旧候选，用代码做出 10 个更弱的版本（出手放慢、手臂送不到头、上身不转），看原版有没有排在前面。

| 方法 | 原版排在前面（10 对） |
| --- | --- |
| 单独打分，两个评审 | 10 / 9 |
| 两两比较，两个评审（顺序相反） | 9 / 9 |
| 力度卡，纯代码 | 9 |

  - 换了先后顺序，10 对的选择全都没变，没看到先入为主。
  - 两两比较判“错”的是同一对：原版的拳先沉再往上挑，减弱版反而更平直，算不上明确的错。力度卡错的也是这一对。
- **实验二，分数接近的真候选**：第 7b 版直拳挑 4 个，两种方法各独立做两遍。四遍的前两名都是 r1_c5 和 r0_c4；单独打分两遍都是 r1_c5 第一（0.70、0.72），两两比较一遍是 r1_c5 第一，一遍两者平分。力度卡的第一名也是 r1_c5。
  - 用量：两两比较一遍要两个子代理，约 25.6 万 token；单独打分约 8.9 万。
- **局限**：没有人的偏好数据，只能证明方法稳定、分得清明显的强弱，不能证明选出的就是 Max 会选的。这两个实验的评审都只看出手逐帧图，且同一个评审一次看完全部候选。

## 目标与范围

第一期的目标：输入一句需求，系统自动产出能直接在 Roblox 里播放的 R15 动画，以及挂在动画关键帧上的特效和程序化修饰，动画师只需要审核和小修。

**范围原则（2026-12-17 确定）**：核心是人物动作，只往外扩一步，扩到“代码能直接产出好结果”的部分。前沿大模型擅长写代码、规划和评审，不擅长直接产出自然的骨骼运动，所以特效和程序化修饰交给大模型写代码，动作本身交给动作生成模型。

**做**

- 人形角色动作：玩家头像和人形 NPC，统一用 R15 骨架
- 编排现成的动作生成模型，不训练、不微调
- 自动重定向到 R15、自动质检、自动渲染预览
- 动画师审核队列，审核通过后上传为 Roblox Animation 资产
- 审核反馈回流到 rubric、范例库和姿势库
- 动作绑定特效：粒子、光效、拖尾、镜头震动、音效触发，由 Luau 代码生成，挂在动画的关键帧标记上（例如出拳那一帧炸开元素特效）
- 程序化修饰：IK 看向目标、脚贴地、呼吸起伏，用 Luau 和 IKControl 叠加在动作上

**第一期不做**

- 怪物、四足和其他非人形骨架
- 训练或微调任何模型
- 把动画接进游戏的正式脚本：系统只负责在 Studio 里测试播放，接线由游戏团队做
- 面部和手指动画
- 场景和地图：和动作是两条不同的生产线，游戏已有场景
- 物理系统：用 Roblox 引擎自带物理，最多在特效里用一点
- 发布到线上游戏：上线前由游戏团队手动发布

**交付物**

1. Agent 系统代码仓库：工具命令、Studio 端脚本、动作库和 rubric，加上给 Claude Code、Codex、Antigravity 共用的 skill 和子代理说明
2. Motion spec 的 JSON schema
3. R15 重定向和导出脚本（Blender bpy）
4. 内部评测集和审核记录
5. 特效与程序化修饰的 Luau 模块库（按元素和动作类别做成可复用模板）
6. MVP 动作包：约 20 个 R15 动画资产，其中开晶石和光环展示类配好绑定特效
7. 使用文档

## Roblox 平台约束

有三条约束决定了系统的形态：骨架统一用标准 R15；在 Studio 里可以用临时 ID 测试播放，不用上传；正式上线必须上传成 Animation 资产。原来打算第一期由动画师手动发布；2026-12-21 找到了 Studio 里 `CreatePlatformContentAsync` 这条全自动路径（见“自动上传进游戏”），资产要发到游戏所有者名下。

| 约束 | 对系统的影响 |
| --- | --- |
| 外部导入的动画必须符合 Studio 要求的 R15 关节层级和命名（Root → HumanoidRootPart → LowerTorso …），FBX 在 Animation Editor 里用 Import > From FBX Animation 导入（[Maya 导出指南](https://create.roblox.com/docs/art/characters/export-avatar-animations-from-maya)） | 重定向目标固定为官方 R15 mannequin，命名和层级写成校验规则 |
| `KeyframeSequenceProvider:RegisterKeyframeSequence` 能生成临时动画 ID，只能在 Studio 里用（[API 文档](https://create.roblox.com/docs/reference/engine/classes/KeyframeSequenceProvider)） | Agent 预览和评审全部走临时 ID，不产生任何线上资产 |
| 要在线上播放，KeyframeSequence 必须上传：在 Studio 里 Save to Roblox，或者调用 `Plugin:SaveSelectedToRoblox`（[KeyframeSequence](https://create.roblox.com/docs/reference/engine/classes/KeyframeSequence)）；2026-12-21 起改用 `AssetService:CreatePlatformContentAsync`，MCP 调用即可发布，见“自动上传进游戏” | `animgen publish` 自动发布，默认只列计划，`--upload` 才上传 |
| Open Cloud Assets API 可以上传 Animation（.rbxm/.rbxmx，每次 20 MB），但官方提醒：在 Studio 外编辑过的文件可能上传失败或无法播放；内容更新目前只支持 .fbx（[Assets API 指南](https://create.roblox.com/docs/cloud/guides/usage-assets)） | 全自动批量上传列为技术验证项，不作为第一期主路径 |
| Studio 内置 MCP server，工具包括 `execute_luau`、`start_stop_play`、`screen_capture`（playtest 时可以录视频）、`generate_animation`、`insert_asset`；`save_place` 不会发布（[Studio MCP](https://create.roblox.com/docs/studio/mcp)） | Agent 通过 MCP 在引擎里建动画、播放、截屏和录屏，评审看的是 Roblox 里真实的效果 |
| `generate_animation` 只接受文字描述，或把 R6 动画的资产 ID 转成 R15；只输出标准 R15，最长 10 秒（[Studio MCP](https://create.roblox.com/docs/studio/mcp)）；不支持 Advanced R15（[第三方教程，2026-11-25](https://www.obby.fun/blog/roblox-studio-ai-animation)） | 作为基线生成器接进路由，和外部模型比较；超过 10 秒的动作拆段或改用 Kimodo |
| `generate_animation` 只能通过 Studio MCP 调用，作用于开着的 Studio 会话，没有对应的 Open Cloud API（[Studio MCP](https://create.roblox.com/docs/studio/mcp)） | 基线生成只能在开着 Studio 的机器上跑，不能放到无人值守的服务器 |
| beta 期间免费；限流约每分钟 4 次，每次 20 到 30 秒（[第三方教程](https://www.obby.fun/blog/roblox-studio-ai-animation)，二手信息，以实测为准） | 一个 clip 出 8 个候选约要 2 分钟；限流写进配置，主循环排队调用 |
| `Animator:StepAnimations` 可以手动推进动画，官方示例用于在 Studio 里预览（[Animator](https://create.roblox.com/docs/reference/engine/classes/Animator)）；配合 `execute_luau` 在编辑模式下逐帧推进，再用 `screen_capture` 截帧 | 预览不进 playtest，截帧时间点可以精确控制；2026-12-17 实测可行（见下表） |
| `Keyframe:AddMarker` 可以给关键帧加 KeyframeMarker（[Keyframe](https://create.roblox.com/docs/reference/engine/classes/Keyframe)） | 搭 KeyframeSequence 时直接写入特效 marker，运行时用 `GetMarkerReachedSignal` 触发 |
| 商用：Roblox 使用条款 §5.3 写明不对生成内容主张新的知识产权，但不保证生成结果唯一，也不提供赔偿；§3.6.1 的 AI 披露要求是否覆盖制作阶段用 AI 做的动画，条款没写清（[Roblox Terms of Use](https://en.help.roblox.com/hc/en-us/articles/52986395990932-Roblox-Terms-of-Use)） | 可以商用，但撞车风险自担；AI 披露问题列入待确认 |
| IKControl 只在 playtest / 游戏里生效；读部件位置拿到的是上一帧 IK 后的结果，`PreSimulation` 里关节 Transform 才是这一帧动画本来的姿势；Position 类型会重解整条链；IK 遵守 Avatar Joint Upgrade 加的 BallSocketConstraint 角度限制（[IKControl](https://create.roblox.com/docs/reference/engine/classes/IKControl)、[AnimationConstraint](https://create.roblox.com/docs/reference/engine/classes/AnimationConstraint)；后三条是 2026-12-21 实测） | 程序化修饰从关节 Transform 正向算动画姿势，手脚用 Transform 类型 IK，生效时临时放开关节限制，见“程序化修饰层” |
| Animation Capture 可以把单人、15 秒以内的视频转成 R15 动画（[Animation capture](https://create.roblox.com/docs/animation/capture)） | 备用路径：模型做不好的动作，由动画师拍参考视频转换 |
| 装了 HumanoidRigDescription 的自定义角色可以播放任意 R15 动画（[Adaptive Animation](https://create.roblox.com/docs/characters/adaptive-animation)） | 二期做怪物和特殊 NPC 时可以走这条路 |
| 测试角色可以选 Masculine 或 Feminine 体型（[Import emotes](https://create.roblox.com/docs/avatar/emotes/import)） | 每个动画至少在两种体型上检查穿模 |

MVP 第 1 步实测（2026-12-17，Max 的 Mac，Studio 0.751.0 / StudioMCP 1.0.0，未保存的空 Baseplate，PlaceId 0，未发布任何内容）：

| 项目 | 结果 | 对系统的影响 |
| --- | --- | --- |
| 1. `generate_animation` 产物形式 | **测不了：这版 Studio MCP 不对外部客户端提供这个工具。** `tools/list` 里 49 个工具没有它，直接调用返回 "Tool handler not found"；有的是 `generate_animation_from_video`（视频转 KeyframeSequence，要求视频放在 Assistant Settings → MCP Permissions 里批准的上传目录）。官方文档（2026-12-17 更新）仍把 `generate_animation` 列在工具表里（[Studio MCP](https://create.roblox.com/docs/studio/mcp)），推测是分批开放或只在 Studio 内置 Assistant 里可用，未确认 | 基线生成器暂时接不上，Kimodo 和 MotionBricks 变成第一期主力；`RobloxGenerateAnimation` 保留占位，Studio 更新后重测 |
| 2. 连续 4 次调用的限流和耗时 | **测不了**，原因同上。约每分钟 4 次、每次 20 到 30 秒仍是二手信息 | 同上 |
| 3. 编辑模式逐帧推进 + 截图 | **可行。** 不进 playtest，用 `execute_luau`（Edit）建 R15 rig、搭 KeyframeSequence、`RegisterKeyframeSequence` 拿临时 ID、`LoadAnimation` 后 `Animator:StepAnimations(dt)` 推进到 0.5 秒和 1.0 秒，Motor6D.Transform 分别是 80° 和 160°（线性插值正确），`screen_capture`（Edit，指定相机位置和朝向）截到了对应的中间姿势，单次截图约 0.4 秒。`screen_capture` 必须带 `capture_id`；`_G` 在多次 `execute_luau` 之间保留；临时 ID 是内容哈希，同一段动画重复注册得到同一个 ID | 预览和评审截帧全走编辑模式，不用 playtest；截一个 6 帧 × 2 体型的 clip 预计十几秒 |
| 4. KeyframeMarker 触发 | **能触发。** 编辑模式下逐帧 `StepAnimations` 时 `GetMarkerReachedSignal` 会触发，但信号是延迟派发：一次调用里连续推进完才统一回调；每步后 `task.wait()` 一次，回调时刻是 1.000 秒（marker 设在 1.0 秒）。playtest 的 Server 端正常 `Play` 也触发，时刻 1.017 秒（一帧以内） | 特效 marker 可以在编辑模式下做预览；需要准确时刻的检查要逐帧让出 |

改用 Mixamo 后跑通第 1 步（2026-12-17，同一个空 place）：3 个 spec（出拳连击、双手施法、胜利庆祝）× 3 个 Mixamo 候选，全部走完 spec → 候选 → Blender 读骨骼换算 R15 → `execute_luau` 搭 KeyframeSequence → 编辑模式两种体型各截 6 帧 → 排序 → 等人挑。结论和踩到的坑：

| 项目 | 结果 | 处理 |
| --- | --- | --- |
| 重定向 | 9 个文件全部转换成功，动作在 Roblox 里方向、左右手正确；Blender 读一个 FBX 约 1.7 秒 | Mixamo T-pose → R15 用“静止姿势对齐 + 世界旋转增量”换算，纯 Python，有合成骨架单元测试 |
| 默认 R15 rig 的关节 | `CreateHumanoidModelFromDescription` 建出的 rig 用 AnimationConstraint 而不是 Motor6D，所有部件和关节 Attachment 静止时都是单位旋转 | 关节局部旋转直接用 W(父)^T·W(子)；欧拉角顺序和 `CFrame.Angles` 一致（实测核对过） |
| 截帧耗时 | 每个 clip（3 候选 × 2 体型 × 6 帧）约 22 秒 | 可以接受，暂不优化 |
| 截帧坑 1 | 刚注册的临时 ID 异步加载，`Length` 为 0 时推进无效，第一个体型截出来全是第 0 帧 | 播放前等 `Length > 0` |
| 截帧坑 2 | 推进后立刻 `screen_capture` 会截到上一帧的渲染 | 推进后等两帧再截 |
| 体型 | Masculine / Feminine 现在只是 `BodyTypeScale` 0 和 1 的近似，截出来差别很小 | 第 2 步已换成 Rig Generator 的官方体型（见下） |
| 大模型排序 | 不调 API，由 agent 会话看联系表排序 | 改成 `animgen preview` 写评审任务、agent 写 `reviews.json`、`animgen rank` 出排序；多个 clip 时用评审子代理并行 |
| 检索 | 纯关键词匹配会被 clip 名里的数字误导（`mvp1` 匹配到 `1H`） | 去掉纯数字，只用 spec 的 text 和类别检索；动作多了以后换向量检索或让 planner 点名 |
| 时长和起止姿势 | Mixamo 动作 2 到 4.5 秒不等，起止多是战斗架势而不是 idle | 第 2 步已加裁剪和 idle 过渡（见下） |

改成 agent 驱动后用新命令重跑了一遍（2026-12-17）：3 个 clip 各派一个评审子代理并行看图，每个约 30 秒；三个子代理排的第一名和主线程之前排的完全一致（Punching Bag、2H Magic Attack 01、Victory）。

**第 2 步结果（2026-12-17）**：`animgen preview` 在截帧前多了两步。第一步把候选裁剪或变速到 spec 时长，首尾接回 idle，脚穿地时抬高根节点（`tools/motion_ops.py`）。第二步跑硬指标，不通过的候选不截帧（`tools/hard_check.py`）。截帧改用 Rig Generator 插入的官方体型，存在 `studio/animgen_test.rbxl` 的 `workspace.AnimgenTestRigs` 下。三个 spec 都重跑了，每个 clip 截帧 20 到 30 秒（2 到 3 个候选 × 3 种体型 × 6 帧）。

| 项目 | 结果 | 处理 |
| --- | --- | --- |
| 官方体型 | Rig Generator 里 Mannequin 选 Masculine 和 Feminine 出来的模型一样（网格 ID 相同），只有 Rthro 会按体型区分。官方文档没写 Body Shape 对哪些样式生效（[Rig Generator](https://create.roblox.com/docs/studio/rig-builder)），以上是实测结果 | 测试体型定为 Masculine（Rthro 男）、Feminine（Rthro 女）、Block（2012 经典方块），另外留了一个 Mannequin。找不到这些 rig 时退回比例参数做的近似体型 |
| idle 姿势 | 原来的 `idle_default` 是全零的绑定姿势，看起来很僵 | 换成 Roblox 默认 R15 idle（`rbxassetid://507766388`）的第 0 帧，在 Studio 里用 `KeyframeSequenceProvider` 读出来，膝盖微屈，根节点下沉 0.085 stud。游戏有自己的 idle 时换成那一帧 |
| 裁剪和变速 | 源动作长于 spec 1.15 倍时，按关节角速度找动作最集中的一段裁出来；否则整段变速。9 个 Mixamo 动作都能自动处理 | spec 可以用 `conform.window` 指定区间 |
| 接回 idle | 先试了在 clip 里烘焙过渡：长度按“离 idle 多远 ÷ 每帧 5°”算，至少 8 帧，最多占 clip 的 1/4。2 秒的出拳 clip 首尾各 15 帧过渡，纯动作只剩约 1 秒，评审认为放不下连击 | **Max 2026-12-17 决定：clip 里不做过渡**，游戏播放时用 `AnimationTrack:Play(fadeTime)` / `Stop(fadeTime)` 和 idle 混合（[AnimationTrack](https://create.roblox.com/docs/reference/engine/classes/AnimationTrack)）。同样的算法改成给出建议 fadeTime，存在候选的 `meta.fade`，导出时带上。起止姿势离 idle 远只报 warn。spec 里写 `conform.bake_transitions = true` 仍可烘焙 |
| 脚穿地 | 按默认 rig 尺寸做 FK，Mixamo 的弓步和战斗架势中段脚会陷进地面 0.1 到 0.2 stud（按髋高缩放根位移有误差） | 只在穿地帧抬根节点并做平滑，腾空帧不动 |
| 过渡段拖脚 | 架势宽、idle 窄，过渡时站着的脚会被拖 0.5 到 1.5 stud。硬指标能报出来，静帧上看不出来。改用播放时淡入淡出后，同样的拖脚会出现在游戏里的混合阶段 | 第 3 步的脚贴地 IK 要在淡入淡出期间也生效 |
| 关节翻转 | 2H Magic Attack 02 的左前臂单帧转了 45°，被挡掉没截帧。正常出拳单帧也能到 43°，阈值 45° 要拿前 50 个 clip 标定 | 阈值在 config `[hard_check]` |
| 截帧防呆 | 改相机位置后复用了旧 rig，三个 clip 截出来全是空画面。三个评审子代理都没打分，直接报告了画面问题 | rig 每次都摆回原位；同一体型的帧完全相同时直接报错，不交给评审 |
| 握拳 | 评审指出出拳时手是张开的。R15 没有手指关节，手型由手部网格决定，靠动作改不了 | 记入平台约束；需要握拳只能换手部网格，或接受张手 |

评审子代理给的第一名：出拳是 Cross Punch（烘焙过渡时 0.50；改成不烘焙后重跑为 0.55，2 秒全是动作本身，但三个候选仍不合格，源动作只有一拳），施法是 2H Magic Attack 01（0.58，推出时只有一只手向前），庆祝是 Victory（0.82）。出拳和施法要补检索词或换源动作。

**第 3 步结果（2026-12-17）**：新增 `animgen vfx <clip> [--playtest]` 命令和 `animgen-vfx` skill。动作选定后，agent 按 FK 算出的手部轨迹定关键帧，写 `out/<clip>/vfx.json`，内容是 marker、特效模板和参数、程序化修饰。命令依次完成：搭带 KeyframeMarker 的 KeyframeSequence；在编辑模式挂特效逐帧播放并截图（两种元素 × 两种体型）；检查每个 marker 实际触发的时刻；`--playtest` 时在 playtest 里检查程序化修饰；最后导出 `out/<clip>/export/<clip>.vfx.luau`，里面是特效计划、marker 和建议淡入淡出时间，交给 `studio/src/VfxRuntime.luau` 的 `bind` 使用。特效模板放在 `library/vfx_templates/`，有元素爆发、闪光、拖尾、镜头震动、音效五种。音效用新的 Audio API（AudioPlayer → Wire → AudioEmitter）；元素调色板 `Elements.luau` 是占位，要和 ADAMmrkeks 对齐。

| 项目 | 结果 | 处理 |
| --- | --- | --- |
| 动作 | 还没有开晶石动作，先用施法（2H Magic Attack 01：第 15 帧蓄力，第 34 帧双手前推释放）和庆祝（Victory：第 9 帧上举拖尾，第 18 帧到顶爆发，第 45 帧放下）代替 | 有开晶石动作后照同样流程做 |
| marker 同步 | 两个动作、2 种元素 × 2 种体型，所有 marker 的触发偏差都 ≤ 1 帧，达到验收标准 | 每次 `animgen vfx` 都记录 `max_sync_error_frames` |
| 编辑模式的粒子 | 粒子和光在编辑模式截得到，但不到 1 秒就不画了（生命周期设 2 秒也一样），而截一张图要约 0.4 秒实时，所以爆发后几帧的截图是空的 | 预览时特效按 0.2 倍慢放（`ParticleEmitter.TimeScale`，光效和拖尾的时长同比放大），截图前等到“特效经过的时间 = 动画经过的时间”。游戏里不带这个参数 |
| IKControl | 编辑模式的 `StepAnimations` 里 IKControl 不生效；playtest 里生效，LookAt 能把头转向目标 | 程序化修饰只能在 playtest 里检查，`--playtest` 会启动并停止 playtest |
| 锁脚（foot_plant） | 从默认 idle 用建议的淡入时间进入动作时，站着的脚原本会被拖：庆祝右脚 1.17 → 0.15 stud，施法右脚 1.44 → 0.26 stud。施法左脚没改善（0.50 → 0.56），锁脚后脚底最低处陷进地面 0.1 到 0.18 stud | 做法是脚落地时把 IK 目标钉在落脚点，脚抬起或被拉开 0.8 stud 以上时松开，权重 0.08 秒渐变。左脚和穿地要再调：用脚的实际最低点代替包围盒，或改用只锁位置的 IK |
| 看向目标（look_at） | 目标放在左前方时，头朝目标的平均点积从 0.81 升到 0.91 | 权重 0.5，参数写在 vfx.json |
| 测试 rig 悬空 | 模板 rig 是在插入时的高度上，比地面高约 4 stud，脚底高度全量错了 | 舞台 rig 新建时按包围盒贴地 |

另外两点：Claude 桌面端的 quick-connect 只写进了 Claude Desktop 的配置，没写进 Claude Code；本次是直接用 stdio 启动 `/Applications/RobloxStudio.app/Contents/MacOS/StudioMCP` 调用的，`animgen` 也走这条路（`src/animgen/tools/mcp_stdio.py`）。每次调用都要带 `studio_id`（先调 `list_roblox_studios`）。

**第 4 步结果（2026-12-19，PC 端）**：Kimodo 接进 `animgen` 作为 `kimodo` 生成器。动作是“获得新光环的力量型展示”：站定，双臂高举成 V 字、挺胸，定格后放下（spec：`library/specs/mvp4_aura_power_showcase.json`，3 秒 90 帧）。

| 项目 | 结果 | 处理 |
| --- | --- | --- |
| 模型和许可 | 只用 `Kimodo-SOMA-RP-v1.2`，NVIDIA Open Model License，可以商用；许可写明 NVIDIA 不主张生成结果的所有权，使用责任在用户（[HF 模型页](https://huggingface.co/nvidia/Kimodo-SOMA-RP-v1.2)、[NVIDIA Open Model License](https://www.nvidia.com/en-us/agreements/enterprise-software/nvidia-open-model-license)）。SMPLX-RP 只许非商用，脚本里直接拒绝 | 生成结果（重定向用的骨骼数据）可以进 git |
| 调用方式 | 没做 HTTP 服务：WSL 里直接跑 `kimodo_gen`，一次 4 个样本约 34 秒（大部分是加载文本编码器，扩散本身约 6 秒） | `scripts/kimodo_tools.py gen` 在 PC 上生成，存成 `library/kimodo_runs/<clip>/r<seed>/`；Mac 拉下来直接读，不需要 GPU，也不用打通两台机器之间的网络。PC 上用 `config/animgen.pc.toml`（`mode = "wsl"`）可以现场生成 |
| 姿势约束 | 姿势用“骨骼朝向”写（比如左上臂指向 [左 0.55, 上 0.83, 前 0.05]），脚本换算成 Kimodo 的 fullbody 约束。本例约束第 0 帧 idle、第 40 和 56 帧 V 字、第 89 帧 idle | 4 个候选在约束帧都精确命中；第 20 帧左右双手就到顶，一直定格到第 63 帧左右。只约束一个高潮帧也试过，节奏基本一样 |
| 重定向 | **没有用 bpy**：Kimodo 的 npz 里直接有每个关节相对 T-pose 的世界旋转，换算成和 Mixamo 一样的格式后复用第 1 步的“静止姿势对齐 + 世界旋转增量”算法。UpperTorso 取 Chest，LowerTorso 到 UpperTorso 的相对旋转包含三节脊柱的弯曲 | Blender 只在读 FBX 时用。合成骨架单元测试覆盖左右、前后方向 |
| 自查 | PC 上没有 Studio，新写 `scripts/r15_sketch.py`：按默认 R15 尺寸做 FK，画正面和侧面的方块小人。方向、左右手、V 字姿势都正确 | 只用来自查，评审仍以 Studio 截帧为准 |
| 硬指标 | 4 个候选都通过；起止姿势和 `idle_default` 平均差 0.19 弧度，超过 0.15 只报 warn（Roblox idle 膝盖弯得更多），建议淡入淡出各 0.27 秒；上举时前臂单帧最大转 22–28°，是快速上举，不是翻转 | 想让起止更贴 Roblox idle 时，可以给 Kimodo 的 idle 姿势加屈膝 |
| 特效 | 第 9 帧双手开始上举挂拖尾；第 21 帧双手到顶，双手元素爆发、胸口闪光、轻微镜头震动；第 40 帧脚下大范围爆发和光效，作为新光环亮相；加锁脚。计划放在 `library/vfx_plans/mvp4_aura_power_showcase.json`（进 git，`animgen vfx` 找不到 `out/<clip>/vfx.json` 时自动用它） | 在 PC 上用假 Studio 跑通了 rank → vfx → 导出；真实截帧、marker 同步和 playtest 待 Mac |
| PC 草图预审排序 | c2（0.74，收势时双臂从两侧划下）> c0（0.70）> c1（0.68）> c3（0.62，上举中途停顿） | 只是草图预审，Mac 上用 Studio 截帧重新评审 |

**第 4 步结果（2026-12-19，Mac 端 Studio）**：在未发布的空 Baseplate 里跑完 `animgen preview`、评审和 `animgen vfx --playtest`，完成标准达成。

| 项目 | 结果 | 处理 |
| --- | --- | --- |
| Studio 截帧评审（agent 看图，`out/mvp4_aura_power_showcase/review.md`） | c2 0.78 > c0 0.72 > c1 0.70 > c3 0.62，和 PC 草图预审顺序一致。c2 起势最快（约 0.6 秒就接近 V 字），1.2–1.8 秒定格清楚，约 2.4 秒双臂向两侧展开再落下，收势最有表现力；c0、c1 收势屈肘像秀肌肉；c3 抬臂最慢，高潮窗口最短。四个候选高潮帧手肘都偏弯，来自姿势约束。三种体型都没看到穿模 | 等 Max 确认 c2 |
| 特效截帧（c2，火和水 × Masculine 和 Block） | 第一版胸口和脚下的 PointLight（range 14、16）把整片地面染色；第 40 帧“脚下光环”挂在 HumanoidRootPart，粒子实际在腰部 | 改成 range 8 和 9，脚下爆发改挂 LeftFoot、RightFoot 各 45 粒，重跑后位置正确，两种元素都看得清 |
| marker 同步 | 三个 marker（9、21、40 帧）最大偏差 1 帧 | 达标（≤ 1） |
| playtest 播放（从默认 idle 淡入 0.27 秒） | Masculine、Block 都正常播放。锁脚：Masculine 左脚 0.72 → 0.07 stud、右脚 0.99 → 0.10 stud；Block 左脚 0.70 → 0.07、右脚 0.95 → 0.10；脚底最低 -0.017 stud，基本不穿地 | `animgen vfx` 的 playtest 只用第一个体型，Block 是用 `--body Block --body Masculine` 另跑的 |
| 人挑结果 | Max 在 playtest 里看完选了 c2，和 agent 排名第一一致；反馈是 4 个候选都差不多 | 候选多样性列为已知限制，第 5 步前先改 |
| 人工查看 | 新增 `animgen viewer <clip>`：把全部候选（配了特效的带 marker）装进测试 place，Studio 里按 Play 后按 1–4 切换，自己的角色和面前三个测试体型同时播放，E 换元素。测试 place 开着 StreamingEnabled，测试体型要设成 Persistent 才能在客户端完整克隆 | 顺手修了导出的 `.vfx.luau` 把 `in` 当键名、Luau 编译不过的 bug（关键字现在加引号） |
| 一个坑 | `animgen vfx` 第一次运行会把 `library/vfx_plans/` 的计划复制成 `out/<clip>/vfx.json`，之后只读这份副本；改了 library 里的计划要同步删掉或覆盖副本 | 以后可以改成比较修改时间 |

**高级特效层（2026-12-20，Mac 端）**：Max 要“极致光影”，并明确要的是系统本身能做高级特效，而不是手工打磨一个动作。做法是两半一起补：**运行时能力**（Luau 模板）和**设计判断**（skill 里的特效设计分册 + 可复用配方），光环展示动作只当验证样例。场景不在范围内。

| 部分 | 内容 | 位置 |
| --- | --- | --- |
| 8 个新模板 | `particle_burst`（一个挂点炸开闪光、拉长火花、余烬、冲击环、烟雾五层）、`trail_layers`（热芯 + 色带 + 外发光三层拖尾，沿途掉火花）、`light_rig`（主光 + 头顶勾边 SpotLight + 脚下打光，快起慢收的包络，按元素闪烁）、`post_fx`（Bloom、按元素调色、白闪、SunRays、景深，拉起后复原）、`highlight`（全身轮廓光）、`camera_impulse`（震动 + FOV 冲击）、`shockwave`（地面冲击环、冲天光柱、贴地尘浪）、`aura_field`（定格期间持续冒能量） | `library/vfx_templates/` |
| 共享模块 | `FxKit`：画质分级、强度、时间包络、借用全局属性并复原、找地面、内置贴图表；`Elements` 扩成元素风格表（余烬上飘或下落、贴图、发光度、闪烁、调色、Bloom 强度、是否带烟），加元素只加一行 | 同上，首字母大写的是模块，小写才是模板 |
| 配方 | 按动作节点的分层组合：`windup` 蓄力、`swing` 挥动、`impact` 释放/命中、`peak` 高潮/定格、`aura_reveal` 光环亮相。`vfx.json` 写 `{"marker": "peak", "recipe": "peak", "attach": "$hands", "intensity": 0.8}`，`animgen vfx` 展开成普通条目再验证和导出 | `library/vfx_recipes/`、`src/animgen/vfx_recipes.py` |
| 计划格式 | 条目新增 `delay`（同一节点错开层次）和 `min_quality`（低画质跳过） | `studio/src/VfxRuntime.luau` |
| 设计分册 | 动作节点怎么找帧、配哪个配方；七层光影分层（热芯、主体、余韵、打光、轮廓、后期、镜头）；元素风格；性能预算；复原和多人规则；自检清单 | `.agents/skills/animgen-vfx/design.md` |
| 查看器 | `animgen viewer` 新增 Q 键切特效画质（自动 / 手机 0.5 / 极简 0.3），切换候选时兜底复原后期和 FOV | `studio/src/ViewerClient.luau` |

关键设计决定：
- **后期和镜头只改“看这个角色的本地玩家”的画面**，别人开光环不会让你屏幕闪（需要时用 `nearby` 放开）。后期不改游戏原有 Lighting：在 CurrentCamera 下临时新建效果、结束删除（[PostEffect 可以放在 Lighting 或 CurrentCamera 下](https://create.roblox.com/docs/reference/engine/classes/PostEffect)）；场景里已有 Bloom 或 SunRays 时，在原值上叠增量，最后一个效果结束时复原原值，FOV 同理。动作被打断时 `VfxRuntime` 监听 `track.Stopped` 兜底复原。
- **移动端自动降级**：触屏设备画质上限 0.5（用 `UserInputService.PreferredInput`，Roblox 现在推荐它代替 TouchEnabled），其他按图形质量设置。粒子数量按画质约打六折；画质 < 0.5 时只保留主光、拖尾去掉外发光层；< 0.6 时后期只做调色；< 0.35 时后期全跳过（[低画质下部分后期不生效](https://create.roblox.com/docs/reference/engine/classes/PostEffect)）。动态光只有主光能开阴影。Highlight 用完即删（客户端最多同时显示 255 个，[Highlight](https://create.roblox.com/docs/reference/engine/classes/Highlight)）。
- **素材授权**：贴图只用 Roblox 客户端自带的 `rbxasset://textures/particles/`（火花、火焰、烟、冲击波、力场光晕），不用工具箱或第三方素材，也没装插件。

验证（光环展示 c2，火和水 × Masculine 和 Block，编辑模式截帧）：19 个特效条目全部触发，没有 Luau 报错，marker 最大偏差 1 帧。第一版发现两个问题已改：光柱实心太粗把角色整个挡住（改成从地面冲起、变细变透明），主光 range 11 仍把大半地面染色（降到 8，高潮帧 9 → 7）。

playtest 验证（2026-12-20，本人角色特写，火和水，0.25 倍慢放在 12、23、43、52 帧定格，旧 v2 计划和新 v3 计划对比，图在 `out/mvp4_aura_power_showcase/compare/`）：

| 检查 | 结果 |
| --- | --- |
| 观感 | 旧版只有手上一小团粒子和脚下零星火星；新版挥手有三层光带，高潮帧双手炸开并带全身轮廓光，亮相帧地面冲击环 + 光柱 + 尘浪，定格期间能量持续往上冒，火和水的区别一眼可见 |
| 第一轮发现的问题 | 高潮帧手部闪光太大、Bloom 叠上去把头整个糊住；亮相帧光柱实心、轮廓光 fill 太高，角色变成一块黄色剪影。改成闪光尺寸减半、轮廓光 fill 0.3 → 0.18（高潮）和 0.12（亮相）、光柱变细并提高透明度、冲击环起始透明度 0.15 → 0.45，复查后角色每帧都看得清 |
| FOV 冲击 | 高潮帧 70 → 66（推近），亮相帧 70 → 77（拉远），动作结束后回到 70.00 |
| 后期复原 | 测试 place 自带 Bloom 和 SunRays，走“在原值上叠增量”的路径；动作结束后 Bloom 1.00 / 24.0 / 2.00、SunRays 0.010，和播放前完全一致；镜头下没有残留的临时效果，场景里没有残留的特效实例 |
| 一个坑 | 编辑模式预览刚结束就开 playtest，playtest 会复制到还在衰减中的 Lighting 值。已改成编辑模式下 `post_fx` 不碰 Lighting 原有效果、只新建临时效果，避免预览中途保存 place 时把拉高的值存进去 |

自己在 Studio 里看：打开测试 place，运行 `animgen viewer mvp4_aura_power_showcase`，按 Play；按 3 播放 c2（带特效），E 换元素，Q 切画质看手机降级效果。

## 技术选型

生成器原计划选四个：Roblox 自带的 `generate_animation` 直接输出 R15 作为基线，三个外部开源模型各补一块短板。2026-12-17 实测 `generate_animation` 不可用，MVP 先用 Mixamo 动作库检索顶上，第 4 步接 Kimodo。动画进 Roblox 的主路径是：agent 通过 MCP 运行 Luau 脚本，直接在 Studio 里搭出 KeyframeSequence。

| 环节 | 选择 | 用途 | 风险或待核对 |
| --- | --- | --- | --- |
| Agent 编排 | 运行本仓库的 agent 会话（Claude Code / Codex / Antigravity），按 skill 调用 `animgen` 命令；不调 API | 拆需求、写 spec、选路由、读诊断、决定修复方式、看图评审 | 批量生产时要有会话开着；Codex 和 Antigravity 还没实测 |
| 生成器：基线 | Roblox `generate_animation`（[Studio MCP](https://create.roblox.com/docs/studio/mcp)） | 直接出 R15 动画，链路最短 | **2026-12-17 实测：Studio 0.751 的 MCP 和 Studio 内的 Assistant 都没有这个工具**，开放前不可用 |
| 动作来源：MVP 第 1 步临时用 | Mixamo 现成动作库（Max 手动下载 FBX）→ Blender 读骨骼 → 换算成 R15 关节旋转 | 在 Kimodo 接好之前跑通整条流程；也可以长期作为检索来源 | 可以用在商业游戏里、不用署名（[Mixamo FAQ](https://helpx.adobe.com/creative-cloud/faq/mixamo-faq.html)）；不能再分发原始文件（[Adobe 社区，2022](https://community.adobe.com/t5/mixamo-discussions/mixamo-faq-licensing-royalties-ownership-eula-and-tos/td-p/13234775)，官方 FAQ 没写明），所以原始 FBX 和换算缓存只放本地、不进 git |
| 生成器：精确约束 | [Kimodo](https://research.nvidia.com/labs/sil/projects/kimodo/docs)：文本 + 全身关键帧、末端位置、2D 路径 | 带指定姿势的动作（光环展示、命中帧、起止姿势） | **2026-12-19 已接通**；只用 SOMA 权重（NVIDIA Open Model License，可以商用，[HF](https://huggingface.co/nvidia/Kimodo-SOMA-RP-v1.2)）；文本编码器 Llama-3-8B 有标注义务，见 SETUP.md |
| 生成器：移动和衔接 | [MotionBricks](https://xbpeng.github.io/projects/MotionBricks/index.html)：目标姿势和根轨迹驱动，实时生成 | idle、走、跑、转身、起停 | 代码和模型已公开，商用条款待核对 |
| 生成器：文本理解 | [HY-Motion 1.0](https://github.com/Tencent-Hunyuan/HY-Motion-1.0)：十亿参数级，覆盖 200 多种动作 | 表情动作、庆祝、杂项 | 社区许可：月活超过 1 亿的平台不能免费商用（[CGWORLD](https://cgworld.jp/flashnews/01-202601-HY-Motion.html)） |
| 重定向 | 纯 Python 旋转换算：Mixamo 用 Blender 读 FBX 后换算；Kimodo 的 npz 自带世界旋转，不需要 Blender | 外部模型的标准人体 → R15 | R15 没有脊柱中段和手指，重定向后要检查扭曲 |
| 进 Roblox | `execute_luau` 根据关节旋转数据搭 KeyframeSequence，再用临时 ID 播放 | 全自动预览，不经过 FBX 导入界面 | 关键帧数量和精度需要技术验证；备选：FBX + Animation Editor 手动导入 |
| 预览 | Studio 编辑模式逐帧 `StepAnimations` + `screen_capture`，拼成联系表 | 给 agent 评审和动画师看 | 已实测可行；程序化修饰要在 playtest 里看 |
| 硬指标 | Python 脚本，处理关节轨迹 | 起止姿势、命中帧、位移、脚滑、穿模、循环接缝 | 阈值需要用前 50 个 clip 标定 |
| VLM critic | agent 会话或评审子代理看截帧联系表 | 按 rubric 打分排序 | 不做系统性校准（人工成本高）；靠动画师打回原因更新 rubric |
| 记忆 | Git 仓库：spec、rubric、范例库、姿势库，加一个向量索引 | 检索复用、few-shot 参考 | 无 |

## 同类项目调研（2026-12-20）

**结论**：目前没有一个成熟的产品或开源项目做到“一句自然语言 → 能直接在 Roblox 里用的 R15 动作 + 关键帧特效 + 自动质检”。市面上成熟的是**单次生成器**（输入文本、出一段动作，质量定位多是原型或打底），以及几个**把 Kimodo 包成 Unreal 插件**的工具；“规划 → 生成 → 看图评审 → 修复”的 agent 闭环只在论文里出现，而且没有一个面向 Roblox。最接近我们的是 Uthana：可商用的文本生成动作，能直接出 R15 骨架，还有给 Claude、Codex 用的 MCP；但它是按秒计费的云服务，只管生成，没有多采样排序、Studio 内评审和特效。我们的差异和价值仍然在 spec、多采样排序、Studio 内评审、特效绑定和记忆层，这和“风险”一节里“生成器随时可替换”的判断一致。

**商业产品和插件**

| 项目 | 做什么 | 成熟度 | 能否商用 | 和我们的差异 |
| --- | --- | --- | --- | --- |
| [Uthana](https://uthana.com/product/text-to-motion) | 文本/视频 → 动作，单次最长 10 秒，导出 FBX/GLB/BVH；可直接出 Roblox R15 骨架（[llms.txt](https://uthana.com/llms.txt)）；有开源 MCP（`uthana-mcp`）给 Claude、Codex、Cursor 调用；已接入 Unity AI（[博客](https://uthana.com/blog/uthana-in-unity-ai)） | 商用服务，在售 | 付费使用的输出可商用，以其使用条款为准（[定价页](https://uthana.com/pricing)，条款全文未细读）；$0.075–0.10/秒 | 最接近的现成生成器，但只是生成环节；云端付费，和“不调 API、本地跑”的现有决定冲突，最多作为对照生成器 |
| [Unity AI Generators](https://docs.unity3d.com/Packages/com.unity.ai.assistant@2.6/manual/Animation/animation-create.html) | 编辑器里 Text to Motion，可调时长、裁剪、循环 | 官方功能，在售 | 用户拥有输出，合作方不拿数据训练（[Unity 条款](https://activation.unity3d.com/kr/legal/unityai-models-partners)） | 只在 Unity 里；单次生成，无评审闭环 |
| [Embodied Space Studio](https://forums.unrealengine.com/t/coding-x-embodied-space-studio-kimodo-ai-motion-authoring-for-gameplay-cinematics/2735839)（UE 插件） | 包装 Kimodo：多段 prompt 时间轴、全身姿势/根轨迹/手脚位置约束、重定向、减脚滑、脚贴地、批量生成 | Fab 在售插件 | 插件不含权重，各组件按各自许可 | 和我们用同一个生成器；只在 UE 里，人来挑，无自动质检 |
| [MIA MotionForge](https://forums.unrealengine.com/t/pr3vail-game-co-mia-motionforge-text-to-animation/2842724)（UE 插件，2026-10） | 基于 kimodo.cpp 本地跑 Kimodo：多 seed 多版本、姿势约束、IK 编辑、清理、一键重定向 | Fab 在售插件 | kimodo.cpp Apache-2.0；权重按 NVIDIA Open Model License + Llama 3 许可 | 同上；多 seed 出多版但不自动排序 |
| [Altercode Text To Anim](https://forums.unrealengine.com/t/altercode-text-to-anim-local-ai-text-to-animation/2838544)（UE 插件，2026-10） | 本地 Kimodo；多段 prompt 自动过渡、**自动检测循环周期做无缝 loop**、通过 IK Retargeter 自动重定向 | Fab 在售插件 | 同上 | 循环检测值得借鉴；只在 UE 里 |
| [Rokoko Create](https://www.cgchannel.com/2026/04/rokoko-create-generates-full-body-animations-for-free/) | 浏览器文本生成动作，导出 FBX | 免费生成，导出要 Rokoko Studio（免费版每月 5 次） | 商用条款文章未写 | 官方定位是原型和打底，不是成品 |
| [DeepMotion SayMotion](https://deepmotion.com/saymotion-api) | 文本 → 动作，多版本生成，支持局部重画（inpainting） | 商用服务 | 付费档可商用（[Cinevva 汇总](https://app.cinevva.com/guides/ai-animation-generators-3d)）；API 只开放给认证合作方 | 单次生成 + 手动编辑 |
| [Animcraft 6.0](https://digitalproduction.com/2026/09/14/animcraft-6-0-adds-ai-rigging-and-kimodo/) | 动画软件集成 Kimodo 做文本生成 | 在售软件 | 未说明用哪个 Kimodo 权重 | 桌面 DCC 工具，不是自动管线 |
| Roblox 原生 | `generate_animation`（Studio beta，Max 的 Studio 0.751 不可用）；Cube 4D 只生成可交互物体，不生成角色动作（[Roblox 新闻稿](https://about.roblox.com/newsroom/2026/02/accelerating-creation-powered-roblox-cube-foundation-model)） | beta | Roblox 使用条款 | 平台取代风险仍在，见“风险” |

**研究和开源的 agent 方案**

| 项目 | 思路 | 代码 / 许可 | 对我们的意义 |
| --- | --- | --- | --- |
| [ArtiMo](https://arxiv.org/pdf/2608.20699)（2026） | VLM 感知 → LLM 规划 → 执行 → **VLM 评审从固定错误类型表里选标签、给有界修复提示** → 确定性修补，最多 3 轮 | 未见代码；对象是铰接物体（微波炉、门），不是人 | 和我们的闭环最像；“固定错误标签表 + 有界修复 + 最多 3 轮”可直接借来约束我们的 critic 和修复 |
| [Motion-Agent](https://github.com/szqwu/Motion-Agent)（ICLR 2025） | GPT-4 拆解对话 + MotionLLM（Gemma2-2B）生成和编辑 | MIT；依赖 HumanML3D、Azure OpenAI；2025-05 后少更新 | 研究原型，质量和许可都不适合直接用 |
| [Re2MoGen](https://arxiv.org/pdf/2604.17807)（2026） | LLM 规划骨盆和四肢末端关键帧 → 补全全身 → 强化学习修脚滑、悬空、穿地 | 未见代码 | 印证“LLM 只出关键点约束，生成器补全”的路线，正是我们给 Kimodo 写约束的做法 |
| [LaMoGen](https://arxiv.org/html/2603.11605)（2026） | 检索相似描述当 few-shot，LLM 组合拉班符号再解码成动作 | 代码待发布 | 检索增强 spec 的思路可参考 |
| [ReMoMask-2](https://huggingface.co/papers/2609.08365)（2026） | 检索增强的文本生成动作模型 | 开源，许可未写 | 需要训练，不符合本项目约束 |
| [UniMate](https://digitaltrends.com/computing/new-ai-tool-could-save-game-developers-weeks-of-animating-weird-3d-characters)（SIGGRAPH Asia 2026） | 文本驱动任意带骨架角色（含四足） | 代码 MIT，权重 CC BY-NC 4.0 | 不能商用；以后做四足怪物时可作参考 |

**对立项书的影响**

1. **方向不变**：没有现成项目覆盖“Roblox 原生输出 + Studio 内评审 + 特效绑定”，继续做。
2. **生成器选择得到印证**：三个 UE 商业插件都选了 Kimodo，说明它是目前可商用、可约束的开源首选。
3. **值得借鉴的做法**：ArtiMo 的固定错误标签表和最多 3 轮修复（用在 critic 和第 5 步局部修复）；Altercode 的循环周期自动检测（用在 loop 类动作）；UE 插件普遍有的多段 prompt 时间轴（用在连招类动作；2026-12-22 已接入，见“多段描述时间轴”）。
4. **Uthana 可作为可选对照生成器**：能直接出 R15、有 MCP，可以拿来和 Kimodo 比质量；但它按秒收费、走云端，用不用要 Max 决定，目前不接。
5. **kimodo.cpp**（[介绍](https://alphasignal.ai/news/kimodo-cpp-brings-nvidia-s-kimodo-motion-ai-to-any-gpu-without-cuda)）：C++/ggml 版 Kimodo，可走 Vulkan、不需要 CUDA。2026-08 时只支持不可商用的 SMPLX 权重、不支持约束；HF 上已有 SOMA 权重的 GGML 转换，如果后来补上约束，有可能在 Mac 上直接跑。暂不跟进。

## 大模型的角色与选型

大模型负责规划、编排、评审和写代码，不直接生成骨骼动画。**不调用任何大模型 API**（Max 2026-12-17 确定）：这些角色全部由运行本仓库的 agent 会话（Claude Code、Codex 或 Google Antigravity）自己承担，Python 只提供确定性的工具命令。

| 角色 | 做什么 | 运行时机 |
| --- | --- | --- |
| Planner | 一句需求 → motion spec（时长、起止姿势、关键帧、脚接触） | 每个 clip |
| 编排 | 选生成器和候选数；读诊断后决定局部修复、改 spec 或换模型 | 每个 clip |
| Critic | 看 Studio 截帧联系表，按 rubric 打分排序 | 每轮候选 |
| 工程师 | 写 bpy 重定向、Python 硬指标、搭 KeyframeSequence 的 Luau 脚本 | 开发期写一次，之后复用 |
| 特效师 | 按动作关键帧写 vfx.json，套用特效模板和程序化修饰 | 每个 clip（动作选定后） |
| 记忆整理 | 把动画师打回原因归纳成 rubric 规则 | 每次审核后 |

**大模型做不了的事**

- 直接输出高质量骨骼动画：逐帧写关节旋转容易抖、脚滑、重心不对，交给动作生成模型（判断，未实测）
- 精确数值判断，比如脚滑距离、穿模：交给 Python 硬指标
- 审美上的最终拍板：由动画师审核

**agent 会话当角色，Python 只做工具（2026-12-17 改）**

- 判断类工作（写 spec、编排、看截帧评审、写特效、整理 rubric）由 agent 会话按 skill 完成；重复、确定的工作是 `animgen` 命令：`check`、`context`、`preview`（出候选 → 硬指标 → Studio 截帧 → 联系表 → 评审任务）、`rank`、`pick`、`vfx`（挂特效截帧、查 marker 同步和程序化修饰、导出）。
- “可以换模型”变成“可以换 agent”：用 Claude Code 就是 Claude，用 Codex 就是 GPT，用 Antigravity 就是 Gemini。
- 原来按 API 设计的模型适配器（Anthropic、OpenAI）、Python 主循环和配置里的模型设置都删掉了，避免误调 API。
- 代价：不花 API 费用，但批量生产时必须有一个 agent 会话开着跑，不能放到无人值守的服务器上；Studio 本来也要求开着，所以影响不大。
- 子代理按需开：同时评审 2 个以上 clip 时，每个 clip 派一个 `animgen-critic` 子代理并行看图，主线程只汇总；单个 clip 由主线程自己做，省得重新加载上下文。

**三家 agent 的接法（2026-12-17 查证）**

| | Claude Code | Codex | Google Antigravity |
| --- | --- | --- | --- |
| 仓库说明 | `CLAUDE.md`（本仓库里只有一行 `@AGENTS.md`） | `AGENTS.md`，从 Git 根目录往下合并，默认上限 32 KiB（[文档](https://learn.chatgpt.com/docs/agent-configuration/agents-md.md)） | `AGENTS.md` 或 `GEMINI.md`，每个文件 24,000 字节，常驻规则合计 20,000 token（[文档](https://antigravity.google/docs/rules.md)） |
| skill | `.claude/skills/`（由同步脚本复制） | `.agents/skills/<name>/SKILL.md`，必填 `name`、`description`（[文档](https://learn.chatgpt.com/docs/build-skills.md)） | `.agents/skills/<name>/SKILL.md`，必填 `description`；skill、子代理和 MCP 工具共用 20,000 token 预算（[文档](https://antigravity.google/docs/skills.md)） |
| 子代理 | `.claude/agents/<name>.md` | `.codex/agents/<name>.toml`（`name`、`description`、`developer_instructions`），默认开启，AGENTS.md 或 skill 可以要求派子代理（[文档](https://learn.chatgpt.com/docs/agent-configuration/subagents.md)） | `.agents/agents/<name>.md`，由主代理调用 `invoke_subagent`，子代理从空上下文开始，最多嵌套 10 层（[文档](https://antigravity.google/docs/subagents.md)） |
| MCP | 项目 `.mcp.json` | `.codex/config.toml` 的 `[mcp_servers.<name>]`，或 `codex mcp add`（[文档](https://learn.chatgpt.com/docs/extend/mcp.md?surface=cli)） | `.agents/mcp_config.json`，或 `agy mcp add`（[文档](https://antigravity.google/docs/mcp.md)） |

做法：工具统一用命令行暴露，三家都能在终端里跑，不需要为每家各配一个 MCP server；Studio MCP 由 `animgen` 内部直接用 stdio 连接。说明文件只维护一份源：`AGENTS.md`、`.agents/skills/`（Codex 和 Antigravity 直接读）和 `agents/`（子代理）；`scripts/sync_agents.py` 生成 Claude Code 的 skill 和三家各自格式的子代理文件。Codex 和 Antigravity 两边还没在这台机器上实际跑过，装好后要各跑一遍 MVP 第 1 步验证。

**各家模型的视觉能力参考（2026-12-17 查证，选哪个 agent 当评审时参考）**

| | Claude Opus 5.5 | GPT-6.3 Astra |
| --- | --- | --- |
| 视觉输入 | 文本 + 图片，不支持视频（录屏要抽帧） | 文本 + 图片 + 音频 + 原生视频 |
| Roboflow Vision Evals 总分 | 64.5%，53 个模型中第 14 | 78.5%，第 1 |

来源：[Roboflow：Opus 5.5 视觉评测](https://playground.roboflow.com/models/anthropic/claude-opus-5-5)、[OpenRouter GPT-6.3 Astra](https://openrouter.ai/openai/gpt-6.3-astra)、[Unite.AI：Astra 视频 API](https://www.unite.ai/openai-launches-gpt-6-3-astra-with-native-audio-and-video-perception/)

## 系统设计

**系统形态：一个代码 repo + agent 会话（2026-12-17 改）**

系统本体是一个代码 repo：确定性的工具命令、Studio 端脚本、动作库和 rubric，加上一份给 agent 的工作说明（skill）。主循环不再写在 Python 里，而是由运行本仓库的 agent 会话（Claude Code、Codex 或 Antigravity）按 skill 一步步调用工具、自己做判断；不调用任何大模型 API。

| 模块 | 语言 | 作用 |
| --- | --- | --- |
| 主流程 | skill（`.agents/skills/`） | agent 按说明依次做 spec、出候选、看图排序、决定下一步、交人挑；可按需派评审子代理 |
| 工具 | Python / bpy | 调 Roblox 生成器、Kimodo、Blender 重定向、硬指标检查、特效模板 |
| Studio 端 | Luau | 插件或 Studio MCP，负责播放、截帧、搭 KeyframeSequence、挂特效 |
| 动作库和 rubric | Git + 向量索引 | 存已通过的动作、spec、特效模板和评审规则，供检索复用 |

入口只有一个：在仓库里打开任一 agent，说“做一个开出稀有晶石时庆祝的动作”，agent 读 `AGENTS.md` 和 skill 后调用 `animgen` 命令。工具不另做 MCP server，因为三家 agent 都能直接跑命令行。

*Diagram: 生成器和大模型都可以替换，质检和审核闭环才是系统核心 (系统架构 · 4 个生成器，2 层 critic，特效与程序化修饰层，1 个人工闸门)*

便宜的检查先做：硬指标不过的候选不进 Studio 录屏，录屏和 VLM 只花在过了硬指标的候选上。动作选定后才配特效，特效只做一份，不对每个候选都做。所有上线动作都要经过动画师审核这一道人工闸门。

**Agent 工具**

| 工具 | 作用 | 实现 |
| --- | --- | --- |
| `make_spec` | 一句需求 → motion spec | agent 自己写，`animgen context` 给相似 spec 和动作库 |
| `search_library` | 查已发布的动画和范例库，能复用就不生成 | 向量检索 |
| `generate` | 按路由生成 N 个候选 | 现在是本地 Mixamo 库检索；以后接 Kimodo / MotionBricks 推理服务（`generate_animation` 暂不可用） |
| `repair_segment` | 只重新生成有问题的帧段 | Kimodo，其余帧作为关键帧约束 |
| `retarget_r15` | 外部模型输出 → R15 | Blender bpy |
| `build_in_studio` | 关节数据 → KeyframeSequence → 临时 ID | Studio MCP `execute_luau` |
| `hard_check` | 起止姿势、命中帧、位移、脚滑、穿模、循环接缝，返回带帧号的诊断 | Python |
| `make_vfx` | 选定动作后，在关键帧加 KeyframeMarker，套用特效模板（粒子、光效、拖尾、镜头震动、音效） | agent 写 `vfx.json`，`animgen vfx` 截帧验证并导出；运行时 `VfxRuntime.bind` 用 `GetMarkerReachedSignal` 触发 |
| `add_procedural` | 叠加脚贴地（锁脚、补步、贴合不平地面）、看向、手部到位 | `studio/src/ProceduralLayers.luau`（IKControl + 关节 Transform），`bind` 挂到动作轨道；`animgen vfx --playtest` 验证；`vfx-auto` 自动起草 |
| `capture` | 在三种官方体型上逐帧推进并截图，拼成联系表 | `animgen preview`：编辑模式 `StepAnimations` + `screen_capture` |
| `vlm_review` | 按 rubric 打分、排序、写出带时间点的问题 | agent 或评审子代理看联系表，写 `reviews.json`，`animgen rank` 出排序 |
| `submit` / `escalate` | 送动画师审核 / 预算用完转人工 | 审核队列 |

**Motion spec 示例**

```json
{
  "clip": "geode_rare_celebrate_01",
  "category": "emote",
  "router_hint": "mixamo",
  "rig": "R15",
  "fps": 30, "frames": 60, "loop": false,
  "priority": "Action",
  "start_pose": "idle_default", "end_pose": "idle_default",
  "keyframes": [
    {"frame": 0,  "pose_ref": "idle_default"},
    {"frame": 20, "desc": "both fists raised overhead, small hop"},
    {"frame": 59, "pose_ref": "idle_default"}
  ],
  "contacts": {"LeftFoot": [[0, 14], [30, 59]], "RightFoot": [[0, 14], [30, 59]]},
  "text": "an excited celebration after opening a rare geode",
  "test_bodies": ["Masculine", "Feminine"],
  "n_candidates": 8
}
```

特效不写在 spec 里：动作选定后，agent 另写 `out/<clip>/vfx.json`（marker、特效模板和参数、程序化修饰），格式见 `animgen-vfx` skill。

**主循环（逻辑示意：由 agent 按 skill 执行，不是 Python 代码）**

```python
def produce_clip(request, budget):
    spec = make_spec(request, examples=memory.similar_specs(request))
    hit = search_library(spec)
    cands = [hit] if hit else generate(spec.router_hint, spec, n=spec.n_candidates)

    for _ in range(budget.max_rounds):                      # 3–5 轮
        cands = [c if c.rig == "R15" else retarget_r15(c) for c in cands]
        checks = {c.id: hard_check(c, spec) for c in cands}
        passed = [c for c in cands if checks[c.id].ok]
        if passed:
            videos = {c.id: capture(build_in_studio(c), spec.test_bodies) for c in passed}
            ranked = vlm_review(passed, videos, spec,
                                rubric=memory.rubric(spec.category),
                                refs=memory.accepted_examples(spec.category))
            if ranked[0].score >= budget.accept_threshold:
                best = ranked[0]
                fx = make_vfx(best, spec)                    # 特效只给选定的动作做
                fx = add_procedural(best, spec, fx)
                return submit(best, fx, spec)               # 动画师连同特效一起审核，通过后 Save to Roblox
        action = agent_decide(spec, checks)                 # 读帧号级诊断
        if action.kind == "repair":
            cands = repair_segment(action.target, action.frames, spec)
        elif action.kind == "edit_spec":
            spec = action.new_spec
            cands = generate(spec.router_hint, spec, n=spec.n_candidates)
        elif action.kind == "switch_model":
            cands = generate(action.model, spec, n=spec.n_candidates)
    return escalate(spec, top_k(cands, 3))
```

**反馈回流（不训练模型）**

- 打回原因归纳成 rubric 规则，critic 和 planner 都读
- 通过的 spec 和动画进范例库，供检索复用和 few-shot 参考
- 动画师手修过的关键姿势进姿势库，spec 里用 `pose_ref` 引用
- 按动作类别统计通过率，长期过不了的类别直接转人工或 Animation Capture
- 通过审核的特效脚本整理成模板，进特效模块库，下次按元素和类别直接套用

## 里程碑与排期

按 8 周排，每个阶段末尾过一道闸门；实习周期确定后再整体压缩或拉长。

*Diagram: 八周五个阶段，对应下面的 5 步 MVP 路线，每个阶段末尾过一道闸门 (项目路线图 · 原生生成跑通 → 硬指标 → 特效与修饰 → 接入 Kimodo → 修复与 critic A/B)*

**MVP 路线（2026-12-17 确定第一步）**

1. 暂不接 PC，动作来源改用本地 Mixamo 库（2026-12-17 改：实测发现 `generate_animation` 不可用，Max 选了先用 Mixamo 跑通、Kimodo 后接）：手写 spec → 按关键词从 Mixamo 库取 3 个候选 → Blender 读骨骼并换算成 R15 → `execute_luau` 搭 KeyframeSequence → 编辑模式逐帧截帧（两种体型）→ agent 看图排序 → 人挑。入口是 `animgen preview / rank / pick`。完成标准：3 个动作（出拳连击、双手施法、胜利庆祝）跑通。**2026-12-17 已完成。** 不统计 agent 和人挑的一致率（Max 2026-12-17 决定：要统计就得人逐个复核，人工成本太高）
2. 加 Python 硬指标（时长、起止姿势接 idle、脚滑），不合格的候选不录屏。完成标准：每个候选有带帧号的诊断。**2026-12-17 已完成**，结果见“第 2 步结果”
3. 加绑定特效和程序化修饰，仍然不需要 PC：给第 1 步的动作加 KeyframeMarker，由 LLM 写 Luau 特效和 IK 修饰。完成标准：2 个开晶石动作配好元素特效，在 Studio 里播放时特效和关键帧同步。**2026-12-17 已完成**（用施法和庆祝代替开晶石动作），结果见“第 3 步结果”
4. 接 3090 上的 Kimodo，经 bpy 重定向到 R15，用 `execute_luau` 搭 KeyframeSequence。完成标准：1 个带姿势约束的光环展示动作在两种体型上都能播放，并配好特效。**2026-12-19 已完成**（实际没用 bpy，见“第 4 步结果”）
5. 局部修复、rubric 回流；同一批候选分别让 Claude Code、Codex、Antigravity 的 agent 评审，看排序是否稳定（只比模型之间，不做人工标注）

**MVP 动作清单（初拟，第 1 周和团队确认）**

| 类别 | 动作 | 数量 | 首选生成器 |
| --- | --- | --- | --- |
| 开晶石 | 举起晶石摇晃、普通结果、稀有结果庆祝、超稀有结果狂喜、失望 | 5 | Roblox 原生 / HY-Motion |
| 光环展示 | 力量型待机姿态、优雅型待机姿态、获得新光环的展示 | 3 | Kimodo（姿势约束） |
| 社交表情 | 挥手、鼓掌、跳舞 × 2、坐下待机 | 5 | Roblox 原生 / HY-Motion |
| 活动岛 NPC | 摊主待机、招手吆喝、递东西、思考 | 4 | Kimodo / HY-Motion |
| 移动（可选） | 自定义 idle、走、跑 | 3 | MotionBricks |

移动类会替换所有玩家的默认动作，影响面最大，只在团队明确要求时才做。开晶石和光环展示两类要配绑定特效，特效颜色和元素跟随玩家当前的光环。

## 成功指标与验收标准

验收看动画师实际省下多少工作，不看公开榜单分数。下面的目标是初定值，第 2 周测完基线后再校准。

| 指标 | 定义 | MVP 目标（初定） |
| --- | --- | --- |
| 动画师接受率 | 审核结果为“不改”或“小改”的 clip 占比 | ≥ 50% |
| 单 clip 动画师工时 | 从拿到候选到发布的人工时间，对比纯手工制作 | 减少 ≥ 50% |
| 引擎内可用 | 在 Masculine 和 Feminine 两种体型上都能播放，起止姿势能接 idle | 100%（硬性要求） |
| 特效同步 | 特效触发时刻和对应关键帧的偏差 | ≤ 1 帧 |
| 自动部分耗时 | 从一句需求到进入审核队列 | ≤ 30 分钟 / clip |
| 单 clip 成本 | GPU + LLM token | 只记录，不设目标 |

**验收标准**

1. MVP 动作包约 20 个 clip，全部通过人工审核并上传成 Roblox Animation 资产
2. 系统能从一句需求无人干预地跑到审核队列
3. 每个被打回的 clip 都留下原因，并已归纳进 rubric

## 风险与待确认问题

最大的风险不在技术，而在需求：这是一款以界面和数值为主的增量游戏，动作需求量可能不大，第 1 周必须和团队对齐动作清单。

| 风险 | 影响 | 对策 |
| --- | --- | --- |
| 游戏动作需求量小 | 项目对这款游戏的回报不足 | 第 1 周确认动作清单；系统设计成与具体游戏无关的通用工具 |
| Roblox 推出更完整的原生 AI 动画 | 生成环节被平台取代 | Roblox 已表示未来用 Cube 根据自然语言生成包含动画的完整场景（[Roblox 新闻稿](https://about.roblox.com/newsroom/2026/02/accelerating-creation-powered-roblox-cube-foundation-model)）；系统的价值放在 spec、质检、审核和记忆层，生成器随时可替换 |
| 生成器接口变动 | 接口或质量变动 | 路由层把生成器抽象成统一接口 |
| 脚本搭 KeyframeSequence 的精度不够 | 动画在 Roblox 里变形或抖动 | 第 1–2 周做技术验证；备选走 FBX 手动导入 |
| 全自动上传（2026-12-21 找到路径） | 第一次真上传还没做；资产归属错了游戏里放不出来 | `animgen publish` 默认只列计划；第一次上传前和 Max 确认账号或群组，发到游戏所有者名下 |
| 外部模型商用许可不清楚 | 产出不能上线 | 法务确认前只做内部原型；Roblox 原生生成器目前不可用，MVP 先用 Mixamo（可商用，原始文件不再分发） |
| Roblox 原生 `generate_animation` 迟迟不开放 | 基线生成器缺位，表情类动作要靠别的来源 | MVP 用 Mixamo 检索顶上；Studio 每次更新后重测一次 |
| R15 关节少，没有手指和脊柱中段 | 复杂动作重定向后失真 | 硬指标加扭曲检测；长期通不过的类别直接转人工 |
| 特效风格和游戏现有 VFX 不一致 | 特效看起来像外来素材 | 先读游戏里现有特效做参考，和负责 VFX 的 ADAMmrkeks 对齐风格；特效同样经过动画师审核 |
| VLM critic 不可靠 | 挑出的候选不是最好的 | 不逐个人工复核（成本太高）；人本来就要从前几名里挑，排序只决定先看哪个；动画师打回的原因归纳进 rubric |

**待确认问题**

- [ ] 游戏的玩家角色用 R15 还是 R6？
- [ ] 第一批需要哪些动作？谁来提需求？
- [ ] 谁来当审核动画师？
- [ ] 我是否有这个 place 的编辑权限？动画用哪个账号或群组发布？
- [ ] 外部模型在哪里跑，GPU 谁提供？
- [ ] MotionBricks、HY-Motion 能否商用（法务）？Kimodo SOMA 权重已确认可商用（见“第 4 步结果”）
- [ ] 3090 那台 PC 什么时候可用？
- [ ] 游戏有没有自己的 idle？有的话换掉默认 idle 作为淡入淡出的参照
- [ ] Roblox 使用条款 §3.6.1 的 AI 披露要求是否覆盖用 `generate_animation` 做的动画？
