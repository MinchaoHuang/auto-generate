---
name: animgen-auto
description: 全自动做动作（主入口）：用户给一句或几句自然语言，你写 spec，用 animgen auto 状态机推进出候选、子代理并行评审、自动修复、自动选定、配特效到导出，中间不需要人跑命令、不需要人挑。用户说“做一个……的动作”“把这几个动作都做出来”时使用。
---

# 全自动做动作（一句话进，成品出）

人只给一句话（或一串），中间不跑命令、不挑候选（Max 2026-12-20 定）。你负责所有判断（spec、评审、特效计划），
`animgen auto` 只做确定性的状态推进。**不要调用任何大模型 API。** 没装成命令时用 `PYTHONPATH=src python3 -m animgen ...`。

## 状态（每个 clip 一个 `out/<clip>/auto.json`）
| 状态 | 含义 | 你要做的 |
|---|---|---|
| `needs_review` | 候选已截帧；`out/<clip>/critic_task.md` 列出还要评审的候选（修复轮只列新候选） | 派 critic 子代理评审 |
| `needs_pairs` | 攻击类动作有 2 个以上候选过线、分数相差不到 0.1，`out/<clip>/pairs/judge1`、`judge2` 各有一份 `task.md` | 派两个新的子代理各比一份 |
| `needs_vfx` | 第一名已自动选定（`picked.json`，note “agent 自动选定”），交接文件 `out/<clip>/selected.json` 已写 | 配特效 |
| `done` | `out/<clip>/export/<clip>.vfx.luau` 已导出，特效计划的 `candidate` 是选定的候选 | 汇报 |
| `failed` | 候选全被淘汰或最高分 < 0.7，原因在 `reason` | 改写 spec 重来 |

每次 `animgen auto next` / `status` 都返回 `next_action`（下一步做什么的一句话）和相关文件，照着做就行。
`next` 可以反复运行，条件不满足时原地不动。

## 0. 开工前
- `animgen check`。Studio 只能开**未发布的空 place**（命令会检查 PlaceId）。
- **Kimodo 的 spec**：在 Mac 上要把 `config/animgen.toml` 的 `[generators.kimodo]` 设 `mode = "queue"`，生成和局部修复
  会通过 git 队列交给 PC；PC 上必须开着 `animgen --config config/animgen.pc.toml worker`（见 SETUP.md 3.6）。
  worker 没开时 `auto start` / `auto next` 会等到超时（默认 30 分钟）然后报错——先确认 worker 在跑。

## 1. 写 spec
每句话一个 spec，写 `library/specs/<clip>.json`。怎么写（字段、`kimodo.variants` 的多样性、约束放哪、候选数）
**照 `animgen-produce-clip` 第 1 步**，这里不重复。原句记在 `request` 字段。批量时 clip 名用同一个前缀。
**出招、连招这类有先后阶段的动作写成多段描述时间轴**（`kimodo.segments`，你自己按这句话拆段，规则见 `animgen-produce-clip` 第 1 步）。
**prompt 别写 fist、chin 这类词**：Kimodo 看到它们常生成双手抱头、捂脸的动作（batch1 直拳、auto2 上勾拳都踩过）。出拳类改写成手臂的轨迹和方向，例如 “drives the right arm up from the hip in a short rising arc, ending above the shoulder” 代替 “uppercut to the chin with the fist”；需要握拳时只写 “closed hand”。

写完先跑 `animgen pose check <spec>`，手臂朝向用 `animgen pose solve` 求（规则见 `animgen-produce-clip` 第 1 步）。

## 2. 出候选
```
animgen auto start library/specs/<clip>.json [更多 spec ...] [--seed N]
```
每个 spec：出候选 → 硬指标不过的自动局部修复（最多 3 轮）→ Studio 截帧 → 写 `critic_task.md` → `needs_review`。
返回每个 clip 的 `{clip, state, critic_task}`。生成排在 PC 队列上时会阻塞，正常。

## 3. 评审（并行）
对每个 `needs_review` 的 clip **同时**派一个 `animgen-critic` 子代理（定义在 `agents/animgen-critic.md`；
Claude Code `.claude/agents/`，Codex `.codex/agents/`，Antigravity `.agents/agents/`），告诉它 clip 名。
它按 `critic_task.md` 看联系表、写 `out/<clip>/reviews.json`（分数 + 错误标签 + notes）。
只有 1 个 clip 时可以自己按 `animgen-critic` skill 评审。auto 模式里评审**不跑** `animgen autofix` / `pick`。

## 4. 推进
```
animgen auto next <clip> [<clip> ...]
```
- 评审没覆盖所有当前候选：原地等（`next_action` 说缺哪些）。标签不在 `library/rubric/error_tags.json` 里：原地等，让 critic 改。
- 有 repair / reject 标签、且没满 3 轮：自动 `autofix`。修出新候选 → 回到 `needs_review`，`critic_task.md` 只列新候选，
  回第 3 步（旧评审保留，auto 按 candidate_id 合并，critic 只写新候选也行）。
