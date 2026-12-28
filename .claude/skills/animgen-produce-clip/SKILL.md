---
name: animgen-produce-clip
description: 分步手动做动作，以及换用 Kimodo 或 Mixamo 时怎么写 motion spec：出候选、质检、截帧、排序、局部修复、选定的各步细节。用户点名用 Kimodo、要手动跑某一步，或 animgen-rework-planner 写 spec 时使用。平常“做一个……的动作”用 animgen-auto。
---

# 分步做动作（手动流程，Kimodo / Mixamo 写法）

> **默认生成方式是动作程序**（`router_hint: "program"`），写法见 `animgen-program` skill。下面第 1 步讲的是 Mixamo 和 Kimodo 的 spec，只在换用它们时看。
> 全自动（一句话进、成品出，中间不用人跑命令、不用人挑）走 `animgen-auto` skill（`animgen auto start/next/status`）；本文件是各步的细节和手动做法。

你就是这条流水线里的策划、编排者和评审。**系统的输入只有一句话**（Max 2026-12-20）：不要让人写 JSON、挑姿势或填参数，spec 和 variants 都由你从这句话推出来，把原句记在 spec 的 `request` 字段。**不要调用任何大模型 API**，判断都由你自己做；
重复、确定的工作交给 `animgen` 命令（在仓库根目录运行；没装成命令时用 `PYTHONPATH=src python3 -m animgen ...`）。

## 0. 开工前
- `animgen check`：Blender 要是 ✓，再看截帧用的是 Studio 还是离线渲染。用 Mixamo 时动作库也要是 ✓。
  用 Studio 时必须开着一个**未发布的空 place**，命令会拒绝其他 place。不要打开、修改或发布游戏的正式 place。
- 要用的项没有 ✓ 时先告诉人，不要绕过。

