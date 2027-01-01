# Infinity Elements 动作量产 Agent 系统立项书

Dec 16, 2026 · @Max Huang · 最后更新 Dec 31, 2026

## 项目概述

本项目为 Roblox 游戏 Infinity Elements Incremental 搭一套工具，让前沿大模型能从一句话做出 Roblox 里能用的人形动作和特效，不训练模型。**交付的是工具本身（代码、流程、检查和 skill），做出来的动作和特效只是验证工具的样本**（Max 2026-12-22 定）。动作由前沿大模型直接写成“动作程序”，编译成 Roblox R15 动作并自动质检（2026-12-25 起的默认；Kimodo 等现成生成模型用配置切换），过线后导出，由人决定是否上传为 Roblox Animation 资产。运行本仓库的 agent 会话（Claude Code、Codex 或 Antigravity）负责所有判断，同时用 Luau 给动作配上绑定特效和程序化修饰，让一个动作成为完整的“技能”或“展示”。第一期只做人形角色，怪物放到后续。

**游戏现状**（2026-12-16 查看 [Roblox 游戏页](https://www.roblox.com/games/90203655609942/Infinity-Elements-Incremental)）：

| 项目 | 数据 |
| --- | --- |
| 开发方 | BooMooBlox 社区；主程 optiotical，联合负责人兼建模 FallenInTheStar，VFX 与数值 ADAMmrkeks，作曲 zSeerified |
| 类型 | Simulation / Incremental Simulator，服务器容量 12 人 |
| 玩法 | 买升级、刷属性、开晶石（geode）、收集光环（aura）；Update 3 加入糖果活动岛 |
| 热度 | 在线 1 人，访问 499.0K+，收藏 7,098，点赞 4,720 / 点踩 452 |
| 最近更新 | 2026-12-15 |

**为什么做**：团队名单里没有专职动画师，而游戏里需要动作的地方不少：开出稀有晶石时的庆祝动作、光环展示姿态、活动岛 NPC、展示台表情动作（具体需求待和团队确认）。目前游戏在线人数很低，所以这个项目的价值主要在于做出一个可复用的工具，而不是只为这一款游戏的回报。

## 当前进展（2026-12-29）

**结论**：一句话进、成品出已经跑通。agent 自己写动作程序和特效程序，中间不需要人。动作过硬指标、看图核对后直接选定（2026-12-28 起，见“动作流程简化”）；特效由两位独立评审打分，平均到 0.7 才算过线，没过自动返工。**工具比裸模型强在特效，动作上没测出来**：2026-12-28 的两次小测试，特效高 0.116 分，动作打平（见下）。两批完整走流程的新描述，动作在流程内评审里 11/11 过线（5 句加 6 句）；特效在前一批当时是 3/5，没过的两句后来由 agent 自己造新画笔重做，也在 Studio 过线；后一批的 6 句在和裸模型的对比里最多改一次，6/6 过线。2026-12-29 又修了几处动作通病（手插进腿、单膝跪地时另一只脚悬空），在 Studio 播放核对过。手机帧率没测，也还没接进真实游戏。0.7 分是同类模型看静态图打的，没有人工盲评。

| 现在能做什么 | 做到什么程度 | 详情（都在附录） |
| --- | --- | --- |
| 一句话写动作（默认，不用 Kimodo 和 PC） | 流程内评审：2026-12-26 的 5 句 5/5、2026-12-28 的 6 句 6/6 过线（后一批换两位评审重打是 4/6）。6 句旧考题的同轮小对比：动作程序 0.71，Kimodo 完整流程 0.63，裸 Kimodo 0.44 | “用前沿模型写动作程序”“动作程序接进一句话流程”“现在的工具对裸模型” |
| 写特效并过质量关 | 同一批 5 句最终都过线，其中两句靠自造画笔重做，都是贴线过。2026-12-28 另外 6 句，最多返工一次，终评 6/6 过线，平均 0.784 | “前沿模型写特效”“现成画笔不够，让模型自己造” |
| 编译时自动处理的动作毛病 | 手和前臂躲开腿：旧动作 28 版里明显插腿的帧从 143 降到 12；单膝跪地时另一只脚踩回地面；空翻和翻滚时脚、膝盖可以跟着身体写。会不会让画面分数更高没测 | “再挖一层 GameFactory-3A”“单膝跪地时另一只脚悬空”“空翻、翻滚时脚和膝盖跟着身体走” |
| 局部改稿 `animgen revise` | 8 条修改要求全部做到，范围外 0 处改动。价值是保证别处不坏，画面质量和直接改打平 | “局部改稿” |
| 不开 Studio 写动作、预览特效 | 动作的截帧、评审、返工全能离线跑完；特效离线图只给作者改稿用，打分和发布仍要 Studio | “动作环节不再依赖 Studio”“不开 Studio 也能看特效” |
| 走跑和待机循环、运行时修饰 | 自动找接缝；脚贴地、看向、手部到位在 playtest 里实测过 | “循环动作自动找接缝”“程序化修饰层” |
| 发布进游戏 | 上勾拳已发到 Max 个人账号，用真实资产 ID 播放正常；动作程序做的动作还没发过 | “自动上传进游戏” |

**工具比裸模型好多少（2026-12-28，两次小测试，各 6 句）**

**特效：测出了提升。** 用 Studio 截图，同轮盲评，工具最终版平均 0.784，裸模型最终版 0.668，差 +0.116（95% 区间 +0.058 到 +0.170），过线 6/6 对 2/6。两组都看过一次 Studio 截图、最多改一次。见附录“特效：现在的工具对裸模型”。

**动作：没测出提升。** 6 句新描述，同轮盲评，工具最终版平均 0.693，裸模型随手一版平均 0.675，差 +0.018（95% 区间 −0.031 到 +0.065）。这次的裸模型是同一个前沿模型自己写脚本、自己画图看，见附录“现在的工具对裸模型”。2026-12-23 的 0.43 → 0.71 比的是裸 Kimodo，不能拿来说明现在这版。之后的小改动里，“看准出手部位”没测出提升，“先定关键姿势”偏低、没有合并（见“今晚的改动到底有没有让动作变好”）。

**早期定下、仍然有效的几件事**

- **第 1 步改用 Mixamo**（只用于当时跑通流程，现在默认是动作程序）：Studio 0.751 的 MCP 和 Studio 内的 Assistant 都没有 `generate_animation`，基线生成器接不上。Max 选了先用 Mixamo 现成动作跑通流程、Kimodo 后接。Mixamo 可商用、不用署名，但原始文件不再分发，所以只放本地、不进 git（[Mixamo FAQ](https://helpx.adobe.com/creative-cloud/faq/mixamo-faq.html)）。
- **不调用任何大模型 API**（Max 决定）：写 spec、编排、看图评审、写特效、整理 rubric 都由运行本仓库的 agent 会话自己做，Python 只提供确定性的 `animgen` 命令。说明文件只维护一份（`AGENTS.md`、`.agents/skills/`、`agents/`），同步脚本生成 Claude Code、Codex、Antigravity 各自的格式。目前只在 Claude Code 里实测过。
- **不统计模型和人的一致率**（Max 决定）：要统计就得人逐个复核，人工成本太高。2026-12-20 起也不再由人挑选，由 agent 自动选定。
- **clip 里不做过渡**（Max 决定）：烘焙过渡会占掉 2 秒 clip 的一半。改成由游戏播放时用 `AnimationTrack:Play(fadeTime)` / `Stop(fadeTime)` 和 idle 混合，系统给出建议淡入淡出时间，随导出文件一起交付（[AnimationTrack](https://create.roblox.com/docs/reference/engine/classes/AnimationTrack)）。

**已知限制**

| 限制 | 影响 | 计划 |
| --- | --- | --- |
| 特效画法不够（2026-12-26；2026-12-28 已改做法） | 5 句新描述里扫堂腿水花和后空翻残影三轮都没过，只能用椭球和薄片拼 | 不再由我们一种一种加：agent 自己写代码造新画笔（见“现成画笔不够，让模型自己造”）。两句已重做并在 Studio 过线 |
| 特效层数偏多，手机帧率没测（2026-12-26） | 过线的三条用了 21、147、437 层；光带以前没计入，见“腾空物理检查和特效计数” | `animgen vfx` 现在报手机上最忙一帧的光带数，提醒线 400 是初定值，要在真机上测帧率来定；手机试玩以后再说 |
| 评审是同类模型、只看静态图 | 看不出节奏、抖动和短促停顿；换一轮评审分数能漂约 0.1，其中一大块来自同一轮里的同伴：旁边放个差的，同一个动作平均高 0.08（见“评审先说看到了什么，再看原句”）。所以贴着 0.7 过线不可靠：2026-12-28 流程内 6/6 过线的动作，换两位评审重打只有 4/6 | 评审任务附逐帧回放和单帧异常提示（见“逐帧动作复核”）；重要动作在 Studio 里播放看一遍 |
| R15 没有手指关节 | 出拳时手是张开的，靠动作改不了 | 换手部网格，或接受张手 |
| 编辑模式里 IKControl 不生效、粒子不到 1 秒就消失 | 程序化修饰只能在 playtest 里检查；特效预览要慢放截图 | 已在 `animgen vfx` 里处理 |
| 锁脚（2026-12-21 已重做） | 旧版的左脚没改善、脚陷地 0.1–0.18 stud 都已解决。还剩：动画本身在地上拖着脚走（直拳的弓步，右脚 2.9 stud）只能降到约 1 stud；骨盆下沉只在代码里，没在“地面比站立处低”的场景实测 | 拖脚走的动作交给评审和局部修复；以后加一个坑洼地面的检查 |
| 2026-12-29 之前导出的动作 | 用不上之后的修正，例如跪地脚要靠导出文件里新加的记录 | 要用时重新导出 |
| 几处已知小毛病（2026-12-29） | 扫堂腿左脚短暂抬起，最高 0.20 stud，Feminine 左膝外张；侧翻推掌左脚蹬地时 6 次里有 2 次贴地滑 0.2–0.4 stud；跪着的小腿陷地约 0.11 stud | 前两条 Max 同意先不改；小腿陷地还没安排 |
| 特效风格和调色板是占位 | 可能和游戏现有 VFX 不一致。2026-12-20 加了高级特效层后，效果强度和颜色更显眼，风格偏差也更明显 | 和 ADAMmrkeks 对齐；元素风格集中在 `Elements.luau`，配方强度集中在 `library/vfx_recipes/`，对齐时只改这两处 |
| 关节翻转阈值 45° 未标定 | 正常出拳单帧也能到 43°，可能误挡 | 拿前 50 个 clip 标定 |
| Codex 和 Antigravity 没实测 | 跨 agent 兼容只是按文档设计 | 装好后各用 `animgen auto` 跑一句 |
| `generate_animation` 还没试过 | 缺少 Roblox 原生基线。2026-12-21 起已出现在 Studio MCP 工具列表里 | 待重测，默认流程不依赖它 |

**下一步**

- **先做，有截止日期**：2027-02-18 前，在开启新关节的副本里测修饰层和游戏代码，见“Roblox 平台的新变化”。还没开始。
- **建议，待 Max 决定**：特效做一次小的拆除实验，看提升来自画笔、说明还是评审。
- **以后再说（Max 2026-12-27 决定先不做）**：手机试玩和测帧率，把动作接进真实游戏。

## 目标与范围

目标：做一套工具，把前沿模型做游戏动作和特效的能力放大出来。输入一句需求，自动产出能直接在 Roblox 里播放的 R15 动画，以及挂在动画关键帧上的特效和程序化修饰，中间不需要人挑选或修改。工具好不好，看它比直接用裸模型强多少，不看攒了多少个动作。

**范围原则（2026-12-17 确定）**：核心是人物动作，只往外扩一步，扩到“代码能直接产出好结果”的部分。动作、特效和程序化修饰都由前沿大模型写成代码或数据，由确定性的工具编译和检查。原来认为大模型不擅长直接产出骨骼运动，所以动作交给生成模型；2026-12-25 的对比推翻了这一条，动作改为默认由大模型写动作程序，生成模型留作可切换的来源。

**做**

- 人形角色动作：玩家头像和人形 NPC，统一用 R15 骨架
- 由前沿模型写动作程序，现成生成模型（Kimodo）可切换；不训练、不微调
- 自动重定向到 R15、自动质检、自动渲染预览
- 动作过硬指标、看图核对后选定；特效由两位独立评审代理打分、自动返工，过线后导出，上传由人决定
- 评审和返工结果回流到 rubric 和返工账本（不存动作供检索复用）
- 动作绑定特效：粒子、光效、拖尾、镜头震动、音效触发，由 Luau 代码生成，挂在动画的关键帧标记上（例如出拳那一帧炸开元素特效）
- 程序化修饰：IK 看向目标、脚贴地、呼吸起伏，用 Luau 和 IKControl 叠加在动作上

**第一期不做**

- 怪物、四足和其他非人形骨架
- 训练或微调任何模型
- 把动画接进游戏的正式脚本：系统只负责在 Studio 里测试播放，接线由游戏团队做；什么时候接，以后再说
- 面部和手指动画
- 场景和地图：和动作是两条不同的生产线，游戏已有场景
- 物理系统：用 Roblox 引擎自带物理，最多在特效里用一点
- 发布到线上游戏：上线前由游戏团队手动发布

**交付物**（都属于工具；动作和特效是验证样本，不设数量要求）

1. Agent 系统代码仓库：工具命令、Studio 端脚本、rubric 和特效画笔，加上给 Claude Code、Codex、Antigravity 共用的 skill 和子代理说明
2. Motion spec 的 JSON schema
3. R15 重定向和导出脚本（Blender bpy）
4. 评测题目、匿名评分记录和返工账本
5. 特效与程序化修饰的 Luau 模块库（按元素和动作类别做成可复用模板）
6. 使用文档

## 系统设计

**系统形态：一个代码 repo + agent 会话（2026-12-17 定，2026-12-26 按现状重写）**

系统本体是一个代码 repo：确定性的工具命令、Studio 端脚本、特效模板和 rubric，加上一份给 agent 的工作说明（skill）。判断由运行本仓库的 agent 会话（Claude Code、Codex 或 Antigravity）做，流程由 `animgen auto` 状态机推进；不调用任何大模型 API。

| 模块 | 语言 | 作用 |
| --- | --- | --- |
| 主流程 | skill（`.agents/skills/animgen-auto`）+ 状态机（`src/animgen/auto.py`、`rework.py`、`vfx_review.py`） | 状态机给出下一步，agent 写动作、派评审、返工、写特效 |
| 工具 | Python / Blender | 编译动作程序、硬指标、截帧拼图、匿名评审任务、特效程序、导出和发布 |
| Studio 端 | Luau（`studio/src/`、`library/vfx_templates/`） | 搭 KeyframeSequence、逐帧截图、运行时特效和程序化修饰 |
| 规则和记录 | Git（`library/`） | spec、动作程序、特效计划和自造画笔、rubric、错误标签、考试记录、返工成效账本 |

入口只有一个：在仓库里打开任一 agent，说“做一个开出稀有晶石时庆祝的动作”，agent 读 `AGENTS.md` 和 skill 后调用 `animgen` 命令。工具不另做 MCP server，因为三家 agent 都能直接跑命令行。

**一个动作怎么走完**

```mermaid
flowchart LR
    U[一句话] --> P[作者代理写动作程序]
    P --> C[编译 + 硬指标]
    C --> S[截帧 + 逐帧回放，Studio 或离线]
    S --> J[看图核对，选一版，不打分]
    J -->|有明显的坏| E[改程序，最多 2 次]
    E --> C
    J -->|能用| V[作者代理写特效程序，不够用就造画笔]
    V --> K[两位独立评审]
    K -->|不到 0.7，从最好的一版接着改，最多评 3 轮| V
    K -->|过线| X[导出 Luau，人决定是否上传]
```

- 特效的作者和评审是不同的代理，两位评审也互相独立。
- 动作核对只拦明显的坏，最多改 2 次；仍不行就停下报告，不放行。用户想改时用 `animgen revise`。
- Kimodo 生成的动作仍走两位评审加返工；动作程序要恢复评审，设 `motion_review = true`。
- 便宜的检查先做：硬指标不过的候选不截帧。特效只给选定的动作做一份。
- 没有 Studio 的机器做到特效草稿为止，选定的动作和特效计划提交后，在 Mac 上用 `animgen auto resume` 接着评审、导出。
- 流程里没有人工挑选，也不从动作库检索复用（Max 2026-12-20、12-21 定）。上传要人点头。
- 默认配置在 `config/animgen.toml`：`default = "program"`、`motion_review = false`、`rework = true`、`vfx_review = true`。改用 Kimodo 是一行配置，要开着 PC。

**主要命令**（完整清单见 `src/animgen/cli.py` 开头）

| 命令 | 作用 |
| --- | --- |
| `animgen auto start / next / status / resume` | 推进整条流程，返回下一步该做什么；`resume` 接着做别的机器上选定的动作 |
| `animgen program check` | 写动作程序时离线自查：写法、硬指标、编译改动了什么、方块人图 |
| `animgen revise open / retime / check` | 局部改稿：只动点名的部位和帧，核对别处没变 |
| `animgen vfx` | 挂特效截帧、查 marker 同步、导出；`--draft` 边写边看（没有 Studio 时离线预览）；`--playtest` 查脚贴地、看向、手部到位 |
| `animgen dynamic motion / play` | 逐帧复核动作、复核试玩录像 |
| `animgen publish`、`game-kit` | 发布成 Roblox Animation 资产（默认只列计划）、生成游戏侧代码包 |

**Motion spec**：字段见 `src/animgen/datatypes.py` 的 `MotionSpec`，动作程序写在 `program.variants` 里，轨道写法见 `src/animgen/tools/program.py` 开头和 `animgen-program` skill，实例见 `library/specs/`。特效另写 `out/<clip>/vfx.json`，格式见 `animgen-vfx` skill。

**反馈回流（不训练模型）**

- 固定错误标签表（`library/rubric/error_tags.json`）把评审意见变成可执行的返工指令。
- 返工账本（`library/rework/`）只记“哪种改法对哪种毛病有效”，写进下一次的返工任务，不存动作供复用。
- 打回原因归纳成 rubric 规则，作者和评审都读（`animgen-curator` 还是草稿）。

## Roblox 平台约束

有三条约束决定了系统的形态：骨架统一用标准 R15；在 Studio 里可以用临时 ID 测试播放，不用上传；正式上线必须上传成 Animation 资产。原来打算第一期手动发布；2026-12-21 找到了 Studio 里 `CreatePlatformContentAsync` 这条全自动路径（见“自动上传进游戏”），资产要发到游戏所有者名下。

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
| `Animator:StepAnimations` 可以手动推进动画，官方示例用于在 Studio 里预览（[Animator](https://create.roblox.com/docs/reference/engine/classes/Animator)）；配合 `execute_luau` 在编辑模式下逐帧推进，再用 `screen_capture` 截帧 | 预览不进 playtest，截帧时间点可以精确控制；2026-12-17 实测可行（见附录“MVP 第 1–4 步和高级特效层”） |
| `Keyframe:AddMarker` 可以给关键帧加 KeyframeMarker（[Keyframe](https://create.roblox.com/docs/reference/engine/classes/Keyframe)） | 搭 KeyframeSequence 时直接写入特效 marker，运行时用 `GetMarkerReachedSignal` 触发 |
| 商用：Roblox 使用条款 §5.3 写明不对生成内容主张新的知识产权，但不保证生成结果唯一，也不提供赔偿；§3.6.1 的 AI 披露要求是否覆盖制作阶段用 AI 做的动画，条款没写清（[Roblox Terms of Use](https://en.help.roblox.com/hc/en-us/articles/52986395990932-Roblox-Terms-of-Use)） | 可以商用，但撞车风险自担；AI 披露问题列入待确认 |
| IKControl 只在 playtest / 游戏里生效；读部件位置拿到的是上一帧 IK 后的结果，`PreSimulation` 里关节 Transform 才是这一帧动画本来的姿势；Position 类型会重解整条链；IK 遵守 Avatar Joint Upgrade 加的 BallSocketConstraint 角度限制（[IKControl](https://create.roblox.com/docs/reference/engine/classes/IKControl)、[AnimationConstraint](https://create.roblox.com/docs/reference/engine/classes/AnimationConstraint)；后三条是 2026-12-21 实测） | 程序化修饰从关节 Transform 正向算动画姿势，手脚用 Transform 类型 IK，生效时临时放开关节限制，见“程序化修饰层” |
| Animation Capture 可以把单人、15 秒以内的视频转成 R15 动画（[Animation capture](https://create.roblox.com/docs/animation/capture)） | 备用路径：模型做不好的动作，拍参考视频转换 |
| 装了 HumanoidRigDescription 的自定义角色可以播放任意 R15 动画（[Adaptive Animation](https://create.roblox.com/docs/characters/adaptive-animation)） | 二期做怪物和特殊 NPC 时可以走这条路 |
| 测试角色可以选 Masculine 或 Feminine 体型（[Import emotes](https://create.roblox.com/docs/avatar/emotes/import)） | 每个动画至少在两种体型上检查穿模 |

## 技术选型

动作默认由 agent 写动作程序（2026-12-25 起），生成模型只作可切换的来源。以下是选型经过。生成器原计划选四个：Roblox 自带的 `generate_animation` 直接输出 R15 作为基线，三个外部开源模型各补一块短板。2026-12-17 实测 `generate_animation` 不可用，MVP 先用 Mixamo 动作库检索顶上，第 4 步接 Kimodo。动画进 Roblox 的主路径是：agent 通过 MCP 运行 Luau 脚本，直接在 Studio 里搭出 KeyframeSequence。

| 环节 | 选择 | 用途 | 风险或待核对 |
| --- | --- | --- | --- |
| Agent 编排 | 运行本仓库的 agent 会话（Claude Code / Codex / Antigravity），按 skill 调用 `animgen` 命令；不调 API | 拆需求、写 spec、选路由、读诊断、决定修复方式、看图评审 | 批量生产时要有会话开着；Codex 和 Antigravity 还没实测 |
| 生成器：基线 | Roblox `generate_animation`（[Studio MCP](https://create.roblox.com/docs/studio/mcp)） | 直接出 R15 动画，链路最短 | **2026-12-17 实测：Studio 0.751 的 MCP 和 Studio 内的 Assistant 都没有这个工具**；2026-12-21 起工具列表里已经出现，还没调用过，待重测 |
| 动作来源：MVP 第 1 步临时用 | Mixamo 现成动作库（Max 手动下载 FBX）→ Blender 读骨骼 → 换算成 R15 关节旋转 | 在 Kimodo 接好之前跑通整条流程；现在不用，也不做检索（Max 2026-12-21 定） | 可以用在商业游戏里、不用署名（[Mixamo FAQ](https://helpx.adobe.com/creative-cloud/faq/mixamo-faq.html)）；不能再分发原始文件（[Adobe 社区，2022](https://community.adobe.com/t5/mixamo-discussions/mixamo-faq-licensing-royalties-ownership-eula-and-tos/td-p/13234775)，官方 FAQ 没写明），所以原始 FBX 和换算缓存只放本地、不进 git |
| 动作来源：默认（2026-12-25） | agent 写动作程序，`tools/program.py` 编译成 R15 | 所有人形动作 | 翻腾类：后空翻、前空翻、侧空翻都在 playtest 里播放过（2026-12-29 前），鱼跃前滚翻只截过图、没在 playtest 播放；走位长的还没试 |
| 生成器：精确约束（可切换） | [Kimodo](https://research.nvidia.com/labs/sil/projects/kimodo/docs)：文本 + 全身关键帧、末端位置、2D 路径 | 带指定姿势的动作（光环展示、命中帧、起止姿势） | **2026-12-19 已接通**；只用 SOMA 权重（NVIDIA Open Model License，可以商用，[HF](https://huggingface.co/nvidia/Kimodo-SOMA-RP-v1.2)）；文本编码器 Llama-3-8B 有标注义务，见 SETUP.md |
| 生成器：移动和衔接 | [MotionBricks](https://xbpeng.github.io/projects/MotionBricks/index.html)：目标姿势和根轨迹驱动，实时生成 | idle、走、跑、转身、起停 | 还没接。代码 Apache-2.0，SOMA 权重按 NVIDIA Open Model Agreement 可以商用（[模型卡](https://huggingface.co/nvidia/MotionBricks/blob/main/soma/README.md)）；附带的动作样例只许评估，不能用 |
| ~~生成器：文本理解~~（已排除） | [HY-Motion 1.0](https://github.com/Tencent-Hunyuan/HY-Motion-1.0)：十亿参数级，覆盖 200 多种动作 | 不用；表情、庆祝这类动作改由动作程序做 | **许可不允许全球上线的游戏使用**：产出不能在欧盟、英国、韩国使用或分发（[许可 §5c](https://github.com/Tencent-Hunyuan/HY-Motion-1.0/blob/master/License.txt)）；月活门槛是 100 万，不是之前写的 1 亿 |
| 重定向 | 纯 Python 旋转换算：Mixamo 用 Blender 读 FBX 后换算；Kimodo 的 npz 自带世界旋转，不需要 Blender | 外部模型的标准人体 → R15 | R15 没有脊柱中段和手指，重定向后要检查扭曲 |
| 进 Roblox | `execute_luau` 根据关节旋转数据搭 KeyframeSequence，再用临时 ID 播放 | 全自动预览，不经过 FBX 导入界面 | 关键帧数量和精度需要技术验证；备选：FBX + Animation Editor 手动导入 |
| 预览 | Studio 编辑模式逐帧 `StepAnimations` + `screen_capture`，拼成联系表；没有 Studio 时用 Blender（动作）和 luau 命令行（特效）离线出图 | 给 agent 评审看 | 已实测可行；程序化修饰要在 playtest 里看，特效打分要用 Studio 截图 |
| 硬指标 | Python 脚本，处理关节轨迹 | 起止姿势、命中帧、位移、脚滑、穿模、循环接缝 | 阈值需要用前 50 个 clip 标定 |
| VLM critic | agent 会话或评审子代理看截帧联系表 | 按 rubric 打分排序 | 不做系统性校准（人工成本高）；靠评审标签和返工结果更新 rubric |
| 记忆 | Git 仓库：spec、rubric、返工账本、特效画笔 | 记住规则、哪种改法有效、造过的画笔；动作不检索复用（Max 2026-12-21 定） | 账本能不能让返工更快过线还没有数据 |

## 大模型的角色与选型

大模型负责规划、编排、评审、写代码，2026-12-25 起也写动作本身（动作程序，由代码编译成关节旋转）。**不调用任何大模型 API**（Max 2026-12-17 确定）：这些角色全部由运行本仓库的 agent 会话（Claude Code、Codex 或 Google Antigravity）自己承担，Python 只提供确定性的工具命令。

| 角色 | 做什么 | 运行时机 |
| --- | --- | --- |
| 动作作者 | 一句需求 → 动作程序（各部位的轨道、命中帧、要保住的姿势）；没过线时按评审意见改 | 每个 clip |
| 编排 | 按 `animgen auto` 给的下一步派作者和评审，看图核对动作 | 每个 clip |
| 评审 | 两位互相独立，看匿名截帧联系表，先写看到什么，再看原句、按 rubric 打分 | 特效的每一轮；动作只在 `motion_review = true` 或用 Kimodo 时 |
| 工程师 | 写 bpy 重定向、Python 硬指标、搭 KeyframeSequence 的 Luau 脚本 | 开发期写一次，之后复用 |
| 特效作者 | 写特效程序（`vfx.json` 的 `layers`），现成的层不够用时用 Luau 自己造画笔 | 每个 clip（动作选定后） |
| 记忆整理 | 把反复出现的毛病归纳成 rubric 规则（skill 还是草稿） | 攒到几条反馈后 |

**大模型做不了的事**

- 凭空逐帧写关节角度：立项时判断会抖、脚滑、重心不对，所以工具只让它写稀疏的身体轨道，IK、插值和惯性由代码算。2026-12-28 实测，让它自己写脚本来算每一帧，静态图上的分数和用工具打平，只是 12 版里有 4 版关节单帧转太快或脚穿地。所以这一条已不能当作“动作必须走动作程序”的理由
- 精确数值判断，比如脚滑距离、穿模：交给 Python 硬指标
- 证明动作真的好看：0.7 分是同类模型看静态图打的，只能当筛选线；要不要用、要不要上传由人决定

**agent 会话当角色，Python 只做工具（2026-12-17 改）**

- 判断类工作（写动作程序、编排、看截帧评审、写特效、整理 rubric）由 agent 会话按 skill 完成；重复、确定的工作是 `animgen` 命令，见“系统设计”。
- “可以换模型”变成“可以换 agent”：用 Claude Code 就是 Claude，用 Codex 就是 GPT，用 Antigravity 就是 Gemini。
- 原来按 API 设计的模型适配器（Anthropic、OpenAI）、Python 主循环和配置里的模型设置都删掉了，避免误调 API。
- 代价：不花 API 费用，但批量生产时必须有一个 agent 会话开着跑，不能放到无人值守的服务器上；Studio 本来也要求开着，所以影响不大。
- 子代理：每个动作派一个作者，每轮派两个互相独立的评审，作者不评自己的动作；几个 clip 可以合给同一个评审。不能派子代理的 agent 自己依次做，并在汇报里写明。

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

## 里程碑与排期

**结论**：立项时按 8 周排的 5 步 MVP 路线已基本走完，5 步的主体都做完了，只剩“三家 agent 评审同一批候选、看排序是否稳定”没做。原路线、动作清单和旧验收指标移到附录“立项时的 MVP 路线、动作清单和验收指标”。

现在不按周排期，按重点推进：

| 重点 | 状态 |
| --- | --- |
| 在新关节副本里测修饰层和游戏代码 | 2027-02-18 前必须做，还没开始 |
| 量出现在这版工具比裸模型强多少 | 已量（2026-12-28，各 6 句）：特效 +0.116，动作没测出提升 |
| 在 Codex 和 Antigravity 里各跑通一句 | 还没做，没有定时间 |
| 手机试玩、接进真实游戏 | 以后再说（Max 2026-12-27） |

## 成功指标与验收标准

验收看工具把前沿模型放大了多少，不看动作数量，也不看公开榜单分数。评审由 agent 做，不安排人工挑选或打分（Max 2026-12-20 定）。

过线分数 0.7 是 Max 2026-12-21 定的。**过线率、平均分差和用时的目标是 agent 给的建议值，还没定**（Max 2026-12-28：不太确定，先按建议值写）。

| 指标 | 定义 | 目标 | 已有数据 |
| --- | --- | --- | --- |
| 过线率 | 没见过的描述里，自动流程走完后两位评审平均到 0.7 的比例，动作和特效分开算 | 建议值：动作 ≥ 80%，特效 ≥ 60% | 动作：5/5（2026-12-26），6/6（2026-12-28，换两位评审重打是 4/6）。特效：3/5（2026-12-26），没过的两句后来用自造画笔重做过线；6/6（2026-12-28，最多返工一次，换两位评审重打） |
| 比裸模型高多少 | 同一批描述、同一轮匿名评审，完整流程减裸模型的平均分差和过线率差 | 建议值：平均分差 ≥ 0.10，且 95% 区间不含 0 | 平均 0.43 → 0.71，过线 0/20 → 14/20（2026-12-23，Kimodo 时期）。现在这版（2026-12-28，各 6 句，裸模型可以自己画图自查）：特效 +0.116，区间 +0.058 到 +0.170，过线 6/6 对 2/6，达到建议值；动作 +0.018，区间 −0.031 到 +0.065，过线：工具 4/6，裸模型 12 版里 4 版，没达到建议值 |
| 多久出一条 | 从一句话到导出的时间，不需要人在场 | 建议值：≤ 30 分钟（沿用立项时的初定值） | 整条记录只有一次：约 33 分钟（2026-12-28，Studio，动作和特效都没返工）。另有动作环节的零散数字（2026-12-28）：写首版平均约 4.5 分钟，唯一一次改稿约 15 分钟 |
| 引擎内可用 | 两种测试体型上都能播放，起止姿势能接 idle | 100%（立项时定的硬性要求） | 每条都由硬指标和截帧检查 |
| 特效同步 | 特效触发时刻和对应关键帧的偏差 | ≤ 1 帧（立项时的初定值） | 已测的都 ≤ 1 帧 |
| 单条用量 | token 和 GPU | 只记录，不设目标 | 2026-12-28，6 句：动作平均每句约 26 万 token，裸模型约 12 万；特效写首版每句约 14 万，裸模型约 10 万，评审每轮另加约 14 万，改稿没记到；不用 GPU |

**怎么量放大效果**（做法是 agent 定的；动作已按这个做过一次，以后再量也照此）

1. 出一小批新描述，动手前锁定。以前的题目都已公开，不能再用。
2. 同一个前沿模型做两组：一组用完整流程，一组只拿到描述和输出格式，不用我们的 skill、检查、评审和返工。2026-12-28 实际做的时候，裸模型可以自己写脚本画图自查，因为不用我们工具的 agent 也会这样做；这比完全不自查的裸模型强。2026-12-23 那次的裸模型是由大模型写提示词、直接用 Kimodo 生成，所以两次的差距不能直接相比。
3. 两组混在一起，同一轮匿名打分，因为换一轮分数会漂约 0.1。同时记下每条的用时。

规模要小（Max 2026-12-27 要求少测）。句数少，区间就宽，只能看出大的差距。评审是同类模型看静态图，这个局限仍在。

## 风险与待确认问题

最大的风险是证据不够（agent 的判断）：2026-12-28 的小测试里，特效上工具比裸模型好，动作上没测出来；两次都只有 6 句，分数又都来自同类模型看静态图。立项时担心的“游戏动作需求量小”影响变小了，因为交付的是通用工具。

| 风险 | 影响 | 对策 |
| --- | --- | --- |
| 动作上没测出工具的放大效果（2026-12-28） | 前沿模型自己就能把常见动作写到接近过线，工具在动作这一段可能多花了用量却没换来画质 | 特效上已经测出放大效果，难动作和局部改稿还没比；见“现在的工具对裸模型” |
| 游戏动作需求量小 | 项目对这款游戏的回报不足 | 系统设计成与具体游戏无关的通用工具；动作清单等接进游戏时再和团队确认 |
| Roblox 推出更完整的原生 AI 动画 | 生成环节被平台取代 | Roblox 已表示未来用 Cube 根据自然语言生成包含动画的完整场景（[Roblox 新闻稿](https://about.roblox.com/newsroom/2026/02/accelerating-creation-powered-roblox-cube-foundation-model)）；生成器随时可替换，系统靠特效绑定、质检、评审和导出这几层（动作质量上还没测出这几层的好处，2026-12-28） |
| 生成器接口变动 | 接口或质量变动 | 路由层把生成器抽象成统一接口 |
| 脚本搭 KeyframeSequence 的精度不够 | 动画在 Roblox 里变形或抖动 | 已在 Studio 里验证可行，两种体型播放正常；备选走 FBX 手动导入 |
| 自动上传的资产归属（2026-12-21 已发过一个到 Max 个人账号） | 资产不在游戏所有者名下，游戏里放不出来 | `animgen publish` 默认只列计划；正式上线前确认游戏所有者账号或群组，必要时用 `animgen grant` 授权 |
| 外部模型商用许可不清楚 | 产出不能上线 | 默认的动作程序不用外部动作模型；切换到 Kimodo 时只用可商用的 SOMA 权重；HY-Motion 已排除 |
| Roblox 原生 `generate_animation` 还没试过 | 少一个对照来源 | 默认由动作程序出动作，不依赖它；工具 2026-12-21 起已出现，待重测 |
| 2027-02-18 Roblox 强制 R15 新关节 | 游戏里依赖 Motor6D 的代码可能失效；修饰层的写入时机可能要改 | 截止前在开启新关节的副本里测游戏代码和修饰层，见“Roblox 平台的新变化” |
| R15 关节少，没有手指和脊柱中段 | 复杂动作重定向后失真 | 硬指标加扭曲检测；返工后仍不过就停下报告，不放行 |
| 特效风格和游戏现有 VFX 不一致 | 特效看起来像外来素材 | 先读游戏里现有特效做参考，和负责 VFX 的 ADAMmrkeks 对齐风格（接进游戏时再做） |
| VLM critic 不可靠 | 挑出的候选不是最好的 | 不逐个人工复核（成本太高）；两位独立评审匿名打分，新旧版本同轮比；重要动作在 Studio 里播放看一遍 |

**待确认问题**

- [x] 要不要做“现在这版工具对裸模型”的小测试？做（Max 2026-12-28）。已做：特效高 0.116 分，动作没测出提升
- [ ] 过线率、分差和用时的目标定多少？现在写的是建议值，见“成功指标与验收标准”
- [x] 外部模型在哪里跑，GPU 谁提供？默认流程不需要 GPU；改用 Kimodo 时跑在 Max 的 3090 PC 上（2026-12-19 跑通）
- [x] MotionBricks、HY-Motion 能否商用？按许可原文：MotionBricks SOMA 可以，HY-Motion 不能用于全球上线的游戏（不是法律意见）。Kimodo SOMA 权重已确认可商用（见“第 4 步结果”）
- [ ] 游戏自己的代码有没有依赖 Motor6D？2027-02-18 前要查完（[公告](https://devforum.roblox.com/t/5011479)）
- [ ] Roblox 使用条款 §3.6.1 的 AI 披露要求是否覆盖用 `generate_animation` 做的动画？

接进真实游戏时再问（以后再说）：

- [ ] 游戏的玩家角色用 R15 还是 R6？
- [ ] 第一批需要哪些动作？谁来提需求？
- [ ] 我是否有这个 place 的编辑权限？动画用哪个账号或群组发布？
- [ ] 游戏有没有自己的 idle？有的话换掉默认 idle 作为淡入淡出的参照

## 同类项目调研（2026-12-20）

**结论**：目前没有一个成熟的产品或开源项目做到“一句自然语言 → 能直接在 Roblox 里用的 R15 动作 + 关键帧特效 + 自动质检”。市面上成熟的是**单次生成器**（输入文本、出一段动作，质量定位多是原型或打底），以及几个**把 Kimodo 包成 Unreal 插件**的工具；“规划 → 生成 → 看图评审 → 修复”的 agent 闭环只在论文里出现，而且没有一个面向 Roblox。最接近我们的是 Uthana：可商用的文本生成动作，能直接出 R15 骨架，还有给 Claude、Codex 用的 MCP；但它是按秒计费的云服务，只管生成，没有多采样排序、Studio 内评审和特效。我们和它们的差异在 Studio 内评审、自动返工、特效绑定和直接导出到 Roblox；这些差异能不能换来更好的结果，动作上没测出来，特效上测出来了（2026-12-28）。12 月下旬新出现的同类项目见附录“为什么工具在动作上帮得不多”。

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
| Roblox 原生 | `generate_animation`（Studio beta，2026-12-17 在 Studio 0.751 不可用，2026-12-21 起出现在工具列表，待重测）；Cube 4D 只生成可交互物体，不生成角色动作（[Roblox 新闻稿](https://about.roblox.com/newsroom/2026/02/accelerating-creation-powered-roblox-cube-foundation-model)） | beta | Roblox 使用条款 | 平台取代风险仍在，见“风险” |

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

## 全网调研（2026-12-21）：让前沿模型更会做动作和特效

**结论**：全网没有现成工具能直接做出有力度的人形攻击动作，也没有比 Kimodo 明显更好、产出又能合法上线的新模型。当时的差距主要在我们的工具上：评审看不清出手那 0.1–0.2 秒，写约束时说不清脚和重心。调研提的 6 件事里，前 4 件已经做完，贴图画好后搁置，只剩 `generate_animation` 没试。

12 个子代理分头搜，只读网页。2026-12-26 并入本文时更新了各项状态，删掉了被后来实验推翻的建议，并重新核对了 Roblox 新关节公告和 HY-Motion、MotionBricks 的许可；其余来源没有重查。证据标记：**【核】** 主线程打开原文核对过；**【读】** 只有子代理读过原文；**【厂】** 数字是作者或厂商自己报的；**【推】** 我们的推断。没有一条来源测过 R15 战斗动作。

### 6 条建议的现状（2026-12-26）

| # | 建议 | 现状 |
| --- | --- | --- |
| 1 | 评审图围绕出手瞬间逐帧取，加侧面和轨迹线 | 已完成。命中帧平均误差从 2.4 帧降到约 1.2 帧，见“出手逐帧评审图” |
| 2 | 姿势约束从骨骼方向改成目标点，用 IK 解全身 | 已完成（`tools/pose_goal.py`）。现在默认的动作程序也写目标点，见“十个动作走完整流程” |
| 3 | 代码算力度，agent 匿名两两比较 | 已完成。两两比较和单独打分选出的结果一样，用量约 3 倍，所以只在攻击动作前几名接近时用，见“力度卡和匿名两两比较” |
| 4 | 用代码加转胯和重心前移 | 已完成，只对右直拳和上勾拳默认打开，见“用代码补力度” |
| 5 | 特效用自己画的贴图 | 28 张已画好，在 `claude/vfx-textures` 分支，没有合并。Max 2026-12-22 决定先不上传，特效继续用内置贴图 |
| 6 | 重测 Roblox 自带的 `generate_animation` | **没做**。2026-12-21 起它出现在 Studio MCP 的工具列表里，还没调用过。官方说它最适合日常动作，挥杆这类运动动作还做不好，也没有姿势约束 |

### Opus 5.6 带来了什么

- **变强的是空间和看图**【核】【厂】：[系统卡](https://www.anthropic.com/document/claude-opus-5-6-sonnet-5-6-system-card) 里 BenchCAD 2.1（带工具重建零件）91.4，5.5 是 65.3；RoboDojo（仿真双臂操作）82.2 对 39.4；ERQA（空间和轨迹问答）89.3 对 80.5。官方“新能力”只写了一条：能写代码搭 3D 场景、仿真和动画讲解（[What's new](https://platform.claude.com/docs/en/models/opus-5-6/whats-new-opus-5-6)）。
- **没有证据说明它看得清快动作**：系统卡没有人形动作评测。它仍不接收视频，动图只看第一帧；单张图最长边 2576 px、最多 4784 个视觉 token，再大会被缩小；小于 200 px 的图容易看错（[Vision](https://platform.claude.com/docs/en/build-with-claude/vision)）【核】。所以把联系表做得更大没有用，要减少每张的格数、裁剪放大。
- **默认思考强度是 medium**，而上面的分数都是 Max 档测的【核】。评审用 medium 还是 high 更准，我们没有比较过。
- **官方示范的做法和我们的方向一致**【核】【厂】：做恐龙短片时，让没参与制作的子代理看帧挑毛病，只改最差的一处，新旧盲比，赢了才留下。同一篇也写明没有自动测试能判断动画对不对，最后要人看（[Getting the most out of Opus 5.6](https://claude.dev/blog/getting-the-most-out-of-opus-5-6/)）。

### 怎么看、怎么评

| 来源 | 结果 | 对我们的意义 |
| --- | --- | --- |
| [Motion-as-Prompt](https://arxiv.org/abs/2608.11655)（2026-08）【核】 | 在帧上画出两帧之间的运动轨迹、挑运动大的帧，GPT-5.5 动作推理提高 4.2% 和 8.9%，不训练 | 我们有 FK，轨迹线可以直接画，不需要跟踪模型 |
| [T2SGrid](https://arxiv.org/html/2603.06973)【读】 | 3×3、4×3 网格约 41 分，4×4 掉到 35.9（微调过的 Qwen2-VL-7B） | 每张不超过 12 格 |
| [VLM-SubtleBench](https://arxiv.org/html/2603.07888)【读】 | 判断先后顺序：Claude Sonnet 4 是 49.3%，人是 93%。把两张要比的图拼成一张，GPT-5 从 71.3 掉到 68.2 | 先后交给代码；两个候选分开给图 |
| [GenArena](https://arxiv.org/abs/2602.06013)【核】 | 评图像生成时，两两比较和人类榜单的相关性 0.86，绝对打分 0.36 | 我们自己测下来，两两比较和单独打分选出的一样，所以只用来给分数接近的候选排先后 |
| [Reels-RSI](https://arxiv.org/pdf/2610.14495)【核】 | Claude 评审偏爱后看到的那个：81%、67%、62%（三个模型）；一次 11:1 的“胜利”其实来自位置 | 必须交换顺序，两次一致才算赢 |
| [GameDevBench](https://arxiv.org/abs/2602.11103)【核】 | 给 agent 截图和视频反馈，GPT-5.4 从 41.1% 升到 52.0%；玩法类任务 51.4%，2D 图形类只有 33.0% | 视觉反馈有用，视觉任务也确实更难 |
| [VibeVideoAgent](https://arxiv.org/abs/2611.34237)【核】【厂】 | 看图放在独立的短上下文里，逐条核对、改前改后对比：Opus 5.5 做代码视频的质量 4.03 → 4.43 | 评审和修复分开；每次修复都和修复前比，保留最好的一版而不是最后一版 |
| [Scaling Agent Systems](https://arxiv.org/abs/2512.08296)【读】 | 多 agent 在可拆分任务上 +81%，在顺序规划任务上 -70% | 并行多个 clip 和多个评审可以；一个 clip 从 spec 到修复只由一个 agent 负责 |

现成的动作打分模型都不采用：MotionCritic 要 SMPL，许可还新加了针对 Anthropic 和 Claude 的限制条款；PP-Motion、MotionRFT 没找到许可文件【读】。

### 力度和姿势

- **同行的亲身经验**【核】：一位日本游戏程序员用 Claude Code 改长枪攻击。数值修好了脚穿地和手臂扭转，看上去仍不自然；放大帧从侧面和斜前方看，才发现左手离开了枪杆。最后只指定握点、枪尖方向、腰和脚的位置，手脚角度用 IK 算；突刺要把后拉做得短而快、和前刺拉开速度差才像突刺。他还攒了一张 13 行的“看上去怎样 → 原因 → 改法”表，每次修改都重读（[taku-game，2026-11-29](https://taku-game.com/entry/2026/11/29/095844)）。
- **可以直接参考的开源代码**【核】：[roblox-vfx-animation](https://github.com/KanzeroG/roblox-vfx-animation)（MIT）是给 Claude Code 和 Codex 用的 Roblox 特效与动画 skill。它的 `aimAt` 让脚钉在目标点、身体移动时重新解腿。突刺配方从蓄力到命中，根节点后 0.4 → 前 0.6 stud，下沉 0.5 → 0.8 stud，根节点转角 25° → -10°，双脚不动。附带的特效包没有写素材来源，不能用。
- **人体数据**【读】：职业拳手交叉拳的手速 7.3–8.5 m/s，骨盆约 10.4 rad/s，躯干 10.8–11.6 rad/s（[Fuchs 2018 摘要](https://pubmed.ncbi.nlm.nih.gov/29192550/)）。按 5 stud ≈ 1.75 m 折算，我们的 21 stud/s 约 7.4 m/s，手速已接近真人，缺的是身体参与【推】。
- **顿帧在运行时做，不烘进动画**【读】：街霸 V 轻、中、重攻击分别停 8、12、15 帧（[整理帖](https://threadreaderapp.com/scrolly/1385104062157254660)）。
- **夸张引导（只对 Kimodo 有用，暂不做）**【核】【厂】：[Controllable Exaggeration](https://arxiv.org/abs/2610.12316)（Autodesk，2026-10）不训练就能让 Kimodo 的动作强度从 0.281 升到 0.801，但动作和描述的匹配（R@3）从 0.656 降到 0.496，FID 从 2.0 升到 20.1，而且锁住根节点轨迹，所以造不出重心转移。代码还没放出来。
- **反面证据**【核】：另一个用 Kimodo 和 MotionBricks 做 Roblox 动作的项目，skill 里写明“绝不用来做攻击动作”，因为项目负责人否掉了生成的出拳；还写了 Kimodo 的关键姿势最好隔 8 帧以上，太快的会漏（[motionbricks-studio](https://github.com/limeflash/motionbricks-studio/blob/HEAD/plugin/skills/motion-studio/SKILL.md)）。我们的结果方向一致：2026-12-25 起默认由 agent 写动作程序，用 IK 解，不经过生成模型。

### 动作来源和许可

以下是按许可原文的理解，不是法律意见。默认的动作程序不用生成模型，没有这一层许可问题；下表是改用生成模型时的选择。

| 来源 | 能不能上线 | 说明 |
| --- | --- | --- |
| Kimodo SOMA | 能 | 代码 Apache-2.0，权重 NVIDIA Open Model License。v1.2 在 2026-10-15 成为默认版本（[更新记录](https://github.com/nv-tlabs/kimodo/blob/main/CHANGELOG.md)），我们用的就是它【核】 |
| [MotionBricks SOMA](https://huggingface.co/nvidia/MotionBricks/blob/main/soma/README.md) | 能 | 权重按 NVIDIA Open Model Agreement 允许商用，2026-12-26 复核【核】；附带的 BONES 动作样例只许评估，不能用。只补姿势之间的动作、不吃文字，最短 0.6 秒一段【读】，更适合移动和衔接 |
| [GEM-X](https://huggingface.co/nvidia/GEM-X)（视频 → 动作） | 能 | 模型卡写明可商用，输出就是 Kimodo 用的 SOMA 骨架；代码里有一部分按 Meta 的 SAM License【核】。备选路线：拍一段参考视频，抽几个关键姿势。官方只列了 A100 80GB，3090 能不能跑不清楚 |
| [ARDY SOMA](https://github.com/nv-tlabs/ardy) | 能【读】 | 同一骨架的第二个文字生成器，可以增加候选差异，暂不接 |
| Roblox `generate_animation` | 按 Roblox 条款 | Beta，2026-11-05 发布（[公告](https://devforum.roblox.com/t/4977709)）【核】 |
| **HY-Motion 1.0** | **不能用于全球上线的游戏** | [许可](https://github.com/Tencent-Hunyuan/HY-Motion-1.0/blob/master/License.txt) 不覆盖欧盟、英国、韩国，并禁止在这些地区使用、分发或展示它的**产出**（§5c）；模型发布时，被许可方全部产品的月活超过 100 万还要另外申请（§4）。2026-12-26 复核原文，仍是这样【核】 |
| GENMO、GVHMR、Multi-HMR、PoseScript | 不能 | 非商用或不许可用于动画制作【读】 |

### 特效

- **序列帧规则**【读】：支持 2×2、4×4、8×8 和自定义网格，最高 30 fps；低内存设备会关掉序列帧，所以第 1 帧要能单独成立（[粒子文档](https://create.roblox.com/docs/effects/particle-emitters)）。尺寸要求几处文档说法不一，稳妥用 1024×1024、4×4。
- **新粒子能力先只做试验**【核】：第二层纹理、扭曲、溶解在 2026-12-04 进入 Studio Beta，现在发布的游戏里不会显示（[公告](https://devforum.roblox.com/t/5016333)）。正式放开后很适合火焰和能量类。
- **有约束的写法不吃亏**【核】【厂】：[VFX-Bench](https://arxiv.org/abs/2612.03822) 里 Opus 5.5 用封闭的效果树得 0.75，自由写引擎代码的 agent 得 0.77，前者模型耗时约为四分之一。我们的特效程序（`layers`）也是这种写法。
- **修复循环**【核】【厂】：[ParticleGen](https://arxiv.org/abs/2608.00629) 用“症状 → 原因”表和有选择的回退，20 位技术美术盲评的语义匹配从 3.26 升到 4.42。我们可以照着做一张 Roblox 版的症状表。
- **离线时间检查**【核】：[EasyVFX](https://github.com/VuxSussy/EasyVFX)（MIT）先写节拍表再逐帧核对，例如闪光不超过 2 帧、每层开始不偏离 2 帧以上。规则可以借，代码要把我们的模板移植过去，先不接。
- **可商用素材**【读】：[Kenney Particle Pack](https://kenney.nl/assets/particle-pack) 和 [Unity 序列帧](https://unity.com/blog/engine-platform/free-vfx-image-sequences-flipbooks) 都标 CC0。社区“特效大礼包”不要用：版权归原作者，其中一个的安全说明还写了曾清出后门（[说明](https://github.com/Frxctured/roblox-vfxmith/blob/HEAD/SECURITY.md)）。

### Roblox 平台的新变化

- **2027-02-18 起所有 R15 游戏强制启用 Avatar Joint Upgrade，不能再退出**【核】（[公告，2026-12-01](https://devforum.roblox.com/t/5011479)，2026-12-26 复核）。
  - **影响**：R15 角色改用 `AnimationConstraint`。R6 不受影响；已有的独立 NPC 模型不会被自动改写。Motor6D 这个类不会删除，自定义角色还能用，但官方说以后不再更新。
  - **游戏代码要查**：凡是依赖角色身上的 `Motor6D`、`C0` / `C1`、`Part0` / `Part1`、`AccessoryWeld` 或固定层级的地方，都要在开启新关节的副本里测一遍。
  - **我们的程序化修饰层**：已经在新关节上测过，但偏移写在 `PreSimulation` 里，公告示例用的是 `RunService:BindToSimulation`，截止日期前要核对一次。
- **playtest 录像**【核】：2026-11-20 起 MCP 能录视频（[公告](https://devforum.roblox.com/t/4998177)）。Claude 看不了视频，要抽帧；它的价值是能录到 IK 和镜头这些编辑模式看不到的效果。
- **无窗口 Studio**【核】：2026-12-18 开放抢先体验，要申请（[公告](https://devforum.roblox.com/t/5038555)）。多个线程抢一个 Studio 的问题有望因此解决。有用户反映它的后期效果和正常窗口不一样【读】，所以只适合截动作，不适合评特效。
- **从 MCP 创建资产**【核】：2026-12-16 正式发布，支持动画和可编辑图片（[公告](https://devforum.roblox.com/t/5035325)）。

### 3D 建模（只调研，不做）

- **带渲染检查的循环有用，多加一个评审 agent 用处不大**【读】：[AgentReconArena](https://arxiv.org/html/2612.15179) 的场景重建里，默认 0.607，加参考几何 0.710，加渲染检查 0.711，工人 + 评审 0.636，10 选 1 是 0.626。
- **Blender**【读】：社区的 [MCP for Blender](https://github.com/ahujasid/mcp-for-blender)（GPL-3.0）能一次给多角度图和动画条；另有 Blender 官方连接器（[教程](https://academy.claude.com/tutorials/using-the-blender-connector-in-claude)）。两者都会执行任意 Python。我们已经能用命令行跑 Blender，暂时不需要。
- **生成模型的许可**【读】：TripoSG、Step1X-3D、UniRig、Puppeteer 的代码和权重是 MIT 或 Apache-2.0。TRELLIS.2 本身是 MIT，但依赖的 nvdiffrast 非商用。Hunyuan3D 2.1 和 HY-Motion 一样排除欧盟、英国、韩国。Roblox 开源的 Cube 权重只许研究。
- **现在能借到动作和特效上的**【推】：用 Blender 做几个低面数特效网格，例如斩击弧面、冲击环、锥形气浪。

### 看着诱人但先不做

- **更大的 agent 团队、自动搜索 prompt**：[SkillsBench](https://arxiv.org/abs/2602.12670) 里人工整理的 skill 提升 18 到 25 个百分点，agent 自己写的反而降 8 到 11.5【读】。`animgen-curator` 归纳的规则继续由人确认后再生效。
- **用物理仿真加力度**：跟踪器的目标是贴近参考动作，不会让它更有力【推】。
- **去掉 FK 数值**：没有证据说明新模型能替代它们。

### 没查清的

- 多大的重心前移和转胯“看起来有力”，没有找到公认数值。
- `generate_animation` 的质量和最长时长（工具说明写 30 秒，公告写 10 秒）、录像的帧率、GEM-X 在 3090 上能否运行，都没有实测。

## 附录：实验和开发记录（按时间）

每节是当时的记录，数字和做法以写下的日期为准；现在怎么做，看前面的“当前进展”和“系统设计”。

### 进展一览（2026-12-17 至 12-29）

做法以后面的行为准。

| 步骤 | 结果 | 详情 |
| --- | --- | --- |
| 第 1 步：跑通流程 | 3 个动作（出拳连击、双手施法、胜利庆祝）各出 3 个候选，完成重定向、Studio 截帧、排序、等人挑 | 见“MVP 第 1–4 步和高级特效层” |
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
| 新动作考试（2026-12-23） | 20 句没见过的描述，完整流程 14 句到 0.7，裸模型 0 句，裸模型抽 6 次挑最好 1 句；平均分 0.43 → 0.71。评审是同类模型、只看静帧 | 见“新动作考试：成绩” |
| 前沿模型写动作成为默认（2026-12-25） | `animgen auto` 默认由 agent 自己写动作程序，不调 Kimodo，返工直接改程序。5 句没见过的描述从写到导出全自动跑完，5 句都到 0.7（首轮 3 句） | 见“动作程序接进一句话流程” |
| 前沿模型写特效，加质量关（2026-12-25） | agent 按帧写“特效程序”（弧刃、冰壳、碎块、拖尾等），看截图自己返工，两位独立评审平均到 0.7 才算完成。4 条试跑终评 0.70–0.76 | 见“前沿模型写特效” |
| 5 句新描述全流程（2026-12-26） | 别人出题、中途不换题不手改。动作 5/5 首版过线，特效 3/5 过线（两条贴线），扫堂腿和后空翻三轮没过。瓶颈是缺残影、水滴这类画法 | 见“5 句没见过的描述” |
| 新旧工具分组对比（2026-12-27） | 12 句新描述、96 个版本匿名同轮打分：PR 17 没测出提升（0.718 对 0.722），PR 18 偏低（0.677） | 见“今晚的改动到底有没有让动作变好” |
| 模型自造特效画笔（2026-12-28，云端） | 现成 8 种层不够用时，agent 自己写 Luau 造新的层，走同一套预览、导出和负担检查。两位作者在没被告知缺什么的情况下造出 4 支，重做了没过线的两句；Studio 评审两句都过线（0.71、0.72，后一句返工一轮） | 见“现成画笔不够，让模型自己造” |
| 现在的工具对裸模型（2026-12-28，云端） | 只比动作，6 句新描述，同轮盲评：工具 0.693，裸模型随手一版 0.675，差 +0.018（95% 区间 −0.031 到 +0.065），没测出提升 | 见“现在的工具对裸模型” |
| 特效：现在的工具对裸模型（2026-12-28） | 同样 6 句，Studio 截图，同轮盲评：工具 0.784，裸模型 0.668，差 +0.116（95% 区间 +0.058 到 +0.170），过线 6/6 对 2/6 | 见“特效：现在的工具对裸模型” |
| 动作流程简化（2026-12-28） | 默认不派评审、不自动返工，硬指标加看图核对后选定。Studio 里完整走过一句，约 33 分钟；那条动作的脚滑和手偏随后修到标准以内 | 见“动作流程简化”“简化流程的第一次 Studio 实跑”“右脚蹬地跳动和推掌手的偏差” |
| 动作通病修正（2026-12-28 至 12-29） | 空翻时脚和膝盖跟着身体、手躲开腿、单膝跪地时另一只脚踩地，都在 Studio 播放核对过 | 见“空翻、翻滚时脚和膝盖跟着身体走”“再挖一层 GameFactory-3A”“单膝跪地时另一只脚悬空” |

早期记下的三条限制，针对 Kimodo 时期的候选和截帧，之后没有逐条复查：

| 限制 | 影响 | 计划 |
| --- | --- | --- |
| 同一批候选之间差异太小（2026-12-20 已改进） | 第 4 步的 4 个候选高潮姿势几乎一样，Max 在 playtest 里看觉得都差不多。原因是 4 帧全身姿势约束把节奏和姿势都钉死了，4 个样本又用同一句 prompt | spec 加 `kimodo.variants`：3 种说法 × 3 种约束松紧（起始 idle + 高潮帧全身 / 高潮帧只约束双手 / 不加约束），每种自己一个 seed。新加候选差异度量（`tools/diversity.py`）：手轨迹两两平均差从 0.27 升到 0.82 stud，关节平均差从 6.9° 升到 22.3°。代价是生成时间从 34 秒到 89 秒（每种说法要重新加载一次文本编码器），不加约束的 2 个里有 1 个、只约束手的 2 个里有 1 个被关节翻转挡掉 |
| 截帧画面偏小、角色全黑 | 4 个候选的高潮姿势被约束成几乎一样，评审只能靠起势和收势区分；细节（仰头、穿模）要裁图近看 | 截帧相机拉近、给 proxy 换浅色或描边 |
| 截帧舞台不干净 | 三个体型的 proxy 停在相距 40 stud 内（Feminine 和 Block 在同一位置），画面边缘会露出别的角色；第一次截帧时 Masculine 首帧外观还没加载（灰白） | proxy 停到镜头外，截帧前等外观加载 |

### 立项时的 MVP 路线、动作清单和验收指标（2026-12-17 定，2026-12-27 移到附录）

只作历史参考，现在的说法见前面的“里程碑与排期”和“成功指标与验收标准”。约 20 个动作的清单不再是验收要求，可以当出题参考；原来的“动画师审核”环节已取消，“谁来当审核动画师”这个问题也一并去掉。原交付物里还有一条：“MVP 动作包：约 20 个 R15 动画资产，其中开晶石和光环展示类配好绑定特效”。

#### 原里程碑与排期

按 8 周排，每个阶段末尾过一道闸门；实习周期确定后再整体压缩或拉长。

*Diagram: 八周五个阶段，对应下面的 5 步 MVP 路线，每个阶段末尾过一道闸门 (项目路线图 · 原生生成跑通 → 硬指标 → 特效与修饰 → 接入 Kimodo → 修复与 critic A/B)*

**MVP 路线（2026-12-17 确定第一步）**

1. 暂不接 PC，动作来源改用本地 Mixamo 库（2026-12-17 改：实测发现 `generate_animation` 不可用，Max 选了先用 Mixamo 跑通、Kimodo 后接）：手写 spec → 按关键词从 Mixamo 库取 3 个候选 → Blender 读骨骼并换算成 R15 → `execute_luau` 搭 KeyframeSequence → 编辑模式逐帧截帧（两种体型）→ agent 看图排序 → 人挑。入口是 `animgen preview / rank / pick`。完成标准：3 个动作（出拳连击、双手施法、胜利庆祝）跑通。**2026-12-17 已完成。** 不统计 agent 和人挑的一致率（Max 2026-12-17 决定：要统计就得人逐个复核，人工成本太高）
2. 加 Python 硬指标（时长、起止姿势接 idle、脚滑），不合格的候选不录屏。完成标准：每个候选有带帧号的诊断。**2026-12-17 已完成**，结果见“第 2 步结果”
3. 加绑定特效和程序化修饰，仍然不需要 PC：给第 1 步的动作加 KeyframeMarker，由 LLM 写 Luau 特效和 IK 修饰。完成标准：2 个开晶石动作配好元素特效，在 Studio 里播放时特效和关键帧同步。**2026-12-17 已完成**（用施法和庆祝代替开晶石动作），结果见“第 3 步结果”
4. 接 3090 上的 Kimodo，经 bpy 重定向到 R15，用 `execute_luau` 搭 KeyframeSequence。完成标准：1 个带姿势约束的光环展示动作在两种体型上都能播放，并配好特效。**2026-12-19 已完成**（实际没用 bpy，见“第 4 步结果”）
5. 局部修复、rubric 回流。**2026-12-20 局部修复已完成**，见“局部修复”“错误标签和自动修复”；2026-12-25 起默认改为直接改动作程序。同一批候选分别让 Claude Code、Codex、Antigravity 的 agent 评审、看排序是否稳定，这一项还没做

**MVP 动作清单（初拟，第 1 周和团队确认）**

| 类别 | 动作 | 数量 | 动作来源 |
| --- | --- | --- | --- |
| 开晶石 | 举起晶石摇晃、普通结果、稀有结果庆祝、超稀有结果狂喜、失望 | 5 | 动作程序 |
| 光环展示 | 力量型待机姿态、优雅型待机姿态、获得新光环的展示 | 3 | 动作程序（原定 Kimodo） |
| 社交表情 | 挥手、鼓掌、跳舞 × 2、坐下待机 | 5 | 动作程序 |
| 活动岛 NPC | 摊主待机、招手吆喝、递东西、思考 | 4 | 动作程序 |
| 移动（可选） | 自定义 idle、走、跑 | 3 | 动作程序的循环写法（原定 MotionBricks） |

移动类会替换所有玩家的默认动作，影响面最大，只在团队明确要求时才做。开晶石和光环展示两类要配绑定特效，特效颜色和元素跟随玩家当前的光环。

#### 原成功指标与验收标准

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

### MVP 第 1–4 步和高级特效层（2026-12-17 至 12-20）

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
    2026-12-27 修了三处，已在 Studio playtest 里确认（见本段末尾），另有假环境里的测试（`tests/test_player_runtime.py`，旧代码 11 项里挂 10 项，新代码全过）：
    - 同一招停下后 2 秒内重播，特效和锁脚会叠成两份：现在重播前先收掉上一次的绑定。停下 1.5 秒后的兜底复原只收自己那一次播放的镜头和后期，不再清掉下一招的。被打断的动作不再补放延后的特效。
    - 走、跑、待机不循环：导出的 `loop` 是表，播放器却只认 `true`。改好后循环动作的优先级是 Movement 或 Idle，不会和招式抢。
    - 会位移的动作播完被拉回原地：导出多了 `travel`（每帧骨盆的水平位移），动作停下后随淡出把 `HumanoidRootPart` 挪到身体所在处，中途打断也一样，前面有墙或人就停在前面。播放过程中根不动，所以判定盒和镜头要到收招时才跟上；NPC 的位移动作要在服务器上播放。
    - 已发布的动作重跑 `animgen publish --upload`，动画没变就不重传，只刷新发布记录里的循环、位移和特效表。
    - Studio 实测（2026-12-27，肩撞、后空翻、跛行走，服务器 NPC 和玩家自己的角色各一遍）：
      - 位移：不挪根时肩撞播完会滑回 5.3 stud（NPC）或 3.0（玩家），现在停在原处。
      - 重播：旧代码同一招触发 15 到 16 次特效、锁脚两份，新代码 8 次、一份。
      - 循环：走路 7.5 秒走了 4 到 5 圈（旧代码 1 圈就停）；走路中出肩撞，关节和单独播放时差不到 3°，播完走路还在。
      - `Stopped` 触发时 `IsPlaying` 已是 false、`WeightCurrent` 还是 1、`TimePosition` 停在末尾；之后权重逐帧降到 0，自然播完约 0.3 秒，中途停约 0.18 秒。中途停下后 `TimePosition` 会继续往前走。
      - 实测多发现一处：淡出时身体会来回晃 0.2 到 0.45 stud。`rootFit` 的水平位移把权重乘了两次，改成一次后播完不再晃，中途停下只剩动作自身的收尾移动。
      - 还没测：前面有墙时停住、真手机。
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
  - 换成“裁剪到角色”的联系表（角色放大约 4 倍）后重新盲评，最高仍是 0.66（换成另一个候选），短板相同，所以分数不是因为图太小。
- **直拳第 6–8 版**（2026-12-22，每版 12 个候选，都是独立子代理用裁剪联系表盲评）：
  - v6 加左脚在前的弓步站姿、打直后收拳回下巴：最高 0.6。v7b 再加大转身（胯 25° + 胸 20°）：最高 0.48。v8 改用 `animgen pose solve` 按手的目标点求手臂朝向，结尾约束回 idle：最高 0.56。
  - 三版都没超过 v5。查出的原因：Hips 是根骨骼，给它 yaw 等于把整个人连脚一起转，转得越多，评审越觉得“转身打旁边的人”（v7b 看着像转了约 90°）；上步站姿让出拳前多了一步，手速峰常落到准备段，还带来 0.3–0.9 stud 的脚滑；手的目标点放在下巴前时，R15 的大头让手看上去像摸额头。
  - 有效的改动：结尾第 59 帧约束回 idle 后，收招都能放下站好（之前停在护架，结束姿势和 idle 差 0.35–0.7 rad）；脚掌朝向写死、大腿给反向 yaw 后，出拳时脚的转角从 20–26° 降到 0°（v9 实测）。
- **统一盲评**（2026-12-22，20 个候选，同一种离线出手评审图，匿名打乱，一个子代理一次评完）：v5、v8 各取旧评审最好的 3/2 个，v9、v10 按 FK 各筛 6 个，加集成线程的重心前移版 3 个。
  - 结果：v9 0.63–0.66（第一）、v8 0.63–0.64、重心前移版 0.55（出拳快、有急停，但后腿膝盖沉到接近着地）、v10 0.38–0.45（轨迹先下后上、双腿并拢）、v5 0.28–0.30。仍没有 ≥ 0.7 的。
  - v5 在旧的 Studio 联系表上是 0.66，换成出手评审图只有 0.3：侧面视角和逐帧窗口暴露了旧图看不出的问题（肘没打直、左手跟着前推、结尾没放下）。所以不同评审图的分数不能直接比，跨版本比较必须用同一种图、同一轮评。
  - v9 第一名离 0.7 还差：出手评审图窗口里骨盆不动（看不到后脚蹬地、骨盆前送）；护架时右拳在眼前，有点捂脸；伸直后完全静止 7 帧，显得冻住。v11 按这三点改（护架放低约 0.3 stud、停顿压到 4 帧、出拳帧后脚跟抬起），已排进 PC 队列。骨盆前送要用 `root_dz`，要等 PC 拉到新代码。
- **直拳第 11 版**（2026-12-22，12 个候选，和 v9 前三名放在同一轮匿名盲评，共 15 个）：
  - FK：12 个都在肩高打直（前伸 2.2–2.3 stud），脚滑都不超过 0.08 stud。
  - 看图：最好的是 `seg11_fast_heel`（第 29 帧伸直、停 2 帧、第 34 帧收）和 `seg11_lowguard`，4 个并列 0.62。同一轮里 v9 对照只有 0.52–0.55，上一轮给过它们 0.64–0.66。所以 v11 比 v9 好约 0.07，但不同轮评审之间有约 0.1 的漂移，绝对分只能在同一轮里比。仍没有 ≥ 0.7 的。
  - 剩下的差距：①护架仍被读成“拳在眼睛到额头之间、像捂脸”。FK 看手在头中心下方约 0.55 stud，大约是下巴高度，但 R15 的头和手都大，方块手的上沿已经到嘴。要读成“护在下巴前”，手得放到胸口上沿。②下半身只有轻微屈膝，看不到转胯、蹬后脚、重心前移，这一项要 `root_dz` 或 force 线程的后处理。③收招在第 54 帧手还在胸前，第 59 帧才一下放下。
- **直拳第 12 版**（2026-12-22，12 个候选，和 v11 最好的 4 个放在同一轮匿名盲评，共 16 个）：护架和蓄力的手再放低约 0.4 stud 到胸口上沿，收招提前到第 42 帧回护架、第 54 帧回 idle。
  - 结果：第一名是 v11 对照 r1_c4（0.61）；v12 最好的 4 个都是 0.60，和另外 3 个 v11 对照同分；v12 里朝向偏的 4 个只有 0.43–0.45。v12 没有比 v11 更好。
  - 评审仍说护架在额头前偏高，所以单靠关键姿势再降手，读感没变。收招提前起作用了（第 54 帧已站好），但没换来分数。
  - **结论：只改关键姿势约束，直拳停在 0.6–0.66。** v9 到 v12 的评语一致，最大的扣分都是下半身不参与（不蹬后脚、重心不前移、胯不前送）。这一项 Kimodo 的关键姿势约束给不出来。force 线程在 v11 r1_c4 上叠加骨盆位移、上步和蹬后脚的后处理后，离线盲评从 0.62/0.56 升到 0.80/0.76。所以直拳的路线是“生成 + 后处理补下半身”，不再继续调关键姿势。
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

### 用代码补力度（2026-12-22）

**结论**：给现成候选用代码加上迈步、转胯和重心前移，不用重新生成就能过 0.7。目前最好的直拳是第 11 版 r1_c4 和 r0_c2 加力度层，两个评审给 0.76–0.80，同一轮里不加时是 0.46–0.62。提升几乎全部来自身体这一层，压缩出手时间只贡献一点。这些是离线方块人图的分数；Studio 三种体型的盲评也做完了，直拳和上勾拳在每种体型上都到 0.7，斩击只差在 Block（0.67）。

- **原因**：原直拳里骨盆前后只动 0.02 stud，“转身”是连脚一起整个人转，胯和脚只差 7°，所以力气全在手臂上。
- **做法**（`animgen force`，`tools/force_layer.py`，确定性计算）：
  - 身体：蓄力时迈开、下沉、反向拧；出手时胯先转、胸跟上、拳最后到，重心压向前脚，后脚以前脚掌为轴蹬转。腿用 IK 接回锁住的脚，直拳的手走直线并在命中时伸直。
  - 时间：把蓄力最低点到命中压到 5–6 帧，命中后停 4 帧；总时长和命中帧不变，特效 marker 跟着换算。压得太快会关节翻转时自动放宽。
  - 四个预设：右直拳、右斜斩、右上勾、双手上掀。

| 候选 | 骨盆前移（stud） | 手速峰值（stud/s） | 出手帧数 |
| --- | --- | --- | --- |
| 直拳（第 5 版 r1_c3） | 0.02 → 0.84 | 21 → 19 | 8 → 5 |
| 斩击 | 0.02 → 0.66 | 20 → 35 | 9 → 5 |
| 上勾拳 | 0.36 → 0.89 | 17 → 35 | 10 → 5 |
| 升柱（双手上掀） | 0.11 → 0.37 | 15 → 24 | 11 → 6 |

- **Studio 三种体型盲评**（真实 rig 截图，出手逐帧加全程概览；两个新评审、顺序相反、不知道哪张加过）。每格是两人的总分：

| 动作 | Block | Masculine | Feminine |
| --- | --- | --- | --- |
| 直拳第 11 版 r1_c4，不加 | 0.53 / 0.46 | 0.58 / 0.53 | 0.57 / 0.53 |
| 同上，加力度层（旧预设） | 0.70 / 0.67 | 0.75 / 0.72 | 0.76 / 0.72 |
| 同上，加力度层（现预设） | **0.72 / 0.70** | **0.79 / 0.76** | **0.78 / 0.75** |
| 直拳第 5 版 r1_c3，不加 | 0.43 / 0.40 | 0.48 / 0.44 | 0.47 / 0.44 |
| 同上，加力度层（旧的大幅度设置） | 0.65 / 0.62 | 0.70 / 0.67 | 0.70 / 0.66 |
| 斩击，不加 | 0.48 / 0.48 | 0.52 / 0.52 | 0.51 / 0.52 |
| 斩击，加力度层 | 0.67 / 0.67 | 0.73 / 0.72 | 0.71 / 0.71 |
| 上勾拳，不加 | 0.48 / 0.47 | 0.52 / 0.53 | 0.51 / 0.53 |
| 上勾拳，加力度层 | 0.70 / 0.71 | 0.78 / 0.79 | 0.76 / 0.78 |

  - 加和不加的排序，两人把握都在 90% 以上。Block 最低，因为手臂方块大，会挡脸、互相穿插。
  - 现预设（出拳线从 4.1 降到 3.85 stud、命中后停 3 帧、手更早收回）在 Studio 里两人都排第一，但比旧预设只高 0.02–0.04，把握只有 62–65%；离线那轮是 0.76 / 0.76 对 0.77 / 0.73，基本打平。
  - 脚贴地（逐帧量脚部包围盒最低点，截图流程自带根高度贴地）：没有整个人浮空，加过的版本每一帧都至少有一只脚贴地。两个评审都看出命中前后**后脚略悬空**，量出来命中附近 Masculine 最多约 0.18 stud、Feminine 最多约 0.11，Block 约为 0。
  - **后脚悬空已修**（运行时锁脚，`ProceduralLayers.luau` 的 `foot_plant`）：同样的关节角换到腿长、胯宽不同的体型，后脚会高出 0.1–0.2 stud，超过锁脚原来 0.1 stud 的判定。现在加过力度层的动作导出时带上“哪些帧脚踩着地”，锁脚在这些帧里把脚拉回地面，够不着就让骨盆下沉，也不再在发力时补碎步。
    - 试玩里量直拳、上勾拳、斩击各三种体型：踩地帧里脚底离地都在 -0.03 到 0.03 stud 之间；原来直拳后脚在 Masculine 上最多 0.17，上勾拳在 Feminine 上命中时两只脚都会跳起约 0.18。
    - 代价：后脚踩着时的水平滑动（含蹬转）从 0.18–0.24 变成 0.18–0.31 stud。没加力度层的直拳和上勾拳不带踩地帧数据，不走新逻辑；新旧两版对跑，补步数和最低脚高一致，踩实滑动差不超过 0.05 stud。旧口径的接触滑动每次波动很大（同一版重跑差到 0.55），新版有两格比旧版两次都高，不能单靠它下结论。
    - 只在试玩和游戏里生效，编辑模式截图仍会看到悬空；修完后没有重新盲评。
  - 限制：都是静帧，没看过实时播放；上勾拳、斩击的特效 marker 没在 Studio 里重新核对。
- **套到第 11 版直拳**（离线盲评，8 个版本放在一起，两个新评审、顺序相反）：

| 候选 | 不加 | 加力度层 |
| --- | --- | --- |
| 第 11 版 r1_c4 | 0.62 / 0.56 | 0.80 / 0.76 |
| 第 11 版 r0_c2 | 0.59 / 0.46 | 0.78 / 0.77 |
| 第 11 版 r1_c3 | 0.59 / 0.45 | 0.77 / 0.75 |
| 第 9 版 r0_c4（对照） | 0.62 / 0.52 | 0.77 / 0.74 |

  - 加过的四个之间差距很小，两个评审都说把握只有约 55–60%；加和不加之间把握在 90% 以上。加过之后，第 9 版和第 11 版的差别基本被抹平，因为下半身和出拳路线都来自同一个预设。
  - 这一轮的共同问题是命中时手臂挡脸、第 38 帧手还没收回来；之后把直拳预设的出拳线压低、收手提前（见上面的现预设）。
- **套到第 8、9 版直拳**（前一轮盲评，两个新评审、顺序相反，评审要求里加了“收招后放松站好”）：

| 候选 | 不加 | 加力度层 |
| --- | --- | --- |
| 第 9 版 r0_c4 | 0.60 / 0.55 | 0.74 / 0.75 |
| 第 9 版 r1_c3 | 0.57 / 0.57 | 0.72 / 0.75 |
| 第 8 版 r0_c3 | 没测 | 0.72 / 0.74 |
| 第 5 版 r1_c3（旧的大幅度设置） | 没测 | 0.52 / 0.59 |

  - 第 5 版从下面那轮的 0.77 掉下来，是因为它停在护架上，没有放下站好；之前的评审要求没写这一条，所以那轮对它偏宽。力度层不改结尾，要选结尾约束回 idle 的候选（第 8 版以后）。
  - 直拳预设改成了较小的幅度：胯转 26°、前倾 5°、骨盆前移 0.42 stud（设定值）。
  - 过程中修了两个错：收拳比出拳快时，会把收拳当成出手；命中时手肘弯约 20°，修好前同一批候选只有 0.66–0.68。
- **压缩出手时间默认开着，但不单独用**：只压时间没有提升；和身体一起用时，三次四版对比里都比只加身体高 0.02–0.04。只在一条直拳上比过，证据弱。特效时间点要跟着换算，上勾拳核对过：挥动 marker 在手刚动的第 25 帧，命中 marker 在拳停住的第 29 帧。
- **第 5、6 版等候选的盲评**（较大幅度的旧设置）：新的出手逐帧图，不标命中帧；两个没看过的评审，顺序相反。每格是两人的总分。

| 动作 | 原动作 | 只压时间 | 只加身体 | 都加 |
| --- | --- | --- | --- | --- |
| 直拳（第 5 版 r1_c3） | 0.45 / 0.46 | 0.46 / 0.45 | 0.74 / 0.73 | 0.77 / 0.76 |
| 直拳（第 6 版 r0_c1） | 0.55 / 0.50 | 没测 | 没测 | 0.78 / 0.77 |
| 斩击 | 0.47 / 0.44 | 没测 | 没测 | 0.73 / 0.74 |
| 上勾拳 | 0.50 / 0.50 | 没测 | 没测 | 0.74 / 0.73 |

  - 达到事先定的通过条件：都加 ≥ 0.7，且只加身体好于原动作。两人都说“都加”和“只加身体”差距小、把握低。
  - 直拳没有“转胯把脚也带着转”的问题：命中时骨盆转 41°，前脚朝正前方（原动作两脚都转了约 30°），后脚按设计蹬转 32°；第 5 版的拳离正前方从偏 0.73 stud 降到 0.12。
  - 升柱只在上一轮评过：0.55、0.56 → 0.68、0.72，刚好在线上。
- **检查**：6 个补过的候选硬检查都通过；直拳和上勾拳有一条警告，后脚蹬转时滑 0.12 stud。主要命中节奏点和原来相差不超过 1 帧。
- **评审方法踩的坑**：
  - 前两轮的图由我标了“命中帧”，按特效节奏点取第 30 帧，但原直拳第 28 帧就伸直了，对原动作不公平，所以最后一轮重做。重做后结论没变。
  - 第二轮有一个评审把两对直拳的名字写反，对照图和答案表才发现；请它重看后自己更正。以后要让评审看完一个就记一个，并核对文件名。
- **还有的毛病**：命中时前倾偏大，后膝折得深，腰部露缝，斩击的定格略长，上勾拳手腕仍然偏弯。
- **局限**：
  - 分数只能在同一轮里比，不能和之前 Studio 图上的 0.66 直接比。评审和补力度的都是同类 agent，也都没看连续播放。Studio 只截了直拳（第 5 版）、斩击和上勾拳的 Block 体型，另外两种体型和特效同步没在 Studio 里查。
  - 同一预设套出来的几条直拳几乎一样，不能当多样性候选。
  - 斩击、上勾拳和升柱的出手帧是手动给的。`strike-sheet` 对往下的斩击会找错出手段，要加 `--at`。
  - 不适用于循环、走位、跳跃、踢腿和连击；左手出手没有预设。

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

### 十个动作走完整流程（2026-12-22）

**结论**：一句话描述加自动流程，10 个不同类型的人形动作里 8 个在 Studio 三种体型的截图上过了 0.7。没过线的头号原因不是生成的动作差，而是动作按方块人的比例做，放到 Masculine 和 Feminine 上手脚就对不上位置。补上“按体型对齐接触”后，鞠躬、砸地从 0.64、0.48 升到 0.72、0.71。

**分数**（0.7 是 Max 2026-12-22 定的线。改后的分数是两位看不到彼此结果的 agent 评审的平均）

| 动作 | 第一批 | 对齐接触之前 | 现在（两位评审） | 结果 |
| --- | --- | --- | --- | --- |
| 斜劈 | 0.68 | 0.70 | 0.75（0.75 / 0.75） | 过 |
| 右直拳 | 0.55 | 0.66、0.71 | 0.745（0.75 / 0.74） | 过 |
| 上勾拳 | – | 0.60、0.67 | 0.73（0.73 / 0.73） | 过 |
| 鞠躬 | – | 0.64 | 0.72（0.71 / 0.73） | 过 |
| 跃起砸地 | 0.55 | 0.48 | 0.71（0.68 / 0.74） | 过 |
| 开出稀有晶石庆祝 | – | 0.66 | 0.70（0.70 / 0.70） | 刚好压线 |
| 转身回旋踢 | 0.62 | 0.71 | 0.745（0.75 / 0.74） | 过 |
| 战斗待机 | – | 0.70 | 0.735（0.74 / 0.73） | 过 |
| 被击倒 | – | 0.57 | 没重评 | 没过：不像被打飞，躺下后离地 |
| 抱臂点头 | – | 0.36 | 没重评 | 没过：抱臂姿势本身就不对 |

**这一轮加的东西**
- **目标点写关键姿势**（`src/animgen/tools/pose_goal.py`）：spec 只写脚钉在哪、重心压在哪只脚、手到哪，用 IK 解出全身，不再逐块骨头写朝向。重心前移、踩地脚不滑、单膝跪地都由它保证。
- **按体型对齐接触**（`contact_fit`，`studio/src/ProceduralLayers.luau`）：Python 按帧记下手相对胸和头的位置、手和膝盖离地多高，运行时换算到当前体型，用两段骨头的 IK 对齐。手够不着地时上身自动往下俯。游戏里随特效计划一起生效，方块人上等于不改。
- **定格时手钉在地上**：砸地后生成的手会慢慢飘起 0.4 stud，现在钉在砸到最低的位置。
- **转身踢横扫**：命中姿势连写两遍时，腿会停住；现在顺着转身方向扫过去。
- **手臂穿模自动转开**（`clear_arms`），直拳和上勾拳自动套力度层。斜劈套了力度层反而从 0.70 掉到 0.32，所以目标点写的斜劈不套。
- **上勾拳预设重调**：蓄力手移到胯外侧，终点从下巴提到脸前偏上。只到下巴时两位评审给 0.71、0.67，提高后都给 0.73。
- **踢腿的脚**（`tuck_feet`、`late_landing`）：一只脚戳进地里时只弯那条腿，不再抬起整个人，支撑脚不会跟着飘；收腿时走到落点才踩实，不再贴着地拖 0.8 stud。
- **手的抽动**：手臂穿模的逐帧修正原来会让手一抽一抽，现在取不穿模前提下最宽的平滑，待机的单帧手速从 5 降到 1.1 stud/s。
- **踢腿的评审图对着脚**：逐帧图原来按手找出手瞬间，踢腿没拍全，现在对着命中帧那只脚，也画脚的轨迹；特效也自动挂到踢出去的脚上。
- **目标点动作过线就不再局部修复**：局部修复不带原来的关键姿势，庆祝修完从 0.70 掉到 0.57，所以已有过线候选时直接选它。
- **命中标记不再推迟**：原来特效之间要隔 9 帧的规则会把命中标记往后推（上勾拳晚 4 帧），现在改为提前蓄力标记。
- **命中特效调暗**：原来的命中配方在火元素上几乎整屏变白，灯光亮度和闪白减半。

**正常速度播放检查**（Studio playtest）
8 个过线的动作在 Masculine、Feminine 上各播了一遍，每个都带特效和程序化修饰：
- 关键帧标记全部触发，最多比该到的帧晚半帧。
- 踩地脚的滑动不超过 0.24 stud；不开锁脚时，多数动作有一只脚滑 1.0–1.25 stud。
- 脚最多穿地 0.02 stud；不开时最深 0.2 stud（砸地）。
- 砸地那一帧，右手离地 0.16（Masculine）、0.29 stud（Feminine），膝盖 0.13、0.21 stud。看着是着地的，但女性体型还差一点。
- 手打到目标的最近距离：斜劈 0.07–0.09 stud；直拳、上勾拳在 Masculine 上 0.06、0.04，Feminine 手臂短，差 0.50、0.41 stud。
- 查出两个特效草稿的错并修了规则：斜劈把“举手过头”当成命中，特效早了 8 帧；上勾拳把特效挂到两只手中间。现在动作自己记着命中帧时一律以它为准。

**局限**
- 评审都是同类 agent，误差大约 ±0.05，也只看静帧；砸地、庆祝离线很近，换一批评审可能掉到线下。没有动画师看过。
- 方块人的分普遍低 0.05–0.08：手臂粗短，屈肘时上臂和前臂叠在一起，还会挡脸。抱臂在方块人上做不出来，两只手最多碰到胸口中间。
- 踢腿两个过线候选（c0、c3）匿名两两比较时两位评审意见相反，最后按评审分选 c0；力度分算的是手，踢腿打平时不看它。
- 命中特效挡住出招的手脚约 2 帧，拖尾在慢放里看得出是方块拼的，美术上还要人来定。
- 锁脚（`foot_plant`）只在 playtest 和游戏里生效，编辑模式的评审截图看不到它。

### 自动返工（2026-12-22）

**做法**（`src/animgen/rework.py`、`src/animgen/tools/fixes.py`，流程见 `.agents/skills/animgen-auto/SKILL.md` 第 6b 节）
- 两位互相看不到的评审给匿名候选打分、按固定的标签指出毛病和帧段，取平均。过 0.7 就选定。
- 没过线时，每种标签对应几种用代码改动作的修法，一共 14 种（放大幅度、加快、多停几帧、背贴地、腾空、力度层等）。每个父版本做一到两个修改版，和原版放进同一轮重新盲评，只在同一轮里比高低。最多两轮。
- 修法带来新的硬伤（关节翻转、脚滑等）时自动撤回那一步。
- 修法带来的分数变化记进 `library/rework/ledger.jsonl`，下次同样的毛病先试以前加分多的。
- 还没过线，就由策划子代理看着评审意见改 spec，换种子重新生成，再走一遍，最多改写一次。之后仍没过就如实记为没过。

**练手里发现并改掉的问题**
- 捶胸被套上出拳的力度层，从 0.61 掉到 0.34。现在这个修法只用在手往外打的攻击动作上。
- 躺下时原来只让躯干贴地，真人体型的脚还悬着最多 0.47 stud。现在手脚也按参考体型的离地高度落下，降到 0.15 stud 以内（Studio 里三种体型实测）。
- 截帧的第 0 帧会混进上一条动作的姿势，还会把躺倒类动作拍得很小；Studio 窗口在后台时会截出白图。两个都已修。

- PC 按动作名和种子缓存结果，描述改了、种子没换时会拿旧动作交差。现在读回来的 prompt 和 spec 对不上就报错。

**练手结果**（8 个动作，两位评审平均分；边测边改，不能当作成绩）

| 动作 | 第 1 轮最高 | 最后 | 说明 |
| --- | --- | --- | --- |
| 直拳、投矛、侧闪 | 0.77、0.72、0.73 | 同左 | 不用返工就过 |
| 双手推冰浪 | 0.56 | 0.70 | 压缩出手、加大蓄力、去掉收尾多余动作，刚好压线 |
| 被击倒 | 0.61 | 0.69 | 修法到 0.65，改写描述重新生成后 0.69，仍差一点 |
| 火球 | 0.63 | 0.65 | 蓄力时双手没合拢，修法补不出来 |
| 受击踉跄 | 0.66 | 0.64 | 缺后退一步，修法补不出来 |
| 捶胸怒吼 | 0.59 | 0.60 | 怒吼时双臂没张开；改写后的描述还没真正生成过 |

看下来，修法对时机、幅度、贴地这类毛病有用，补不出原本就没有的动作，那种要靠改写描述重新生成。

### 新动作考试：规则（2026-12-22，开封前冻结）

**目的**：量出这套流程把同一个大模型放大了多少。只看流程自己的过线率不够，要有裸模型对照（Max 2026-12-22 同意）。

**考题**：20 句没见过的描述，由不知道考试目的的子代理写好封存，SHA-256 为 `3cac26ed7a1183a0809723267c1ca2ddfd5b590d62fd8bc52c3df22ef906c425`。代码冻结之后才打开，之后不改流程、不针对考题调参，中途不插手。

**两组**
| | 对照组（裸模型） | 实验组（完整流程） |
| --- | --- | --- |
| 谁写提示词 | 没看过本仓库的子代理，只知道 Kimodo 是文本生成动作的模型 | 按仓库 skill 工作的策划子代理 |
| 写什么 | 一句英文 prompt 和时长 | 分段、关键姿势、力度层等 |
| 每句生成 | 6 个 | 6 个，返工时另加修改版，最多改写重生成一次 |
| 修饰、质检、返工 | 没有 | 有 |
| 重定向到 R15 | 相同 | 相同 |

两组用同一个大模型、同一个 Kimodo、同样的机位和三种体型，都不带特效。

**终评**：每句最多 4 个版本混在一起匿名，由两位没参与这一句前面评审的评审同场打分。
- `plain_one`：对照组第一个样本，不挑。
- `plain_best`：对照组 6 个里由评审挑的最好一个。
- `full_first`：实验组第一版 6 个里的最好一个。
- `full_final`：实验组最终版，没过线也交最好的那个。

`plain_best` 减 `plain_one` 是多抽几次签的好处；`full_first` 减 `plain_best` 是抽签次数相同时策划和修饰的好处；`full_final` 减 `full_first` 是返工的好处（它用的候选更多，个数一起报告）。

**报告**：每组过 0.7 的句数、逐句分差、平均分差的 95% 自助区间。实验组一个候选都没有的句子按 0 分算。

**重考**：`animgen exam brief|control|final|report <考题> --sha <哈希>`（`src/animgen/exam.py`）。这 20 句用过一次就不再是没见过的，下次改完流程要么换一批新题，要么只当回归测试看。

**局限**：评审和写提示词的是同类模型，只看静帧；20 句样本小，分差要看区间；对照组代表“直接用生成模型”，不代表人工精修的上限。

### 新动作考试：成绩（2026-12-23）

**结论**：20 句没见过的描述里，完整流程有 14 句到 0.7，裸模型 0 句，裸模型抽 6 次再挑最好的 1 句。平均分从 0.43 升到 0.71，差 0.28（95% 区间 0.23 到 0.32），20 句里 19 句更好、1 句更差。

| | 过 0.7 的句数 | 平均分 | 每句用了几个候选 |
| --- | --- | --- | --- |
| 裸模型，只生成一次（`plain_one`） | 0/20 | 0.43 | 1 |
| 裸模型，6 个里挑最好（`plain_best`） | 1/20 | 0.50 | 6 |
| 流程第一版，6 个里挑最好（`full_first`） | 9/20 | 0.58 | 6 |
| 流程返工后（`full_final`） | 14/20 | 0.71 | 平均 11.3 |

**好处来自哪里**（平均分差，括号里是 95% 自助区间）
- 多抽几次签：+0.07（0.04 到 0.10）。
- 抽签次数相同，加上策划和修饰：+0.08（−0.02 到 0.18）。区间跨 0，因为扫堂腿和落雷两句第一版全被脚滑硬检查拦下，按 0 分算；去掉这两句是 +0.14（0.05 到 0.21）。
- 自动返工：+0.13（0.04 到 0.24）。其中很大一块就是把这两句从 0 分救回来；去掉它们是 +0.06（0.02 到 0.13）。它用的候选更多。

| 句子 | 裸模型一次 | 裸模型最好 | 流程第一版 | 流程最终 |
| --- | --- | --- | --- | --- |
| 笑得前仰后合，还拍了拍自己的大腿 | 0.40 | 0.525 | 0.645 | 0.70 |
| 压低身子悄悄潜行，脚步很轻，循环 | 0.49 | 0.585 | 0.735 | 0.735 |
| 向侧面翻滚躲开攻击，起来后保持戒备 | 0.48 | 0.565 | 0.545 | 0.69 |
| 石头巨人仰天怒吼，然后双拳轮流捶打胸口 | 0.26 | 0.355 | 0.61 | 0.73 |
| 轻快的跑步循环，身体稍微前倾 | 0.365 | 0.475 | 0.75 | 0.75 |
| 玩家死亡，踉跄两步，身子一软往前扑倒 | 0.445 | 0.50 | 0.725 | 0.725 |
| 单膝跪地，右手放在胸口，向国王宣誓效忠 | 0.40 | 0.34 | 0.59 | 0.775 |
| 单手从身侧往前甩，像扔飞镖一样丢出一枚冰锥 | 0.42 | 0.425 | 0.725 | 0.725 |
| 无奈地耸耸肩，两手一摊 | 0.695 | 0.755 | 0.51 | 0.62 |
| 水系法术，原地转一圈，手臂顺势甩出一道水鞭 | 0.49 | 0.535 | 0.71 | 0.71 |
| 被雷电击中，全身抽搐几下，然后跪倒在地 | 0.39 | 0.50 | 0.72 | 0.72 |
| 低身扫堂腿，扫完马上站起来 | 0.30 | 0.30 | 0（全被拦下） | 0.69 |
| 左右手快速连打三拳，最后一拳打得最重 | 0.415 | 0.415 | 0.71 | 0.71 |
| 盘腿坐在地上冥想，呼吸缓慢平稳，循环播放 | 0.42 | 0.51 | 0.25 | 0.75 |
| 双手举过头顶，猛地向下一劈，放出一道落雷 | 0.535 | 0.52 | 0（全被拦下） | 0.73 |
| 风元素大招，先蹲下蓄力，然后张开双臂把气流往四周炸开 | 0.435 | 0.45 | 0.79 | 0.79 |
| 向前冲两步，用肩膀狠狠撞过去 | 0.36 | 0.50 | 0.695 | 0.655 |
| 肚子挨了一记重击，弯腰捂住，缓一下再站直 | 0.375 | 0.375 | 0.60 | 0.69 |
| NPC商人站着等客人，偶尔换个重心，左右看看 | 0.475 | 0.645 | 0.74 | 0.74 |
| 僵尸拖着一条腿往前走，两只胳膊无力地垂着，身体一晃一晃 | 0.42 | 0.63 | 0.515 | 0.51 |

**没过的 6 句**
- 侧滚 0.69、扫堂腿 0.69、肚子挨重击 0.69：差一点。
- 肩撞 0.655：返工时评 0.72，终评反而比第一版低。
- 耸肩摊手 0.62：唯一输给裸模型的一句（裸模型最好 0.755）。评审说手腕折得生硬、手心没朝上，裸模型那版手心朝上、更自然。
- 僵尸拖腿走 0.51：右腿没有真的拖着走。裸模型最好的一个是 0.63。

**和冻结规则不一样的地方**
1. 对照组的循环动作去掉了匀速位移，不然会走出画面。
2. 对照组按真正的竖直方向重算了胯的高度。原因是我们转骨架的代码（`mixamo.py` 的 `_world_basis`）把“上”方向取成静止姿势胯到头的方向，对 Kimodo 骨架歪了约 2.7°，往前走会越走越高。这不是裸模型的错。规则是任一候选高度变化到 0.1 stud 就重拍，一共换了 7 句（潜行、侧滚、跑步、死亡、雷击、扫堂腿、三连拳），肩撞、僵尸等第 14 句以后的直接用新算法拍。旧版留在本机 `out/exam20/uncorrected/`。实验组没有改，往前走的非循环动作可能还带着这点误差。
3. 第 18、20 句（肚子挨重击、僵尸）的改写版没跑成，因为 PC 离线，按没过线处理，交现有最好的版本。
4. 对照组第 7 到 10 句第一次截图时跑到了另一个本地 place 里，天空颜色略有不同，已在测试 place 重拍；挑 `plain_best` 用的是第一次截图的评分，候选本身没变。

**换几种算法看结论稳不稳**（完整流程减裸模型一次的平均分差）
- 去掉和练手题相似的捶胸：0.27。
- 去掉对照组跑出画面的侧滚和肩撞：0.28。
- 去掉所有改过高度的句子，剩 11 句：0.28。
- 两位评审各算各的：完整流程过 13 句和 17 句，裸模型一次过 1 句和 0 句。

**怎么看这个成绩**
- 0.7 附近很挤：14 句里 13 句在 0.70 到 0.775 之间，最高 0.79。只能说“大多数到了可用线”，不能说质量很高。
- 评审和返工时的评审是同类模型，流程等于一直在朝这类评审的口味改，分数可能偏高。要确认真的更好，需要人看实际播放。
- 只看静帧，看不出节奏和抖动。样本 20 句。

**下一步要修的**：转骨架时“上”方向歪了的问题；手心朝向和手腕（耸肩）；策划写的脚部位移和触地段打架，造成脚滑硬检查全灭（扫堂腿、落雷）；拖腿这类左右不对称的走路。

原始评分、匿名对应表和挑选记录在 `library/exams/exam20/`。

### 考试后修的三个通用问题（2026-12-24）

**结论**：考试暴露的三个通用问题都已修好。用考试存下来的 27 批、162 个生成结果重算，首次就通过硬指标的候选从 130 个升到 150 个，因脚滑被拦的动作从 7 批降到 1 批。还没有重新生成、重新打分，所以不能说分数会涨多少。

| 问题 | 原因 | 改法 | 结果 |
| --- | --- | --- | --- |
| 往前走会越走越高 | 转骨架时“上”取静止姿势胯到头的方向，Kimodo 的头靠前，歪 2.7° | 贴近哪根坐标轴就用那根轴（`mixamo.py` 的 `_world_basis`） | 潜行、跑步、肩撞、僵尸的裸生成结果往前走 11 到 24 stud，脚底高度变化不到 0.15 stud；改前约每走 1 stud 升 0.047 |
| 手心朝反 | 关键姿势只写手臂朝向，前臂平伸时默认手心朝下，把模型做对的手心压反了 | keypose 可以写 `palms`，生成后绕前臂轴校准（`pose_goal.py` 的 `aim_palms`）；描述提到手心却没写会提醒 | 耸肩摊手在摊开的关键帧上，手心从几乎正朝下（−0.97）变成几乎正朝上（0.97，1 是正上） |
| 迈步被当成脚滑 | spec 手写的接触段把迈步也圈了进去 | 只在脚真正踩住的帧里按错误查，其余只提醒；小步也抬脚至少约 0.1 stud | 扫堂腿和落雷第一版从 0/12 变成 12/12 通过 |

**注意**：重定向结果有小变化，2 个原来能过的候选现在卡在阈值边上（潜行首尾差 6.5°，侧滚一帧转 46°）。发给 Kimodo 的约束没变，只在生成后校准手心，所以模型本身看到的手心约束仍是旧的。考试数据保持原样，不回填。

**在 Studio 里看过**：耸肩摊手、扫堂腿、落雷、跑步各拍 1 个候选、3 种体型，手心朝上，脚都踩在地上。耸肩摊手的 6 个候选里有 2 个在手还没收回时手心就提前翻下去，还要改进。

### 用前沿模型写动作程序，替代 Kimodo：小对比（2026-12-25）

**结论**：6 个旧动作里，模型直接写的动作程序没有一个输给 Kimodo 全流程，平均分 0.71 对 0.63（同一轮盲评）。跑步循环和死亡扑倒优势明显，双手劈落雷和肚子挨重击略好，甩冰锥和三连拳打平。这支持把它作为主要候选来源继续试，但还不能删掉 Kimodo：动作是考过的旧题，程序是看着图手工改了几版的，也还没有人看过播放。

**做法**：模型不直接写每个关节的角度，而是写一份“动作程序”：骨盆、胯、胸、头、双脚、双手各一条关键帧轨道，可以互相错开。`src/animgen/tools/program.py` 用 IK、插值和惯性跟随把它算成 R15 动作。全程不调 Kimodo，也不检索动作库。

| 动作 | 裸 Kimodo 一次 | Kimodo 全流程 | 动作程序 | 程序减全流程 | 自然度（全流程 → 程序） |
| --- | --- | --- | --- | --- | --- |
| 跑步循环 | 0.385 | 0.55 | **0.72** | +0.17 | 0.54 → 0.66 |
| 死亡扑倒 | 0.435 | 0.54 | **0.675** | +0.135 | 0.51 → 0.61 |
| 双手劈落雷 | 0.50 | 0.655 | **0.745** | +0.09 | 0.575 → 0.68 |
| 肚子挨重击 | 0.39 | 0.645 | **0.71** | +0.065 | 0.60 → 0.66 |
| 三连拳 | 0.475 | 0.69 | 0.715 | +0.025 | 0.605 → 0.64 |
| 甩冰锥 | 0.435 | 0.695 | 0.69 | −0.005 | 0.62 → 0.64 |
| 平均 | 0.44 | 0.63 | 0.71 | +0.08 | 0.575 → 0.65 |

分数是两位独立评审的平均。评审看匿名的 Studio 三体型截帧、24 格连续画面和最快一段的逐帧画面，不知道来源。到 0.7 的：程序 4/6，全流程 0/6，裸 Kimodo 0/6。这一轮普遍比考试时严（全流程这 6 句考试时平均 0.72），所以只能横着比，不能和考试分数比。

**两边花的功夫不一样**：动作程序每个动作只有 1 条，由写它的 agent 看图改到第 4 版（跑步用第 3 版）。Kimodo 全流程是考试的最终版，自动生成第一版 6 个候选再返工，考试里平均每句 11.3 个候选，没有人工看图精修，也不含 12-24 的三个通用修复。

**程序版还差什么**（评审意见）
- 死亡扑倒：中途上身直起来一下，像断了劲；落地后静止得太死。
- 甩冰锥：躯干前压偏少，后脚抬得偏高。
- 三连拳：最后一拳后脚翘起，支撑发虚；右臂还有约 0.2 stud 压进身体。
- 跑步：起伏略大，左右两步太对称，有点机械。
- 劈落雷：顶点和底部停得略死。
- 肚子挨重击：受击那一下冲击不如 Kimodo 版。

**这个对比说明不了的**
- 只有 6 个动作，两位评审；0.03 以内的差当打平。
- 评审、写程序的是同类模型，程序又是看着同一种方块人图改的，分数可能偏向程序版。要有人看实际播放才能定。
- 没测没见过的句子，也没测不看图、一次写成的成功率，所以不知道量产时的稳定程度。
- 走位长、原地转圈、地面翻滚、精细手部这几类没有试。

**盲评之后发现的问题**：这一轮用的程序版，大腿和小腿绕自身转反了 180°。方块人图和截图里看不出来，但从 idle 淡入时腿会拧一圈。已修，部件中心位置不变，起止姿势和 idle 的平均差从约 1.0 降到约 0.14 弧度。

### 动作程序接进一句话流程（2026-12-25）

**结论**：前沿模型写动作已是 `animgen auto` 的默认来源（Max 看过上面的对比后定的），Kimodo 改 `config/animgen.toml` 的 `default` 就能切回。5 句没见过的描述全自动跑完，5 句都到 0.7，首轮就过的 3 句，返工后过的 2 句，都走到了特效导出。

**怎么用**：说一句话。agent 按 `animgen-program` skill 写两种演法的动作程序，`animgen program check` 出图和实测数据自查，然后截帧、两位独立评审。没过 0.7 就按评审意见改程序，最多 2 轮，每轮和原版一起匿名复评；还不过就重写 1 次。代码里没有模型名，也不调 API，换 agent 就是换模型。Claude Code、Codex、Antigravity 的说明都已生成，这次只实跑了 Claude Code。

| 描述 | 首轮最高 | 最终 | 返工 |
| --- | --- | --- | --- |
| 站稳了抬起右脚，往前狠狠一脚正蹬 | 0.685 | 0.70 | 1 轮 |
| 双臂交叉护胸，猛地甩开，甩出两道风刃 | 0.725 | 0.725 | 无 |
| 突然被冰冻住，哆嗦几下，用力挣开 | 0.76 | 0.76 | 无 |
| 原地高高跳起，空中团身，落地缓冲 | 0.77 | 0.77 | 无 |
| 受伤捂着腰，一瘸一拐慢慢走（循环） | 0.655 | 0.72 | 2 轮 |

分数是两位评审的平均。5 句和配置在写动作前就定好，中间没有人改动作。

**这个结果说明不了的**
- 只有 5 句，句子由做系统的 agent 自己选，也没有和 Kimodo 同轮比。
- 写动作、评审的是同类模型，评审只看截图。正蹬刚好压线，评审说蹬腿的快慢从图上看不准。
- 这一轮的特效只验证了触发时机，画面没有评审（同日已补，见下一节）。4 句一次性动作在 playtest 里偏差 ≤ 0.5 帧；瘸腿走是循环，只在编辑模式测过，偏差 ≤ 1 帧。截图里风刃和碎冰几乎看不见，自动配方只有通用的蓄力、拖尾和命中。

**试跑暴露的问题**
- 踢腿被当成出拳：出手逐帧图取在抬手那几帧，特效草稿挂到左手。这次审特效草稿时改挂右脚；工具已修，动作程序可写 `hit`（命中帧），评审图和特效按它找出招的脚。修完后没有重评正蹬。
- 手贴身体的动作要多返工：自查图只有方块人，真人体型的手会落到别处。瘸腿走的作者从 Studio 截图反推手臂比例才按到腰上。已修（2026-12-25）：`animgen program check` 不开 Studio 就能画 Masculine 体型，并给出两种真人体型上手在躯干的位置。5 条试跑动作逐部件和 Studio 对照，最大差 0.001 stud；只套关节角的话，手最多差 0.9 stud。能不能真的少返工，还没有用新动作验证。
- 哆嗦这类快速小动作，12 格联系表看不出来，两位评审都没法确认。数据里手确实在抖。

### 前沿模型写特效，加质量关（2026-12-25）

**结论**：风刃、碎冰现在看得清，评审不看需求就能认出是什么。4 条动作的特效都由 agent 从头写，统一终评都到 0.7，其中正蹬刚好压线（一位给 0.72，一位给 0.68）。

**之前为什么看不见**：模板只有粒子和光，没有刀刃、冰块这类形状；风刃的元素名不在表里，退回灰白色；截图机位太远；发光叠在亮天空上会化掉。

**怎么做**
- **特效程序**：agent 在 `vfx.json` 里写 `layers`，和动作程序一样按帧写关键帧，有弧刃、拖尾、碎块、冰壳、实体、电弧、粒子、灯光 8 种。Python 检查并编译，Luau（`library/vfx_templates/fx_layers.luau`）播放。只用 Roblox 内置素材，不上传贴图。
- **质量关**：导出后两位独立评审看右前方和玩家背后两个机位，先写看到了什么，再看需求打分。平均不到 0.7 就按意见返工，最多评 3 轮；还不过就如实记为没过，不算完成。走跑、待机不评。配置是 `config/animgen.toml` 的 `vfx_review`。

| 动作 | 流程里的得分 | 统一终评 |
| --- | --- | --- |
| 甩出两道风刃 | 0.74 | 0.76 |
| 冰冻、哆嗦、挣开 | 0.715 | 0.735 |
| 高跳团身落地 | 0.63 → 0.66 → 0.62，评满没过 | 0.71 |
| 正蹬 | 0.57 → 0.715 | 0.70 |

分数是两位评审的平均。统一终评用最终版模板重新导出四条，换两位新评审。marker 偏差 ≤ 1 帧，playtest 检查通过。

**团身跳是额外多评一次才过的**：流程里 3 轮没过。第 3 轮最初给 0.64，之后发现截图工具切机位后没有重画朝镜头的拖尾，修好重评是 0.62；评审指出的拖尾平切和硬边是模板的毛病，也修了，终评才到 0.71。特效程序第 3 轮后没再改。

**这个结果说明不了的**
- 只有 4 条，返工和修模板用的是同一批动作，没有拿没见过的描述再测。
- 写特效、评审的是同类模型，只看截图，没看连续播放。
- 风格没有和游戏现有 VFX 对齐。

**还不够好的地方**
- 水元素落地的溅点像雪花，不像水花：内置贴图里没有合适的水滴。
- 冰壳看得出是一个个方盒拼的；裂纹是一条粗光带。
- 正蹬的冲击环像传送门，玩家视角里被身体挡住一部分。
- 锁脚：四条的右脚当时都滑 0.16–0.20 stud，超过 0.15 的线。**已修（2026-12-26）**：滑动全在动作切入的前 3 帧，因为锁脚权重是慢慢加上去的，脚先被新动作拖走再拉回。改成切入时就锁在脚当前的位置、权重直接给满。

### 5 句没见过的描述，从动作到特效（2026-12-26）

**结果：动作 5/5 首版过线，特效 3/5 过线，所以全流程走完并合格的是 3 条。** 题目由没看过代码和旧动作的子代理写，开跑前提交锁定（`library/specs/trial6_items.json`），中途没换题，也没手工改成品。每轮由两位独立评审打分取平均，0.7 过线，特效最多评 3 轮。

| 动作 | 动作首轮 | 特效第 1 / 2 / 3 轮 | 结果 |
|---|---|---|---|
| n1 砸拳炸岩浆 | 0.76 | 0.695 / 0.71 | 过线（贴线，两位给 0.72 和 0.70） |
| n2 举手劈雷 | 0.745 | 0.71 | 过线（贴线，0.70 和 0.72） |
| n3 扫堂腿带水 | 0.73 | 0.665 / 0.68 / 0.645 | **没过**，留第 2 版 |
| n4 中毒倒地 | 0.71 | 0.625 / 0.72 | 过线 |
| n5 后空翻留暗影 | 0.765 | 0.475 / 0.67 / 0.63 | **没过**，留第 2 版 |

- **瓶颈是特效的画法不够用。** 没有定格人形残影、连续水滴和泡泡、贴地裂缝这几种层，作者只能用椭球、薄片一个个拼。残影被说像木偶，水花像碎纸条。第 3 轮两条都比第 2 轮低，说明靠多改几轮补不上，要先加层：`ghost`（复制角色自己的部件，定住后淡出）和“沿路径甩出的水滴/泡泡”。
- **层数太多。** 过线的三条是 21、147、437 层，建议是 4–9 层。部件和粒子上限检查通过，手机帧率没测，上线前必须测。
- **动作带着身体离开原点时会被拉回。** n4、n5 离开原点约 3 stud，播完淡出回待机时脚从那里滑回来，整段脚滑读数因此有 1.0–4.7；逐帧看，动作进行中是 0.02–0.24。接进游戏时要移动角色根部，或停在末帧。
- **脚滑还有两处要知道。** n1 左脚三次测得 0.03–0.22（采样正好落在触地那帧时偏大），n2 左脚 0.19–0.33，n2 逐帧看是大步触地那一帧的余速，踩实后不动。n3 轴心脚 1.5 是原地转圈时动画自己在挪，没有单独修。
- **途中修了四个工具问题，都没改作品：** 浮点误差让准时的标记被判晚；没挂特效的标记被判没触发；Studio 返回超过 10 万字符被截断；没过线时进 git 的计划没换回最高分那版。
- 分数来自评审代理看截图，没有人工看过，也没看连续播放。

### 让模型看到编译改了什么，并保住关键姿势（2026-12-26，云端）

**结果：给关键姿势加上标记，6 个动作的同轮盲评均分从 0.648 升到 0.683；收尾真的改坏过关键姿势的那 3 个涨 0.05–0.085。但让作者按新反馈改稿，和用旧工具改稿打平（0.707 对 0.708），所以还不能说“逐阶段反馈让模型改得更好”。** 起因是另一个 agent 的[调研报告](docs/research/2026-12-26-frontier-motion.md)。全部是离线渲染，没有 Studio 实拍。

**先复现报告的数字**：三组实验在云端重跑，输出和报告附的文件逐字节一致。

| 说法 | 复现结果 |
|---|---|
| 363 个手部关键帧里，偏离写的位置超过 0.1 stud 的 | 初始编译 12，避穿后 197，平滑后 198 |
| 285 个脚部关键帧 | 0、0、4 |
| 风刃双手交叉护胸 | 两个版本初始编译都是 10/10 帧，收尾后都是 0/10 |
| 正蹬出脚缓动 `in` 改 `io` | 误差 0.423→0.051、0.451→0.053；对场景里固定的靶子，两种真人体型的误差反而变大 0.17–0.33 |
| 循环接缝 30° 急转、`fps=0`、`head_r`、`hit=true` | 都能通过旧检查 |
| 命中帧保护和动态修复工具不统一 | **没法在云端复现**，`dynamic_fix.py` 等只在 Mac 本地 |

**改了什么**
- **三个工程问题。** ① 命中帧、力度层命中、`impact` 标记和 `keep` 统一成一份保护区间（`tools/protect.py`），平滑、返工修法、变速都认它。② 动作程序的循环接缝改成实测，和循环自己的其余部分比，超过 6°/帧² 提醒，超过 18 算错：20°、30° 急转被拦，10° 提醒，现有 3 个真循环不误报。③ 校验器精确认轨道名，`fps` 限 10–60 的整数，帧号不收布尔值，写错会提示最像的名字。
- **逐阶段反馈。** `animgen program check` 多了 `compile` 一栏：哪只手脚、哪几帧、被编译 / 避穿 / 平滑哪一步挪了多少、为什么、目标改到哪就能避开。最多 6 条。`keep` 的部位另报换体型后还成不成立。
- **意图标记 `keep`。** 例：`{"part": "foot_r", "frames": 35}`、`{"part": "hands_cross", "frames": [12, 21]}`。平滑会把转动提前到命中之前；避穿先只转肘、在容差里挪手。保不住就报错，任何后续工具改坏了也会被硬指标拦下。没写 `keep` 和 `hit` 的旧程序，编译结果和以前完全一样。

**盲评**：8 个动作、30 个版本打乱匿名，两位独立评审同轮看真人体型的全程图和关键段连续帧。改稿的作者每个动作最多自查 4 次。

| 动作 | 原版 | 只加标记 | 旧工具改稿 | 新工具改稿 |
|---|---|---|---|---|
| 正蹬 | 0.640 | **0.725** | 0.715 | 0.725 |
| 风刃 | 0.605 | **0.655** | 0.705 | 0.730 |
| 冰冻挣开 | 0.615 | **0.675** | 0.670 | 0.710 |
| 三连拳 | 0.695 | 0.710 | 0.735 | 0.710 |
| 砸地 | 0.665 | 0.665 | 0.755 | 0.710 |
| 劈雷 | 0.670 | 0.670 | 0.690 | 0.710 |
| 挨打捂肚子 | 0.670 | 没做 | 0.700 | 0.670 |
| 中毒倒地 | 0.685 | 没做 | 0.690 | 0.690 |
| 8 个平均 | 0.656 | | 0.708 | 0.707 |

- 加标记不会变差：没被改坏过的动作得分不变。两位评审分别给出 +0.042 和 +0.028。
- **几何误差和分数不成比例。** 三连拳第三拳原来偏 0.85 stud，修好只涨 0.015。
- **穿模的代价在方块体型上。** 冰冻全程标住双手后，手臂压进胸 0.1 stud 以上的帧从 0% 变成 49%，最深 0.18；风刃 0%→8%，最深 0.15。真人体型的手没有新增压进躯干。标记只该写一两处，`allow` 和 `keep` 的冲突会提醒。
- **Studio 实拍复核（2026-12-26，Mac）**：正蹬、风刃、冰冻的原版和“只加标记”版各拍了 Block、Masculine、Feminine 三种体型，每条 8 个静帧，正面和侧面。正蹬命中帧腿已经伸直，风刃真的交叉护胸，冰冻的双手收在胸前，都比原版清楚。冰冻在 Block 上看起来是手臂贴胸，肉眼看不出压进去。风刃在 Block 上交叉时两条小臂会互相穿一点，约 0.3 秒，近看可见；两种真人体型没看到穿模。这些是我自己看的截图，没有重新打分，也没看连续播放。[Block 放大图](docs/research/evidence/compile-feedback/studio_block.jpg)（上排原版，下排加标记；左三格冰冻，右两格风刃）。
- **局限**：动作是看过偏差数据后挑的；每组只改一次稿，差 0.02 以内不算；评审是同一种模型，只看静态格子；作者之间的差别和工具的差别分不开。

**下一步要看的**：① 在 Studio 里确认三个动作（正蹬、风刃、冰冻）的方块体型穿模和实播。② 把 `dynamic_fix.propose` 和 `ground_repair` 的保护判断换成 `protect.locked(cand, spec)` / `protect.spans(cand, spec)`，再跑 `docs/research/evidence/motion-program-audit/bridge.py`，两组都应该不建议改第 15 帧。③ 局部参数搜索先不做：改稿这一步没测出收益，先弄清作者差在哪。

原始程序、分数和说明在 [compile-feedback](docs/research/evidence/compile-feedback/README.md)。

### 逐帧动作复核（2026-12-26 并入 main）

**结论**：评审任务现在给每个候选附一份离线逐帧回放，并标出静态截图之间的单帧折返和孤立跳变。提示只供评审复看，不改分数、排名和硬指标。

- **为什么要**：联系表每个体型只抽 12 帧，两帧之间手腕翻一下看不到。
- **检测能力**：在 120 个没参与开发的旧 Kimodo 候选里各注入一帧手腕异常，定位到 115 个，旧规则 107 个。这是人为注入的单关节异常，不代表自然缺陷的召回率。
- **误报量**：抽 13 个现有动作程序重新编译，其中 4 个有提示，共 5 处。这 5 处是不是真毛病还没有人看过。
- **试玩录像**：`animgen dynamic play` 核对录像时间戳，把按键、动画标记和命中事件对到画面。
- **没有并入的部分**：自动修手腕和穿地（`dynamic_fix.py`、`ground_repair.py`）还没接上 `tools/protect.py` 的关键姿势保护，直接用可能改坏标了 `keep` 的帧；三体型 Studio 逐帧实拍（`body_review.py`）没有在 main 的截帧代码上重新实测。都留在 `claude/local-review-tools-backup` 分支。

用法和规则见[动态评审与回放](docs/dynamic-review.md)。

### 腾空物理检查和特效计数（2026-12-26，云端）

**结论**：跳、翻的高度现在可以交给重力算，后空翻半空变慢的毛病修掉了，真人体型也一样；特效里的光带开始计数，手机比电脑少画 27%–44%（按本节末尾加到 9 层后的四条特效算）。Studio 检查的结果见本节末尾，没有重新评审。

**腾空**
- **问题**：动作分最高（0.765）的后空翻，下落到 6.6 stud/s 后在半空减到 3.3，再重新加快。评审看静态图，没有发现。
- **检查**：离地 8 帧以上的段，用部件体积加权算重心，和最贴合的抛物线比。偏离超过 0.2 stud，或下落中途减速超过 2 stud/s，就给 `air_arc` 提醒，不拦。阈值是初定的。
- **修正**：动作程序写 `"air": [[17, 38]]`，工具按重力（35 stud/s²）上下平移整个人，姿势不变。没写 `air` 的旧程序，动作不变。
- **结果**：试过的 5 个腾空版本里只有这个后空翻被提醒，加 `air` 后不再提醒，硬指标通过。只管竖直方向，水平方向和转速没管：这个后空翻的重心在空中还会往回拐一下。

**特效**
- **问题**：一道弧光以前算 1 个部件，实际画 128–384 条光带（Beam）。省画质的条件是“低于 0.5”，而触屏设备正好是 0.5，所以手机没有减。
- **修正**：手机改走省的一档，每道弧光、拖尾、电弧由 16 层减到 6 层（后来加到 9 层，见下）；电脑画面不变。`animgen vfx` 返回 `cost`，列出电脑和手机最忙那一帧的光带数和最重的几层，手机超过 400 条给提醒。

| 特效 | 电脑 | 手机，改前 | 手机，改后 |
|---|---|---|---|
| n2 举手劈雷 | 2368 | 2368 | 888 |
| n3 扫堂腿带水 | 2256 | 1992 | 1512 |
| 正蹬 | 1412 | 1344 | 704 |
| 风刃 | 1112 | 1056 | 536 |
| n1 砸拳炸岩浆 | 1024 | 1024 | 384 |

数字按模板代码算出，是最忙那一帧的光带条数，不是实测帧率。丝状的弧光（`strands`）手机上只减四分之一，所以扫堂腿减得少。

**Studio 检查（2026-12-26，Mac）**
- **手机画质有明显色带。** 同一帧对照雷劈、扫堂腿、正蹬、风刃：“手机 0.5”下，近看闪电外圈和地面冲击环是一级一级的台阶，风刃脚下的细圆环还缺了一段；玩家视角离得远，轻得多。Studio 里实数的光带条数和上表完全一致（2368/888、2256/1512、1412/704、1112/536）。
- 查看器里按 Q 能切到“手机 0.5”和“极简 0.3”；切换后的特效没在查看器里看成（测试 place 中途断线），上面的图是用同一个画质参数在编辑模式下截的。
- **后空翻没有完全修好。** 按部件质量加权的重心，下落途中的减速：方块体型从 4.9 降到 3.0 stud/s，真人体型（Masculine）只从 24.7 降到 17.3，第 32–34 帧仍看得到往上一抬。
- **原因**：`ProceduralLayers.rootFit` 每帧按“身体最低点离地多高”给体型贴地。空中最低点从头换成脚时，腿长的体型被抬起来。关掉这一步，两种体型的减速都是 0。离线的 `air_arc` 只查参考骨架，所以没发现。游戏里用的是同一段代码。

**两处已修（2026-12-26，Studio 实测）**
- **后空翻**：导出时标出腾空的帧段（`air`），这些帧只按腿长缩放高度，不再按最低点贴地，起跳和落地各用 4 帧过渡（`rootFit` 和 `bodies.py` 一起改）。下落途中的减速：Masculine 17.3 → 0，Feminine 0.5，Block 3.0 → 0。`air_arc` 现在也查两种真人体型。只实测了这一个空翻，另离线比过一个抱膝跳，改前改后都没有减速；以前导出的动作要重新导出才生效。
- **手机色带**：每道弧光、拖尾、电弧从 6 层加到 9 层。近看只剩很浅的台阶，玩家视角里和电脑几乎一样。光带条数：雷劈 888 → 1332、扫堂腿 1512 → 1656、正蹬 704 → 896、风刃 536 → 692。四条都超过 400 的提醒线，这条线是初定的。

**还要做的**：真机测帧率，把 400 这条线定下来；太卡就退回 6 层。

### 动作环节不再依赖 Studio（2026-12-26，云端）

**结论**：写动作、截帧、双评审、返工现在能在没有 Studio 的机器上跑完，用一句新描述在云端走通了；特效、脚滑实测和发布仍要 Mac 上的 Studio。只试了一个动作。（特效后来也能离线写了，见“不开 Studio 也能看特效”。）

- **截帧**：`[studio] client = "auto"`，本机装了 Roblox Studio 就用它，没装就用 Blender 离线渲染（`src/animgen/tools/offline_studio.py`）。体型、姿势、机位和 Studio 截帧用同一套数据：部件位置和从 Studio 读的对照数据差在 0.01 stud 内（`tests/test_program.py`，两个动作、两种真人体型）；机位只和以前的 Studio 截图肉眼对过。图上没有皮肤和表情，评审任务里写明了。
- **装法**：`bash scripts/setup_offline.sh`，用 pip 上的 `bpy`，不需要装 Blender（SETUP.md 4.6）。
- **换到 Mac**：动作选定后存成 `library/selected/<clip>.json`，Mac 上 `animgen auto resume <clip>.json` 用 Studio 重新截一次帧，接着写特效。
- **试跑**：原句“向前猛冲两步，侧过身用右肩狠狠撞开面前的敌人，撞完踉跄一步才站稳”。第一轮两个版本 0.60、0.595，改一次程序后同轮复评 0.745（两位评审 0.75、0.74），原版 0.60、0.58。评审是同类模型，只看静态图。
- **试跑中发现并修掉的**：评审图的机位是固定的，往前冲的人物会跑出画面，真人体型后半段几乎全在画外。现在位移大的动作机位对准路线中点再拉远（`capture_view`），原地动作的机位不变。Studio 截帧也走这段代码。自查图同样改成跟着人物居中，脚下标出走了多少 stud。
- 联系表拼图失败以前没有提示，现在直接报错。

**Studio 检查（2026-12-26，Mac）**
- **接手走通**：`animgen auto resume` 在 Studio 里重新截帧，接着写特效、导出、双评审、返工，状态机没有出错。
- **特效没过线**：三版 0.58、0.66、0.63，按规则留下第 2 版（0.66），记为 `vfx_failed`。主要扣分：冲击环太规整像传送门，玩家视角里撞击和拖尾偏弱，水的粒子不像水花。第 3 版把圆环拆成两段弧，接头断开，反而退步。
- **跟随镜头有效**：三种体型 12 帧都在画面里；旧机位在撞击那两帧裁掉了真人体型的头和身体。
- **发现的小问题**：`vfx-auto` 把这个动作当成受击，marker 放在 47 帧，实际撞击在 28 帧；测试台子和 place 里的旧角色重叠时，新角色会悬空约 3 stud，换到空位就正常；`--draft` 同时传两个 `--element` 只出第一个。都还没修。

### 特效返工：新旧两版同轮评，从最好的一版接着改（2026-12-26，云端）

**结论**：特效返工以前总从最新一版改起，每轮只评新版；评满 3 轮的 4 条里，第 3 版都不如第 2 版（肩撞 0.58、0.66、0.63）。现在每轮把目前最好的一版和新版放在一起匿名评，改差了就换回旧版再改。流程在云端验证过，能不能让更多特效过线还不知道，要等 Mac 上实际返工几条才能看出来。

- **为什么要同轮比**：换一轮评审分数会漂约 0.1，上面那些 0.02 到 0.04 的差距说不清是改差了还是评审手紧。
- **怎么评**：两版用随机字母，路径里看不出新旧，两位评审看的先后相反。这一轮里分高的留下，一样高取新的。评审次数不变，每位多看一版。
- **怎么过线**：线还是 0.7。旧版参加过几轮就取几轮的平均，免得多评几次碰巧过关；新版看这一轮。
- **怎么接着改**：留下的那版自动放回 `vfx.json`。改稿任务写明新版差在哪，让作者换个改法。原样交回，或交回评过的差版，都不算改过。
- **试评**：拿以前同一个回旋踢的新旧两版截图走了一遍真实流程，两位评审都判新版更好（0.50 对 0.30，0.50 对 0.25），格式和换字母都没出错。截图只有一个机位，这两组分数不能和别的特效比。改差后换回旧版的情况只有单元测试。
- 代码在 `src/animgen/vfx_review.py`。

### 返工经验记录：哪种毛病、怎么改、有没有用（2026-12-26，云端）

**结论：动作程序和特效的每次返工现在都会记账，同样的毛病再出现时，以前的改法和成效会写进返工任务。能不能让返工更快过线还没有数据。**

- 起因：账本原来只记 Kimodo 的自动修法，50 行全是 2026-12-22 的。默认改成动作程序之后，返工由作者直接改程序，什么都没记下。
- 记什么：针对的毛病、作者写的一句话改法、代码比对出的改动、同一轮匿名评里比原版高多少、毛病还在不在、有没有带出新毛病。
  没写改法时流程不往下走。
- 怎么用：返工任务末尾列出同样毛病的旧改法，分成“管用”“涨了分但毛病还在”“没管用”，同类动作在前，每种最多 3 条。
  平均高 0.03 以上、两位评审都没给低、毛病也没再被提到，才算管用。只存改法的文字，不存动作，不做检索复用。
- 特效评审以前只写文字意见，现在每条问题还要从 6 个标签里选一个（认不出、部位或时刻不对、看不清、糊住角色、穿帮、没层次），这样才对得上。
- 验证：拿肩撞动作的真实返工（两版改稿、两位评审）重走一遍，得到 3 条记录，已补进账本。改法是事后比对前后两版程序补写的，标了 `backfilled`。
  删掉腾空、让撞击和落脚对齐的那版高了 0.17，两个毛病都没再被提到；加大步幅的那版高了 0.06，毛病还在，还带出脚的跳变。
- 局限：一次改几处时分数一起涨，分不清是哪处的功劳，任务里会注明。每条只来自一次返工，只当参考。早先几个特效的返工记录不在云端，没有补。

代码在 `src/animgen/lessons.py`，测试在 `tests/test_lessons.py`。

**Studio 实测（2026-12-26，Mac）**：用这个流程从 0.66 的那版接着改肩撞，两次改稿后过线，计划在 `library/vfx_plans/c1_shoulder_charge.json`。没跑 playtest 和真机。

| 同一轮里比 | 原来最好的一版 | 新改的一版 | 结果 |
|---|---|---|---|
| 第 1 次：大圆环换成弓形激波加三根长刺 | 0.63 | 0.57 | 改差了，自动换回旧版；计划、导出、截图和库里那份都核对过，一致 |
| 第 2 次：保留圆环，去掉中间的色膜，加爆闪和一串往前推的小环 | 0.57 | **0.71**（0.70、0.72） | 过线，留下新版 |

- 同一版旧特效在三轮里得了 0.66、0.63、0.57，所以跨轮比分数靠不住，同轮比是必要的。0.71 只高出线一点，换一批评审可能又落到线下。
- 改稿经验：整圈圆环在背后视角也看得清，换成弧就被身体挡住。问题出在环太宽、中间有色膜、停在最大尺寸，把宽度从 1.2 压到 0.42、34 帧前散掉就不像传送门了。
- 还差的：34 帧两个细环离肩膀太远，像悬着的铁圈；背后视角里冲刺拖尾偏短、撞击收得偏快。手机最忙一帧 432 条光带，超过 400 的提醒线（这条线是初定的，要真机测过才知道行不行）。

### 不开 Studio 也能看特效（2026-12-27，云端）

**结论**：云端的模型现在能自己写特效、看图、改，不用等 Mac。9 个有 Studio 旧截图的动作离线重画，弧刃、光带、电弧、碎冰、裂缝、剪影的位置和时机肉眼对得上；粒子、材质和泛光是近似的。所以离线图只给作者改稿用，打分、marker 实测和发布仍以 Studio 为准。

- **做法**：用 luau 命令行（MIT）跑仓库里原样的特效模板和 `VfxRuntime`，只有 Roblox API 是仿的（`studio/offline/RobloxShim.luau`），逐帧交出部件、光带、灯和粒子，再由 `scripts/fx_render.py` 画图（只用 numpy）。没有第二套特效代码要维护；模板用到仿品里没有的属性会直接报错。
- **随机数一致**：`Random` 按 PCG32 重写，三个种子和 Studio 的真实输出对上（`tests/test_offline_fx.py`），所以碎块、冰刺飞的位置和 Studio 相同。
- **用法**：没有 Studio 的机器上 `animgen vfx <clip> --draft` 自动改用它，12 帧两个机位约 6–8 秒。
- **不会冒充 Studio**：离线导出记为 `sync_mode: offline`、`marker_check: unmeasured`，状态机停在 `needs_vfx`，不进评审、不算完成。
- **看不到的**：轮廓光、后期、镜头冲击、声音，用了会在 `warnings` 里写出来。粒子贴图是程序画的替身（仓库公开，不放 Roblox 素材），火、烟的浓淡只看大概。Studio 预览截图时粒子会按实际时间继续老化，所以 Studio 图里的烟散得更开（暗影后空翻落地那格差别最大）。
- **试用**：一个子代理只看离线图给肩撞写首版特效，改了 4 轮。它自己找出了撞击出画面、气浪被地面切断、气浪离肩太远并改掉。还没进 Studio 评分，不知道和直接在 Studio 里写的差多少。
- **顺手加的**：`view.shift` 平移特效镜头，往前冲的动作不用拉很远就能看全。Studio 端用同一段机位代码，但还没在 Studio 里跑过。

### 今晚的改动到底有没有让动作变好：分组对比（2026-12-27，云端）

**结论**：没测出提升。“看准出手部位和命中帧”（PR 17）首版平均 0.718，改动前是 0.722，分不出高下。“先定关键姿势再连动作”（PR 18）是 0.677，比 PR 17 低 0.04。Max 决定（2026-12-27）：合并 PR 17，不合 PR 18。

同一个模型、同样的自查次数，写 12 句没见过的描述。每组每句写两版，共 96 个版本，匿名打乱，同一轮打分，每句 2 位没参与过的评审。改动前的工具独立做了两遍，用来量“只是换个作者”会差多少。

| 组 | 工具 | 平均分 | 单版到 0.7 |
| --- | --- | --- | --- |
| A1 | main 742646c | 0.718 | 16/24 |
| A2 | 同上，换一批作者 | 0.726 | 18/24 |
| B | A 加 PR 17 | 0.718 | 15/24 |
| C | B 加 PR 18 | 0.677 | 13/24 |

| 按句配对的差 | 全部 12 句 | 6 句针对性（出手部位不是手，或要踮脚转） | 6 句一般动作 |
| --- | --- | --- | --- |
| B − A 平均 | −0.004，95% 区间 −0.029 到 +0.023 | −0.005 | −0.003 |
| C − B | −0.041，−0.081 到 −0.002 | −0.047 | −0.035 |
| A1 − A2（噪声） | −0.008，−0.041 到 +0.020 | −0.033 | +0.017 |

- **PR 17**：连专门为它出的 6 句也没涨。按这个区间，就算有好处，平均也不超过约 0.02。它修的是测量错误（以前踢腿、顶膝也去量手），而首版作者主要靠看图，用不上这个数。踮脚转圈那句，支撑脚前掌的漂移 B、C 是 0.15 stud，A1 是 0.30，A2 也是 0.15，说明 A 的作者手写也能做到。
- **PR 18**：低的主要是两句，肘击 0.50、捡东西 0.57。评审说关键姿势摆得太极端，肘击那一下往下蹲成近跪姿，力没往后走。去掉这两句，差距缩到 −0.016，区间包含 0，所以“更差”也不算稳。此前 5 个动作的小试验是 +0.045，这次没有重复出来。
- **没测的**：改稿环节。10 份改稿写完了，但为了缩短时间没有评，所以 PR 17 对返工有没有用还不知道。
- **局限**：评审和作者是同类模型，只看离线静帧，没进 Studio；两位评审的打分相关系数 0.69，平均差 0.05；12 句的样本偏小。

方案（看到分数前锁定，中途三次修订都写明了时间）、题目、原始评语、分数和脚本在 `docs/research/evidence/tool-comparison/`。这 12 句已经公开，下次考试要换新题。

### 评审先说看到了什么，再看原句（2026-12-27，云端）

**结论**：动作评审现在按用户的原句打分，并且要先写“看到了什么”再看原句。想用固定参照动作校准分数，试下来没用，没有加进流程。

- **原句不再丢**：以前动作评审看到的是作者自己改写的 `text`，不是用户的话；特效作者的说明让它读 `preview.json` 里的 `spec.request`，这一项其实从来没有。现在 spec 带着 `request` 一路传下去，两边看到的都是原句。原句里的特效是后加的，动作评审不因此扣分。
- **先看图，后看原句**：和特效评审一样，每个候选先写一句 `saw`，再打开 `request.md`。没写 `saw` 的评审会被退回，返工任务里也附上这句话，作者能看到旁人把动作看成了什么。任务里不再写动作名，但文件路径里还有。这一步对分数有多大影响没有单独测。
- **参照动作校准的试验**：3 个动作各评 4 轮，每轮 2 个候选加 2 个固定参照（风刃旧版、正蹬），8 位独立评审。

| 动作 | 同一版在 8 次打分里的标准差 | 按参照修正后 | 旁边放强的 | 旁边放差的 |
| --- | --- | --- | --- | --- |
| 砸地拳 | 0.036 | 0.036 | 0.74 | 0.80 |
| 雷劈 | 0.040 | 0.056 | 0.72 | 0.78 |
| 冰冻挣脱 | 0.058 | 0.058 | 0.61 | 0.72 |

  - 修正没有让分数更稳。风刃参照自己就在 0.28–0.58 之间跳；正蹬参照很稳（0.72–0.77），可它不跟着别的动作一起漂，扣掉它也没用。
  - 真正带偏分数的是同伴：同一版动作，旁边是删掉躯干动作的差版时，平均高 0.08。冰冻挣脱因此从没过线变成刚过线。
  - 所以看 0.7 过没过线时要留意同一轮的另一个候选；贴线的动作，最好和一个水平相当的版本再评一次。这一条还没有写进流程。
  - 样本小：每位评审把同一个参照的分数沿用到三个动作，参照其实只有 8 次独立打分；评审都是同类模型。

### 看准出手部位和命中帧，支持前脚掌为轴（2026-12-27，云端）

**结论**：力度卡现在量作者写明的出手部位，评审截图一定拍到命中帧，支撑脚能以前脚掌为轴转身。三条都起因于另一个 agent 的评审报告，核对后属实。能让评审分提高多少还没测，另做新旧工具同轮对比。

- **力度卡量错部位**：原来只会找手。肩撞两个版本量的都是手，扫堂腿两个版本也是。动作程序新增 `hit_part`，和 `hit` 一起写，可以是手、肘、肩、脚、膝、头、胸、胯。没写的旧动作照旧按手找，砸地拳和雷劈的分数一点没变。
  - 肩撞重做那份报告的反事实实验：冻住左臂，右肩的数字完全不变；去掉往前冲，速度峰从 14.6 掉到 7.3 stud/s，送出从 5.35 掉到 1.87 stud。
  - 不是手的部位只给数字，不给力度分：分数两端是拿出拳定的，套在腿和肩上没有依据。
  - 盲评里力度卡挪到 `request.md`，写完 `saw` 才看得到，免得“量的是右脚”提前说出这是踢腿。
- **截图拍到命中帧**：每种体型还是 12 张，首尾照拍，命中帧前后两段各自等分。例：扫堂腿命中第 28 帧，取 0、7、14、21、28、36……87。任务里不写哪一帧是命中；命中太靠近片头片尾时两段间距会差得多一些，细看能猜到。
- **前脚掌为轴**：写 `"pivot": [{"part": "foot_l", "frames": [18, 46]}]`。只改这一条，重编译两条扫堂腿，前脚掌在这段里的最大偏移（stud）：

| 动作 | Block | Masculine | Feminine |
| --- | --- | --- | --- |
| 前扫 | 0.800 → 0.001 | 1.481 → 0.002 | 1.150 → 0.002 |
| 后扫 | 0.800 → 0.001 | 1.259 → 0.002 | 1.006 → 0.002 |

  - 真人体型靠播放时的 `contact_fit` 把前脚掌钉住，只动这条腿；锁脚层在这几帧让开。Python 和 Luau 两份实现离线对过数。
  - 真人体型上，转之前那几帧脚仍会滑 0.1–0.6 stud。这是换体型的老问题，没有 `pivot` 时也有。
- **Studio 实测（2026-12-27，playtest，NPC，前扫和后扫加 `pivot`，三种体型）**：转身中钉得住；转身开始时会跳一下，当天已修。
  - 转身中前脚掌最多偏 0.002 stud；不写 `pivot` 时偏 0.45–1.16。
  - 转身结束时没有跳，画面每刷新一次最多挪 0.07 stud。
  - 转身开始时，6 组里有 5 组左脚在一次画面刷新（1/60 秒）里挪了 0.18–0.28 stud，只有后扫配 Masculine 没有（0.05）。原因：锁脚层之前把脚留在原地，进入 `pivot` 时目标立刻换成动画里的位置，IK 权重却还是满的，脚就直接过去了。
  - 把 `pivot` 提前到脚还没动的那一帧（第 9、10 帧）开始写，只对 Masculine 有效（0.02），Block 仍跳 0.14，Feminine 0.25。所以改的是锁脚代码。
  - **修法**（`ProceduralLayers.luau`）：进入 `pivot` 时记下脚实际所在处和动画位置的差，交给 `contactFit` 的腿部解算，整段绕脚当时所在的位置转；转完原地锁住，再收回这段差。试过用 IKControl 带着转，蹲低时前脚掌会晃 0.06–0.09 stud，没用。
  - **修后重测同样 6 组**，转身开始时前脚掌单次最多挪（修前 → 修后，stud）：

    | | Block | Masculine | Feminine |
    |---|---|---|---|
    | 前扫 | 0.29 → 0.03 | 0.24 → 0.08 | 0.24 → 0.08 |
    | 后扫 | 0.18 → 0.04 | 0.05 → 0.06 | 0.25 → 0.06 |

    转身中最多偏 0.003，结束时单次最多 0.03；角色转 130 度再测，结果一样。
  - **普通动作没有变差**：两条不写 `pivot` 的扫堂腿、后空翻、双臂甩开、走路、踢腿，三种体型新旧代码各播一遍。同一份代码重复播也有波动（Masculine 前扫各播 12 遍，新旧都是补 1–2 步，单次最大都是 0.9–1.1 stud），新旧差别没有超出这个范围。
  - 没测：转身一结束马上抬脚、玩家自己操控的角色、真手机。
  - 库里的旧动作没有改写，要用新写法得重新导出。

### 局部改稿：一句话改一处，别处不动（2026-12-27，云端）

**结论**：8 条真实的修改要求，用新命令 `animgen revise` 全部改成，没点名的部位和帧都没被改坏。不用它也能改成 8 条，其中 3 条漏出了范围外的改动，但最大只有 0.09 stud，肉眼看不出。所以它的主要价值是保证和自动核对，不是画面质量大涨。

- **做法**：agent 把用户的话拆成三份，要改的部位和帧（`change`）、用户点名不许动的（`lock`：命中时刻、总长、脚步、部位或一段帧）、要量到的变化（`expect`）。编译时没点名的轨道直接用原版的值，范围外的帧整帧写回原版。编译完再逐帧和原版比，漏了就报是哪个部位、哪几帧、差多少、哪一步带出来的。skill 是 `animgen-revise`。
- **试跑**：每条要求由同类模型用新旧两种做法各改一遍，共 16 份。旧做法是复制程序直接改，再用 `program check` 自查。参照范围在动手改之前就写定。

| | 旧做法 | 新命令 |
| --- | --- | --- |
| 要求的变化做到了 | 8/8 | 8/8 |
| 范围外有改动 | 3/8（0.02、0.03、0.09 stud） | 0/8 |
| 盲评：做到了没有 | 0.841 | 0.884 |
| 盲评：别处保住没有 | 0.919 | 0.938 |
| 盲评：画面质量 | 0.825 | 0.825 |
| 两位评审共 16 票，更喜欢哪份 | 5 票 | 10 票（1 票平） |

- **必须多动的地方**：“左手扶住右手腕”这一条，两种做法都把右手也挪了约 1.4–1.5 stud，因为原来的位置左手够不到。工具拦不了这种取舍，skill 要求汇报时说出来。
- **按试跑反馈补的**：身体动、手留在原处（`hold`）；只有一帧跳出去又弹回的抽动；锁一段帧；目标区间；没要求却明显变了的量。补完重新核对那 8 份，7 份通过，后空翻落地那份查出右手有一帧抽动 0.14 stud，两位评审都没看出来；改一个关键点后通过。这些新功能没有再做一轮盲评。
- **局限**：只支持动作程序写的动作。改稿和评审都是同类模型，只看静帧，样本小，画面上的差别不能当定论。它也不判断改得好不好看，要看对照图。
- **Studio 实测（2026-12-27，playtest，NPC，三种体型）**：e7 后空翻和 e3 双臂甩开的改稿播放正常，改动范围外和原版一致（最大差 0.08 stud，来自两次播放的采样时刻错开）。评审看到的那份 e7 右手第 41 帧的抽动在播放里也在，约 0.15–0.2 stud，发生在落地那一下；原版在真人体型上同一时刻本来就有约 0.5 stud 的手部横跳，改稿没有更差。补修后的那份 e7 没有存档，没播。
- 试跑数据在 [docs/research/evidence/scoped-revision/](docs/research/evidence/scoped-revision/README.md)。

### 现成画笔不够，让模型自己造（2026-12-28，云端）

**结果：通路做好了，模型自己造出了画笔。** 之前没过线的影子后空翻和水流横扫，由两个作者代理从头重做，共造出 4 支新画笔。之后在 Mac 的 Studio 里评审，两句都过了 0.7（见下面“Studio 评审”）。

**起因**：Max 问，工具是不是只能做我们准备好的特效。当时的 8 种层都要我们一种一种加，模型总会碰到不够用的时候。所以没有替模型写“定格残影”和“水珠”，而是让它能自己写。

**怎么做**
- 作者写 `out/<clip>/brushes/<名字>.luau`，`layers` 里 `kind` 写它的名字，挂点、关键帧、淡出、换元素照旧。说明在 `.agents/skills/animgen-vfx/brush.md`。
- **出图前自动检查**：先离线跑一遍，报错给出画笔的行号。拦下这几种：样子随帧率变、改动角色、东西没收干净、超过部件和粒子上限、引用外部素材或游戏服务。
- **手机负担是跑出来的**，按电脑和手机两档逐帧数部件、光带、粒子。`--draft --phone` 可以看手机画质下的样子。
- 导出后画笔存进 `library/vfx_brushes/`，以后的动作可以直接用；游戏包会带上。客户端不能现场编译代码，所以每支画笔是一个 ModuleScript。改了别的动作也在用的画笔会被拦下，要另起名字。

**考试**：动作用的是 2026-12-26 评审过的同一份候选。作者只拿到原句和说明，没有告诉它们以前缺什么、怎么做，也要求不看本文件和旧计划。

| | 影子后空翻 | 水流横扫 |
|---|---|---|
| 造的画笔 | `shadow_afterimage` 定格残影、`smoke_tendrils` 贴地烟须 | `splash_crown` 一圈水帘、`drop_fling` 甩水珠 |
| 层数（旧 → 新） | 121 → 6 | 165 → 5 |
| 手机最忙一帧的光带（旧 → 新） | 144 → 270 | 1656 → 285 |
| 最忙一帧的部件，手机（旧 → 新） | 99 → 83 | 118 → 57 |
| 离线草稿轮数 | 6 | 6 |

**我看图的判断**（不是评分）：水流横扫明显更像水。后空翻的残影是角色自己的身形，但几个影子叠在一起有点乱，散开时有零散的肢体，玩家视角里前半段又被身体挡住，这条能不能过线说不准。

**这个结果说明不了的**
- 只有两句，每句一位作者。旧版没有在同样条件下重做，不能说进步全来自自造画笔。
- 工具箱里有一个 `env.copy`（照外形复制部件），说明里写了角色的部件也能复制。直接克隆会把真角色的关节一起带上，所以必须由工具提供。它等于给残影递了一块料，但留几个、何时留、怎么散都是作者写的。

**Studio 评审（2026-12-28，Mac，两位独立评审，0.7 过线）**

| | 第 1 轮 | 第 2 轮 |
|---|---|---|
| 水流横扫 | 0.71、0.70，过线 | 不用返工 |
| 影子后空翻 | 0.50、0.50 | 新版 0.72、0.71，过线；旧版同轮 0.42、0.42 |

- **实播**：两条都没有报错，marker 最多差 1 帧；复制部件做残影后，真角色没有被固定住，也没有变样。查看器里两条都能放。
- **离线图没看出来的**：残影散开时拆成零件，空中飘着一张脸，像散架；烟须根部是直切口，像刀片。返工由作者代理自己做，只拿到评审意见，它又造了 `shadow_silhouette`（人影化烟）和 `fog_bank`（贴地铺开的雾），换掉原来两支。最忙一帧的光带，手机从 270 降到 74。
- **两条都是贴线过**：水珠像药片、地面白沫像贴纸；残影变淡时关节重叠处颜色更深，方块体型的残影连成一条黑块，雾贴地处有时有硬边，落地后（第 41 帧）会短暂盖住人，第 50 帧让开。
- **顺手修的工具毛病**：查看器从 `vfx.json` 读标记，而特效程序里没有这一项，所以以前在查看器里特效一个都不放，现在改读导出的标记；返工任务对改法记录的格式说明和检查对不上，改成一致。
- **还缺的工具**：整个人做成一片均匀的半透明剪影做不到（`Highlight` 只涂挂上去的那一个部件，画笔又不能建 `Model`），没有加。
- 评审是同类模型看静态图打的；玩家自己操控和真手机没测。

### 移出旧 Kimodo 骨骼数据（2026-12-28）

`library/kimodo_runs` 占 612 MB，默认流程不读它，Max 同意从 main 移除、在 git 历史里保留。试玩场景（`trial.py`）、晶洞场景（`geode_place.py`）和测试还要读其中 4 个动作的数据，所以这 4 个留下，其余移除。取回方法见 [library/README.md](library/README.md)。没有改写历史，完整克隆的下载量不变。

### 立项书的目标和验收改版（2026-12-27）

- **Max 的决定**：交付的是工具，动作和特效只是验证样本（2026-12-22）；不靠人工偏好挑选，由 agent 自动选（2026-12-20）；手机试玩先不做，立项书按这些更新（2026-12-27）。
- **agent 的建议值，还没定**：过线率、分差和用时的目标数字。
- **agent 提出、Max 2026-12-28 同意**：下一步做一次“现在这版工具对裸模型”的小测试。

### 现在的工具对裸模型：小测试（2026-12-28，云端）

**结论**：只比动作，6 句新描述里没测出工具比裸模型好。工具最终版平均 0.693，裸模型随手一版平均 0.675，差 +0.018（95% 区间 −0.031 到 +0.065）。让裸模型写两版、挑终评更高的那版是 0.704，和工具打平（工具减它 −0.012，区间 −0.059 到 +0.045）。没达到建议目标（分差 ≥ 0.10）。

**两组怎么分**（规则在写动作之前锁定，[PROTOCOL.md](docs/research/evidence/tool-vs-bare/PROTOCOL.md)）
- 两组都是 Claude Opus 5.6，每句一个新的子代理，各写 2 版。
- 裸模型只拿到骨架数据和输出格式，自己写脚本算每帧 15 个关节的角度，可以自己画图看，交了就算。它没有用动作程序、我们的检查、评审和返工。6 个作者都自己写了正运动学和画图脚本，看了 3 到 10 轮图。
- 工具组走 `animgen-auto` 默认流程到动作选定为止：5 句第一轮过线，前滚翻改了一次。
- 终评把两组混在一起匿名打分，两位评审都没参与前面的步骤。图用同一段脚本渲染，裸模型也用了我们的真人体型贴地换算，所以它的脚底看起来可能比直接导入游戏更稳。

| 句子 | 裸模型 1 | 裸模型 2 | 工具第一版 | 工具最终版 |
| --- | --- | --- | --- | --- |
| 左手虚晃、右手大摆拳 | 0.675 | 0.645 | 0.615 | 同左 |
| 助跑跳起侧身飞踹 | 0.745 | 0.715 | 0.660 | 同左 |
| 掌心朝上隔空拎起、往地上摔 | 0.570 | 0.765 | 0.710 | 同左 |
| 眼睛被晃瞎，捂眼乱摸退两步 | 0.635 | 0.630 | 0.745 | 同左 |
| 鱼跃前滚翻、回头戒备 | 0.715 | 0.630 | 0.745 | 0.720 |
| 叉腰点脚、看旁边、摇头 | 0.690 | 0.680 | 0.705 | 同左 |
| 平均 | 0.672 | 0.678 | 0.697 | 0.693 |

- **过 0.7**：工具 4/6；裸模型 12 版里 4 版，两版里更高的那版有 3/6。
- **工具输的两句都是出招**：大摆拳选了“从头顶斜着砸下来”的那版，评审说不像横打侧脸；飞踹选了空中换腿的那版，评审说侧身不明显。两句里没选上的那版没有进终评，所以不知道选它会不会更好。
- **返工没有加分**：前滚翻流程内评审说从 0.69 改到 0.725，终评里改稿 0.720，原版 0.745，差别在噪声里。
- **硬指标**：工具 7 版没有错误。裸模型 12 版里 4 版有单帧转角过大（飞踹、前滚翻各两版），前滚翻两版还有脚穿地（最深 0.23 stud）。工具组写的时候就看着这套检查改，所以这项本来就偏向它；评审在静态图上也没明显扣这几处。
- **用量**：6 句的子代理用量，裸模型约 73 万 token，工具约 156 万，2.1 倍。差在评审和返工，光写动作两边差不多（73 万对 71 万，每句都约 4.5 分钟）。

**怎么理解**：2026-12-23 那次 0.43 → 0.71，裸模型是“大模型写提示词、Kimodo 生成”，提升里有多少来自换成前沿模型自己写动作，那次分不开。现在两边都是前沿模型自己写，动作这一段的差距就很小了。

**局限**
- 只有 6 句，大约 0.07 以上的提升才容易看出来；小的提升和小的退步都不能排除。
- 两位评审平均差 0.059，相关只有 0.38，而各版分数大多挤在 0.6 到 0.75，单句的高低不可靠。
- 评审是同类模型看静态图，看不出抖动和节奏；没有在 Studio 里播放。
- 裸模型的任务说明要求结尾回到站姿，工具组可以停在架势上。终评说明里写了两种都不扣分。
- 没有测特效、循环动作、局部改稿和发布，这些裸模型要自己从头做。

原始分数、评审评语、两组动作和脚本在 [docs/research/evidence/tool-vs-bare/](docs/research/evidence/tool-vs-bare/)，`python3 analyse.py` 可以重算。这 6 句已公开，下次要换新句子。

### 特效：现在的工具对裸模型（2026-12-28，云端写、Mac 的 Studio 截图）

**结论**：6 句新描述里，工具做的特效比裸模型好。最终版平均 0.784 对 0.668，差 +0.116（95% 区间 +0.058 到 +0.170），6 句赢 5 句，剩下一句打平。过 0.7：工具 6/6，裸模型 2/6。达到了建议目标（分差 ≥ 0.10，区间不含 0）。

**两组怎么分**（规则在写特效之前锁定，[PROTOCOL.md](docs/research/evidence/tool-vs-bare-vfx/PROTOCOL.md)）
- 两组都是 Claude Opus 5.6，用同样的 6 个动作（上一次动作测试选出的），每句每组一个作者、一个作品。
- 裸模型拿到动作数据、机位和接口约定，直接用 Roblox API 写 Luau，自己写脚本画图自查。6 个作者都自己搭了模拟和预览。
- 工具组走 `animgen-vfx` 流程，在云端用离线预览写。
- 第一版都在 Studio 里截图，然后各有一次修改机会：裸模型看自己的截图改；工具组由两位评审提意见，紫色重力球第一版就过线，没改。
- 终评把两组的第一版和最终版混在一起匿名打分，评审没参与前面的步骤。截图用同一段脚本、同样的机位和时间点。

| 句子 | 工具第一版 | 工具最终版 | 裸模型第一版 | 裸模型最终版 |
| --- | --- | --- | --- | --- |
| 大摆拳，金色沙尘炸开 | 0.585 | 0.720 | 0.615 | 0.725 |
| 飞踹，蓝色彗星尾巴 | 0.665 | 0.830 | 0.485 | 0.610 |
| 托起再摔碎紫色重力球 | 0.785 | 同左 | 0.540 | 0.620 |
| 白光爆闪、头边光斑 | 0.575 | 0.780 | 0.710 | 0.705 |
| 前滚翻卷起绿叶 | 0.715 | 0.795 | 0.505 | 0.670 |
| 头顶冒红色怒气 | 0.520 | 0.795 | 0.525 | 0.680 |
| 平均 | 0.641 | 0.784 | 0.563 | 0.668 |

- **差距主要在最终版才稳定**：第一版差 +0.077，但区间 −0.038 到 +0.186，6 句只赢 3 句。改一次之后，工具涨 0.143，裸模型涨 0.105。
- **两组都要看 Studio 截图才行**：第一版都是没看过真实画面写的，过线只有 2/6 和 1/6。
- **裸模型主要输在质感**：评审反复提到硬边平涂的色块、碎片和圆环，以及特效盖住角色。
- **自造画笔用得很多**：工具组 6 句全都自己造了画笔，没有一句只靠现成的层。
- **评审一致**：两位平均差 0.034，相关 0.94；分开算，差距是 +0.127 和 +0.105。
- **用量**：写第一版，裸模型约 62 万 token，工具约 83 万；工具的流程内评审另外约 85 万。改稿的用量没记到。截图占用 Mac 约 18 分钟。

**顺带发现**
- 已修：动作里有拧脚（pivot）时，`animgen vfx` 会把算出来的参数写进作者的计划，导出后对不上 `vfx.json`，自动流程就一直停在 `needs_vfx`，进不了评审。6 句里有 2 句碰上。
- 离线预览不画光带贴图，软烟画成方块（6 位工具组作者里 4 位提到）。当天已修，见“修好离线预览的软烟”。大摆拳的作者还发现，粒子沙云在 Studio 截图里比离线图散得快，改成由动画时间决定的烟图才留得住。

**局限**
- 只有 6 句。评审是同类模型看静态图，看不出节奏；没有在 playtest 里播放，也没有真机帧率。
- 评分标准就是工具自己的特效评审标准，工具组的作者写的时候看得到相近的要求，裸模型只被要求“看得清、好看”。这是工具的一部分，但会让差距偏大。
- 工具组返工靠独立评审的意见，裸模型靠自己看图，所以分不出提升来自画笔、说明还是评审。
- 正式流程最多评 3 轮，这次只让改 1 次。

原始分数、评语、两组特效的源文件和脚本在 [docs/research/evidence/tool-vs-bare-vfx/](docs/research/evidence/tool-vs-bare-vfx/)，`python3 analyse.py` 可以重算；截图没有进仓库。这 6 句已公开，下次要换新句子。

### 修好离线预览的软烟（2026-12-28，云端）

- **问题**：离线预览不认 `Beam`、`Trail` 的贴图，大模型用“朝镜头的 Beam 贴一张烟图”画的软烟，全成了实心方块。中间还有关键点的颜色和透明度也只画了两头。两处都已修好。
- **对照**：用当天特效小测试的沙尘和怒气两套特效，和 Studio 截图逐帧比。烟的位置、外形和浓淡对得上；沙尘那套特效区域的平均色差约 8（满分 255），颜色比 Studio 略偏橙、偏灰，细纹理更平。
- 烟贴图的替身没有动：另试 9 组浓淡和边缘参数，最多只好 0.5。没有贴图的光带，修前修后逐像素相同。
- **还不能靠离线图判断**：烟的细纹理、贴图滑动的实际观感。打分仍以 Studio 为准。

### 为什么工具在动作上帮得不多，以及能借鉴谁（2026-12-28）

**结论**：动作这一段，工具给模型的大多是它自己就能做到的事，而本该带来提升的评审返工几乎没起作用。特效有提升，但还不知道是哪一块带来的。建议把动作流程减薄，精力放到模型自己拿不到的信息上。Max 当天决定减薄，见下一节。

**原因**（前三条的数字来自本附录两节对裸模型的测试；“说明什么”是推断，没做过逐项拆除的实验）

| 原因 | 证据 | 说明什么 |
| --- | --- | --- |
| 工具和模型自带的能力重复 | 裸模型 6 个作者都自己写了正运动学和画图脚本，看了 3 到 10 轮图；光写动作两边用量差不多（73 万对 71 万 token） | 轨道写法、方块人图、写作提示换来的是方便，不是更好的动作 |
| 评审返工几乎没跑起来 | 6 句里 5 句第一轮就过 0.7，只有前滚翻返工一次，终评没有加分 | 及格线正好落在首版的水平上，后面的环节没有发力的机会 |
| 评审在动作上分不清好坏 | 两位评审的相关系数：动作 0.38，特效 0.94（动作分数挤在一起，也会压低相关） | 静态图加同类模型，给不出可靠的修改方向，选版本也接近碰运气 |
| 有些好处测不出来 | 裸模型 12 版里 4 版单帧转角过大、前滚翻两版脚穿地，评审没明显扣分；裸模型还借用了我们的贴地换算；循环、局部改稿、发布没有测 | “没测出提升”不等于“没用”，但画面质量上就算有提升，按区间上限也只有约 0.065 |
| 早先的大提升来自换掉 Kimodo | 0.43 → 0.71 比的是裸 Kimodo | 那次分不开工具和前沿模型各自的贡献 |

**外部证据方向一致**
- [3AGameFactory-Motion](https://arxiv.org/html/2611.30013) 在参考骨架的题目上，同一个 Claude 加上他们的框架只从 48.19 涨到 50.07；大提升在绑骨（来源保真 66% → 100%）。作者自己的评测。
- [NextMotionQA](https://arxiv.org/html/2606.04773)：视觉模型评动作，粗看单个动作和人的一致性 κ=0.70，细看到身体部位只有 0.10（20 段，单机位视频，Gemini）。
- [SkillsBench](https://www.alphaxiv.org/abs/2602.12670v1)：人工整理的 skill 平均 +16.2 个百分点，模型自己写的平均 −1.3；84 题里 16 题加了 skill 反而更差；软件工程只 +4.5，医疗 +51.9。
- [Anthropic 的 harness 文章](https://www.anthropic.com/engineering/harness-design-long-running-apps)（经 GitHub 镜像读到）：每个部件都是“模型自己做不到什么”的假设，应逐个拆掉看影响；评审只在任务超出模型单独能稳定做到的范围时才值得。

**GitHub 上的同类项目**（星数是抓取页面当时的数，各页抓取时间不同）

| 项目 | 做法 | 许可和热度 | 能借什么 |
| --- | --- | --- | --- |
| [roblox-ai-skills](https://github.com/SyphoDev-yt/roblox-ai-skills) | 姿势 JSON → Blender 渲染多角度联系表 → 生成 Luau 在 Studio 里搭 KeyframeSequence（按[第三方介绍页](https://www.typingmind.com/skills/syphodev-yt-roblox-animation)） | 约 87 星；许可没确认，不能直接拿代码 | 和我们最像但薄得多；导出时逐关节核对渲染和 Roblox 的旋转 |
| [animate-roblox-characters](https://github.com/dillydog580/animate-roblox-characters) | agent 在 Blender 里用真实绑定摆姿势、调曲线、导出 | 代码 MIT，附带的扩展是 GPL-3.0；65 星 | 交付可继续编辑的 `.blend`，人能接手改 |
| [Eclipse-Animator-MCP](https://github.com/VuxSussy/Eclipse-Animator-MCP) | agent 直接读写 Studio 里的动画，存进 `AnimSaves` | MIT；0 星；要自备 Eclipse Animator | 同上，成品留在动画编辑器里能打开的位置 |
| [blender-procedural-animation-skill](https://github.com/remi-kailli/blender-procedural-animation-skill) | 关键姿势、动画、评审分工；明说视觉不擅长评运动，用每帧转角和接触距离补 | MIT（角色和影片除外）；3 星 | 用数值查运动，视觉只看姿势。它的“先定关键姿势”我们试过（PR 18），没有提升 |
| [GameFactory-3A](https://github.com/OpenDCAI/GameFactory-3A) | 3AGameFactory 的代码；论文里 agent 写参数化动作程序，确定性执行器解算，再按网格修穿插和贴地 | Apache-2.0（第三方模型各按各的）；1.3k 星 | 和动作程序同一路线；代码已放出，细读见“从 GameFactory-3A 能学什么” |
| [roblox-anim-forge](https://github.com/Volubal/roblox-anim-forge) | 用代码写 R15 动作，PNG 预览、检查、发布，带 skill | 没读到正文，只看到仓库简介 | 简介上最接近我们，待细看 |

读到正文的项目里，没有一个给出“比裸模型好多少”的对照。

**两条带来新信息的思路**（论文）
- 物理执行后诊断：[SIMON](https://arxiv.org/abs/2612.35514) 让 agent 写机器人动作代码，在物理环境里跑、诊断、再改，只读到摘要。它有客观的成败信号，我们没有。
- 参考视频：[Video Models are Excellent Motion Models](https://arxiv.org/html/2611.32432) 用视频模型生成再提取动作，43 人里自然度 72% 偏好它、不选 Kimodo（只给文字时）。没有和“前沿模型写程序”比过；生成视频要另找可商用、不付费的来源。

**建议**
1. 动作默认改成：模型写 → 硬指标 → 引擎里播放核对 → 导出。取消两位评审的 0.7 关和返工，只在用户不满意时用 `animgen revise`。按上次的用量，大约能省一半 token。
2. 保留并加强模型自己拿不到的东西：Studio 真实画面、R15 换体型和贴地、循环接缝、发布、特效画笔。
3. 以后加功能前先证明有用。特效先做一次小的拆除实验，看提升来自画笔、说明还是评审。
4. 想让动作本身更好，要引入新信息，比如真人参考视频，不再加同类模型的评审。

### 动作流程简化（2026-12-28，云端）

**结论**：动作程序默认不再派两位评审、不打 0.7 分、不自动返工（Max 决定）。现在是：写两版 → 硬指标 → 截帧、看图核对、选一版 → 配特效。特效流程不变。

- **核对什么**：只拦明显的坏，比如认不出动作、用错部位、穿模、插地悬空、突然翻转。有明显的坏就改程序重新截帧，最多 2 次。选的人要先写下图上看到什么。
- **硬指标没放松**：没过的版本不能选，错误直接列进核对任务。
- **怎么改回去**：`config/animgen.toml` 设 `motion_review = true`。Kimodo 生成的动作一直走原来的评审和返工。
- **预计省多少**：上次 6 句动作用了 156 万 token，光写动作约 71 万，差的主要是评审和返工。新流程的实际用量还没量。
- **代价**：动作不再有分数，“过线率”以后只能在专门的对比测试里量。
- **试过什么**：云端用旧题“叉腰点脚”走通了从编译、离线渲染、核对到选定。Studio 里还没走过；云端选定的动作到 Mac 上会重新截帧，要再看一遍。

### 简化流程的第一次 Studio 实跑（2026-12-28，Mac）

**结论**：流程走通，从一句话到导出约 33 分钟，动作没返工，特效第一轮过线（0.71、0.70）。这个动作还不能直接进游戏：推掌落脚时左脚会滑。顺带修了试玩检查的两处量法问题。

原句：“单手撑地侧翻避开，落地站稳后往前推出一掌，掌心迸出一圈青色气浪”（`library/specs/s1_cartwheel_palm.json`）。

| 阶段 | 用时 | 子代理 token |
| --- | --- | --- |
| 动作作者 | 13 分 07 秒 | 283,155 |
| 截帧、核对、换测试 place | 约 5 分钟 | 没记到 |
| 特效作者（含截图） | 13 分 13 秒 | 172,681 |
| 特效两位评审 | 约 27 秒 | 84,539 + 82,074 |

- **动作**：两版里选了站得稳的那版，另一版末段悬空。小毛病：倒立时头几乎贴地，左手刚下手时离地还有一段。
- **特效**：自造了画笔 `air_ring`。两位评审都说冲击力偏弱、掌心缺亮核。
- **用量**：动作子代理 28 万 token，比上次 6 句的平均（约 26 万，含评审和返工）还多一点。只有一句，这句又是翻腾动作，还说明不了省没省。

**试玩检查**（Masculine 体型，stud）

| 指标 | 一开始 | 修好量法后 | 标准 |
| --- | --- | --- | --- |
| 踩实的脚滑动（左 / 右） | 两脚在 2.5–9.2 之间 | 0.71 / 0.06 | ≤ 0.15 |
| 推掌的手离目标 | 0.64 | 0.069 | ≤ 0.05 |

- **脚滑大部分是量法问题**：检查里角色的根留在起点，淡出时身体被拖回约 8.5 stud。按游戏的播放路径（`AnimgenPlayer`）实测，根会跟到身体位置，淡出时脚只滑约 0.01 stud。会位移的动作现在把淡出段单独报成 `fade_out_slide`。游戏里不要传 `travel = false`。
- **手差是目标点没按体型换算**：Masculine 腿长是参考体型的 1.38 倍，多走的那段没算进去，已补上。
- **左脚还在滑**：两次都是 0.71，最明显的是推掌落脚（60–62 帧），脚贴了地还在平移。后来改好了，见“推掌左脚滑动的局部改稿”。
- **右脚**：蹬地离开时锁脚松开会跳一下。前后两次量到 0.52 和 0.06，代码没变，是采样有时抓不到，不算修好。
- **空 Baseplate 不能用来截帧**：里面没有真人体型，以前会悄悄换成方块人。`animgen check` 现在会报错，提示打开 `studio/animgen_test.rbxl` 的副本。
- **进游戏前留意**：腿长的体型走得更远，这个动作参考体型侧移 6.2 stud，Masculine 是 8.5，同一站位的命中位置会不同。

### 推掌左脚滑动的局部改稿（2026-12-28）

用 `animgen revise` 只改 `s1_cartwheel_palm` 选定版的左脚轨道：脚先在空中走完水平距离再竖直踩下，收步时先抬脚再移动。改稿核对通过，命中帧、时长和其他部位没变，特效计划可以接着用。

按体型离线算“脚底离地不到 0.1 stud 时每帧的水平位移”，从第 30 帧累加（stud）：

| 体型 | 改前 | 改后 | 推掌落脚（60–62 帧）改前 / 改后 |
| --- | --- | --- | --- |
| Masculine | 2.45 | 0.99 | 0.67 / 0.11 |
| Feminine | 1.50 | 0.72 | 0.29 / 0.09 |

这是离线算的累计值，和 Studio 试玩检查的 `planted_slide` 不是同一个量，不能直接对 0.15 的标准。

**Studio 重量**（提交 8fe535e，Masculine，加修饰，连跑三次，stud）：

| 指标 | 改前 | 三次 | 标准 |
| --- | --- | --- | --- |
| 左脚踩实滑动 | 0.71 | 0.065 / 0.095 / 0.093 | ≤ 0.15 |
| 右脚踩实滑动 | 0.06（更早一次 0.52） | 0.546 / 0.028 / 0.033 | ≤ 0.15 |
| 推掌的手离目标 | 0.069 | 0.090 / 0.061 / 0.090 | ≤ 0.05 |

- 左脚达标，推掌落脚（60–62 帧）三次都是 0.014。
- 右脚没改：第 1 次的 0.546 里有 0.488 来自 13–14.5 帧蹬地离开那一下，三次出现一次，还没修。
- 手三次都超标。手的轨道没改，原因没查。

### 从 GameFactory-3A 能学什么（2026-12-28，云端）

**结论**：路线和我们一样，都是 agent 写参数化动作程序、代码解算，所以整套搬过来不会让动作明显变好。值得拿的是一处我们真缺的写法：**腾空时手脚跟着身体走**。另有一个想法值得小试：把原句里能数、能量的要求变成程序检查。它的 skill 正文大多和我们的重复。

读的是[仓库](https://github.com/OpenDCAI/GameFactory-3A) `6fd3bbd` 的动作 [skill](https://github.com/OpenDCAI/GameFactory-3A/blob/main/agent_skills/asset_qa/motion/SKILL.md) 和执行器 `operators/gen_motion/funcs/vibe_motion_utils/`，以及[论文](https://arxiv.org/html/2611.30013)全文。没有运行它的代码。Max 选了只做第 1 条，已做完，见下一节。

**它的提升在哪里**（论文表 4，同一个 Claude，850 题，满分 100）

| 指标 | 裸模型 | 加框架 | 差 |
| --- | --- | --- | --- |
| Accuracy（数值要求，程序核对） | 47.03 | 50.72 | +3.69 |
| Quality（穿模、脚滑等，程序算） | 49.06 | 52.35 | +3.29 |
| Semantic（像不像原句，模型看图） | 45.68 | 45.84 | +0.16 |
| Aesthetics（好不好看，模型看图） | 52.52 | 51.44 | −1.08 |
| 总分 | 48.19 | 50.07 | +1.88 |
| 每题花费（美元） | 0.065 | 0.047 | 少 28% |

- 和我们自己测到的一致：框架让动作更准、更省，没让动作更像、更好看。
- 人形单独一张表（表 5）里它是 57.27，MotionBricks 加 Claude 是 49.09，但没列裸 Claude 在人形上的分数，所以人形上的提升没有证据。
- 论文没给误差范围。表 6 写着它这组的输入多了一项 numeric spec，裸模型要自己从原句里拆，两边未必完全对等。
- 拆除实验（9.3 节）只有三个例子的图，没有分数。

**能借的，按值不值得做排**

| 借什么 | 它怎么做 | 我们的现状 | 建议 |
| --- | --- | --- | --- |
| 1. 腾空时脚和膝盖跟着身体 | 脚的关键帧可写 `"frame": "body"`，膝盖朝向可写 `"pole_frame": "body"`；skill 里点名翻滚、空翻要用 | 手可以相对骨盆写，脚和膝盖只能写世界坐标 | **做**，改动小，证据见下 |
| 2. 能量的要求由程序核对 | 每道数值题先定好要量什么、容差和时间窗，再按误差给分 | 只有通用硬指标，和 `hit`、`keep` | **小试**：写动作前先把原句里的次数、先后、角度、高度、时刻列成检查。客观，不靠同类模型看图。日常短句里这类要求可能不多，收益没验证 |
| 3. 症状对修法的表 | skill 后半是一张“报告里出现什么，就改哪个字段” | 散在“自查”和“常见毛病”两节 | 可选，顺手整理，不指望提升质量 |

**第 1 条的证据（用仓库里已有的动作程序量的）**
- 后空翻的两版程序各有 377 和 418 个关键帧，仓库里 34 版动作程序的中位数是 95.5。多出来的主要是腾空段逐帧写的脚和膝盖，光膝盖就占 176 和 192 个。
- 把同样的脚步轨迹换成相对骨盆来写，腾空段每只脚 6 个关键帧就能还原，最大误差 0.05 stud；原来约 20 帧几乎每帧一个。
- 这两版如果不写膝盖、用我们的自动朝向，分别有 3 帧和 7 帧膝盖朝后弯。原因是自动朝向混进了世界坐标的脚尖方向，人倒过来时两者相互抵消。这是个小毛病，应该一起修。
- 预计好处是翻滚类动作更好写、更好改、少出错；画面分数会不会涨，没有测。普通站立动作不受影响。

**不借的**
- 绑骨和蒙皮：论文里最大的提升在这里（来源保真 66% → 100%），但 R15 骨架是现成的。以后做非人形怪物时再看。
- MoMask、MotionBricks 和视频转动作：在它的人形题上分别只有 20–25、49、18–19 分，都低于直接写程序的 57。上一节“真人参考视频”的想法不受这个影响：这里测的是生成的视频再还原。
- 按网格反复修穿模和贴地、惯性、按重力算腾空、不可达目标提示：我们已有对应的做法。披风、尾巴的弹簧链：R15 没有这些骨头。

**许可**：代码是 Apache-2.0，可以商用，搬代码要保留声明；上面几条自己写更简单，不用搬。它的评测集 [DivDynBench](https://huggingface.co/datasets/zbhpku/DivDynBench) 页面没有写许可，两个人形模型来自 Reallusion iClone，所以不用它的题目和模型。

**怎么验证第 1 条**：改完后让作者代理写 2 句新的翻滚或空翻，看腾空段还用不用逐帧写、膝盖有没有反弯、硬指标过不过。不另开盲评。

### 空翻、翻滚时脚和膝盖跟着身体走（2026-12-28，云端）

**结论**：做好了。腾空段每只脚写 2–3 个关键帧，膝盖不用写，两句新的空翻动作 4 个版本都没有写法错误和硬指标错误。画面分数有没有提高没测，也还没在 Studio 里播放。

- **新写法**：脚的关键帧末尾加 `"p"`，位置和朝向都相对骨盆，和踩地的写法之间自动过渡。膝盖朝向也能加 `"p"`。人侧着翻时脚也跟着身体转。
- **自动膝盖**：脚离地、身体倾过 60° 后，改成绕骨盆的左右轴弯，不再受世界坐标的脚尖方向影响。两版旧后空翻去掉手写膝盖后，反弯从 3 帧和 7 帧降到 0。
- **旧动作没变**：仓库里 43 版动作程序用新旧代码各编译一遍，关节旋转和位置完全相同。

**验证**（两个作者代理照新 skill 各写一句，每句两版；没有写脚本换算坐标）

| 动作 | 全部关键帧 | 膝盖关键帧 | 腾空段每只脚 |
| --- | --- | --- | --- |
| 前空翻、跪地砸拳，两版 | 122、129 | 0、0 | 2、2 |
| 侧空翻躲避，两版（团身、分腿） | 95、101 | 0、0 | 3、3 |
| 旧的后空翻，两版（对照） | 377、418 | 176、192 | 约 20，几乎逐帧 |

动作不同，关键帧总数只能看个量级。

- **还弱的地方**：侧空翻在 Feminine 体型上落地前 2 帧下落会顿一下（4–5 stud/s）；团身那版抱得不紧；助跑脚和滑步有脚滑提醒，滑步是有意的。
- 作者反馈后，skill 补了三处：翻一圈角度写到 360 不写回 0、更紧的团身和劈腿参考值、单脚蹬起时先离地的脚早点写 `"p"`。补完没有再派作者试写。

### 右脚蹬地跳动和推掌手的偏差（2026-12-28，云端改、Mac 量）

**结论**：`s1_cartwheel_palm` 的右脚和推掌的手都达标了，Studio 连跑 6 次全部在上限以内（提交 d980b8a，Masculine，加修饰，stud）。

| 指标 | 改前 3 次 | 第一版 5 次 | 最终 6 次 | 标准 |
| --- | --- | --- | --- | --- |
| 右脚踩实滑动 | 0.546 / 0.028 / 0.033 | 0.028–0.220，2 次超标 | 0.030–0.069 | ≤ 0.15 |
| 左脚踩实滑动 | 0.065–0.095 | 0.046–0.096 | 0.065–0.082 | ≤ 0.15 |
| 推掌的手离目标 | 0.061–0.090 | 0.010–0.012 | 0.000 | ≤ 0.05 |

- **右脚的原因**：脚被锁在地上时动画里的脚已经漂开约 0.27 stud，抬脚又是贴着地横移；锁一松，目标一帧就换回动画位置。动作改成先竖直抬脚再横移；`ProceduralLayers` 松开锁脚时，这段差在 0.08 秒里收完。只改运行时不够，旧动作 3 次里仍有 1 次超标。
- **手的原因**：`hand_reach` 只在目标上停 2 帧，默认平滑又让手晚到。“最近距离”看不出这一点：第一版已经是 0.01，但特效在第 62 帧迸发时手还差约 0.47。现在停到第 74 帧，并写 `smooth: 0`，第 62 帧就到位。
- **还剩一处没改**：左脚在 17–19 帧蹬地离开时，6 次里有 2 次贴着地快速移动 0.21 和 0.43，脚底高度刚过 0.04 的判定线，没算进踩实滑动。
- 锁脚的改动对所有动作生效，这次只在这一个动作上量过。

### 再挖一层 GameFactory-3A：手会插进腿里（2026-12-29，云端）

**结论**：剩下的不多。这次读完上一轮没细看的执行器代码（手臂、碰撞、时间、曲线）、手感 skill 和示例动作，真缺口只找到一个：**我们的避穿只管头、胸和地面，不管腿**。建议补这一条。skill 正文没有新东西可拿。

读的仍是[仓库](https://github.com/OpenDCAI/GameFactory-3A) `6fd3bbd`（当天没有更新），没有运行它的代码。下面的数是用它的思路量我们自己的动作：`library/specs/` 里 14 句、28 版，换成 Masculine 体型，离线算。手最窄处约 0.39 stud，压进去超过 0.15 算明显。

| 检查 | 它怎么做 | 我们的动作量出来 | 建议 |
| --- | --- | --- | --- |
| 手、前臂插进腿 | 每段肢体当成胶囊，障碍物可以点名任何部位，反复推开（`mesh_checks.py` 的 `collision_feedback`） | **28 版里 14 版有明显的，7 版超过 5 帧。**瘸腿走第一版 49 帧里有 20 帧，最深 0.31，图上看得见手陷在大腿里 | **做**：先量出来报给作者，再让现有的避穿也躲开腿 |
| 手、前臂插进头和躯干 | 同上 | 明显的每版最多 2 帧，现有避穿够用 | 不用做 |
| 两腿互相穿 | 同上 | 没有超过 0.03 的 | 不用做 |
| 肩膀角度上限 | 手臂按四个角度解，每个都有上下限（`arm_constraints.py`） | 14 版的上臂向后抬超过 60°，最大 89°（扫堂腿第一版第 14 帧） | 可选，只提醒不强改：蓄力本来就要夸张，图上多数看着像有意的 |

**上一轮剩的两条**
- 原句里能数的要求交给程序核对：先不做。14 句里带的多是“两步”“一圈”“右脚”这类简单要求，还没看到做错的例子（没有逐条核对）。等真出现数错再做。
- 症状对修法的表：不单独做，我们 skill 的“自查”和“常见毛病”已经覆盖人形用得到的几行。

**看过、不借的**
- 用名字代替帧号写时间（阶段、节拍）：挪动一段时间 `animgen revise` 已经能做。
- 更多缓动和振荡曲线、弹簧：我们有 `follow`、`shake`、`life`，没有证据说明缺这些。
- 浏览器里的现成动作（`motion-kit.js`）：走、跑、出拳都是几帧手写角度，没有脚踩地的处理，比我们的简单。
- 手感 skill：讲镜头、震动和“确认打中才播反馈”，属于游戏接入，不是动作生成。

**怎么验证**：补完后重量这 28 版，明显插腿的帧数应降到接近 0；扶膝、捂腰这类要贴着身体的手不能被推开；硬指标不能变差。收益是少穿模，不承诺画面分数会涨。

**已做（2026-12-29，Max 选“做，检查加自动躲开”）**

- **自动躲开**：避穿先照旧躲开头、胸、地面，再按两种真人体型量手和前臂有没有插进腿，插进去就转上臂躲开（`leg_clear.py`、`arm_clear.py`）。一遍最多转 15°，最多三遍，离插腿的帧 8 帧以外不动。标了 `keep` 的手不动。
- **检查**：躲完还插着超过 0.15 stud 的帧写进 `animgen program check` 的 `warnings`，说明哪只手、哪几帧、最深多少。

同样 28 版重编一遍，离线量，和改之前比：

| | 改之前 | 现在 |
| --- | --- | --- |
| Masculine 明显插腿的帧 | 84 | 4 |
| Feminine 明显插腿的帧 | 59 | 8 |
| 硬指标报错 | 0 | 0（提醒条数也没变） |
| 命中帧手的位置 | — | 最多挪 0.13 stud |
| 编译 28 版用时 | 139 秒 | 272 秒 |

（帧数按 `leg_clear` 的量法，点取得比上表稀，所以改之前是 84，不是上表量法的 99。）

- 剩下的 12 帧里 9 帧在后空翻第一版抱膝那几帧。第一版做法不限转多少，插腿更少，但看图发现手被推到膝盖前方约 1 stud，抱膝散了；所以改成每遍只挪一点，剩下的报给作者。看图核对，现在的手仍抱着小腿。
- 一处变差：毒发倒地第一版两只手互相重叠超过 0.15 的帧从 2 变成 12，最深 0.18。避穿不管手碰手。
- **Studio 播放（Mac，2026-12-28 晚）**：6 个动作（瘸腿走、后空翻、毒发倒地、扫堂腿，加上之前没播过的前空翻、侧空翻，各取第一版）在 playtest 里各播一遍，逐帧记录部件位置，没有报错，姿势和离线算的基本一致（中位差 0.001 stud）。截图没截到：Studio 窗口不在当前桌面，不渲染。
- Studio 里发现**扫堂腿右手急停**：第 57 到 58 帧手速从 44 直接掉到 4 stud/s。原因是躲腿的平滑拖出几度的长尾巴，让后面“抹平跳变”那一步换了一种抹法。改成只动离插腿 8 帧以内的帧后，手速和改之前一样。逐帧重查 28 版，没有别的急停，只有后空翻第一版第 69 帧右手从 5 快到 13 stud/s，仍是慢动作。上表是修完之后的数；修完之后没有再进 Studio。
- **另一个旧问题**：前空翻第一版跪地砸拳时（约第 54–70 帧），左脚悬空 0.25 stud，右膝陷进地面约 0.11。PR 33 之前就有，修法见下一节。

### 单膝跪地时另一只脚悬空（2026-12-29，云端）

**结论**：修好了。前空翻砸拳时那只脚在 Masculine 上从悬空 0.25 stud 降到 0，Feminine 从 0.14 降到 0。只动那条腿，身体、手和跪着的腿都没动。

- **原因**：方块人身上两只脚都贴着地，问题出在换到真人体型那一步。贴地是整个人一起放，跪着的那条腿的脚先碰到地，另一只脚就停在半空；之后放低膝盖时又特意把它留在原处。
- **做法**：导出的接触记录多一项 `feet`，只在一条腿跪着、另一只脚踩地时有。换体型时按它把脚放回地面。`bodies.py`（离线图）和 `ProceduralLayers.luau`（Studio 和游戏）一起改，测试里用真的 Luau 脚本跑过，两边脚的位置差不到 0.002 stud。
- **旧动作核对**：28 版在两种体型上重算，没有哪一版的脚变得更飘（最多差 0.02），脚的单帧位移最多只多 0.01。扫堂腿、雷霆下劈这类深蹲或跪地的也一起变好，例如扫堂腿第一版在 Feminine 上最多悬空 0.26 降到 0.10，代价是支撑腿的膝盖比原来更往外张，最多挪 0.5 stud，动作仍连贯。
- **没解决**：跪着的小腿仍陷进地面约 0.11 stud；旧的导出文件要重新导出才有这项记录。
- **Studio 播放（Mac，2026-12-29）：两处修正都成立。** 用当时最新的 main（0872fab）重新编译前空翻第一版和扫堂腿第一版，在 playtest 里两种体型各播两遍，另播一遍关掉脚部修正作对照，没有报错。下面是播放时逐帧记录的数。
  - 前空翻跪地时左脚离地：Masculine 从 0.25 降到 0，起身时的一次小滑步也没了。Feminine 是 0，但关掉修正也是 0，看来锁脚那一层已经把它拉平。右小腿陷地 Masculine 约 0.11、Feminine 约 0.05，没变。
  - 扫堂腿右手不再急停：第 55–60 帧 Masculine 手速 25、23、33、23、3.5、3 stud/s，分两帧减下来（修之前离线算是第 57 到 58 帧从 44 掉到 4）。
  - 扫堂腿 Feminine 左脚平均离地从 0.24 降到 0.07，但约 24–26、31–32、40–42 帧各短暂抬起一次，最高 0.20。Masculine 也有三次，最高 0.17，开不开修正都一样，推测是锁脚层补的小步，没有验证。
  - 扫堂腿 Feminine 左膝外张看得出来，像盘腿深蹲，静帧看不难看，没有穿地。