- 否则在没有 repair/reject 标签的候选里取分数最高的：≥ 0.7 → 自动选定 → `needs_vfx`；否则 `failed`。
- 攻击类动作（`category` 是 `combat`）过线的候选有 2 个以上、分数离最高的不到 0.1 时先到 `needs_pairs`：派**两个没评审过这批候选的**子代理，
  各给一份 `task.md` 的路径，不要告诉它们评审分、候选 id，也不要让它们看 `key.json`。两份里 X/Y 是互换的。
  都写完 `votes.json` 后再 `animgen auto next`。评审分决定过不过线，两两比较只在过线的候选里定先后；
  两次选的不一样就各算半分，总分相同时看力度卡的分数。
- 退路：没有合格的无标签候选时，在评过的所有候选（含被修复版顶替的原版）里，找 ≥ 0.7、只带 repair 类标签、且它所有修复版分数都比它低的，取最高分选定，notes 和 `picked.json` 标“带标签选定，需近看”（修复越修越差时原版才是最好的）。汇报时要把这类 clip 单独列出来。
重复第 3–4 步，直到没有 clip 停在 `needs_review` 或 `needs_pairs`，每个都是 `needs_vfx`、`done` 或 `failed`。

## 5. 配特效（needs_vfx）
1. `animgen vfx-auto <clip> [--element fire]`：读 `out/<clip>/selected.json` 的节奏点，按配方自动写特效计划草稿到
   `library/vfx_plans/<clip>.json` 和 `out/<clip>/vfx.json`（`candidate` = 选定的候选，带 `auto` 块）。
2. 按 `animgen-vfx` skill 审草稿（marker 帧、配方、挂点、程序化修饰），需要就改；`candidate` 必须保持是选定的候选。
3. **Mac（有 Studio）**：`animgen vfx <clip> --playtest` 截特效帧、查 marker 同步、导出 `out/<clip>/export/`。
   **PC（没有 Studio）**：停在第 2 步，把 `library/vfx_plans/<clip>.json` 提交推送，由 Mac 跑 `animgen vfx`。
4. `animgen auto next <clip>` → `done`。

## 6. 失败（failed）
看 `reason`：候选方向不对、节奏不对、最高分太低，多半是 spec 的问题。**改写 spec**：换 `text` / `kimodo.prompt` 的说法、
重写 `variants`（措辞、约束松紧），然后换一个新 seed 重来：`animgen auto start <spec> --seed <上次 + 1>`
（旧评审自动存档，`auto.json` 的 `attempt` 加 1）。**最多重来 2 次**；还失败就停下，把原因和最好的几个候选交给人。
`reason` 是“出候选出错”时先查环境（PC worker、Studio 连接），不要改 spec。

## 6b. 自动返工模式（配置 `[pipeline] rework = true`，推荐）
代码在 `src/animgen/rework.py`，修法在 `src/animgen/tools/fixes.py`，毛病对应哪些修法写在 `library/rubric/error_tags.json` 的 `fixes`。
这个模式下第 3、4、6 步换成下面这样，你不用判断怎么修，也**不许为某个动作改代码**：
1. 每句话派一个 `animgen-rework-planner` 写首版 spec，然后 `animgen auto start <spec>...`。
2. `needs_review`：派**两个互相独立的** `animgen-rework-judge`，分别做 `out/<clip>/rounds/rN/task_a.md`、`task_b.md`。
   几个 clip 可以合给同一个评审（一次 4–5 份），但同一个 clip 的 a、b 不能是同一个代理。候选是匿名的，不要告诉它们哪个是修改版。
3. `animgen auto next <clip>...`：两份平均 ≥ 0.7 就选定；没过就自动挑修法做修改版，和原版放进同一轮再评，最多 2 轮。
4. `needs_rewrite`：派 `animgen-rework-planner` 按 `rewrite_task.md` 改 spec，再 `animgen auto next`（自动换 seed 重新生成），最多 2 次；还不过就是 `failed`。
5. 每个修法的分数变化记在 `library/rework/ledger.jsonl`，下次同样的毛病先试成效好的，连续变差的不再用。
   考试或对比实验要条件一致时，在配置里写 `rework_ledger_out = "<别的文件>"`：只读固定的账本，新记录写到别处。

## 7. 汇报
`animgen auto status` 列出所有 clip。全部结束后用中文给人一张表：clip、状态、选定候选和分数、导出文件
（`out/<clip>/export/<clip>.vfx.luau`）、特效联系表、失败原因。人想看动作时用 `animgen viewer <clip>`。

## 命令速查
- `animgen auto start <spec.json>... [--seed N]`
- `animgen auto next <clip>...`
- `animgen auto status [<clip>...]`

## 规矩
同 `animgen-produce-clip`：Mixamo 原始文件不进 git、HY-Motion 产出不进 `library/`、不碰游戏正式 place。