## 1. 写 spec（策划）
1. `animgen context "<需求>"`，看相似 spec、rubric 类别、姿势库和动作库里有什么。
2. 写 `library/specs/<clip>.json`。字段见 `src/animgen/datatypes.py` 的 `MotionSpec`，要点：
   - 骨架固定 R15；时长用 `fps` 和 `frames`；单段最长 10 秒。
   - `router_hint` 写生成器名：`mixamo`（检索现成动作）或 `kimodo`（3090 PC 上的生成模型，适合要指定姿势的动作）。
   - `mixamo`：`text` 同时写中文描述和英文关键词，检索靠英文词匹配文件名和 `library/mixamo_raw/tags.json`。
   - `kimodo`：另写 `kimodo` 字段：`prompt`（英文，一两句写清动作和节奏）、`duration`（秒，和 frames/fps 一致）、
     `keyposes`（姿势约束：`[{"frame": 40, "pose": "power_v"}]`，姿势名见 `scripts/kimodo_tools.py` 的 `POSES`，
     也可以直接写 `{SOMA 骨骼: [左, 上, 前]}` 朝向）。起止帧放 `idle`，高潮帧放目标姿势，节奏会跟着约束走。
     例子：`library/specs/mvp4_aura_power_showcase.json`。
     **prompt 别写 fist、chin 这类词**：Kimodo 看到它们常生成双手抱头、捂脸的动作（batch1 直拳、auto2 上勾拳都踩过）。出拳类改写成手臂的轨迹和方向，例如 “drives the right arm up from the hip in a short rising arc, ending above the shoulder” 代替 “uppercut to the chin with the fist”；需要握拳时只写 “closed hand”。
   - **多段描述时间轴**（`kimodo.segments`，2026-12-21 起）：有明确先后节奏的动作（出招、连招、蓄力后释放、起跳落地）
     **由你把这句话拆成 2–4 段**，人不用写分段。每段 `{"label", "duration", "prompt"}`，例如直拳拆成
     windup 0.5 秒（抬手、重心后移）→ strike 0.8 秒（手臂沿直线打出、急停）→ recover 0.7 秒（收回、站好）。规则：
     - 每段 prompt 是完整的一句英文，只写这一段身体在做什么，不写“然后”；各段主语一致（都写 A person）。
     - 从第 2 段起，每段前 5 帧被用来接上一段的末尾（Kimodo 的过渡约束），这几帧基本不动。所以**出手段要 0.7–0.9 秒**，
       不能按真实出拳时长写 0.4 秒：2026-12-22 实测出手段 0.4–0.5 秒时一半以上候选的手速峰落在蓄力段，出手段几乎不动；
       拉长到 0.8–0.9 秒后上勾拳 83% 的峰落在出手段。蓄力 0.5–0.6 秒，收招 0.7–1.0 秒，任何一段不短于 0.3 秒。
     - 各段时长加起来等于 `frames / fps`（`animgen` 会检查），总长不超过 10 秒。写了 segments 就不用写 `prompt`/`duration`。
     - `keyposes` 的帧号是整段的全局帧号。出招类除了第 0 帧 idle，可以在出手段放一帧出招姿势（比如手臂打直），
       在收招段放一帧双手胸前的护架：2026-12-22 直拳实测护架约束让收招双手停在脸前从 4/12 降到 0/12。
       例子：`library/specs/ms_punch_straight_seg4.json`。
   - **收尾处理默认都开**，一般不用写：
     - `conform.clear_arms`：逐帧把插进头、胸、地面的手臂绕肩转开。贴着身体才对的动作（比如叉腰）误伤时写 `false`。
     - `conform.soften_arms`：`[[起, 止]]` 帧段里手臂做宽平滑。收势段手突然挪一下（评审报 `jitter`，出手段之外）时用，不要盖住出手。
     - `force`：右手单次直拳、上勾拳自动套力度层（顶替原候选）；目标点写的斜劈不套（2026-12-22 盲评套了更差）。
       不要就写 `{"mode": "off"}`；要指定就写 `{"preset": "straight_right", "mode": "both"}`，`both` 是两版都送评审。
     - `conform.loop.stretch`：待机循环嫌快就放慢几倍再找周期，比如 1.5。
     - 不要在 prompt 里写转胯、拧身（twist the hips）：实测 Kimodo 会把它当成准备动作，手速峰提前到蓄力段。
     - variant 里可以各自写 `segments`（不同说法、不同段长都算多样性），也可以混一个只写 `prompt` 的一句话 variant。
     - 待机、走跑循环、单一姿态的展示这类没有先后阶段的动作，继续用一句话。
     例子：`library/specs/ms_uppercut_seg2.json`。生成后评审任务里会列出每个候选的分段、手速峰落在哪段，以及双手贴头的帧占比。
   - **kimodo 候选要有差别**：同一句 prompt 加多帧全身约束，出来的候选几乎一样（Max 2026-12-20 反馈）。写 `kimodo.variants`：
     2–3 种说法（你来改写，动作含义不变、措辞和细节不同），约束松紧也错开：一个只约束起始 idle 和高潮帧全身，
     一个高潮帧只约束手（`"mode": "hands"`），一个不加约束只靠文字。每个 variant 自己一个 seed。
     `animgen preview` 会打印“候选差异”：手轨迹平均差低于约 0.3 stud 说明太像，再加说法或放松约束
     （本身手动得少的动作，比如垂头叹气，0.3 左右是正常的）。
   - **关键姿势都要写约束，不只是站立帧**（2026-12-22 全流程验证的结论，见 `proposal.md`）。Kimodo 会把全身约束做到只差 1–3°，
     所以“姿势没做到”基本是 spec 的问题：要么朝向写错，要么跪地、踢腿、腾空、躺倒这类姿势只写在文字里，模型经常不做。
     - 先按“准备 → 发力 → 命中 → 定格 → 收回”列出 4–7 个关键姿势，每个写一帧全身约束。腿也能写（`LeftLeg`、`LeftShin`、`LeftFoot`……），
       所以下蹲、单膝跪地都能约束；写了 `Hips` 就必须写两条腿，写了 `Shin` 就必须写 `Foot`（平放是 `[0, -0.31, 0.95]`）。
       腾空用 `root_dy`（米，跳高 0.5–0.6）；转身用 `"yaw": {"Hips": 度}`（正数向左转）；躺倒把 `Hips`、`Chest` 写成 `[0, 0, -1]`、腿写成朝前，`root_dy` 约 0.17。
       例子：`library/specs/e2e_ground_slam_v3.json`（下蹲、腾空、跪地砸拳）、`e2e_wind_kick_v2.json`（转身踢）、`e2e_knockdown_v2.json`（倒地）。
     - **优先用目标点写 keypose**：用 `"goal"` 代替 `"pose"`，只写脚踩在哪、重心压在哪只脚、手到哪，IK 解出全身朝向；PC 不用更新。
       字段见 `src/animgen/tools/pose_goal.py` 开头，单个姿势用 `animgen pose goal '<goal JSON>'` 试。要点：
       - 出手动作一定写 `weight`：准备时压后脚（出右拳时左脚约 0.18），命中时压前脚（约 0.8），成品里骨盆会真的往前送；后脚写 `heel` 抬跟。
       - 出拳、砸地的命中帧写 `"straight": ["Right"]`，不然 R15 手够到最远时肘还弯着约 140°。
       - 踩地的脚会被 IK 钉住，不滑；落点变了会自动抬脚迈一步。转身时支撑脚的 `feet` 一直写同一个点，`foot_yaw` 跟着转。
       - `hands` 的高度是手底离地高度，不是手中心：平着出拳要写得比肩低约 0.6 stud（站姿约 3.0），写成肩高拳会往上翘。
       - 命中那个 keypose 加 `"hit": true`：评审图和力度卡按它找出手（往下劈、往下砸不标会找错），命中后下一帧再写一遍同样的姿势，免得冲过头。
       - 定格照旧每 5 帧重复同一个目标，代码会自动加冲过头、回落和慢慢下沉，不会冻住。
       - 踢腿、跪地这类腿的朝向写在 `goal.pose` 里（跪地另写 `"kneel": "Right"`）；腾空帧直接写 `pose` + `root_dy`。
       - **手心朝向要写 `"palms": {"Left": "up", "Right": "up"}`**（up / down / in / out / front / back）：摊手、托举、推掌、挡、敬礼都要写。
         不写时约束会按默认朝向压住手，前臂平伸时手心正好朝下，prompt 里写 palms up 也救不回来（考试的耸肩摊手因此输给裸模型）。
       - 手放胸前这类贴身动作往同侧偏一点（右手抚胸写左 -0.3，不写 0.05）：窄肩体型上手会比方块体型更越过中线。
       例子：`library/specs/goal_punch_straight_v2.json`、`e2e_lightning_slash_v3.json`（跨步）、`e2e_wind_kick_v3.json`（转身）、`e2e_ground_slam_v4.json`（跪地）。
     - **手臂朝向不要凭感觉写**：用 `animgen pose solve '<姿势 JSON>' --right 左 上 前` 给手的目标位置，它算出上臂和前臂朝向。坐标相对躯干中心，单位 stud：
       按胸口约 `0.05 0.3 1.05`，胸前护架约 `∓0.7 0.2 1.2`，举过头顶约 `∓1.0 2.1 0.1`；手碰地用 `--space ground --right -0.4 0 1.7`。够不到会报，就让躯干前倾或转向。
     - 写完跑 `animgen pose check <spec>`，手臂插进头或躯干的先改掉，再去生成。
     - **定格段每 5 帧重复一次同一个约束**：只约束首尾，中间身体会继续往下沉（砸地 v2 的手穿进地面 0.6–1.3 stud，v3 重复约束后没有了）。
     - 约束不要正好落在两段的分界帧上（下一段前 5 帧是过渡），错开至少 6 帧，否则会出现单帧跳变。
     - 约束把髋的水平位置钉在原点，所以走跑和真的要位移的动作不要约束。
   - 只靠文字的 variant 也建议在第 0 帧放 `idle`：完全不约束时开头常常已经摆好架势，淡入要 0.6 秒（batch1 的施法 c4/c5）。
   - 起止默认接 `idle_default`，但 clip 里不烘焙过渡（Max 2026-12-17 决定），游戏播放时用 `fadeTime` 淡入淡出；`animgen preview` 会按离 idle 的远近给出建议 fadeTime（写在候选的 `meta.fade`）。需要烘焙时在 spec 里写 `"conform": {"bake_transitions": true}`。
   - `contacts` 写每只脚着地的帧段，硬指标据此查脚滑；用目标点写法时迈步的帧会自动排除，不用为了迈步把帧段切碎。特效不写在 spec 里，动作选定后另写 `out/<clip>/vfx.json`（见 `animgen-vfx`）。
   - `n_candidates`：mixamo 一般 3 到 4；kimodo 写 6（3 个 variant × 2）。

