---
name: animgen-produce-clip
description: 为 Infinity Elements 做一个 R15 人形动作：从一句需求写 motion spec，用 animgen 命令出候选、在 Roblox Studio 截帧，看图排序后交给人挑。用户说“做一个……的动作”或要跑 MVP 流程时使用。
---

# 做一个动作（主流程）

你就是这条流水线里的策划、编排者和评审。**不要调用任何大模型 API**，判断都由你自己做；
重复、确定的工作交给 `animgen` 命令（在仓库根目录运行；没装成命令时用 `PYTHONPATH=src python3 -m animgen ...`）。

## 0. 开工前
- `animgen check`：Blender、Mixamo 库、Studio 连接都要是 ✓。Studio 必须开着一个**未发布的空 place**，
  命令会拒绝其他 place。不要打开、修改或发布游戏的正式 place。
- 没有 ✓ 的项先告诉人，不要绕过。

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
   - **kimodo 候选要有差别**：同一句 prompt 加多帧全身约束，出来的候选几乎一样（Max 2026-12-20 反馈）。写 `kimodo.variants`：
     2–3 种说法（你来改写，动作含义不变、措辞和细节不同），约束松紧也错开：一个只约束起始 idle 和高潮帧全身，
     一个高潮帧只约束手（`"mode": "hands"`），一个不加约束只靠文字。每个 variant 自己一个 seed。
     `animgen preview` 会打印“候选差异”：手轨迹平均差低于约 0.3 stud 说明太像，再加说法或放松约束。
   - 起止默认接 `idle_default`，但 clip 里不烘焙过渡（Max 2026-12-17 决定），游戏播放时用 `fadeTime` 淡入淡出；`animgen preview` 会按离 idle 的远近给出建议 fadeTime（写在候选的 `meta.fade`）。需要烘焙时在 spec 里写 `"conform": {"bake_transitions": true}`。
   - `contacts` 写每只脚着地的帧段，硬指标据此查脚滑；特效不写在 spec 里，动作选定后另写 `out/<clip>/vfx.json`（见 `animgen-vfx`）。
   - `n_candidates` 一般 3 到 4。

## 2. 出候选并截帧
`animgen preview library/specs/<clip>.json`。约 20 到 30 秒；输出里有 `critic_task`（评审任务文件）和每个候选的联系表。

`kimodo` 的 spec 分两台机器做：
1. **3090 PC**（Windows + WSL）：`animgen --config config/animgen.pc.toml preview <spec>` 现场生成（约 35 秒，4 个样本），
   存成 `library/kimodo_runs/<clip>/r<seed>/`；PC 上没有 Studio，截帧是假的。用
   `PYTHONPATH=src python scripts/r15_sketch.py <spec> out/<clip>/sketch.png`（在 Kimodo 的 venv 里跑，需要 Pillow）
   画方块小人自查方向和姿势，然后把 run 提交推送。
2. **Mac**：拉下 run，`animgen preview <spec>` 直接读 run、重定向、在 Studio 截帧，之后照常评审。
换一批候选用 `--seed 1`，会生成新的 `r1`。

## 3. 评审排序
按 `animgen-critic` skill 做：读 `out/<clip>/critic_task.md`，看每张联系表，写 `out/<clip>/reviews.json`，
再运行 `animgen rank <clip> --reviewer <你是哪个 agent>`。

**子代理**：同时处理 2 个以上 clip 时，如果你的 agent 支持子代理，每个 clip 交给一个 `animgen-critic` 子代理
（Claude Code：`.claude/agents/`；Codex：`.codex/agents/`；Antigravity：`.agents/agents/`），主线程只汇总结果。
只有 1 个 clip 时自己做，省得重新加载上下文。

## 4. 决定下一步（编排）
看 `out/<clip>/ranking.json`：
- 第一名分数 ≥ 0.7 且没有硬指标 error：交给人挑（第 5 步）。
- 所有候选都偏离需求（检索没取对）：改 spec 的 `text` 关键词或在 `tags.json` 补标签，重跑第 2 步。
- 候选方向对但这一批质量差：`animgen preview ... --seed 1` 换下一批。
- 问题集中在少数帧：记下帧段，等第 5 步局部修复工具上线后再处理，现在先交给人并写明。
- 同一个 spec 连续 3 轮不达标：停下，把前三名和原因交给人。

## 5. 交给人挑
把 `out/<clip>/review.md` 的要点（每个候选一句话，加联系表图片）发给人，请他挑编号。
人挑完运行 `animgen pick <clip> <candidate_id>`。不统计你和人的一致率。

## 6. 配特效
动作定了以后按 `animgen-vfx` skill 配特效和程序化修饰（`animgen vfx <clip> --playtest`；
`out/<clip>/vfx.json` 不存在时会用进 git 的 `library/vfx_plans/<clip>.json`），
把特效联系表和 `out/<clip>/export/` 一起交给人审核。

## 规矩
- Mixamo 原始文件和 `library/mixamo_raw/` 不进 git，也不放到任何公开的地方。
- HY-Motion 的产出在许可确认前不能进 `library/`。
- 不要动 Studio 里 `workspace.AnimgenStage`、`workspace.AnimgenTestRigs`（只读，测试体型模板）和 `ServerStorage.AnimgenKS` 以外的东西。
