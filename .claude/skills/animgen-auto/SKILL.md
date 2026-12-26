---
name: animgen-auto
description: 全自动做动作（主入口）：用户给一句或几句自然语言，agent 自己写动作程序（默认，不需要 Kimodo 和 PC），用 animgen auto 状态机推进截帧、双评审、改程序返工、自动选定、配特效到导出，中间不需要人跑命令、不需要人挑。用户说“做一个……的动作”“把这几个动作都做出来”时使用。
---

# 全自动做动作（一句话进，成品出）

人只给一句话（或一串），中间不跑命令、不挑候选（Max 2026-12-20 定）。你负责所有判断（spec、评审、特效计划），
`animgen auto` 只做确定性的状态推进。**不要调用任何大模型 API。** 没装成命令时用 `PYTHONPATH=src python3 -m animgen ...`。

## 默认流程：动作程序 + 自动返工
配置 `config/animgen.toml` 里 `[generators] default = "program"`、`[pipeline] rework = true`。动作由你（运行仓库的 agent，任何前沿模型）自己写，
不需要 PC，不用 Kimodo。两位独立评审取平均，0.7 过线；没过就直接改动作程序，再和原版同一轮匿名复评。
能派子代理时按下面派；不能派时自己依次做，但**评审不能由写这个动作的同一段上下文来做**，做不到就在汇报里写明。

| 状态（`out/<clip>/auto.json`） | 你要做的 |
|---|---|
| （开始） | 每句话派一个 `animgen-program-author` 写 `library/specs/<clip>.json`，然后 `animgen auto start <spec>...` |
| `needs_review` | 派**两个互相独立的** `animgen-rework-judge`，分别做 `out/<clip>/rounds/rN/task_a.md`、`task_b.md`。几个 clip 可以合给同一个评审（一次 4–5 份），同一个 clip 的 a、b 不能是同一个代理，也不能是这个动作的作者。候选是匿名的，不要说哪个是修改版 |
| `needs_edit` | 派 `animgen-program-author` 按 `out/<clip>/edit_task.md` 直接改程序副本（最多 2 轮） |
| `needs_rewrite` | 派 `animgen-program-author` 按 `rewrite_task.md` 换一种演法重写 spec（最多 1 次） |
| `needs_vfx` | 已自动选定，配特效（第 5 步） |
| `done` / `failed` | 汇报 |

每做完一步跑 `animgen auto next <clip>...`，返回的 `next_action` 写着下一步做什么；条件不满足时原地不动，可以反复运行。几个 clip 并行派。
开工前跑 `animgen check`。Studio 只能开**未发布的空 place**。开着多个 Studio 时在配置里写 `studio_name`。

## 改用 Kimodo
整个项目换：`[generators] default = "kimodo"`。单个动作换：spec 里写 `"router_hint": "kimodo"`。spec 由 `animgen-rework-planner` 写，
写法照 `animgen-produce-clip` 第 1 步，先跑 `animgen pose check <spec>`。Mac 上要设 `[generators.kimodo] mode = "queue"`，PC 上开着
`animgen --config config/animgen.pc.toml worker`（SETUP.md 3.6）。没过线时系统按标签自动挑修法（`src/animgen/tools/fixes.py`），
没有 `needs_edit` 这一步；修法的成效记在 `library/rework/ledger.jsonl`。考试要条件一致时写 `rework_ledger_out`。

## 5. 配特效（needs_vfx）
1. `animgen vfx-auto <clip> [--element fire]`：读 `out/<clip>/selected.json` 的节奏点，按配方自动写特效计划草稿到
   `library/vfx_plans/<clip>.json` 和 `out/<clip>/vfx.json`（`candidate` = 选定的候选，带 `auto` 块）。
2. 按 `animgen-vfx` skill 审草稿（marker 帧、配方、挂点、程序化修饰），需要就改；`candidate` 必须保持是选定的候选。
3. **Mac（有 Studio）**：`animgen vfx <clip> --playtest` 截特效帧、查 marker 同步、导出 `out/<clip>/export/`。
   **PC（没有 Studio）**：停在第 2 步，把 `library/vfx_plans/<clip>.json` 提交推送，由 Mac 跑 `animgen vfx`。
4. `animgen auto next <clip>` → `done`。

## 6. 失败（failed）
`reason` 是“出候选出错”时先查环境（Studio 连接、PC worker），不要改 spec。改过、重写过仍没到 0.7 就停下，把原因、最高分和图交给人，不要手工放行。

## 附：关掉自动返工时（`rework = false`）
只有一位评审，按 `critic_task.md` 写 `reviews.json`，没过线时用 `animgen autofix` 做局部修复（只支持 Kimodo），攻击动作另有匿名两两比较
（状态 `needs_pairs`，两份 `task.md` 派两个没评过的子代理，写完 `votes.json`）。照 `next_action` 做就行。日常不用这个模式。

## 7. 汇报
`animgen auto status` 列出所有 clip。全部结束后用中文给人一张表：clip、状态、选定候选和分数、导出文件
（`out/<clip>/export/<clip>.vfx.luau`）、特效联系表、失败原因。人想看动作时用 `animgen viewer <clip>`。

## 命令速查
- `animgen auto start <spec.json>... [--seed N]`
- `animgen auto next <clip>...`
- `animgen auto status [<clip>...]`

## 规矩
同 `animgen-produce-clip`：Mixamo 原始文件不进 git、HY-Motion 产出不进 `library/`、不碰游戏正式 place。
