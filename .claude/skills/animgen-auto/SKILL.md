---
name: animgen-auto
description: 全自动做动作（主入口）：用户给一句或几句自然语言，agent 自己写动作程序（默认，不需要 Kimodo 和 PC），用 animgen auto 状态机推进截帧、看图核对、选定、配特效、特效评审到导出，中间不需要人跑命令、不需要人挑。用户说“做一个……的动作”“把这几个动作都做出来”时使用。改已经做好的动作用 animgen-revise。
---

# 全自动做动作（一句话进，成品出）

人只给一句话（或一串），中间不跑命令、不挑候选（Max 2026-12-20 定）。你负责所有判断（spec、评审、特效），
`animgen auto` 只做确定性的状态推进。**不要调用任何大模型 API。** 没装成命令时用 `PYTHONPATH=src python3 -m animgen ...`。

## 默认流程：动作程序 + 播放核对
配置 `config/animgen.toml` 里 `[generators] default = "program"`、`[pipeline] motion_review = false`。动作由你（运行仓库的 agent，任何前沿模型）自己写，
不需要 PC，不用 Kimodo。动作不评审、不打分、不自动返工（Max 2026-12-28 定：小测试里没测出提升）：过硬指标，看图核对一遍，选一版就往下走。
评审只用在特效上。能派子代理时按下面派，不能派时自己依次做。

| 状态（`out/<clip>/auto.json`） | 你要做的 |
|---|---|
| （开始） | 每句话派一个 `animgen-program-author` 写 `library/specs/<clip>.json`，然后 `animgen auto start <spec>...` |
| `needs_check` | 自己打开 `out/<clip>/check_task.md` 里列的图，只拦明显的坏（认不出动作、用错部位、穿模、插地悬空、突然翻转）。有能用的就选更贴原句的一版，写 `check.json`；都坏了才让作者改 spec（最多 2 次）。不要因为“还能更好”去改 |
| `needs_vfx`、`needs_vfx_review`、`needs_vfx_edit` | 动作已选定，写特效、评特效、改特效（第 5 步） |
| `done` / `vfx_failed` / `failed` | 汇报 |

每做完一步跑 `animgen auto next <clip>...`，返回的 `next_action` 写着下一步做什么；条件不满足时原地不动，可以反复运行。几个 clip 并行派。
开工前跑 `animgen check`，看截帧用的是 Studio 还是离线渲染：本机没装 Studio（比如云端）时自动用离线渲染，写动作和核对照常跑完，
特效也能先用离线预览写好，打分要换到 Mac（下面“换到 Mac”）。没有 Studio 的 Linux 机器先跑 `bash scripts/setup_offline.sh`。Studio 只能开**未发布的空 place**。开着多个 Studio 时在配置里写 `studio_name`。

用户看完成品想改动作，用 `animgen revise`（`animgen-revise` skill），不要整份重写。

### 要动作评审和返工时（`motion_review = true`，Kimodo 生成的动作一直走这条）
两位独立评审取平均，0.7 过线；没过就改，再和原版同一轮匿名复评。**评审不能由写这个动作的同一段上下文来做**，做不到就在汇报里写明。

| 状态 | 你要做的 |
|---|---|
| `needs_review` | 派**两个互相独立的** `animgen-rework-judge`，分别做 `out/<clip>/rounds/rN/task_a.md`、`task_b.md`。几个 clip 可以合给同一个评审（一次 4–5 份），同一个 clip 的 a、b 不能是同一个代理，也不能是这个动作的作者。候选是匿名的，不要说哪个是修改版，也不要把原句告诉评审：他们要先写看到了什么（`saw`），再自己打开 `request.md`。没写 `saw` 时 `next` 不往下走 |
| `needs_edit` | 派 `animgen-program-author` 按 `out/<clip>/edit_task.md` 直接改程序副本（最多 2 轮） |
| `needs_rewrite` | 派作者（Kimodo 是 `animgen-rework-planner`）按 `rewrite_task.md` 换一种演法重写 spec（最多 1 次） |

### 返工经验
动作程序和特效每返工一次，作者都要在 task 指定的 `*.how.json` 里用一句话写改法，没写 `next` 不往下走。同一轮复评后，改法、分数变化、毛病还在不在、
有没有带出新毛病，自动记进 `library/rework/ledger.jsonl`；以后别的动作出现同样的毛病，会写进它的返工任务。做完一批把这个文件一起提交。

