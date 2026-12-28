# 前沿模型游戏制作改进日志

> 2026-12-22 至 23 的历史记录，之后不再更新，现状看[立项书](../proposal.md)。指向 `out/` 的链接只在当时那台 Mac 上有文件，不在 git 里。

依据 [研究报告](research/2026-12-22-frontier-game-production-experiments.md) 和 [立项书](../proposal.md)。每个节点记录做了什么、如何复查和还缺什么。时间为芝加哥当地时间。

## 2026-12-22 22:01 · 开始实施

- 工作基线为 `2dc7019`。先解决均匀截帧漏掉瞬时姿势的问题，在现有候选上做同预算对照。原始数据和默认均匀预览保留。
- `auto-rework` 的冻结考试和返工代码在另一个工作树，保持不动。先做可独立运行的返工证据分析。3D 试点选用研究中的晶石台，按参数化装配、可重复改稿、交互验证的顺序推进。
- 复核口径分开记录离线几何指标、Studio 实测和人工判断。只有真实播放和观察过的内容才记为通过相应检查。

## 2026-12-22 22:08 · 选帧与测试环境

- 已增加 `preview --sampling events`，按最终骨骼前伸、举手和上升极值选帧。默认仍按时间等分。每次预览保留原始约束帧、裁剪映射、FK 事件、各体型截图前的轨道时间。模拟客户端没有真实读数。
- 初次检查未连到 Studio。将仓库空测试文件复制至 `out/frontier-check/`，在 Studio 打开本地副本。配置按名称限定副本且 PlaceId 仅允许 0，复查通过。后续产物也放在这个目录，避免覆盖此前评审。

## 2026-12-22 22:11 · 第一轮复算和异常

- [回归脚本](../scripts/check_frontier.py) 跑完 168 个缓存候选。第一版六帧选样覆盖计划伸拳前后两帧的 43/48，肩高几何覆盖退到 67/129。增加同一只手前后 0.2 秒的肩高候选后，两项均改善。
- 最终六帧离线对照中，均匀取样和事件取样的计划帧 ±1 分别为 0/48 和 42/48，±2 分别为 0/48 和 44/48。肩高条件在 162 个硬过候选中的 129 个出现，覆盖分别为 70/129 和 115/129。后者直接使用了肩高条件，属于开发集指标，不能外推到审美或新动作。
- 账本分析只读固定提交 `4ee8e66`，50 行中 34 行为组合，单改与原排序的首选仅 `weak_strike` 变化。未改考试策略。
- 首轮 Studio 对照作废。两轮共 36 个截图时刻中 12 个读数偏离，另一个工作树当时也在截帧，存在共享轨道风险。暂不复用这些图。补轨道身份与时间检查后复测。

## 2026-12-22 22:15 · Studio 实拍对照

- 预览使用独立角色、播放上下文和轨道标识，定位偏差超过 2 ms 时中止。重新截取同一个 seg11 候选，三体型各六张，两组共 36 张。截图前读回的播放时间与请求时间最大偏差 0.030 帧，包含结尾的 1 ms 防越界处理。此读数不代表渲染完成时间。
- [对照图](research/evidence/punch-comparison.png) 上半为均匀取样 0/12/24/35/47/59，下半为事件取样 0/12/30/31/47/59。后者中间两列能看到拳头前伸，Block 正面有遮挡。单次用时约 25 秒和 27 秒，样本不足以评估吞吐。原始截图在本机忽略目录中，对照图随本文保存。
- 全套 104 项测试通过或跳过，其中 3 项跳过。下一步接入带尺寸约束的原生晶石台，并在独立区域验证改稿与复位。

## 2026-12-22 22:17 · 晶石台首个构建

- 已用 [参数文件](../library/props/geode.json) 生成可单独运行的 Luau 脚本。示例采用 12 枚水元素侧晶，主晶保留半径 0.45，隔枚抬高 0.20，解得轨道半径 0.78856 stud。改稿只写尺寸和元素，位置由工具计算。
- 已接入原生 Part、铰点、触点、揭示挂点、开合和 ProximityPrompt。下一项在 Edit 中跑 20 轮控制器、取消、改色和晶体数量变化。共享测试场景有其他任务在运行，保持编辑模式。

## 2026-12-22 22:18 · 第一版实拍与改稿

- 60 组尺寸独立穷举两两间距，平面通过 37 组、交错通过 44 组，与研究实验一致。无解示例会给出限制来源和缺少的 stud 数。
- Studio 编辑态执行了 20 次正常循环、触发中重复请求、接触前取消和揭示后取消。首版 124 个后代实例，累计揭示 21 次。12 枚改为 8 枚时其余部件和挂点保持一致。此处直接驱动控制器，未模拟真实键盘。
- 第一版图中发亮的侧晶抢过主晶，主晶的交叠方块在斜视角缺少完整轮廓。已在测试副本量过 CornerWedgePart 的顶点方向，正在改为八块共顶切面和一条发光腰线。

## 2026-12-22 22:21 · 侧拍与导出核查

- [晶石新版开合实拍](research/evidence/geode.png) 复测完成。新版 151 个后代，20 轮后数量保持，核对每个部件的变换、尺寸和挂点。改色和 12 → 8 通过，未检测整个开合轨迹的外壳碰撞。
- `preview --sampling events --side` 可额外拍手速峰前后和主要姿态极值。seg11 的平滑手速峰为第 4 帧，伸拳为第 30/31 帧，手速峰落在抬手阶段。不能用最大手速直接代替击打时刻。初次侧拍发现别的体型在远处，已调整预览角色间距。
- `auto status` 的 done 保持旧含义，新增 checks 报告导出文件、展开配方和候选是否仍一致，独立显示带缺陷回退及 marker 实测范围。测试已覆盖模拟、历史旧件、文件改写、超一帧、有程序化层但未播放、回调不完整等情形。

## 2026-12-22 22:23 · 复拍与复现

[侧拍图](research/evidence/punch-side.png) 每行对应 Masculine、Feminine、Block，列为 3、4、5、30、31 帧。错开角色位置后，背景角色已离开画面。含主图共 33 张，单次约 47 秒。与 18 张主图的约 27 秒相比有额外成本，保留为按需选项。Block 能看清前伸轮廓，仍不适合单凭这一角度判断掌面和面部遮挡。

