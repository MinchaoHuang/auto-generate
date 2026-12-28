# auto-generate：给 agent 的说明

这个仓库为 Roblox 游戏 Infinity Elements 量产 R15 人形动作。立项书是 `proposal.md`（唯一主文档）。

## 分工
- **你（运行本仓库的 agent 会话）负责所有判断**：写动作程序、看截帧评审、决定下一步、写特效程序，现成的画笔不够时自己造。
  **不要调用任何大模型 API**，也不要在代码里加 API 调用。
- **`animgen` 命令负责确定性的工具活**：把动作程序编译成 R15 动作、硬指标、截帧（Studio，没有就离线渲染）、
  拼联系表、出匿名评审任务、预览和导出特效、核对局部改稿、发布。命令清单见 `src/animgen/cli.py` 开头。
  没装成命令时用 `PYTHONPATH=src python3 -m animgen ...`。

## 工作流程
按 skill 做，源文件在 `.agents/skills/`：

| 要做什么 | skill |
| --- | --- |
| 一句话做一个或一批新动作（主入口） | `animgen-auto`，用 `animgen auto start/next/status` 状态机推进 |
| 写动作程序（默认的动作来源，不需要 Kimodo 和 PC） | `animgen-program` |
| 改已有动作的一处 | `animgen-revise` |
| 写特效程序、自己造特效画笔 | `animgen-vfx`（画笔写法在同目录 `brush.md`） |
| 看图打分 | `animgen-critic` |
| 手动跑某一步，或换用 Kimodo、Mixamo | `animgen-produce-clip` |
| 整理 rubric（草稿） | `animgen-curator` |

子代理定义在 `agents/`：作者 `animgen-program-author`、`animgen-vfx-author`，评审 `animgen-rework-judge`、`animgen-vfx-judge`（每轮两个，互相独立，作者不评自己的）。
动作程序默认不评审，看图核对一遍就选定；`animgen-rework-judge` 只在 `motion_review = true` 或用 Kimodo 时派。
`animgen-rework-planner`（写 Kimodo 的 spec）和 `animgen-critic`（手动流程）平常用不到。

没有 Studio 的机器（云端）先跑 `bash scripts/setup_offline.sh`，能做到特效草稿；特效打分和发布回到 Mac。

## 通用建模与 Benchmark
- [工具入口与数据格式](docs/game-toolkit.md) 说明了已有的造型、单部件改稿、玩法日志验收和配对实验工具。
  `animgen mesh` 支持具名装配，`animgen bench --help` 列出评测命令。
- 区分公开样例回归和独立模型实验。公开样例用于调试。比较模型收益时，在独立会话中使用相同任务、约束和预算，保留失败、超时和未完成的记录。

## 规矩
- 立项书 `proposal.md` 前半是现状和设计，后半附录是按时间的实验记录。有新结论时更新“当前进展”，记录加在附录末尾，不另开新文档。
- Roblox Studio 只在**未发布的空 place** 里操作（命令会检查 PlaceId）；不打开、不修改、不发布游戏正式 place。
- `library/mixamo_raw/`（Mixamo 原始文件和换算缓存）不进 git，不放到公开的地方。
- HY-Motion 的产出不能进 `library/`：许可不允许用在全球上线的游戏里。用到新模型或工具前先确认 license 能否商用。
- 回复用中文，结论先行，引用附来源。
- git 相关内容一律用英文：commit message、分支名、PR 标题和描述（Max 2026-12-20 定）。

## 改说明文件
只改源文件：本文件、`.agents/skills/`、`agents/`。改完运行 `python3 scripts/sync_agents.py`，
它会生成 Claude Code（`.claude/`）、Codex（`.codex/agents/`）和 Antigravity（`.agents/agents/`）各自的格式。