### 循环动作（走、跑、待机）
走、跑、慢跑、冲刺、各种待机这类要循环播放的动作，spec 写 `"loop": true`，系统自动在生成的长动作里找最顺的一个周期、
切出来做成首尾无缝的循环（`src/animgen/tools/loop.py`，2026-12-21）。例子：`library/specs/loop_walk.json`、`loop_run.json`、`loop_idle.json`。
- `start_pose` / `end_pose` 写 `null`（循环不接 idle）；`priority` 走跑写 `Movement`、待机写 `Idle`；`category` 走跑写 `locomotion`、待机写 `idle`（各有 rubric）。
- `kimodo.duration` 写长一点：走 6 秒、跑 6 秒、待机 8 秒。开头约 0.6 秒是从站立起步，会被跳过；要能放下好几个周期。
- 走跑**不要加姿势约束**（约束会把髋钉在原点，人走不出去）；待机可以在第 0 帧放 `idle`。prompt 写 “in a straight line, at a steady pace”，让模型匀速直线走。
- `conform.loop` 给周期范围（秒）：走 `{"min_s": 0.8, "max_s": 2.6}`，跑 `{"min_s": 0.5, "max_s": 1.8}`，待机 `{"min_s": 1.5, "max_s": 4.0}`。
  默认 `in_place: true`：去掉根的水平位移，游戏里由 Humanoid 推着走；去掉的平均速度记成“自然速度”。