![晶石台从合拢到揭示的 Studio 编辑模式截图](research/evidence/geode.png)

### 本地复现

在仓库根目录执行。直拳对照需要已有的 Kimodo 缓存。离线晶石命令输出到所选配置的 `pipeline.out_dir/geode/`，默认目录是 `out/geode/`。

```sh
export PYTHONPATH=src
python3 scripts/check_frontier.py
python3 -m animgen geode library/props/geode.json
python3 -m unittest discover -s tests
```

- **改稿**　复制 [geode.json](../library/props/geode.json)，把 `orbit.count` 改成 8，或把 `element` 改成 `fire`，再将文件路径传给 `geode`。设置 12 枚、半径 0.20、同高会得到无解诊断。失败时旧产物不会更新。本地 [生成器](../src/animgen/geode.py) 同时写入求解报告和独立服务器脚本。
- **实拍**　在本机 Studio 打开未发布的 `studio/animgen_test.rbxl` 副本，单独复制配置，指定 `studio.client = "mcp"`、`studio.studio_name` 为副本名称，设置独立的 `pipeline.out_dir`。用 `python3 -m animgen --config <配置路径> geode --studio` 生成模型、执行 [编辑态检查](../studio/src/GeodeCheck.luau) 并拍两张图，随后移除临时模型。查看 `report.json` 的 `studio` 字段，值为 null 表示该次未完成实拍。
- **交互入口**　导出的 `demo.server.luau` 是自包含脚本，供未发布空 Baseplate 的 ServerScriptService 使用。Play 后台座位于原点前方 10 stud，进入 6 stud 内可用 Open 提示触发。成功揭示、远离取消、角色重生后重新使用都要由真实玩家路径再测。当前测试未接 R15 手掌 IK、庆祝动作、奖励发放或持久化，也没有多人和设备性能结论。
- **直拳实拍**　将 `library/specs/ms_punch_straight_seg11.json` 复制到实验目录，仅改 `n_candidates` 为 1。运行 `python3 -m animgen --config <配置路径> preview <规格路径> --sampling events --side`。只做六张图的对照时去掉 `--side`，在两个独立输出目录分别使用 `uniform` 与 `events`，防止后一次覆盖前一次。查看 `preview.json` 的 `candidates.*.evidence` 和 `critic_task.md`。
- **核查历史归因**　用 `git show 4ee8e66:library/rework/ledger.jsonl` 和 `git show 4ee8e66:library/rubric/error_tags.json` 分别取出账本与规则，传给 `python3 scripts/check_frontier.py --ledger <账本路径> --rules <规则路径>`。计数是操作记录数，同一次联合修改的行相互关联。

### 读懂检查结果

[导出核查](../src/animgen/tools/delivery.py) 将 `checks.files` 分成 current、unverified、stale 和 incomplete。current 仅说明候选、展开后的计划和两个导出文件与该次记录相符。带标签回退单列为 `checks.fallback`。模拟模式不产生实测结论。同步按元素和体型逐个检查，每个计划 marker 要恰好一次且偏差不超过一帧。edit_passed 只覆盖编辑模式，edit_and_playtest_passed 额外覆盖之前记录的单体型程序化层开关对照。两者均不能证明特效已经显示。本轮未在共享场景启动 Play，真实服务器回调仍待实测。

下一个实验先在独占的空测试副本验证玩家接近、按键、离开和重生，再把真实手掌轨迹对齐到 `base.collider.touch`，按接触时间窗记录误差。视效盲评与冻结考试保留独立样本。

## 2026-12-22 22:23 · 验收记录

默认 Python 跑 109 项，106 项通过、3 项因缺 NumPy 跳过。换用本机 Blender 5.3 自带的 Python 3.13，完整重跑 109 项全部通过，耗时 41.74 秒。重复执行离线直拳脚本与此前 JSON 结果完全一致。新版晶石台再次在 Studio 编辑模式通过，临时模型已移除。本文本地链接和 `git diff --check` 已检查。

## 2026-12-22 22:28 · 玩家交互阶段

- 已确认本机 Studio MCP 提供客户端按键、Client 截图与 Server/Client Luau。唯一的测试副本仍有另一工作树在截帧，先不切换该副本的模式。
- 从仓库已有稀有庆祝计划读取候选、windup 和 peak 时刻。计划输出独立的本地空场景文件，将输入与状态放在服务器，表现放在操作者客户端，接触测量与触发次数分别验证。

## 2026-12-22 22:29 · 输入与接触

服务器按角色身份、生命值和距离检查交互，在接近、等待和揭示阶段阻止重复启动。加入可选掌面校正，优先使用角色自带 Palm 挂点，缺失时按手部包围盒内侧估算。原有 hand_reach 默认路径保持原旋转。尚待在运行模式实测。

## 2026-12-22 22:31 · 本地试玩包首次构建

新增 `out_dir/geode/GeodeLab.rbxlx`。文件包含空测试地面、出生点、舞台、服务器脚本和操作者的 LocalScript。离线构建从已入库的 batch1_geode_rare_cheer_r0_c2 还原 90 帧，按原计划第 22、45 帧触发，仅保留角色上的 4 个效果实例。脚本支持 `--hand Left`，主晶和原模型局部挂点不随换手改变。当前已生成文件，仍需 Play 验证。

## 2026-12-22 22:33 · 首轮真实客户端输入

- 在独立 Studio 实例打开本地 GeodeLab.rbxlx，复查 PlaceId 为 0 后启动 Play。通过 MCP 向 Client 发 E。第一轮走近、按下、开合、庆祝、复位全部发生，两个 marker 分别在 0.74583 和 1.51250 秒回调，各一次，产生四个局部效果。第二轮中再次按 E 未额外启动。
- 前两次完整流程各记录 12 个物理帧，右手包围盒掌面到按钮的最大残差约 0.00044 和 0.00051 stud。取消实验在触发后将角色移到范围外，网络状态同步期间记录到 6.80 stud 的脱离，揭示数保持 2，范围外按 E 也没有新启动。该轮保留为取消样本。
- [手触按钮和庆祝时刻](research/evidence/geode-play.png) 是客户端指定机位实拍。出生时默认相机被入口灯柱挡住，手部也有过曝，准备调低环境光和打开入口。

