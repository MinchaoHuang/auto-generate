# 让前沿模型写的 R15 动作在游戏里保持原意

2026-12-26 · 仓库审查、文献调研与离线实验 · [项目立项书](../../proposal.md)的研究附件

**建议把下一轮开发集中在一个问题上。模型说“这帧蹬到、这段交叉、这只脚不动”之后，工具能否告诉它哪一项没做到、在哪一步丢了，以及改哪几个参数能补回来？** 建议以已有动作程序为作者入口，先把编译后复测和局部试改接通。把 Kimodo 留作需要自然节奏和复杂全身协调时的对照来源。两条路线共用任务验收和真实播放测试。

最有价值的发现来自一次很小的改动。两条正蹬样例，保持出脚时刻、目标、其余轨道不变，只换右脚一个关键帧的缓动，默认 R15 在蹬直帧的位置误差从 **0.423、0.451 降到 0.051、0.053 stud**。原版和修改版的硬检查全部通过。换一种缓动有一条反而恶化到 0.584。模型需要拿到这些差异来选择下一步。这个结果只说明特定样例的几何可控性，力度、观感和游戏命中仍待实测。[逐次数据](evidence/motion-program-audit/kicks.json)

## 一、项目判断和评审边界

项目服务于 Infinity Elements 的 R15 人形动作生产。用户给一句需求，运行仓库的会话负责拆解、编排动作和特效、看证据、改稿。确定性工具负责求解、编译、质检、匿名比较、Studio 验证与导出。成功要看动画师能接收几条、返工花多久、不同体型能否使用。首批高价值任务是开晶石、光环展示、表情和 NPC 交互。[立项目标与验收](../../proposal.md#成功指标与验收标准)

同一台机器上的三个版本有实质差异。本文按本地已有 Git 引用审查，未刷新远端、切换分支、合并代码或操作 Studio。

| 版本 | 已有能力 | 对决策的影响 |
|---|---|---|
| 当前工作区 `feature/game-toolkit-benchmarks` 的 `842bde3` 加未提交变更 | [自动流程](../../src/animgen/auto.py)门槛 0.5，已有[动态评审](../dynamic-review.md)、[局部修复](https://github.com/MinchaoHuang/auto-generate/blob/604c2bf/src/animgen/dynamic_fix.py)、[三体型接地回读](https://github.com/MinchaoHuang/auto-generate/blob/604c2bf/src/animgen/ground_studio.py)、[配对比较](../paired-benchmark.md) | 动态工具能定位具体的帧和关节。这里的默认流程与下面两个版本不同。 |
| 本地 [main · ee599bb](https://github.com/MinchaoHuang/auto-generate/blob/ee599bb/proposal.md#L622-L729) | Kimodo、姿势目标、力度层、循环、匿名复评、20 题考试 | 终版 14/20 达到 0.70，裸模型单次 0/20。六选一同候选数的首轮分差约 +0.08，区间跨零。终版平均 11.3 个候选，不能把全部增益归给策划。 |
| 本地 [origin/claude/motion-programs · fb1349a](https://github.com/MinchaoHuang/auto-generate/blob/fb1349a/proposal.md#L735-L828)，基于上述 main | 会话写分轨 JSON，编译成 R15。默认走 program、两位评审、0.70 过线、改程序复评，另有特效程序和评审 | 6 个旧题同轮均分 0.71 对 0.63，预算和迭代方式不同。另 5 题首轮 3 题、最终 5 题过线，题目由开发会话选定，未与 Kimodo 同轮比较。支持继续试验，不能据此取消其他来源。 |

**最容易误读的地方**是把三个版本的能力相加，当成已经打通的默认流程。例如程序分支的特效终评中，团身跳在预算内三轮没过，修模板后额外评审才过。建议分别统计预算内成功和后续救回。现有[路线图](https://github.com/MinchaoHuang/auto-generate/blob/604c2bf/docs/frontier-roadmap.md)涉及造型、玩法与评测，本文聚焦动作生产。道具和玩法优先用来检验动作能不能工作。

## 二、本次新做的离线实验

从 `fb1349a` 独立导出源码，用 6 份 `library/programs` 及 5 份 `pt*` 规格中的 10 个变体，复算 16 份程序。它们是开发样例，含初始版本，不能当作线上资产、最终获选版或 16 个独立需求。没有调用生成模型。详见[复跑方法](evidence/motion-program-audit/README.md)。

### 1. 手和脚的误差出现在不同阶段

在 [program.build](https://github.com/MinchaoHuang/auto-generate/blob/fb1349a/src/animgen/tools/program.py#L510-L544) 中依次记录初始编译、手臂避穿、关节平滑后的实际姿势。用正向运动学（FK）把手中心换回作者指定的胸、头、骨盆或世界坐标，脚按脚尖或脚跟支点计算目标中心。仅统计有明确整数帧的键，另 17 个分数帧保留记录。下表以 0.10 stud 为观察线，未标定为质量门槛。[程序](evidence/motion-program-audit/audit.py) · [全部逐键结果](evidence/motion-program-audit/results.json)

| 部位 | 键数 | 初始误差超过观察线 | 避穿后 | 平滑后 | 最终误差中位数 / P95，stud |
|---|---:|---:|---:|---:|---:|
| 手 | 363 | 12 | 197 | 198 | 0.137 / 0.796 |
| 脚 | 285 | 0 | 0 | 4 | 0.00013 / 0.00028 |

[避穿器](https://github.com/MinchaoHuang/auto-generate/blob/fb1349a/src/animgen/tools/arm_clear.py#L78-L157)转动上臂来减少穿模，代价里包含转角、连续性和抬手高度，缺少“必须交叉”或“仍握住把手”的目标。[平滑器](https://github.com/MinchaoHuang/auto-generate/blob/fb1349a/src/animgen/tools/motion_ops.py#L313-L344)在跳变附近逐关节球面插值，可能移动整条运动链的末端。[program check](https://github.com/MinchaoHuang/auto-generate/blob/fb1349a/src/animgen/steps.py#L115-L148) 已提供够不到的距离、体型和接近躯干的抽样信息，但 `arm_short`、`leg_short` 来自收尾之前。

**这些数字衡量的是目标被改了多少。** 许多键是表演引导，避开躯干本身可能做对了。应给任务关键点单独声明容差与优先级。脚部 P95 很低仍漏掉两次正蹬，尤其说明为什么需要按事件查最坏帧。

### 2. 正蹬的可控改稿

[原始规格](https://github.com/MinchaoHuang/auto-generate/blob/fb1349a/library/specs/pt1_push_kick.json)的备注和脚轨道给出了第 33、35 帧两个目标。第一条平滑跨越右大腿 31–34、右小腿 30–35、右脚 31–34 帧。第二条也平滑了跨越第 35 帧的腿部轨道。两条都没填后来引入的 `hit`。这里按原有动作意图取帧，未测敌人碰撞。

| 目标键缓动 | 原地正蹬 f33 误差 | 上步正蹬 f35 误差 | 出脚最后四步内前向速度峰所在帧 | 右腿发生跳变平滑 |
|---|---:|---:|---|---|
| 原版 `in` | 0.423 | 0.451 | 32 / 34 | 两条 |
| `lin` | 0.051 | 0.584 | 30 / 34 | 仅上步 |
| `io` | 0.051 | 0.053 | 31 / 33 | 均无 |
| `out` | 0.051 | 0.053 | 30 / 32 | 均无 |

四种设置都通过原规格的硬检查。以原地版为例，`io` 的前向速度峰约 20.72 stud/s，接近原版 20.80，提前 1 帧。`out` 则提前 2 帧，蹬直那一步只剩 2.22 stud/s。若要求临近命中仍有加速感，应保留原版和 `io` 做原速对照。不能把某个缓动写成所有攻击的默认答案。[实验代码](evidence/motion-program-audit/kicks.py)

**换成场景固定目标，结论会反转。** 为考察迁移，额外假设三种体型根部水平对齐、脚下地面同高，各自瞄准同一演法在默认 R15 上设定的脚中心。对 [bodies.fit](https://github.com/MinchaoHuang/auto-generate/blob/fb1349a/src/animgen/tools/bodies.py#L265-L279) 的输出按各自地面高度对齐后，得到以下欧氏距离。原需求未指定固定靶位，这是压力测试。

| 演法 | 默认 R15，原版 → io | Masculine，原版 → io | Feminine，原版 → io |
|---|---:|---:|---:|
| 原地 | 0.423 → 0.051 | 1.160 → 1.492 | 0.876 → 1.148 |
| 上步 | 0.451 → 0.053 | 1.553 → 1.783 | 1.202 → 1.370 |

只看默认骨架会选 `io`。若必须击中世界中的同一物体，按最差体型看，两个改稿都应退回。可以先调整预备站位或提前迈步，保留出脚帧，再尝试局部 IK。若需求只要求“高抬腿”，应测抬脚相对髋高、腿伸展和朝向。压力测试的距离不能直接解释成游戏里踢空。这里没模拟移动、对手、脚底碰撞面、混合和实时 IK。

### 3. 风刃的交叉护胸能否保留

[风刃原稿](https://github.com/MinchaoHuang/auto-generate/blob/fb1349a/library/specs/pt2_wind_blades.json)要求交叉护胸再甩开双臂。取两只手都进入交叉目标后的区间，弓步版 f12–21，侧弓步版 f13–22。按胸部局部坐标，测左手中心是否在身体右半边且右手在左半边。

- 初始编译两条各 10/10 帧满足，收尾后各 0/10。两种额外体型离线拟合后也各为 0/10。侧弓步右手 f22 离目标从 0.003 增至 1.109 stud，变化发生在避穿时。
- 同时，按避穿器的手与前臂对头、胸、地面的超限量之和，取两臂和窗口内最大值，两条分别由 0.272、0.312 降至 0.051、0.051 stud。直接关闭避穿会重新暴露原问题。
- 试把交叉的两手目标同时前移 0.35 stud。侧弓步收尾后，默认骨架仍 0/10，另外两体型达到 4/10、5/10。调整方向有一定作用，表现不稳定。[代码](evidence/motion-program-audit/guard.py) · [逐帧数据](evidence/motion-program-audit/guard.json)

手中心跨中线是原稿中可测的线索。前臂也可能在手中心未过线时形成可读的 X。验证时应加胸前投影中两前臂线段的相交、深度先后、臂间距离，并用玩家镜头原速复看。保留可行的替代演法。

### 4. 三个可复现的代码问题

| 优先级 | 发现与影响 | 最小修改及回归 |
|---|---|---|
| P0 · 跨分支接入 | 程序的 `hit` 写入 `meta.strike_at`。[当前腕部修复](https://github.com/MinchaoHuang/auto-generate/blob/604c2bf/src/animgen/dynamic_fix.py#L22-L43)和[根高度保护](https://github.com/MinchaoHuang/auto-generate/blob/604c2bf/src/animgen/tools/ground_repair.py#L11-L37)主要读其他字段。合成 31 帧候选，f15 设为命中并注入右腕 30° 折返。仅有 `strike_at` 时修复器建议改 f15，重复写入 `spec.keyframes` 就拒绝。[复现](evidence/motion-program-audit/bridge.json) | 在工具交接处统一生成保护区间，覆盖命中、接触、保持、特效和裁剪变速。把同一事件的两种写法纳入等价测试。此例针对候选文件互通，当前两条分支并未自动串接，没有发生线上覆盖。 |
| P0 · 循环评测 | 程序[直接写入零](https://github.com/MinchaoHuang/auto-generate/blob/fb1349a/src/animgen/tools/program.py#L523-L535)作为额外接缝加速度，[硬检查](https://github.com/MinchaoHuang/auto-generate/blob/fb1349a/src/animgen/tools/hard_check.py#L69-L104)沿用该字段。合成转头最后一帧取 0°、10°、20°、30°，均通过且额外量都报 0。独立调用 [seam_jerk](https://github.com/MinchaoHuang/auto-generate/blob/fb1349a/src/animgen/tools/loop.py#L268-L291) 实测接缝绝对量约 0.13、10.13、20.08、30.07 °/帧²。 | 绝对量与相对源片的额外量定义不同。程序无源片时，额外量记未知，另算同关节接缝两侧角速度差与片内分布，按帧率换算，先报警。保留正常落脚对照，不能直接搬用 6° 阈值。 |
| P1 · 程序输入 | [validate](https://github.com/MinchaoHuang/auto-generate/blob/fb1349a/src/animgen/tools/program.py#L438-L494) 接受 `head_r` 但动作和零转头完全相同，`fps=0` 通过后编译除零，`hit=true` 被当作帧号。三项均有[最小输入](evidence/motion-program-audit/results.json)。 | 精确枚举轨道名，帧率验证正整数和允许范围，排除布尔帧号。错误附 JSON 路径与可选值，让作者只修相应字段。 |

## 三、研究如何改变实现选择

以下是论文、工业实现与平台文档提供的设计依据。近年的预印本结论限于各自任务。这里没有接入论文模型、下载权重、训练模型或调用大模型 API。

| 研究问题 | 相关证据 | 仓库中的具体选择 |
|---|---|---|
| 前沿模型该输出到什么粒度 | [Agentic Programming of Articulated Motion](https://arxiv.org/html/2612.25288v1) 让后续编辑保留原 3D 程序。在扩展的 47 题人形和动物消融中，有检索的版本获 59.9% 偏好，但部分视频基线自然度更好。[DyCraft](https://arxiv.org/html/2610.40754v1) 在 24 个长时序任务上先验证关键状态，再编排局部运动。 | 延续已有 JSON。长交互先解“接近、接触、受力、释放”的空间关系，再补过渡。给作者检索有前提和失败记录的短程序片段。上述结果不能推导 Roblox 的胜率。 |
| 如何让模型改得准 | [Iterative Motion Editing](https://arxiv.org/abs/2312.11538) 将编辑意图编译为局部操作与关键约束。[Disney 的曲线切空间优化](https://studios.disneyresearch.com/2019/07/12/tangent-space-optimization-of-controls-for-character-animation/)将时间区间和非关键帧上的位置条件带进插值求解。[不精确时间关键帧研究](https://arxiv.org/abs/2503.01016)允许修正节奏。 | 先试已有曲线的离散缓动、切线与有限时间偏移。命中时钟固定，允许预备动作提早。保存可读的修改差异，并测改动窗口之外的姿势变化。暂缓引入新的生成网络。 |
| 交互和体型该保留什么 | [ReCHOIR](https://arxiv.org/abs/2609.10982)联合考虑骨架变化与物体运动。[BeyondContact](https://arxiv.org/abs/2612.08389)区分接触功能和优先级，研究对象含机器人。[Epic Motion Warping](https://dev.epicgames.com/documentation/unreal-engine/motion-warping-in-unreal-engine)用指定窗口调整根运动以对齐目标。 | 区分世界固定、物体挂点、身体相对三种目标。门把手跟着门转，必须能带动门。跨体型优先改允许移动的根部和站位，不能悄悄挪靶。只迁移方法，Roblox 的实现另测。 |
| 怎么保护支撑、节奏和循环 | [Footskate Cleanup](https://graphics.cs.wisc.edu/Papers/2002/KSG02/)研究编辑后的脚滑修正。[StepControl](https://arxiv.org/abs/2610.38153)用左右脚接触日程控制动作。[Creating Looping Animations](https://theorangeduck.com/page/creating-looping-animations-motion-capture)说明首尾速度连续的重要性。 | 先写支撑相位，分脚跟、全掌、前掌、腾空。脚跟抬起时测前掌锚点，避免错把滚脚当滑移。循环连续播放至少三遍，查跨圈速度与累计位移。 |
| 是否保留外部动作源 | [Kimodo](https://arxiv.org/abs/2603.15546)支持全身关键帧、稀疏关节与路线约束，论文中的能力并不保证现有适配器全部暴露。 | 精准连击和道具交互先用程序。长距离变向、倒地后翻滚和自然过渡用 Kimodo 做同预算对照。只有通过 R15 复测且优于纯程序时，才增加混合路线。 |
| 怎么评估“动作做对了” | [FrontierAnimation](https://arxiv.org/abs/2612.33372)按事件、前提与视觉质量分评，任务刻意集中在难点。[MotionGraphicsBench](https://arxiv.org/abs/2611.10592)为 SVG 动画写可执行验收，允许多种解。[T2MBench](https://arxiv.org/abs/2602.13751)区分语义、物理和细节。[MotionCritic](https://arxiv.org/abs/2407.02272)研究人类感知偏好。 | 先检验“发生了什么”，再匿名比较自然度、节奏和游戏可读性。没有做出第三拳就不能靠光效补分。现有评审会话继续判断风格，不用外部模型打分。 |

## 四、下一版怎样放大同一个模型的能力

### 让作者、编译器和评审共用一份事件定义

保留现有轨道，允许每个变体把具名事件绑到自己的帧。外层需求只声明必须发生的关系和顺序，便于两个变体用不同节奏。比如“向前跨一步右脚踢中训练靶，收腿后站稳”，由会话写出下列增量。**这是提议的接口，当前 CLI 尚不支持。** 例中容差供试验标定。

```json
{
  "events": [
    {"id":"plant", "interval":[24,43], "joint":"LeftFoot",
     "mode":"plant", "anchor":"sole", "space":"world", "max_drift_stud":0.08},
    {"id":"kick", "frame":35, "joint":"RightFoot", "anchor":"sole_front",
     "mode":"touch", "space":"object", "target":"dummy.chest",
     "max_gap_stud":0.10, "tolerance_frames":1, "after":"plant.start"},
    {"id":"recover", "interval":[55,72], "mode":"stable_support", "after":"kick"}
  ],
  "editable": {"tracks":["foot_r","pelvis","knee_r"], "frames":[25,43]},
  "preserve": ["plant","recover","kick.frame"],
  "cues": [{"event":"kick","marker":"impact","vfx":"wind_burst"}]
}
```

1. **作者先验算关键状态。** 从场景读目标挂点和运动轨迹，按各体型算支撑足固定时脚底能否到靶。对不可达的，返回最近距离、缺口方向和允许调整站位的区间。要求原地且不可达时明确报告冲突。训练靶与角色自身的腰部使用不同参照系。
2. **编译器给出逐步实测。** 各次变换保留同一个事件 ID，记录 `目标 → 初始 IK → 避穿 → 平滑 → 分体型 → 实播`。每步返回目标与实际向量、误差、首次越界帧、受影响关节、时间映射和来源。时刻未知就写未知。把最先改变结论的一步排在作者反馈首行，完整轨迹供复查。
3. **作者只提出小范围假设，工具批量试算。** 位置本来就够不到，先调站位或步幅。平滑跨了到位帧，先枚举四种缓动，再试预备键 ±1、±2 帧。交叉丢失时在双臂一起求解的窗口内尝试前后错层、肘向与胸部转角。同时测末端目标、臂间间隙、躯干穿入、支撑和改稿范围外的姿势。不要只把平滑关掉，也不要全局放宽穿模容差。
4. **模型决定表演取舍。** 硬要求先筛选。保留误差、出手时间与原作保真度上各有优势的两三个版本，原版始终参加复评。作者看到因果诊断。评审只看匿名回放和原始需求，先描述所见，再看异常窗口。录像、数值与原速感受冲突时保留分歧。
5. **实际播放另验。** [Roblox 动画事件](https://create.roblox.com/docs/animation/events)可观测 marker 回调，[IKControl](https://create.roblox.com/docs/reference/engine/classes/IKControl)能按目标调整运动链。分别记录输入、动画回调、IK 后接触、可见特效与服务端命中。比较不同来源的时间戳前要校准时钟。仅在未发布空测试场景测站立、移动中触发、中途取消、重复触发和结束复原，不能用 marker 准时替代击中判断。

### 给模型可检索的成功改稿和反例

[Library](https://github.com/MinchaoHuang/auto-generate/blob/fb1349a/src/animgen/tools/library.py#L21-L54)按文本与文件名的词重合找 spec，成品检索仍返回空。[rework._record](https://github.com/MinchaoHuang/auto-generate/blob/fb1349a/src/animgen/rework.py#L256-L273)按成功执行的操作记录分差，但[直接改程序的子候选](https://github.com/MinchaoHuang/auto-generate/blob/fb1349a/src/animgen/rework.py#L399-L417)写入空的 `plan` 和 `worked`，这个账本无法还原改了哪条曲线。已有轮次历史仍可利用。

建议从每对父子程序自动提取轨道差异，以“目标空间、支撑足、动作阶段、首次失真步骤、体型、失败原因”为索引。检索时先匹配任务条件，返回一个成功案例和一个退步案例。比如正蹬的 `io` 只在默认骨架目标下有效，`lin` 在上步版退步。多处同时修改只记组合结果。未通过、超时、没实播都保留，冻结实验时排除同题、同源变体和未来的改稿。先用小型 JSONL 和标签检索，验证有益后再决定是否需要向量索引。

### 开发顺序和完成标准

| 顺序 | 代码入口 | 可验收的交付 |
|---|---|---|
| 1 · 统一基础 | 从包含程序分支能力的独立集成工作树接入当前动态工具，保留未提交改动。核对 `datatypes`、`steps._capture_one`、`rework.write_round`、`dynamic_review.task_section` 与两套 skill | 旧 Kimodo、程序两种来源均能做匿名复评。不同长度变体有各自的事件时间，不能拿顶层 96 帧拒绝合法的 76 帧变体。合成命中保护、循环和输入校验反例全部进入测试。 |
| 2 · 编译反馈 | 在 `program.build`、`program_check`、`bodies.fit` 记录阶段差异，复用[动态回放](../../src/animgen/dynamic_review.py) | 正蹬能定位到平滑，风刃能定位到避穿。按事件同时显示默认骨架与两个额外体型，报告最差值。未指定接触的普通引导键不自动淘汰。 |
| 3 · 小范围改稿 | 在 `rework.apply_edits` 前后接入有预算的试算与差异记录，复用[局部编辑](../../src/animgen/tools/local_edit.py) | 给出父版本、可回放补丁、受影响窗口、每条约束的前后值和回退理由。验收包括“只强化第三拳，前两拳不变”和“只延长摊掌，不推迟特效”。 |
| 4 · 游戏内验收 | [地面回读](https://github.com/MinchaoHuang/auto-generate/blob/604c2bf/src/animgen/ground_studio.py)、[试玩录像](../../src/animgen/play_review.py)、[配对验证钩子](../../src/animgen/paired.py) | 先做开晶石。手从接近到握住，再跟随旋转的盖把手，释放后触发光效。换高台、换体型、半途取消再来一次。固定物体的挂点不随手改，未采样的阶段列为未知。 |

支持先做多体型复测的另一条证据来自工作区已有[地面修复记录](https://github.com/MinchaoHuang/auto-generate/blob/604c2bf/docs/research/evidence/dynamic/ground-chain.json)。44 条带人工注入腕部异常且原有硬错误的旧候选中，本地提出 10 个改版，三体型短窗检查通过 4 个，扩大到修改范围再核查仅 1 个通过。这里的分母经过筛选，部分撤回涉及修改范围或约束冲突，不能外推为日常修复成功率。

## 五、怎样证明模型能力真的提高了

建议先测**固定预算下，同一个模型能否把一次新要求和一次追加改稿都做对**。以下为拟议实验，没有跑新的模型对照。

- **主要对照**以 `fb1349a` 原有动作程序流程为 A，B 只增加事件复测和阶段定位。下一轮以 B 为基线，C 增加局部试算。最后再独立试案例检索。将 Kimodo 对程序的来源对照另做，保持作者、评审证据和预算一致。这样能分清生成来源、诊断和更多搜索各自的贡献。
- **题目**先用 24 个全新需求试点，每类 4 题，覆盖爆发与多击、持续手势、循环步态、跳落支撑、移动道具、受击与中断。每题首版冻结后揭晓一次改稿，要求同时列出不得改变的部分。每题各组跑两次，首轮共 96 次独立会话。两次是重复测量，统计单位仍为 24 个需求。公开示例只作回归，评测条件由独立出题方预存，作者不能改验收目标。
- **预算**先用公开样例校准，再冻结每次总墙钟、Token、候选、编译试算和 Studio 回放上限。可从 15 分钟、2 个首稿、2 轮修改、最多 8 次编译和 3 次 Studio 批次试起。记录所有失败和成本，含子会话、超时、GPU 排队。两组工具不同但总限额相同。无法读取用量就明确标缺，不声称同 Token 收益。
- **判定**主指标是初稿和改稿都满足指定事件、无受保护项退步且通过匿名原速评审的任务比例。数值不替代自然度。并列报告首稿通过、修回、改坏、未知、到达第一份可用稿的时间、单位工时合格数。使用实际接收环节的“不改、小改、重做”和耗时衡量制作价值，不另要求逐候选人工标注。缺人工记录时只能报告代理评审结果。
- **推断**复用 [bench compare](../paired-benchmark.md) 登记每个任务和轮次，另给动作增加原始产物复核，保存父子程序、目标、体型、版本、回放和验收摘要。按题对两次取均值后配对自助抽样，报告差值、95% 区间和正反例。失败、超时记 0，未执行或证据缺失单列。区间跨零时保留不确定性。若只提高几何分却降低原速偏好或增加返工，不升级为默认流程。

**第一项值得交付的能力**是让 `animgen program check` 能准确告诉模型“右脚原先够得着，哪一步让它偏了，改动对其他体型有什么代价”。先把正蹬和交叉护胸两种相反的情况做对，再用没见过的开盖、握杖和动作中断检验迁移。