- 候选的 `meta.loop` 里有：周期、自然速度（stud/s）、方向偏差、找到的源帧段、首尾差、接缝多出的角加速度、落脚帧（用 Kimodo 自带的触地标记）。
  硬指标：首尾差大于 `loop_seam_tol`、接缝比原动作多出的角加速度大于 `loop_seam_jerk_deg` 报 `loop_seam`；
  按自然速度推着走时站立脚在世界里滑超过 `loop_foot_slide_tol` 报 `foot_slide`；斜着走报 warn。
  周期里动得最多的关节转不到 `loop_min_motion_deg`（3°）报 `stiff` warn（待机像雕像）。
  走跑只在“巡航速度”段里找周期：Kimodo 常常最后一秒减速停下，停下那段首尾也对得上，不筛会切出原地踏步。
- 截帧对循环动作改成从正侧面拍，6 帧均匀取在一圈里。
- 游戏里：`track.Looped = true`，移动时 `track:AdjustSpeed(当前速度 / 自然速度)`，脚才不滑；导出的 `<clip>.vfx.luau` 开头有说明。

## 2. 出候选并截帧
截帧前先筛：`animgen boxes <clip>` 不开 Studio，约 2 秒把全部候选画成方块人联系表（左蓝右橙，上排 3/4 正面、下排侧面），
动作明显不对的不用截；`animgen auto start <spec> --only 0,2,3` 只截挑出来的几个（Studio 截一个候选约 30 秒）。

`animgen preview library/specs/<clip>.json`。约 20 到 30 秒；输出里有 `critic_task`（评审任务文件）和每个候选的联系表。

`kimodo` 的 spec 分两台机器做：
1. **3090 PC**（Windows + WSL）：`animgen --config config/animgen.pc.toml preview <spec>` 现场生成（约 35 秒，4 个样本），
   存成 `library/kimodo_runs/<clip>/r<seed>/`；PC 上没有 Studio，截帧是假的。用
   `PYTHONPATH=src python scripts/r15_sketch.py <spec> out/<clip>/sketch.png`（在 Kimodo 的 venv 里跑，需要 Pillow）
   画方块小人自查方向和姿势，然后把 run 提交推送。
2. **Mac**：拉下 run，`animgen preview <spec>` 直接读 run、重定向、在 Studio 截帧，之后照常评审。
换一批候选用 `--seed 1`，会生成新的 `r1`。

**批量**（一串需求）：每句写一个 spec，然后在 PC 上一个进程跑完（模型和文本编码器只加载一次，第一个约 40 秒，之后每个 6 样本约 13 秒）：
`flock ~/ml/gpu.lock python scripts/kimodo_tools.py batch library/specs/<前缀>_*.json --seed 0`（WSL，Kimodo venv）。
已有的 run 会跳过。Mac 上 `animgen preview library/specs/<前缀>_*.json` 一次截完所有 clip，多个 clip 的评审交给子代理并行。

## 3. 评审排序
按 `animgen-critic` skill 做：读 `out/<clip>/critic_task.md`，看每张联系表，写 `out/<clip>/reviews.json`，
再运行 `animgen rank <clip> --reviewer <你是哪个 agent>`。