## 2026-12-22 22:37 · 双手回归通过

[客户端实拍](research/evidence/geode-cycle.png) · [测量记录](research/evidence/geode-play.json) · [复测脚本](../scripts/check_geode_play.py)

在全新的未发布本地演示副本中运行单人 Play，用 Studio MCP 模拟 E 键。离场用客户端移动角色，重生由测试服务器执行，换手只改运行中的 Hand 属性。右手和左手分别完整走过一轮，接触窗口按伸手后 0.29–0.49 秒计算。

| 运行 | 操作 | 累计揭示 | 观察 |
| --- | --- | ---: | --- |
| 1 | 右手，开合中再按 E | 1 | 12 个接触采样，最大误差 0.000443 stud，两个回调各晚 0.25 帧 |
| 2 | 揭示前移到范围外，随后再按 E | 1 | 取消，范围外没有新运行。离场时仍有 7 个采样，最大脱离 6.802 stud |
| 3 | 揭示后重生 | 2 | 取消并复位，未重播揭示 |
| 4 | 重生后改左手 | 3 | 12 个接触采样，最大误差 0.000236 stud，两个回调各晚 0.5 帧 |

- 完整的两轮中各生成 4 个角色局部效果。结束时均回到 idle，角色自动转向与交互提示重新启用。角色上未发现测试命名的残留 IK 或特效。这项检查没有统计所有 Lua 连接。
- 两手都采用包围盒内侧估算掌面。误差衡量解算器与目标的对齐，不能证明手掌皮肤表面无穿插。手速、落脚、其他体型与多人抢占未纳入此轮验收。实拍第一列为入场，后两列为客户端指定机位。峰值图可见粒子，回调时刻不等于首个可见像素时刻。
- 这轮把入口三根灯柱移出取景范围，降低了晶石灯光和辉光，放宽自动走近结束判定。初次试玩还出现一次在靠近阶段重生的取消，该轮未用作揭示后重生的证据，已单独重测。
- 另一工作树的连续截图约在 22:34 停下。检查 `auto-rework/out/exam20/logs/next_x20.log` 中的连接错误，确认我关闭第一次独立试玩后留下的 Studio 空首页仍在 MCP 列表中。旧客户端因此拒绝选场景，`exam_x20` 的 `auto next` 重试后中断。22:38 只读检查时仍为第 1 轮，没有该条目的返工账本行。已恢复为原测试副本唯一可见，本工作树的选择逻辑排除了无场景的空首页，仍拒绝在多个打开的场景间猜选。

## 2026-12-22 22:39 · 交付与复测

**本地试玩**　用 Studio 打开 [GeodeLab.rbxlx](../out/frontier-release/geode/GeodeLab.rbxlx)，点击 Play，角色出生后按 E。开合过程中可以走开取消，结束后可再次按 E。场景固定演示稀有庆祝，没有发放物品、付费、存档或发布操作。

![从入场到触碰再到庆祝](research/evidence/geode-cycle.png)

**从干净仓库重建**　在仓库根目录运行下列命令。默认使用右手，换手可加 `--hand Left`。默认使用水元素，复制并调整 [geode.json](../library/props/geode.json) 中的 element，传入副本路径即可改色。生成物位于本机忽略目录 `out/geode/`，无需上传动画。完整体验需打开场景文件，它同时包含场景脚本、客户端和服务器。

```sh
PYTHONPATH=src python3 -m animgen geode
```

**自动回归**　在没有并行 Studio 任务时，将生成的 `out/geode/GeodeLab.rbxlx` 打开至编辑模式，再执行以下命令。测试会自己开始和结束单人 Play，模拟按键、移走及重生测试角色。切勿在其他任务依赖未指定场景名的 Studio 时另外打开测试窗口。纯离线构建不受此限制。

```sh
PYTHONPATH=src python3 scripts/check_geode_play.py --out out/geode/play
```

检查 `play/play.json` 和同目录三张截图。当前实验要求完整轮次至少两个接触采样，最大位置误差不超过 0.10 stud，滑移不超过 0.06 stud，最大法向偏角不超过 15°，每个 marker 恰好一次且在一帧以内。这些为试验阈值。工具的主要实现见 [打包](../src/animgen/geode_place.py)、[交互状态机](../studio/src/Geode.luau)、[本地动作与测量](../studio/src/GeodeClient.luau) 和 [舞台](../studio/src/GeodeStage.luau)。

**校验结果**　Blender 自带 Python 3.13 执行 111 项单元与回归测试，全部通过。对照 Studio 运行过的文件和离线重建的交付文件，GeodeClient、GeodeDemo、GeodeStage 三份脚本逐字相同。测试只覆盖这台电脑上的一名 R15 玩家。下一项值得验证的是体型差异和多人同时操作。

## 2026-12-22 22:44 · P0 局部编辑

- 确认另一工作树的 exam_x20 已在第 2 轮，保持原进程和结果不动。此轮继续用当前工作树的直拳开发样本，避免启动第二个 Studio 实例。
- 对明确给定的手部目标和脚部接触区间，采用两骨 IK。编辑窗、目标保持窗、可改关节分别声明。复核段外逐帧一致性、足底高度、端部朝向、动作硬指标以及目标误差，保留父候选供回退。

## 2026-12-22 22:46 · 默认骨架初测

- 直拳 seg11 第一个候选的左脚在 14–18 帧累计水平移动 0.06352 stud，使用 10–22 帧作为编辑窗，固定水平位置后接近零，保留每帧脚底高度。另用 21–39 帧作独立试验，要求右手中心在 30–31 帧到达 (0.35, 1.25, -2.45) stud。
- 目前只证明默认 R15 关节偏移下的几何关系。下一步用 Studio 实测各体型并列出不同结果。所有帧号从 0 开始，坐标以 HumanoidRootPart 为原点。

## 2026-12-22 22:47 · 实测发现体型差异

同一版锁脚旋转在 Block 上把保持段的脚中心水平路程从 0.06559 降到 0.00916 stud，但 Masculine 从 0.03768 增至 0.05970，Feminine 从 0.02500 增至 0.07560。右手目标偏差三种体型都减小，仍离目标 0.128–0.916 stud。默认骨架的通过结论不能当成跨体型通过。回读三种体型的 Attachment 偏移，确认肢段长度和踝关节偏移不同。下一步把共享版对照结果保留，按每种体型的实际关节变换分别计算和复测。