## 改用 Kimodo
整个项目换：`[generators] default = "kimodo"`。单个动作换：spec 里写 `"router_hint": "kimodo"`。spec 由 `animgen-rework-planner` 写，
写法照 `animgen-produce-clip` 第 1 步，先跑 `animgen pose check <spec>`。Mac 上要设 `[generators.kimodo] mode = "queue"`，PC 上开着
`animgen --config config/animgen.pc.toml worker`（SETUP.md 3.4）。没过线时系统按标签自动挑修法（`src/animgen/tools/fixes.py`），
没有 `needs_edit` 这一步；修法的成效也记在 `library/rework/ledger.jsonl`。考试要条件一致时写 `rework_ledger_out`。

## 5. 配特效（needs_vfx）
1. 每个动作派一个 `animgen-vfx-author`（不能是评审），按 `animgen-vfx` skill 写特效程序、看图改、用 `animgen vfx <clip>` 导出。
   `candidate` 必须是选定的候选。几个作者可以同时跑，Studio 截图会自动排队。
2. `animgen auto next <clip>` → `needs_vfx_review`：派**两个互相独立的** `animgen-vfx-judge`，各做一份 `out/<clip>/vfx_rounds/rN/task_a.md`、`task_b.md`（几个 clip 可以合给同一个）。
3. 都写完再 `next`：平均到 0.7 → `done`；没到 → `needs_vfx_edit`，派作者按 `edit_task.md` 改，再 `next` 重评，最多评 3 轮。
   从第 2 轮起，task 里是匿名的两版：目前最好的一版和新改的一版，同一轮比高低。新版更差时 `next` 会把旧版换回 `vfx.json`，下一次从旧版接着改。
   还没过是 `vfx_failed`：留下分数最高的那版导出，**汇报时说明特效没过线，不算完成**。走跑、待机循环不评特效。
   配置里 `vfx_review = false` 时不评审，导出就算 `done`。

### 换到 Mac
没有 Studio 的机器到 `needs_vfx` 时照第 5 步第 1 条派作者，用离线预览写特效并完整跑一次 `animgen vfx <clip>`，然后停下：离线图里的粒子和材质是近似的，
不拿来打分，状态留在 `needs_vfx`，不要说整个动作已完成。选定的动作自动存成 `library/selected/<clip>.json`，特效计划存成 `library/vfx_plans/<clip>.json`，
把它们和 spec 一起提交、推送。在装了 Studio 的 Mac 上拉下来跑 `animgen auto resume <clip>.json`：用 Studio 重新截一次帧，状态接在 `needs_vfx`。
先看新截的联系表：和选定时的动作一致、没有明显的坏再往下。这是动作第一次在真引擎里播放，不能跳过。有离线写好的特效就直接 `animgen vfx <clip>`，看一眼 Studio 里的样子，再 `next` 进评审。

## 6. 失败（failed）
`reason` 是“出候选出错”时先查环境（Studio 连接、PC worker），不要改 spec。改过仍有明显的坏（或评审模式下重写过仍没到 0.7）就停下，把原因、最高分和图交给人，不要手工放行。

## 附：关掉自动返工时（`motion_review = true` 且 `rework = false`）
只有一位评审，按 `critic_task.md` 写 `reviews.json`，没过线时用 `animgen autofix` 做局部修复（只支持 Kimodo），攻击动作另有匿名两两比较
（状态 `needs_pairs`，两份 `task.md` 派两个没评过的子代理，写完 `votes.json`）。照 `next_action` 做就行。日常不用这个模式。

## 7. 汇报
`animgen auto status` 列出所有 clip。全部结束后用中文给人一张表：clip、状态、选定候选（动作没有分数，不要编）、特效分数、导出文件
（`out/<clip>/export/<clip>.vfx.luau`）、特效联系表、失败原因。人想看动作时用 `animgen viewer <clip>`。

## 命令速查
- `animgen auto start <spec.json>... [--seed N]`
- `animgen auto next <clip>...`
- `animgen auto status [<clip>...]`
- `animgen auto resume <clip>.json...`（接着做别的机器上选定的动作）

## 规矩
同 `animgen-produce-clip`：Mixamo 原始文件不进 git、HY-Motion 产出不进 `library/`、不碰游戏正式 place。