**子代理**：同时处理 2 个以上 clip 时，如果你的 agent 支持子代理，每个 clip 交给一个 `animgen-critic` 子代理
（Claude Code：`.claude/agents/`；Codex：`.codex/agents/`；Antigravity：`.agents/agents/`），主线程只汇总结果。
只有 1 个 clip 时自己做，省得重新加载上下文。

## 4. 决定下一步（编排）
看 `out/<clip>/ranking.json`：
- 第一名分数 ≥ 0.7 且没有硬指标 error：自动选定（第 5 步）。
- 所有候选都偏离需求（检索没取对）：改 spec 的 `text` 关键词或在 `tags.json` 补标签，重跑第 2 步。
- 候选方向对但这一批质量差：`animgen preview ... --seed 1` 换下一批。
- 自动修复（默认先用）：`animgen preview ... --autofix` 让硬指标不过的候选（关节翻转、脚滑、穿地、循环接缝）
  按 `library/rubric/error_tags.json` 自动局部修复，最多 3 轮，不过就淘汰；评审给了标签后用 `animgen autofix <clip>`
  修评审发现的问题（穿模、姿势不到位、僵硬等）。日志在 `out/<clip>/autofix.json`。
- 问题集中在少数帧、想手动指定：`animgen repair <clip> <候选> --frames A B [--prompt "..."]` 只重生成这一段，段外逐帧不变
  （Kimodo 的修复在 PC 上用 `--config config/animgen.pc.toml` 生成，结果在 run 目录的 `repair_*` 里，进 git 后 Mac 直接读）。
  修复段短于约 50 帧时模型几乎重出原样，要改得明显就把段放长并换说法。修复结果是新候选（id 带 `_fix<A>_<B>`），照常截帧评审。
- 手臂动作对、但下半身不动、看着没力（人形单次出手）：`animgen force <clip> <候选> --preset <预设>` 用代码补蓄力、转胯、
  重心前移和蹬地，再压缩出手时间，不重新生成。预设有 `straight_right`、`slash_right`、`uppercut_right`、`lift_both`。
  - 结果是新候选 `<候选>_force`，不覆盖原候选；硬检查和前后数字会打印出来，`hard_check_ok` 为 false 的不要用。
  - 自动找不准出手帧时手动给：`--start` 开始蓄力、`--launch` 蓄力最低点、`--impact` 命中。斩击和上勾拳一般要手动给。
  - 有 `vfx.json` 时会写一份换算过帧号的 `vfx_force.json`，选定后用它替换。
  - 前后对比用 `animgen strike-sheet <前>.json <后>.json`，斩击这类往下的出手加 `--at <命中前 3 帧>`，否则会截错段。
  - 先看 `before` 里的 `pelvis_forward`：已经有约 0.4 stud 以上前移、上身也转够的候选（例如用目标点约束生成的）一般不用再加，叠上去容易过头。
  - 不改结尾：源候选停在护架上，结果也停在护架上，所以优先挑结尾放松站好的候选。
  - 不要用在：循环、走位、跳跃、踢腿、连击；左手出手目前没有预设。同一预设套出来的几条直拳会很像，不要当成多样性候选。
- 同一个 spec 连续 3 轮不达标：停下，把前三名和原因交给人。

## 5. 自动选定
现阶段不考虑人的偏好（Max 2026-12-20）：排名第一的候选分数 ≥ 0.7（Max 2026-12-22 定）就直接选定，不到 0.7 不选、按第 4 步继续改。运行
`animgen pick <clip> <第一名 id> --note "agent 自动选定"`，然后配特效。人想看时用 `animgen viewer <clip>` 在 Studio 里按数字键切换。

## 6. 配特效
动作定了以后按 `animgen-vfx` skill 配特效和程序化修饰（`animgen vfx <clip> --playtest`；
`out/<clip>/vfx.json` 不存在时会用进 git 的 `library/vfx_plans/<clip>.json`），
把特效联系表和 `out/<clip>/export/` 一起交给人审核。

## 规矩
- Mixamo 原始文件和 `library/mixamo_raw/` 不进 git，也不放到任何公开的地方。
- HY-Motion 的产出不能进 `library/`（许可不允许用在全球上线的游戏里）。
- 不要动 Studio 里 `workspace.AnimgenStage`、`workspace.AnimgenTestRigs`（只读，测试体型模板）和 `ServerStorage.AnimgenKS` 以外的东西。