## 2026-12-22 22:50 · 分体型复测

- 使用实测的关节中心、绑定偏移和旋转，分别生成三份修正版，送回 Studio 重新读取。修正后 Masculine、Feminine、Block 的左脚保持段水平路程分别为 0.000528、0.000342、0.000373 stud。
- 固定目标实验保留为失败用例。Masculine 的最大关节改变量为 49.93°，超过本试验设置的 35°。Feminine 和 Block 存在不可达帧。该命令返回 1，报告区分默认骨架与体型复测结论。
- 新增独立的相对目标试验。在第 30 帧以各自的原始右手中心为基准，向下 0.10、向后 0.04 stud。三种体型的目标误差均小于 0.0002 stud。该结果只验证相对位置，不能替代固定目标。

## 2026-12-22 22:52 · 局部编辑交付

**先看实测。** 每份复核页可切换体型和投影方向，并逐帧查看相对目标的轨迹。三项实验都从同一个原始候选出发，彼此没有叠加。页面画的是几何测量，未评审动画观感。

| 实验 | Studio 结果 | 复核与原始数字 |
| --- | --- | --- |
| 左脚 14–18 帧保持水平位置 | 三种体型通过。直接共用一套旋转会让两个体型退步 | [交互图](research/evidence/edit-plant.html) · [JSON](research/evidence/edit-plant.json) |
| 第 30 帧按原始姿势偏移右手 | 三种体型通过。目标以各体型原始手中心为基准 | [交互图](research/evidence/edit-offset.html) · [JSON](research/evidence/edit-offset.json) |
| 第 30–31 帧右手到达同一个固定位置 | 默认骨架通过，体型实测均未通过，不产生可用的体型版本 | [交互图](research/evidence/edit-absolute.html) · [JSON](research/evidence/edit-absolute.json) |

### 怎样试用

已有该候选和 preview.json 的目录可以直接运行下列命令。这里使用默认的 out/。本机开发用的是独立配置 `--config out/frontier-check/events_v2.toml`，把它放在 edit 前。若需重建父候选，运行前文的直拳预览步骤，保持 seed 0。

```sh
export PYTHONPATH=src
clip=ms_punch_straight_seg11
parent=ms_punch_straight_seg11_r0_c0
python3 -m animgen edit "$clip" "$parent" --op plant --joint LeftFoot --window 10 22 --hold 14 18
python3 -m animgen edit "$clip" "$parent" --op reach --joint RightHand --window 25 35 --hold 30 30 --offset 0 -0.10 0.04
python3 -m animgen edit "$clip" "$parent" --op reach --joint RightHand --window 21 39 --hold 30 31 --target 0.35 1.25 -2.45
```

- 默认只读本地候选，结果进 `edits/<新标识>/report.json` 和同名 HTML，通过时把新版本写入 candidates 供后续使用。源候选、preview、排名和已选动作保持原样。未自动接入 autofix。
- 追加 `--studio` 时需指定打开的未发布空测试副本名称，使用仓库测试 rig。它在 Edit 中创建和清理临时克隆，测量原版、共享修正和按体型重算的修正。输出 `studio.json`、`studio.html` 和 `bodies/` 下的独立版本。按返回的 variants 路径取对应文件。存在不通过的体型时整体返回 1，即使默认骨架通过也一样。离线与实测分开保存。
- [解算器](../src/animgen/tools/local_edit.py) 只改同一条肢体的三个关节，编辑窗首尾固定，在保持窗两侧平滑渐变。plant 要求显式指定近地帧，保留原高度和脚的朝向，度量脚中心在 HRP 坐标系 XZ 平面走过的总路程。reach 测量手中心与目标的三维距离，--offset 以保持窗第一帧为基准，--target 指定固定 HRP 坐标。不会自动缩短目标或改动骨长。
- [回读与验收](../src/animgen/edits.py) 使用 [Studio 临时角色](../studio/src/MeasureEdit.luau) 的实际关节变换。当前试验限制为单关节改动最多 35°、体型复测最大目标误差 0.005 stud、朝向变化 0.1°、脚中心高度变化 0.001 stud。只支持绑定轴与默认 R15 约定相同的角色。脚底与环境的实际碰撞、手心接触、物理播放和审美仍需另测。
- 本机从磁盘重读六个体型文件，对照父候选哈希和保存范围。三份 HTML 使用 Node 模拟 DOM 验证了 201 种帧与投影组合，尚未做浏览器像素比较。

22:53 全套回归已完成，Blender 自带 Python 3.13 运行 116 项测试，全部通过。本文的本地链接与 `git diff --check` 检查通过。

## 2026-12-22 22:57 · 接入节奏和出手修复

复查了直拳 seg11 的第一条缓存动作。右手相对骨盆的前伸在第 30 帧达到 2.436 stud，准备阶段的全片手速峰不能代表出手力度。本轮以指定帧段内沿前方的两帧平均速度为参考，分别测试移动关键姿势和保持关键姿势时刻的加速。计划沿用 reviews.json、autofix 和重新评审流程，使用本地样本和模拟客户端，不占用 Studio。

## 2026-12-22 23:00 · 首次配对结果

- 在 seg11、seed 0、c0 上单独指定第 30 帧提前到第 27 帧，以及保持到位时间的提速。两次均通过离线硬检查，提速版右手前送峰值从 9.6326 到 12.3580 stud/s。扩大到四组缓存直拳，逐个验证源动作帧、边界和失败原因。
- 已把标签格式写进评审任务与 animgen-critic 技能并运行同步脚本。旧的无参数 timing_off 沿用淘汰规则，不能猜出手时间。已有特效只生成候选专属草稿，仍需特效评审核对按秒描述的参数。

## 2026-12-22 23:02 · 配对复查与脚滑

48 条缓存中有 1 条原动作关节翻转，余下 47 条分开测试两种操作。最初单曲线提前 3 帧通过 33 条，提速通过 45 条。将原接触区间映射到新时间轴并限制脚部水平累计路程增量后，分别降至 25 和 44 条。保持限制及目标帧不变，允许把加速区间稍微前移或后移，额外挽回 12 条提前动作。以上均为开发样本离线复算。

