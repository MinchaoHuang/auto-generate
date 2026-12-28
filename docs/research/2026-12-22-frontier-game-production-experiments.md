# 让前沿模型做出能改、能玩的游戏内容

**Infinity Elements · 动作、3D 道具与交互制作的深度调研和离线实验**

2026-12-22 · 研究附件 · 当前工作树 `2dc7019` · 立项范围以 [proposal.md](../../proposal.md) 为准

## 先做哪三件事

**先让模型拿到正确的现场证据，再让它改一个确定的部件或一段动作，最后用玩家输入验证结果。** 现有项目最值得复用的能力，是把一句自然语言需求变成可执行、可检查、能反复修改的制作步骤。往 3D 和玩法扩展时，最好的起点是做一套能随体型和道具尺寸变化的「开晶石」交互。

| 决策 | 这次找到的证据 | 第一件可交付的东西 |
| --- | --- | --- |
| 先修评审采样，保留正在进行的考试规则 | 48 个有明确伸拳姿势约束的候选，按默认六帧近似采样，**没有一个**在计划帧前后两帧内取到样。现有肩高筛选也排除了这 48 个计划帧 | 每个关键事件一条记录，分别写下计划、实际、截图和运行时观测。原考试结束后用同一批候选做补充盲评 |
| 把返工经验按单改和组合分开 | 返工分支的 50 条记录中 34 条来自组合。只看单改记录，`weak_strike` 的首选修法会翻转 | 按父子候选保存一次修改的完整结果，优先补最可能改变决策的一组对照 |
| 把 3D 资产做成带连接点的可编辑部件 | 60 组假设尺寸里，调到最优的固定平面半径能放下 33 组，逐组求半径能放下 37 组，允许高低错开后能放下 44 组 | 一个带手掌接触点、开合轴和特效挂点的晶石台，能响应第二轮改稿并在空场景重复运行 |

前两行来自仓库数据复算，第三行来自几何模型。它们分别度量观测覆盖、经验归因和尺寸可行性。**目前还没有证据能给出团队制作效率提升了几倍。** 要回答这个问题，须记录人工修订时间、固定预算下通过验收的任务数和失败成本。下文给出可复算代码和决策标准。

## 1. 项目现状需要按分支读

[立项书](../../proposal.md) 定义的首期产品是 Roblox R15 人形动作包。输入可以是「开出稀有晶石后兴奋庆祝」。仓库内的模型会话写动作规格、看图、判断哪里要改、安排特效。Python 和 Luau 承担检索、生成调度、重定向、检查、截图、修复和回放。产物包括候选动作、审核记录、关键帧、事件和特效计划。游戏团队保留上线决定。

```mermaid
flowchart LR
    A[需求与参考] --> B[会话写动作规格]
    B --> C[Mixamo 检索或 Kimodo 生成]
    C --> D[R15 重定向与硬检查]
    D --> E[Studio 多体型预览]
    E --> F[会话评审]
    F -->|局部问题| G[修复并保留父版本]
    G --> D
    F -->|缺动作阶段| B
    F -->|选定| H[事件与 Luau 特效]
    H --> I[导出与播放验证]
    J[建议增加的道具装配与接触点] -.-> B
    J -.-> H
    I -.-> K[建议增加的独立输入回放]
```

入口见 [配置](../../config/animgen.toml)、[steps.preview 与 vfx](../../src/animgen/steps.py)、[auto 状态机](../../src/animgen/auto.py) 和 [Studio 客户端](../../src/animgen/tools/studio.py)。本次只读对照各提交，没有合并分支。以下链接固定到仓库版本，本机也可用 `git show <提交>:<路径>` 查看。