## 2026-12-22 23:03 · 评审驱动的局部变速

[工具实现](../src/animgen/tools/tempo.py) · [路由](../src/animgen/tools/autofix.py) · [离线复算](../scripts/check_tempo.py) · [逐条结果](research/evidence/tempo.json) · [自动测试](../tests/test_tempo.py)

以 seg9 至 seg12 的右手直拳缓存为开发集，每组 seed 0、1 各 6 条。seg10_r1_c2 原本就有关节翻转，排除后分别对 47 条原版做两次独立修改。脚本用第 18–38 帧内右手相对骨盆沿 HRP 前方的最大伸出距离确定事件，固定编辑窗口为第 18–42 帧。真实工作中由评审给出事件。

| 操作 | 通过并送复评 | 未通过 |
| --- | --- | --- |
| 提前 3 帧（30 fps 下提前 0.1 秒） | 37/47，保持事件姿势。首条曲线通过 25 条，两条备选曲线分别多通过 11、1 条 | 10 条，三种时间曲线均触发关节翻转或脚滑检查 |
| 原到位帧不动，加快向前出拳 | 44/47，通过者前送峰值增幅中位数约 31% | 3 条，较小改动提速不足，较大改动引发翻转或脚滑 |

![同一条直拳提前到位与保持到位帧加速的两组曲线](research/evidence/tempo.svg)

- 图中 seg11_r0_c0 的两次调整各自保留前伸 2.4362 stud 的原姿势。提速版在出手段的前送速度峰值由 9.6326 升到 12.3580 stud/s。按两帧位移除以时间计算，只测前向分量。没有测碰撞冲量，也没有证明观看者更偏爱新版。
- 用下面两条标签之一写入对应候选的 `reviews.json` 的 `tags` 数组。帧号从 0 开始。示例只适用于图中的动作，左右手均可指定。

```json
{"tag":"timing_off","frames":[18,42],"event":30,"to":27}
```

```json
{"tag":"weak_strike","frames":[18,42],"event":30,"joint":"RightHand"}
```

- 常规流程先 `animgen rank <clip>`，再 `animgen autofix <clip>`。auto 流程只需写评审，由 `animgen auto next <clip>` 调度。已有分数更高且无问题的版本时，auto 可以跳过修复。没有足够信息、存在多个待处理问题或已经变速过的版本，均不尝试叠加变速。原候选文件保留，被替换或淘汰时从当前评审列表移出。查看 `autofix.json` 的各次尝试和拒绝原因。
- 保持总帧数、帧率、窗口外和窗口首尾各两帧。根位移线性插值，旋转采用四元数球面插值。源时间每帧前进 0.4–1.8 帧。提速尝试 4 档，选通过检查且前送峰值提升在 5%–50% 内的最快版本。原接触区间映射后，每段脚中心水平累计路程最多多出 0.01 stud。这些是开发阈值。
- 分段、源约束、接触帧随候选映射。已有明确绑定到父版的特效计划时，另写 `vfx_drafts/<新候选>.json`，映射 marker 和程序化窗口帧号。保留原计划，按秒写的参数需单独复核。固定关键帧或内嵌特效的 spec 暂不支持。通过者按事件取样，重新看图后才能打分。
- 复算命令如下，仅使用缓存。这个开发集也用于调节工具，不能用其通过率估计未见动作的效果。此次使用模拟客户端验证评审流程，未在 Studio 实播这些变速版。

```sh
PYTHONPATH=src python3 scripts/check_tempo.py --svg out/tempo.svg >out/tempo.json
```

23:04 全套 124 项测试通过，其中本轮新增 8 项。两次复算逐条结果一致。已核对 SVG 四条折线的 100 个坐标、三个峰值帧和文档本地链接，`git diff --check` 通过。

## 2026-12-22 23:06 · 战斗试玩启动

选择原创单人关卡 Emberfall，在新建的本地空场景里测试。场景与造型、服务端战斗、界面与特效分三路并行开发。主流程负责动作复用、武器、组装、按键回放和证据采集。验收覆盖进入、移动、追击与受击、三种技能、冷却拒绝、掉落与结算、重开。服务端状态和客户端动画分别测量。

## 2026-12-22 23:09 · 第一版组装

完成 EmberfallLab.rbxlx 首次打包，场景为沉没的星盘神殿，敌人为 Cinder Warden。Q、F、X 分别读取库中选定的双手施法、上勾拳和举手聚能候选。服务器独立判断范围、冷却和伤害，客户端用原动作的 release 或 peak 标记测量命中同步。护臂按 R15 前臂尺寸装配。下一步用 Studio 的客户端按键接口验证。

## 2026-12-22 23:13 · 首轮真实按键试玩

- 初版 6f3fd8693ecf6e84 已在未发布测试场景实跑两次，完成移动、被击、三种技能、冷却拒绝、拾取、重复领取拒绝、重开。首轮记录到计划外位移，第二次加测移动方向和速度后未复现，施法阶段 z 保持 6.8，重开回到出生点。下一轮把意外位移列为检查项。
- 实拍发现默认聊天框遮住标题，近身时玩家头部挡住敌方核心。第二版准备关闭本地试玩的聊天界面，调整镜头，在近战时切到斜侧方。对照完成前保留初版及其录像。

## 2026-12-22 23:15 · 第二轮对照

第二版 f0890612904b3c46 跑完了完整扩展用例。角色走出红圈后无伤，远距离 F 挥空，战败后按 R 可以重生。斜侧镜头让双方轮廓分离。客户端读到 CoreGui.Chat 已关闭，实拍左上角仍被挡。检查发现旧聊天界面是独立的 PlayerGui.Chat，第三版在本地单人演示隐藏这一层，验收也加入旧节点和 HUD 数值检查。初版和第二版各保留原始生成文件 initial.rbxlx。

## 2026-12-22 23:18 · Emberfall 单人样例和验收结果

**本机试玩**　[已测试的本地场景](../out/emberfall-final/EmberfallLab.rbxlx) · [战斗录像](../out/emberfall-final/play/20261222-231554-a970830d35230ad3/play.mp4) · [可切换 12 个检查点的报告](../out/emberfall-final/play/20261222-231554-a970830d35230ad3/index.html)

**随源码保存的证据**　[实测摘要](research/evidence/trial.json) · [首版遮挡](research/evidence/trial-before.png) · [开场](research/evidence/trial-ready.png) · [近战](research/evidence/trial-cast-F.png) · [结算](research/evidence/trial-won.png)

在本地 Studio 点击 Play 后生成场景。按 Enter 开战，WASD 移动并躲开红圈，角色自动朝向守卫。击败敌人后走近晶石，按 E 领取，按 R 重开。奖励只在本轮显示。键盘操作和英文 HUD 目前仅在单人 R15 测试中验收。

| 技能 | 范围 / stud | 伤害 | 冷却 / 秒 | 复用的动作与源帧 | 动画标记减去客户端收到命中的时刻 |
| --- | ---: | ---: | ---: | --- | ---: |
| Q · Sun Lance | 26 | 22 | 2.0 | batch1_fireball_cast_r0_c1 第 33 帧 | −16.45 ms |
| F · Rift Cleave | 10 | 34 | 2.6 | auto2_fire_uppercut_r2_c2 第 29 帧 | +17.29 ms |
| X · Starfall | 14 | 48 | 5.0 | mvp4_aura_power_showcase_r1_c2 第 27 帧 | +0.68 ms |

- 最终构建 `a970830d35230ad3` 在未发布的本地场景完成三轮测试。第一轮前进、引敌、原地受击、依次释放三招，守卫 HP 依次为 100、78、44、0。最后一击按剩余血量结算。重复 Q 没有绕过冷却，重复 E 也只获得 1 颗晶石。重开时角色回到出生点、恢复 100 HP。第二轮远距离 F 挥空，按住 D 躲开落点，保持满血。第三轮静止承受 7 次攻击，战败后按 R 触发重生。录像只覆盖主战斗和结算，扩展场景见报告和 JSON。
- 从第三版一次失败的记录中确认，脚本首个按键之前已有非零移动方向，持续位移使近战构图检查失败。输入来源没有确认。加上初始位置、移动方向和静止检查后，最终一轮从预警到拾取的坐标稳定。仅限当前样例，无法据此断言其他镜头与设备没有遮挡。三次命中时间差测的是本地客户端收到事件和播放标记的差值，不能推算线上延迟。
- [组装器](../src/animgen/trial.py) 复用本地动作，按命中时间调整播放速率。[服务器](../studio/src/TrialServer.luau) 判定范围、时序和掉落。[客户端](../studio/src/TrialClient.luau) 生成护臂、镜头和角色动作。[关卡](../studio/src/TrialStage.luau)、[模型](../studio/src/TrialArt.luau)、[界面](../studio/src/TrialHud.luau)、[特效](../studio/src/TrialFx.luau) 独立维护。技能数值和配色在 [TrialConfig](../studio/src/TrialConfig.luau) 中。
- [试玩器](../src/animgen/playtest.py) 可复用本地文件校验、按键、条件等待、失败截帧、录像和清理。[关卡测试](../scripts/check_trial_play.py) 定义角色和界面探针、固定按键路径及阈值。[报告](../src/animgen/play_report.py) 按状态采样时刻列出输入，实际截图略晚。按键和验收脚本可重复运行，画面审阅与改稿仍由 agent 完成。

### 复跑

先运行构建。使用本地缓存，无需生成服务或发布动画。out/ 为本机生成目录，跨机器应重新构建。

```sh
PYTHONPATH=src python3 -m animgen trial
```

在 Studio 仅打开一个同名的本地 `out/emberfall/EmberfallLab.rbxlx`，保持 Edit 状态，启用 Studio MCP。已有本轮的 `out/emberfall-final/` 副本时，可直接在下一条命令末尾附加 `--out out/emberfall-final`。避免在测试运行时另行控制测试角色。

```sh
PYTHONPATH=src python3 scripts/check_trial_play.py --video --extended
```

每次运行保留独立目录，包含 play.json、各阶段 PNG 和 index.html。加 --video 时额外保存录像及帧时间。测试通过内置按键接口驱动角色，读状态时不写入血量、背包或位置。若构建文件、场景标识、PlaceId、云端状态或运行模式不符则中止。

23:18 全套 129 项测试通过。对照重新构建的场景，文件哈希一致。已检查报告的 12 个视图、键盘循环切换和资源链接，录像为 1776 × 1152、327 帧、10.865 秒。进度文档本地链接和 git diff --check 均通过。

## 2026-12-22 23:20 · Emberfall 造型升级

以 a970830d35230ad3 的开场、近战和结算实拍为基线。场景、守卫与掉落、玩家装备并行制作。计划将切角板、圆弧、晶体、装备装配和配色抽成公共模块。保留原战斗数值、角色动作、拾取和重开用例，增加几何预算、挂接和碰撞检查。本轮试验预算为场景 1500、守卫 200、掉落 65、玩家装备 125 个 BasePart。

## 2026-12-22 23:51 · 首次装配和回读

Studio 中对单位楔块四角做射线检查。WedgePart 的高边朝局部 +Z，CornerWedgePart 的高点在 +X、−Z。FormKit 依据实测方向拼接切角板和晶体。加入 eclipse、moonrise 两种配色，由构建器生成只读 FormStyle。新场景已成功载入，首轮脚本只记录了 Enter 与 W，但等待预警时出现额外 Q、F 和持续位移，按失败保留。增加独立模型检视脚本和多角度拍照，便于区分造型与输入问题。

## 2026-12-22 23:54 · 第一轮模型检视及修正

第一版实测守卫 187 个零件，装备 118 个零件、12 个身体挂点，场景 1310 个零件。近景发现腕部露白，且正面腿甲覆盖不足，随后加宽护臂并补制前侧腿甲。场景调整远景雾色、树冠和瀑布反光。修订版 196bfc1c30f60e61 已完成一轮真实战斗、挥空、躲避、战败和重生。继续检查新装配的零件预算、掉落高度和可编辑文件导出。

## 2026-12-22 23:57 · 可编辑资产与实测交付

[新旧画面对照与特写](research/evidence/emberfall.html) · [实测摘要](research/evidence/forge.json) · [战斗截图](research/evidence/forge-cast-F.png) · [守卫特写](research/evidence/forge-warden.png)