| 版本 | 当时已经有的能力 | 后续要解决的具体断点 |
| --- | --- | --- |
| [当前树 2dc7019](../../proposal.md#多段描述时间轴2026-12-22) | 多段时间轴、FK 极值提示、局部修复、自动选定、VFX 导出。`MIN_SCORE` 为 0.5，`done` 看导出与候选对应关系 | 报告中写清使用哪个版本和阈值，导出、运行通过、人工接受分别记账 |
| [force-layer · b2d0b3e](https://github.com/MinchaoHuang/auto-generate/blob/b2d0b3ebdecfdd9bb03918cedaa78ed7247ee90f/proposal.md) | 骨盆与支撑脚联动、局部变速、力度卡和匿名比较。该分支记录直拳 v5 在同轮两位评审中从 0.45/0.46 到 0.77/0.76 | 这是小样本模型偏好。该预设也会把不同直拳做得很像，应另测风格差异 |
| [loop-seam · f7291c2](https://github.com/MinchaoHuang/auto-generate/blob/f7291c2585eb57c85c6058227305d6927c2d69c8/proposal.md) | 找循环、按实际移动速度测锁脚，记录了重复播放波动 | 增加停步、转向、坡面和体型，按次报告滑移范围与踩实占比 |
| [auto-rework · 4ee8e66](https://github.com/MinchaoHuang/auto-generate/blob/4ee8e66b6e8f62bea0d1ed936cb2b199f7c82092/proposal.md#自动返工2026-12-22) | 已有 0.7 选定线、接触适配、14 种修法、双评审、经验账本及 20 题四组考试。十动作开发实验中 8 个达到截图评分线 | 保留冻结设计。补齐终评可见性、修法归因、实际播放和人工时间。8/10 不能代替未见题成绩 |

需要特别区分两种上限。直拳 v12 说明继续调整单帧姿势的边际收益低。另一分支叠加下半身动作后仍能进步。相反，分支记录的捶胸误套出拳力度层后从 0.61 降至 0.34，说明增加算子也会引入错误。**让模型先判断缺的是动作阶段、空间关系、时机还是表现力，再开放相应的修改选项。**

## 2. 实验一 · 评审能看到计划中的动作吗

### 2.1 同一批动作，先只换取样时刻

我重放了 `library/kimodo_runs/ms_punch_straight_*`（2026-12-28 已移出 main，取回方法见 [library/README.md](../../library/README.md)）下 14 组、每组 2 个 seed × 6 个缓存样本。使用当前树的 [KimodoGenerator](../../src/animgen/tools/generators.py)、[conform 和正向运动学 FK](../../src/animgen/tools/motion_ops.py) 和[硬检查](../../src/animgen/tools/hard_check.py)，没有重新推理。168 个候选均为 60 帧、30 fps，162 个通过硬检查。

沿用 [timeline.reach](../../src/animgen/tools/timeline.py#L159-L183) 的几何定义，取右手中心比头中心低 0.5–2.2 stud，且沿角色初始前方超过上胸中心至少 1.5 stud 的帧。使用未取整的距离。162 个里有 129 个至少一次满足。按 [Studio 的等时间隔](../../src/animgen/tools/studio.py#L260-L283) 取最近整数帧，只要抽到一次就算覆盖。这里没有模拟插值、遮挡、相机、真实体型和显示延迟。

| 对同一批 129 个候选取样 | 覆盖数 | 比例 | seed 0 / 68 | seed 1 / 61 |
| --- | ---: | ---: | ---: | ---: |
| 均匀 6 帧，0、12、24、35、47、59 | 70 | 54.3% | 43 | 27 |
| 均匀 12 帧 | 109 | 84.5% | 62 | 47 |
| 6 个位置，保留 0、12、47、59，另取相对根的前送速度峰和最远前伸 | 88 | 68.2% | 52 | 36 |
| 保留均匀 6 帧，另加相对根的最远前伸 | 73 | 56.6% | 43 | 30 |

12 帧新增覆盖 40 个，同时漏掉原来覆盖的 1 个，两套网格不嵌套。把前伸阈值改为 1.4 或 1.6 stud，六帧到十二帧分别是 81→124 / 137 和 57→104 / 113。只加一张「手最远」收益很小，值得查清它和肩高条件为什么不一致。

### 2.2 用规格里的计划帧反查，暴露了指标盲区

在 v9–v12 的每个变体里，取第 28–32 帧间第一次伸拳姿势约束，见 [v9](../../library/specs/ms_punch_straight_seg9.json)、[v10](../../library/specs/ms_punch_straight_seg10.json)、[v11](../../library/specs/ms_punch_straight_seg11.json)、[v12](../../library/specs/ms_punch_straight_seg12.json)。这里保留全部 48 例，包括 1 个硬检查未通过者。计划帧的分布是第 28 帧 4 例、第 29 帧 14 例、第 30 帧 30 例。

| 取样方法 | 正中计划帧 | 相差 ≤1 帧 | 相差 ≤2 帧 |
| --- | ---: | ---: | ---: |
| 均匀 6 帧 | 0 | 0 | 0 |
| 均匀 12 帧 | 0 | 4 | 48 |
| 仅取右手相对根最远前伸帧，无高度限制 | 25 | 41 | 43 |

**48 个计划帧的右手都前伸超过 2.3 stud，但都被现有肩高条件排除。** 手中心比头中心低约 0.415 stud 的有 36 个，低约 0.245 的有 12 个。这个筛选原本用于排除举过头的手，严格照此执行会跳过高位拳。例子是 v11 r0 c0，第 30 帧前伸 2.312，低于头中心 0.415，旧条件却在第 26、31、32、49、50 帧成立。晚至收招也能满足，解释了上表两种覆盖率为何看似矛盾。

以下是 v11 r0 c0 的 60 帧时间轴。每列一帧，竖线表示该行选中的帧。最后一行同时要求高度和前伸距离达标。

```text
帧号十位  000000000011111111112222222222333333333344444444445555555555
帧号个位  012345678901234567890123456789012345678901234567890123456789
均匀 6 帧 |...........|...........|..........|...........|...........|
均匀12帧  |....|.....|....|....|.....|....|.....|....|....|.....|....|
计划伸拳  ..............................|.............................
几何达标  ..........................|....||................||.........
```

这个结果只能说明**计划、几何代理和抽样时刻会分离**。计划帧集中在片段中央，换一批时间布局就可能改变排名。前伸距离也不能证明肘直、发力或击中目标。旧条件用作胸肩高度描述仍有价值，单纯放宽它会让更多护脸姿势混进来。

### 2.3 怎么改才公平

[返工分支的出手图](https://github.com/MinchaoHuang/auto-generate/blob/4ee8e66b6e8f62bea0d1ed936cb2b199f7c82092/src/animgen/tools/strike_sheet.py) 已有近景、侧视和轨迹。[终评 blind_round](https://github.com/MinchaoHuang/auto-generate/blob/4ee8e66b6e8f62bea0d1ed936cb2b199f7c82092/src/animgen/exam.py#L164-L192) 交给评审的是均匀联系表和原图，未把该诊断图一并交付。两者用途不同。建议现有冻结考试照原规则结束，另起一次同素材复评。

1. **制作时同时记四个时间。** `planned` 来自编排，`observed` 来自全帧运动或真实目标最近接触，`captured` 是实际拍到的姿势时间，`played` 是运行时事件时间。保留来源、帧率和变速映射。无目标时写「前伸极值」，不要标为命中。
2. **终评时消除特权信息。** 所有组统一从最终 R15 数据估计事件，不借用实验组独有的关键姿势、修法标签或特效标记。相同画幅、同样帧数、不给评审画命中箭头。给制作人看的诊断图可带标注。重复帧用邻帧补足，事件缺失时保留等距图并记录不确定性。
3. **先做一个低成本对照。** A 用原六帧，B 用等预算六帧重排，C 只对分歧大的样本补事件窗或短回放。另用未参与排序的人标记事件和偏好。统计漏看关键动作数、错选数、审阅秒数。若只增加几何覆盖却没减少错选，保留为诊断工具。

## 3. 实验二 · 返工系统学到了哪一条经验

我复算了 [4ee8e66 的账本](https://github.com/MinchaoHuang/auto-generate/blob/4ee8e66b6e8f62bea0d1ed936cb2b199f7c82092/library/rework/ledger.jsonl)。[plans、_record 与 order_fixes](https://github.com/MinchaoHuang/auto-generate/blob/4ee8e66b6e8f62bea0d1ed936cb2b199f7c82092/src/animgen/rework.py) 允许多步合用，再把同一个子版本相对父版本的总分差记到每个生效操作上，`with` 保留同用操作。排序按标签和操作名聚合，向零收缩，并略偏好规则表中排在前面的选项。

| 账本行 | 总计 | 标签消失且加分 | 标签消失但没加分 | 标签仍在却加分 | 标签仍在且没加分 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 只记录一个生效操作 | 16 | 4 | 4 | 2 | 6 |
| 与其它操作合用 | 34 | 17 | 2 | 9 | 6 |
| 合计 | 50 | 21 | 6 | 11 | 12 |

这 50 行只覆盖 5 个 clip，组合行可能来自同一子版本。不能据此推断组合修复成功率高，也不能把同一个子版本的多行当作独立试验。标签消失和整体偏好可以相反，尤其要防止「放大手臂幅度解决了表现不足，却挡住了脸」。

**一个会改变下一步选择的例子**。按 [weak_strike 的规则顺序](https://github.com/MinchaoHuang/auto-generate/blob/4ee8e66b6e8f62bea0d1ed936cb2b199f7c82092/library/rubric/error_tags.json)，排序值为 `sum(delta)/(n+2) − 0.01 × 顺序下标`，下标从零开始。以下两项都没有触发负收益淘汰。

| 采用的历史 | drive | snap | 首选 |
| --- | ---: | ---: | --- |
| 所有相关行 | 0.0667，1 行 | 0.0488，6 行 | drive |
| 仅单改 | 0，0 行 | 0.0138，2 行 | snap |

唯一一条 `drive` 与跟随动作、放大幅度和减速同时使用，整组加 0.20。这足以改变排序，尚不能测出 `drive` 的独立贡献。只看单改也有选择偏差，两个 `snap` 都来自同一条冰浪动作。**现在应该补对照，直接改成永久优先 snap 缺乏依据。**

建议在[现有 14 个算子](https://github.com/MinchaoHuang/auto-generate/blob/4ee8e66b6e8f62bea0d1ed936cb2b199f7c82092/src/animgen/tools/fixes.py)上做三个小改动。

- 一次父子比较存一条主记录，含父子 ID、操作顺序、实际生效操作、目标区间、时间映射、修前修后指标、回滚原因、同轮匿名分差、耗时和证据版本。子步骤可另存。单步经验按单步更新，组合经验按组合查找。
- 只在首选可能被一两条记录翻转时追加对照。以相同父动作比较原版、仅 A、仅 B、A+B，B 可以是其余操作的固定组合。若 A+B 胜 B，仅说明 A 在 B 存在时有增益。负例也入库，跨动作验证按整条 clip 留出。
- 用可观察条件缩小候选修法。双手从未靠近，先补合掌目标。已合掌但太短，才延长停留。目标超出臂长时先移动允许调整的台座或变更站位。脚已踩实而画面仍飘，检查相机、根速度和播放混合。把「无法在保留条件下修复」作为有效输出。

## 4. 外部研究对制作流程的启发

查阅截至 2026-12-22 的作者论文、会议版、引擎文档与一线制作复盘。论文以链接版本为准。不同基准的分母、任务和评分器不同，下表只比较设计选择。除另有说明，论文结果是作者报告，本项目没有复跑这些外部基准。

| 研究问题 | 证据与局限 | 在本仓库做的决定 |
| --- | --- | --- |
| 先研究场景还是直接写代码 | Roblox 专项 [OpenGameEval §6–7、附录](https://arxiv.org/html/2610.02563v1) 的 84 个核心任务中，头部五个模型总体通过率只差 1.1 个百分点，脚本与场景子项排名却不同。纯场景子集里先观察相关依赖与成功相关，属于观察性结果 | 每次编辑前返回最小现场清单，包括体型、目标对象、父级、连接点、坐标系、现有轨道和必须保留的对象。把找错对象和代码错误分开统计 |
| 更多图能解决多少问题 | [GameDevBench · ICML 2026 正式版](https://proceedings.mlr.press/v306/chi26a.html) 报告 GPT-5.4 加视觉反馈后从 41.1% 到 52.0%。[BlenderArena §5.2 表 6](https://arxiv.org/html/2612.19785v1) 在 154 个无需参考图的任务中，中间视觉反馈的两个平均增益区间都跨零，中位耗时却上升约 42%–64% | 时间问题给短回放，外观问题给同光照多视角，轴心、连接和穿透给数字。能直接算的错误优先走本地检查。只在需要时增加视觉证据 |
| 怎样给建模模型反馈 | [3DCodeEdit](https://arxiv.org/html/2610.38231v1) 在 108 个 Blender 程序上设计 2,592 个编辑任务。结构和风格改动仍难，指出渲染结果与目标差异的反馈有效。研究对象限单物体。[BlenderGym](https://blendergym.github.io/) 把材质、灯光、形状和摆放等拆开评估 | 让评审指出哪个部件、哪个视角、实际值与期望值。一次只开放一个修改范围。调发光时冻结曝光、相机与网格，防止靠换灯蒙混过关 |
| 怎样保证模型能继续改稿 | [P3D-Bench](https://arxiv.org/html/2606.11152v1) 分开测程序可执行、几何、拓扑与部件。[Procedura §3–4](https://arxiv.org/html/2608.26238v1) 用具名部件和配合坐标系解装配。36 个硬表面案例中去掉精修后综合分从 0.828 到 0.800，其余消融还同时少了精修，无法单独归因 | 输出带参数和连接关系的源文件。交付时加一道陌生改稿，例如把八枚晶体改成十二枚，中心、碰撞体和特效挂点保持不动 |
| 什么关系必须跨体型保留 | [Ho 等的交互网格研究](https://www.edho.net/papers/Ho_VRST2014.pdf) 通过保留空间关系适配近距离交互。[Epic Motion Warping](https://dev.epicgames.com/documentation/en-us/unreal-engine/motion-warping-in-unreal-engine) 在时间窗内对齐目标。一个是研究方法，一个是异引擎实现 | 只借用必要的关系，例如手掌与晶石表面、脚底与地面、肘与胸部净距。先用项目已有 IK，保留不可达诊断 |
| 如何把动作变化变成可选风格 | [约束式 MAP-Elites 地牢设计](https://arxiv.org/abs/1906.05175) 按行为维度维护多种可选设计。原研究是关卡设计 | 延伸 [diversity.py](../../src/animgen/tools/diversity.py) 的两两距离。把庆祝按「动作幅度 × 离地程度」分格，每格留一个合格代表。看人最终选择覆盖多少格，避免六个候选只有节奏略异 |
| 怎么判断玩家看懂了 | [Riot 制作复盘](https://www.leagueoflegends.com/en-us/news/dev/clarity-in-league/) 强调效果与作用范围、注意力层级和降噪。它提供制作原则，未给出适用于本游戏的数值线 | 同屏多人触发时先问测试者谁开出了什么、何时揭晓，再评价漂亮程度。保留关特效对照和低画质版本，分别查误读与帧耗 |
| 交互代码能跑，能否完成玩法 | [GameCraft-Bench](https://arxiv.org/html/2606.17861v1) 用真实 Godot 运行和输入重放，其一个模型的 5 个零分任务都能构建却没有演示轨迹。[CEGame-Bench](https://arxiv.org/abs/2610.26098) 跨五个引擎，实际到达结局的运行仅 16%。两者都不能直接预测 Roblox 通过率 | 检查从输入到复位的完整路径。区分缺证据、构建失败、机制失败和表现不合格，另由独立脚本试取消、重入与重生 |

这些研究给出一个可测试的工作方式。模型接收需求和现场信息，提出局部修改，工具返回违反要求的最小反例。例子是「Feminine，释放前一帧，右掌离接触点 0.31 stud，脚在可接受范围，允许台座前移 0.12」。这是建议的反馈格式，数值为示例。对比组拿相同任务和时间，只看整幅截图。这样才能知道收益来自哪类反馈。

## 5. 实验三 · 用一次 3D 改稿检验建模方案

### 5.1 在固定台座上增加晶体

设计一道与玩法相连的改稿题。中心晶石和底座碰撞体保持不动，把环绕的小晶体从八枚增到十二枚，玩家还得看得清中心奖励。模型决定造型、节奏和允许变化的部件，几何工具先判断能否摆下。没有尺寸解时，回报哪条限制冲突。

**以下是自建的几何压力测试。** 尺寸是研究假设，单位为 stud。可用外半径 1.02，中心晶石留出半径 `c` 的竖直圆柱。侧晶包在半径 `r` 的球内，均匀摆在半径 `R` 的圆环上，相邻晶体可交替错开高度 `h`。球间和球到中心柱的净距至少 0.04。令 `s = 2r + 0.04`，分别检查中心、最近异层邻居、最近同层邻居和外沿。

```text
R_min = max(c + r + 0.04, sqrt(max(0, s² − h²)) / (2 sin(π/n)), s / (2 sin(2π/n)))
R_max = 1.02 − r
可行条件为 R_min ≤ R_max
```

遍历数量 6、8、10、12、16，半径 0.12、0.16、0.20、0.24，中心半径 0.30、0.45、0.60，共 60 组。对每层方案，都允许固定半径基线提前看完整张表，找出最多可容纳的组合数。这样避免挑一个很差的默认值夸大求解收益。另用三维坐标逐对验距交叉检查了 360 个配置。

| 设计自由度 | 固定 R=0.75 | 全表最优的单个固定 R | 每组单独求 R |
| --- | ---: | ---: | ---: |
| 同一高度 | 28/60 | 33/60 | 37/60 |
| 交替高差 0.20 | 28/60 | 39/60 | 44/60 |

**拆开看，平面内自动选半径多解决 4 组，开放高度维度再多解决 7 组。** 只开放高度、保持原半径不动，仍只有 28 组可行。对工具设计的启示是让模型声明哪些尺寸能动，联动参数由求解器处理。

具体到 12 枚、侧晶半径 0.20、中心半径 0.45，同高时要求 `R ≥ 0.850`，外沿又要求 `R ≤ 0.820`。允许隔枚抬高 0.20 后，范围变成约 `[0.7571, 0.8200]`，可选 0.79。若用户要求同高，就应返回无解及所需额外空间，不能偷偷缩小主晶。

限制也很明确。球是保守包围体，实际尖晶可能更紧密。没有测试顶盖高度、支撑结构、运动中相交、手部可达性、导入损失、帧率或审美。44/60 度量这组抽象几何的可行性，无法当作模型生成合格率。

### 5.2 生产路径怎么选

| 路径 | 优先用于 | 要保存和检查什么 | 何时换路线 |
| --- | --- | --- | --- |
| **Roblox 原生参数化模型** | 低面晶体、台座、符文环、重复组件 | 用普通 Luau 构建函数产生具名 Model、Part 与 Attachment。可用时接 [ProceduralModel](https://create.roblox.com/docs/parts/procedural-models) 的 `Attributes`、`OnGenerate(params, targetContainer)`。相同输入产生相同几何 | 先探测本机支持，再选择原生包装或普通模块。改参数会重新生成，事件绑定要重新按稳定名称解析，别长期缓存旧实例 |
| **Blender 参数源文件和导出件** | 需要特定切面、倒角、UV、法线或烘焙材质的主晶和外壳 | [节点组](https://docs.blender.org/manual/en/4.5/interface/controls/nodes/groups.html) 暴露有限参数，保留 .blend、生成脚本、导出预设和挂点清单。FBX 或 glTF 进引擎后重新量尺寸、轴向、材质槽、层级和碰撞 | 如果基础轮廓和材质已够用，继续用原生件。不要为一次改色重复生成整套网格 |
| **许可明确的模块库** | 已有美术风格的装饰、手持道具、可替换核心 | 保留来源、改作和分发依据、原始与标准化轴心、LOD、插槽及可换色区域。对每件做一次左右手替换和缩放测试 | 修整比重新建模更慢、缺乏可拆部件或许可不清时放弃该来源 |
| **本地图生网格候选** | 不规则岩壳、雕塑和远景装饰 | [TRELLIS.2 官方仓库](https://github.com/microsoft/TRELLIS.2) 要求至少 24 GB NVIDIA 显存，作者验证平台为 A100/H100。输出仍要测部件可拆性、孔洞、面数、UV、清理时间和第二轮可编辑性 | 现有 3090 只达到名义显存下限。没有验证本机、依赖和素材权利前不接入。与前两路比较时把重拓扑和再导入时间也算入 |

**引擎约束会改变方案。** [Roblox 通用建模规格](https://create.roblox.com/docs/art/modeling/specifications) 给出的单网格上限为 20,000 三角面，要求几何封闭，头像另有预算。它是平台上限。道具目标应按最坏同屏数量和实测帧耗另定。拆开外壳后每瓣都要有内壁和封口，用简化碰撞体承接玩法。测试 [Importer](https://create.roblox.com/docs/studio/importer) 时显式关闭默认开启的 `Upload to Roblox`，检查重名节点可能出现的 `_Node` 后缀。必须在未发布空 place 验证，不能依赖线上资产写入。

### 5.3 模型下一轮到底能改什么

下面是一份**提案示意**，不传给当前 `MotionSpec.from_dict`。将道具和交互规格独立于 [MotionSpec](../../src/animgen/datatypes.py)，用 ID 引用。对新增执行字段做严格校验，未知字段报出路径，避免参数拼错后被静默忽略。

```json
{
  "id": "geode_reveal_01",
  "space": "pedestal_local",
  "units": "stud",
  "parts": ["base", "shell_L", "shell_R", "core", "orbit"],
  "anchors": ["base.touch", "base.hinge_L", "base.hinge_R", "core.reveal"],
  "orbit": {"count": 12, "bound_radius": 0.20, "stagger": 0.20, "seed": 7},
  "solve": {"ring_radius": [0.7572, 0.82]},
  "preserve": ["base.collider", "base.touch", "core.pivot"],
  "events": [
    {"id": "touch", "actor": "RightHand.Palm", "target": "base.touch"},
    {"id": "reveal", "after": "touch", "target": "core.reveal"}
  ]
}
```

其中 `solve` 是计算结果，每次尺寸改动后重算。`RightHand.Palm` 为建议新增的手掌参考点，不能假定每个 R15 身上都有。对接时做以下三件事。

1. **由连接点算装配。** 约定配合方向后，部件世界变换等于目标世界坐标系乘以部件局部连接坐标系的逆。需要面向相反时显式插入固定翻转。见 [Attachment.WorldCFrame](https://create.roblox.com/docs/reference/engine/classes/Attachment)。用已知左右、上下、前后三个偏移做往返测试。[Kimodo 约束](https://research.nvidia.com/labs/sil/projects/kimodo/docs/user_guide/constraints.html) 的默认朝向为 +Z，仓库 FK 以前方 −Z 计算，[pose_goal](https://github.com/MinchaoHuang/auto-generate/blob/4ee8e66b6e8f62bea0d1ed936cb2b199f7c82092/src/animgen/tools/pose_goal.py) 还使用「左、前」的水平表示。统一转换入口，并在导入后重新读取实际接点。
2. **区分手中心和手掌表面。** [handReach](../../studio/src/ProceduralLayers.luau#L416-L448) 取目标位置并保留原手旋转，这适合保持表演。对按下晶石台的动作，先按当前手旋转扣除手掌局部偏移，再求手中心，或验证 [IKControl.EndEffectorOffset](https://create.roblox.com/docs/reference/engine/classes/IKControl) 的等价做法。记录接触窗内的最大误差、滑移和掌面朝向。锁脚、体型适配和目标 IK 同时改一条链时明确优先级，最后在播放结果上重测。
3. **先验可达，再生成。** 在三种体型上估算肩到目标距离与手臂可达上界。超限就返回缺多少，先试允许的站位和台座参数。通过粗筛后再测关节限位、肘部穿模及脚接触。按 [Kimodo 官方实践](https://research.nvidia.com/labs/sil/projects/kimodo/docs/key_concepts/limitations.html) 保持约束稀疏，避免相互矛盾，给第二段开头留过渡时间。接触精度由实际播放测量兜底。

改稿验收分三次进行。第一次只改色，几何和轴心不变。第二次增加晶体数，接点与碰撞体不变。第三次改成左手触发，奖励位置、事件数和复位结果不变。换随机种子只允许声明过的装饰差异。源文件可重建，且从干净场景导入后仍能完成这三次改稿，才值得沉淀为模板。

## 6. 第一段可玩的内容怎么做

**验证范围是一个未发布空 place 里的独立演示。** 用固定的普通或稀有结果替身，复用[稀有庆祝规格](../../library/specs/batch1_geode_rare_cheer.json)和[特效配方](../../library/vfx_recipes/)。不用真实奖励、背包、付费或存档。首个里程碑是玩家能触发、看懂、打断并再次使用。

| 从玩家输入开始的情形 | 可执行判定 | 需要观看的证据 |
| --- | --- | --- |
| 玩家靠近并按一次交互键 | 一个运行 ID，按序出现开始、接触、开壳、揭示、复位。揭示恰好一次，结尾可再触发 | 玩家视角看手与触点，侧面看外壳避让，事件窗看光效是否遮住核心 |
| 交互前离开范围、重复按键 | 范围外零启动，进行中重复输入不能重复开壳或重置计时 | 画面和提示是否让人理解为何无法再次操作 |
| 接触前取消，或揭示后角色重生 | 前者无揭示。后者不重播已发生的揭示。二者都恢复相机、灯光、轨道、IK 和输入 | 有无镜头突跳、残影、悬空晶体或人物卡住 |
| 两人同时操作，旁观者靠近 | 每轮只认一个操作者。可共享开壳，个人镜头效果仅在本人播放，离场后能恢复 | 旁观者能分辨谁在操作，自己的视野没有被强制拉近 |
| 连续触发 20 次，切低画质再试 | 比较预热后和末轮的实例数、已登记连接数、活动效果数，以及帧时间中位数、P95 和最慢帧 | 稀有结果能否靠轮廓、动作或声音区分，减少粒子后是否仍清楚 |

执行时分三层取证。**行为层**记录独立测试驱动发出的输入和引擎可观察结果。**动作层**在同一次运行记录动画时钟、目标残差和 [marker 回调](https://create.roblox.com/docs/animation/events)。**画面层**按玩家视角截帧，重点查露出第一帧和特效先后。回调时间不能自动证明特效已经显示。把偏差同时记录为毫秒和按源动作帧率换算的帧数，注明播放倍率。

[Studio MCP 文档](https://create.roblox.com/docs/studio/mcp) 列出模拟按键、启动播放、画面捕获及播放中录像。[当前 screenshot 封装](../../src/animgen/tools/mcp_stdio.py#L98-L111) 指定 Edit。接入前只读探测本机工具与参数，记录版本。可用时用输入操作驱动回放，缺工具时用独立 Luau 测试驱动模拟意图并明确标为「尚未验证真实输入」。普通脚本不能默认具有 [StudioTestService](https://create.roblox.com/docs/reference/engine/classes/StudioTestService) 部分方法要求的插件权限。多人路径用 [Studio 测试模式](https://create.roblox.com/docs/studio/testing-modes)，耗时用 [MicroProfiler](https://create.roblox.com/docs/performance-optimization/microprofiler) 查峰值，桌面模拟不能证明真机性能。

**先证明验收器能拒绝坏结果。** [OpenGameEval 附录](https://arxiv.org/html/2610.02563v1) 报告空操作也能通过 113 题中的 5 题。为本项目准备一份正确参考和五个单故障版本，分别不接输入、交换左右开合轴、延迟特效三帧、重复发出揭示、取消后留下灯光。检查器须在对应项失败。测试驱动独立于被测包，直接读取目标变换、实例和结果次数。缺运行证据单列，避免一个脚本自己打印「成功」便得分。

## 7. 怎么证明同一个前沿模型做得更好

### 7.1 保留已有考试，补上成本和因果边界

[考试实现](https://github.com/MinchaoHuang/auto-generate/blob/4ee8e66b6e8f62bea0d1ed936cb2b199f7c82092/src/animgen/exam.py#L209-L283) 已含 `plain_one`、`plain_best`、`full_first`、`full_final` 和按题配对的自助区间。这比从头另建动作榜单更有用。以下是读数方式，不修改冻结考试，不使用其题目调参。

| 对比 | 可以解释的收益 | 仍然混在一起的因素 |
| --- | --- | --- |
| plain_best − plain_one | 抽六个再挑，相对固定第一个的整体收益 | 多采样与选片判断 |
| full_first − plain_best | 同为首轮六个，结构化制作流程相对直接提示的收益 | 分段、约束、后处理、过滤和挑选证据 |
| full_final − full_first | 允许返工后的增量 | 更多候选、改写、重试和额外时间 |
| full_final − plain_one | 团队采用整套流程的综合差值 | 所有工具与预算差异，无法独立归功于模型能力 |

新增评测单独立版本。固定会话模型、推理配置、初始素材、总时间、候选上限和设备。模型升级时再以相同条件复跑。按需求配对，重复 seed 嵌套在需求内，每道题先求均值再跨题统计，别把同一道题的 12 个候选当成 12 个独立需求。保留失败、超时、缺证据和未完成人工验收的数量。

**建议以「每人工小时验收通过的独立需求数」作为生产主指标。** 分母包含挑选、手修、返工和失败任务的人工分钟。同时报告固定预算通过率、首次通过率、GPU 分钟、会话用量、排队与总历时、第二次改稿通过率。若人工时间为零或缺失，单列数量和自动耗时，不算倍率。先沿用[立项书的初定目标](../../proposal.md#成功指标与验收标准)，人工接受率至少 50%、人工时间减少至少 50%、自动部分每条不超过 30 分钟。与纯手工相比需要另采手工作业时间。模型盲评分不能代替团队接受率。

### 7.2 下一轮按这个顺序投资

| 顺序与范围 | 最小实验 | 决定继续还是停止 |
| --- | --- | --- |
| 1 · 现有动作 | 在冻结考试外，用缓存候选比较等距、等预算事件取样和短回放。先查直拳，再换成挥手、砸地、施法，防止只适配出拳 | 只有错选下降或相同人工时间内审完更多合格件，才把新证据作为默认项 |
| 2 · 返工和复用 | 针对上文 `weak_strike` 做同父四版本。给[动作库](../../src/animgen/tools/library.py) 的已审记录增加动作阶段、支撑脚、目标类型、体型、允许改动、失败反例和版本 | 留出整个动作族，比较首次通过率、回滚数和人工时间。没有收益就保留人工检索，暂停自动排序 |
| 3 · 道具改稿 | 晶石台、光环、手持物各做改色、改尺寸、改结构。相同模型与时间，对照自由编写 Luau 和带参数、连接点、约束反馈的版本 | 先看二次改稿能否保留指定区域，再看三视图盲选和总工时。模板只省首次生成时间就不扩库 |
| 4 · 可玩交互 | 开晶石作为开发样例，NPC 递物作为独立迁移样例。冻结目标和测试，再分别尝试直接写脚本与调用已有部件 | 默认路径和取消、重入、重生检查都通过，再比较人工修复时间和玩家识别结果。只在晶石上有效就保持专用模块 |

先复用 `auto-rework`、`force-layer`、`loop-seam` 中已验证的部分，整合前固定每条资产的规格、模型版本、种子、约束、工具提交、体型和证据格式。该分支的 [stale_prompts](https://github.com/MinchaoHuang/auto-generate/blob/4ee8e66b6e8f62bea0d1ed936cb2b199f7c82092/src/animgen/tools/generators.py#L110-L119) 已防部分旧提示误用。建议让缓存同时区分提示未变但帧数、约束、目标位置或生成配置变化的情况。渲染缓存再单独记机位、光照和体型，方便只重拍必要证据。

**暂缓事项和重启条件。** 当相同预算下，多类任务仍稳定缺失必要动作阶段，再比较新动作模型。当程序化道具的瓶颈持续集中在有机表面细节，再测本地图生网格。当一个交互包能在第二个交互上复用，才评估场景布局或更长玩法。优先解决可测的失败，避免在没有需求和验收器时同时扩展到地图、角色绑定和整游编排。

## 8. 证据与使用边界

本次查阅游戏引擎专项评测、程序化建模与编辑、角色动作适配、玩法回放和平台文档，优先选择能读到实验方法、失败情况或具体接口的一手资料。会议版、预印本、厂商文档与团队经验的证明力度不同。预印本可用于设计对照，厂商文档可说明接口，均不能替本机实测。文中未链接的参数、优先级和测试门槛由本报告提出。

工作限于仓库阅读、公开资料与下列 Python 离线复算。未调用大模型 API，未安装新模型或新工具，未运行 GPU 推理、Blender 渲染、Studio、移动端或人工评审，未上传任何资产。当前使用的 [Kimodo SOMA-RP-v1.2 模型卡](https://huggingface.co/nvidia/Kimodo-SOMA-RP-v1.2) 标明可商用，该信息只适用于明确版本。新来源另核代码、权重、依赖、输入素材、输出和再分发许可。继续执行 [AGENTS.md](../../AGENTS.md) 对原始素材、HY-Motion、空 place 和发布的限制。

## 附录 · 在仓库根目录复算

以下三段是本次分析代码，复制各段分别以 `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python3` 运行。第一段使用 `2dc7019` 的源码与已跟踪缓存，第二段只读本地 Git 对象 `4ee8e66`，第三段仅需标准库。没有依赖被忽略的 `out/` 或 Mixamo 原始文件。

<details>
<summary>实验一 · 取样、几何条件和计划时间</summary>

输出依次为总数、硬过、满足几何条件、四种策略覆盖数、十二帧相对六帧新增数和漏掉数。然后分 seed、前伸阈值、手相对头的最低落差和三个版本复算。末尾打印计划样本及硬过数、时间容差对照、距离分布。所有帧从 0 编号，速度极值用中心差分，重复取样不重复计数。

```python
import json
from collections import Counter
from pathlib import Path
from animgen.config import load_config
from animgen.datatypes import MotionSpec
from animgen.tools.generators import KimodoGenerator
from animgen.tools.hard_check import hard_check, load_pose
from animgen.tools.motion_ops import conform, fk_frame

cfg, lib, gen = load_config(), Path('library'), KimodoGenerator()
rows, plan = [], []
for suffix in 'single seg seg2 seg3 seg4 seg5 seg6 seg7b seg7c seg8 seg9 seg10 seg11 seg12'.split():
    folder = lib/'kimodo_runs'/('ms_punch_straight_' + suffix)
    s = MotionSpec.from_dict(json.loads((lib/'specs'/f'{folder.name}.json').read_text()))
    poses = {}
    for k, name in [('start', s.start_pose), ('end', s.end_pose)]:
        if name:
            poses[k], poses[k+'_root'] = load_pose(lib, name, with_root=True)
    for seed in (0, 1):
        for raw in gen.generate(s, 6, seed):
            c = conform(raw, s, poses)
            ok = hard_check(c, s, cfg.hard_check, lib).ok
            assert (c.frames, c.fps) == (60, 30)
            d, y, z = [], [], []
            for i in range(60):
                p = fk_frame(c, i)
                h = p['RightHand'][1]
                z.append(c.root[i][2] - h[2])
                d.append(p['UpperTorso'][1][2]-h[2])
                y.append(p['Head'][1][1]-h[1])
            v = max(range(1,59), key=lambda i: z[i+1]-z[i-1])
            m = max(range(60), key=z.__getitem__)
            u, w = [[round(59*i/(n-1)) for i in range(n)] for n in (6,12)]
            rows.append((folder.name,seed,ok,d,y,[u,w,[0,12,v,m,47,59],u+[m]]))
            if c.id == 'ms_punch_straight_seg11_r0_c0':
                print('v11 r0 c0',round(d[30],3),round(y[30],3),
                      [i for i in range(60) if .5<=y[i]<=2.2 and d[i]>=1.5])
            if folder.name.split('_')[-1] in ('seg9','seg10','seg11','seg12'):
                label = c.meta['kimodo_variant']
                variant = next(x for x in s.kimodo['variants'] if x['label']==label)
                k = min(x['frame'] for x in variant['keyposes'] if 28 <= x['frame'] <= 32)
                plan.append((k,d[k],y[k],m,u,w,ok))

def results(rows, t=1.5, low=.5):
    hits = []
    for name,seed,ok,d,y,grids in rows:
        event = {i for i in range(60) if low <= y[i] <= 2.2 and d[i] >= t}
        if ok and event:
            hits.append([bool(event.intersection(g)) for g in grids])
    print(len(rows),sum(r[2] for r in rows),len(hits),*map(sum,zip(*hits)),
          sum(b and not a for a,b,*_ in hits),sum(a and not b for a,b,*_ in hits))
results(rows)
for seed in (0,1):
    results([r for r in rows if r[1]==seed])
for t in (1.4,1.6):
    results(rows,t)
for low in (.4,.6):
    results(rows,low=low)
for suffix in ('seg9','seg11','seg12'):
    results([r for r in rows if r[0].endswith(suffix)])

print('plan',len(plan),sum(p[-1] for p in plan))
for tol in (0,1,2):
    print(tol, *[sum(min(abs(p[0]-i) for i in grid(p))<=tol for p in plan)
                  for grid in (lambda p:p[4], lambda p:p[5], lambda p:[p[3]])])
print(sum(d>=1.5 for _,d,*_ in plan),sum(.5<=y<=2.2 and d>=1.5 for _,d,y,*_ in plan))
print(Counter(p[0] for p in plan))
print(Counter((round(p[1],3),round(p[2],3)) for p in plan))
```

</details>

<details>
<summary>实验二 · 账本归因和首选修法</summary>

依次输出全表、单改、组合的行数及分布。布尔值分别表示该标签是否消失、分差是否大于零。最后两项为该修法的记录数和排序值。

```python
import json, subprocess, collections
data = subprocess.check_output(['git','show','4ee8e66:library/rework/ledger.jsonl'],text=True)
rows = [json.loads(s) for s in data.splitlines() if s.strip()]
print(len(rows),len(set(r['clip'] for r in rows)))
for part in (rows,[r for r in rows if not r['with']],[r for r in rows if r['with']]):
    print(len(part),collections.Counter((r['resolved'], r['delta'] > 0) for r in part))
    values = {}
    for i,op in enumerate(('drive','snap')):
        d = [r['delta'] for r in part if r['tag']=='weak_strike' and r['op']==op]
        values[op] = (len(d), round(sum(d)/(len(d)+2)-.01*i,4))
    print(values)
```

</details>

<details>
<summary>实验三 · 装配参数求解和逐对验距</summary>

每个闭区间代表一组尺寸的全部可行半径。最多区间重叠处可在某个左端点找到，因此遍历左端点就能为固定半径基线求全表最优值。最后在默认半径、下界和上界分别用逐对距离交叉检查。

```python
from itertools import product
from math import sin, pi, sqrt

def interval(n,r,c,h):
    # 主晶按竖直圆柱保留空间，侧晶用包围球，交替高差 h
    s = 2*r + .04
    adjacent = sqrt(max(0,s*s-h*h))/(2*sin(pi/n))
    same_level = s/(2*sin(2*pi/n))
    return max(c+r+.04, adjacent, same_level), 1.02-r

cases = list(product((6,8,10,12,16),(.12,.16,.20,.24),(.30,.45,.60)))
for h in (0,.20):
    intervals = [interval(*case,h) for case in cases]
    print(h, len(cases), sum(a<=.75<=b for a,b in intervals),
          sum(a<=b for a,b in intervals))
    print(max((sum(a<=x<=b for a,b in intervals),x) for x,_ in intervals))
for h in (0,.20):
    print(interval(12,.20,.45,h))
from math import dist, cos
from itertools import combinations
for n,r,c in cases:
    for h in (0,.20):
        a,b=interval(n,r,c,h)
        for R in (.75,a,b):
            ps=[(R*cos(2*pi*i/n),(i%2)*h,R*sin(2*pi*i/n)) for i in range(n)]
            fit=(min(dist(p,q) for p,q in combinations(ps,2))>=2*r+.04-1e-10
                 and R+r<=1.02+1e-10 and R-r>=c+.04-1e-10)
            assert (a-1e-10<=R<=b+1e-10)==fit
```

</details>