本机交付目录为 `out/emberfall-forge/`，构建号 `196bfc1c30f60e61`。当前 Studio 已打开这个本地副本并结束了 Play。需要试玩时点击 Play，进场按 Enter。其余键位与原版相同。

- [Studio 测试文件](../out/emberfall-forge/EmberfallLab.rbxlx) · [战斗录像](../out/emberfall-forge/play/20261222-235416-196bfc1c30f60e61/play.mp4) · [12 个回放检查点](../out/emberfall-forge/play/20261222-235416-196bfc1c30f60e61/index.html)
- [模型包](../out/emberfall-forge/Emberfall-3D.zip) · [Blender 工程](../out/emberfall-forge/models/Emberfall.blend) · [守卫](../out/emberfall-forge/models/Warden.glb) · [战装](../out/emberfall-forge/models/Armor.glb) · [晶石](../out/emberfall-forge/models/SunShard.glb)

[FormKit](../studio/src/FormKit.luau) 在模型坐标或单个身体部件的局部坐标中创建零件，提供圆盘、连杆、弧段、切角板和晶体。用 [配色表](../library/props/emberfall_styles.json) 的 metal、trim、glow、ember 四个颜色控制主材质和发光层。eclipse 是实测版，moonrise 已检查可构建、动作引用不变，尚未进 Studio 检查观感。场景中的树叶和建筑等辅助色单独指定。

| 模型 | Studio 实测 BasePart / 试验上限 | 检查结果 | GLB 网格数 / 三角面数 |
| --- | --- | --- | --- |
| [玩家装备](../studio/src/TrialGear.luau) | 124 / 125 | 12 个身体挂点，124 个有效焊接。重生后数量一致 | 124 / 2736 |
| [守卫](../studio/src/TrialArt.luau) | 187 / 200 | 无碰撞，站立检查时悬空 | 186 / 7044 |
| 晶石 | 56 / 65 | 无碰撞，拾取前检查时包围盒底离地约 0.156 stud | 55 / 804 |
| [星盘神殿](../studio/src/TrialStage.luau) | 1406 / 1500 | 仅地板和 32 面边界参与碰撞 | 由 Studio 脚本在 Play 时生成 |

- [实拍工具](../scripts/check_trial_art.py) 在单独的本地 Play 中隐藏 HUD 并固定镜头。[零件回读](../studio/src/TrialExport.luau) 仅提取本次制作的装备、守卫和晶石。两个透明定位件不导出。Blender 保留 365 个独立网格，装备按身体挂点分组，静态快照不包含玩家身体、头发、动画骨架或技能特效。圆柱和球使用多边形近似，材质按颜色、金属和发光类别转换。GLB 回读与 Blender 工程的包围盒最大偏差为 0.00000036 个场景单位。1 stud 对应 1 个场景单位。Blender 写系统缩略图缓存时有权限警告，工程和三份 GLB 均已成功重读。
- 修订版在 Studio 完成两次完整试玩。第二次同时检查[装配属性](../studio/src/TrialInspect.luau)和[预算](../src/animgen/model_check.py)。Q、F、X 的客户端动画标记与收到命中事件的时间差分别为 −16.27、+0.99、+16.54 毫秒。没有核验所有角度的穿插、多人网络或移动端帧率。
- Blender 自带 Python 全套 133 项测试通过。对照页 8 个视图和 9 次滑块位置检查通过。模型包通过 ZIP 完整性检查。out/ 目录不进版本库，跨机器需从源文件复跑。

### 复跑新造型

先构建，再用 Studio 打开新生成的本地测试文件。已有同名副本时请避免同时打开另一份。使用本机当前已打开的版本时可跳过构建，直接把下面的目录改为 `out/emberfall-forge`。

```sh
export PYTHONPATH=src
python3 -m animgen trial --style eclipse --out out/my-trial
# 也可单独构建 moonrise 配色
python3 -m animgen trial --style moonrise --out out/my-moonrise
```

进入 Edit 模式并启用 Studio MCP。下面两次检查各自启动和停止本地 Play。第二条命令打印模型检视报告路径，models.json 就在同一目录。

```sh
python3 scripts/check_trial_play.py --out out/my-trial --models --extended --video
python3 scripts/check_trial_art.py --out out/my-trial
```

运行 [Blender 转换脚本](../scripts/trial_blender.py)，参数为回读文件和导出目录。本机使用 Blender 5.3.1。

```sh
/Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup --python-exit-code 1 \
  -P scripts/trial_blender.py -- \
  out/emberfall-forge/play/20261222-235406-196bfc1c30f60e61/models.json out/emberfall-forge/models
```

## 2026-12-23 00:21 · 参数化 Mesh 试验启动

上一版 Blender 工程来自 Studio 零件回读。这次从截面和曲线直接建模，做一件 Emberfall 日蚀长杖和一件换形变体。沿用试玩配色，握点设在原点，保留造型源文件，另导出能重新导入并检查的 GLB。先验证 Blender 内的造型、材质和网格数据，单独记录游戏内尚未验证的部分。

## 2026-12-23 00:24 · 首次 GLB 回读

Solstice 第一轮无渲染构建通过。63 个可见源物件中有 13 条曲线。布尔开孔、倒角和曲线求值后合并成 8,992 个三角面。Blender 5.3.1 重新导入 GLB 后，材质名称、包围盒、握点和施法点一致。首轮 UV 三角形面积之和只有 0.234，接着优化排布，并检查预览中的轮廓和反光。

## 2026-12-23 00:25 · 检视与修正

第一张特写的左上角有一条硬边，侧刃贴着主刃。已拉开背景和轮廓光的距离、展开侧刃，加密主刃截面。新增 UV 重叠检测后，一次试验检出 184 个重叠面，改用 39° 展开、统一岛比例再排布，两个样例都通过。预览改为从文件重新导入 GLB 渲染。材质核对增加底色、金属度、粗糙度和自发光。

## 2026-12-23 00:28 · 长杖 Mesh 交付

已接入 `animgen mesh`，详见[参数、特写与复跑说明](emberfall-mesh.md)。[两套本地资产包](../out/mesh/Emberfall-Staffs.zip)共 12 个文件，已检查 ZIP 完整性。每套含 Blender 工程、GLB、配方、回读报告、全身图和杖头特写。

| 样例 | 三角面 / 自定预算 | UV 面积之和 | 验收 |
| --- | --- | --- | --- |
| [Solstice](../out/mesh/Solstice-eclipse/report.json) | 9,712 / 12,000 | 0.31766 | 0 重叠面、0 退化面，GLB 回读一致 |
| [Vesper](../out/mesh/Vesper-moonrise/report.json) | 9,536 / 12,000 | 0.35673 | 0 重叠面、0 退化面，GLB 回读一致 |

两份工程在 Blender 5.3.1 中重新打开，确认可见源件、13 条曲线、布尔切刀引用、两个挂点、带 UV 的隐藏导出副本均在。两次独立构建 Solstice 的 GLB 和报告逐字节一致。[全量测试](../out/frontier-check/tests-mesh.txt)开启 ANIMGEN_TEST_BLENDER=1 后 138 项通过，包含超预算拒绝和已有工程保护。

本轮完成长杖这一类道具的参数化流程。材质使用 PBR 参数，未烘焙纹理。两版预览均来自 Blender 回读，尚未验证 Studio 中的比例、材质还原和 R15 实际持握。下一步应优先检查施法时的握点、杖头轨迹及与角色、护甲的穿插。

## 2026-12-23 00:28 · 留给后续模型的能力清单

用新任务能否复用来判断工具的价值。样例用来复现问题、比较修改和保留回归用例。下面列出接手模型可以直接调用或继续拆分的入口。

| 能力 | 当前入口 | 迁移边界 |
| --- | --- | --- |
| 找到动作关键帧、核对播放时间 | [事件取样](../src/animgen/tools/evidence.py)，`animgen preview --sampling events` | 可在 R15 候选上使用。前伸峰值不能单独证明打中了目标 |
| 局部改手脚、节奏，检查未指定的部分 | [局部编辑](../src/animgen/tools/local_edit.py)、[节奏](../src/animgen/tools/tempo.py) | 可复用求解与检查。不同体型仍需分别验证可达性 |
| 零件装配和网格加工 | [FormKit](../studio/src/FormKit.luau)、[造型函数](../scripts/staff.py)、[网格导出与检查](../scripts/mesh_blender.py) | 装配已用于多件装备。网格入口仍绑定长杖，两个配方只验证了同类变体 |
| 操作游戏、读取状态、留存失败证据 | [Playback](../src/animgen/playtest.py)、[晶石台测试](../scripts/check_geode_play.py)、[战斗测试](../scripts/check_trial_play.py) | 可复用按键、等待、截图、报告。新玩法需提供状态读取和通过条件 |

**建议的下一次迁移试验，尚未实施。** 让独立会话只看工具说明，给一种未做过的道具建模并按要求改稿，例如给宝箱改盖子弧度，同时保持铰链位置和箱体尺寸。先记录裸用 Blender 的基线，再用同模型、同预算和相同验收条件对比。允许写新造型，记录是否还需改动导出、预览或验收代码。留存失败样例、改稿前后证据和人工修复时间。衡量方式沿用[研究报告第 7 节](research/2026-12-22-frontier-game-production-experiments.md)。单元测试通过、同类配方数量和整套工具带来的生产效率提升分别计量。

## 2026-12-23 10:56 · 通用工具与独立评测启动

把新道具对长杖的依赖拆开。建模配方定义具名部件、材质、挂点和预算，Blender 负责导出和预览。评测从提交的 GLB 独立读取几何，分别检查指定部件和受保护部件。先用两道公开题验证工具与评分器，再支持同一模型同等预算的配对记录。公开题的通过率只说明工具能否完成这些指定操作。

## 2026-12-23 11:00 · 具名部件与局部改稿

公共造型函数迁至 scripts/mesh_ops.py，保留原长杖配方。装配支持长方体、旋转体、截面拉伸、沿路径扫掠、曲线、布尔减法和倒角。第一轮实测两份宝箱与两份信标 GLB 都通过独立验收。把原版和改稿对调、重复提交任一版本共六次，均被拒绝。改稿缩为单件几何参数补丁，正在重跑带预览的整套流程。

## 2026-12-23 11:03 · 玩法日志与配对统计

`bench trace` 读取已有 Studio 记录，晶石的取消、重生与复位通过 18 条断言，战斗的拾取、重开、闪避与战败通过 26 条。战斗规则也在另一份带嵌套 state 的原始记录上复查通过。没有新开 Studio。新增配对登记检查，保留失败、超时与缺失项。可选 --verify-mesh 会对登记为通过的记录重新读取 GLB。

## 2026-12-23 11:07 · 兼容性与迁移复核

- [工具说明](game-toolkit.md)覆盖数据格式、失败诊断、独立评分和复跑。[配对实验](paired-benchmark.md)列出对照组、预算和缺失值规则。后续模型可从 AGENTS.md 找到入口。
- 公开样例回归 2/2 通过，6 组错误对照全部拒绝。宝箱 9 件、684 个三角面，盖高从 0.50 改成 0.75。信标 10 件、928 个三角面，顶罩宽从 1.20 改成 1.60。已检查两张改稿预览。四份最终 GLB 与渲染时的文件逐字节相同。
- 比对预先保存的日蚀长杖发现，改造后 UV 面积从 0.31766 降至 0.22421。恢复 UV 选择同步，装配逐件使用 Smart Project，合并图集额外排布。日蚀 GLB 与改造前逐字节一致，已加入覆盖率回归测试。
- 独立目录首轮跳过一项依赖本机 out 的特效测试。改用仓库已有的同一动作、种子和候选序号重建测试输入，不依赖本机预览。
- 本轮覆盖几何改稿、脚本可复用性与旧日志复核。未在独立的模型会话之间完成正式 A/B 实验，不据此计算生产效率倍率。

## 2026-12-23 11:08 · 干净目录验证完成

从 Git 暂存区导出独立目录，以 Blender 5.3.1 自带的 Python 3.13 开启 ANIMGEN_TEST_BLENDER=1 复跑全套测试。157 项全部通过，未跳过。原有特效测试不再需要 out 中的候选。未提交生成的游戏工程、原始动作素材或本地测试缓存。
