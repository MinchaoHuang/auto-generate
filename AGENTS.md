# auto-generate：给 agent 的说明

这个仓库为 Roblox 游戏 Infinity Elements 量产 R15 人形动作。立项书是 `proposal.md`（唯一主文档）。

## 分工
- **你（运行本仓库的 agent 会话）负责所有判断**：写动作程序或 motion spec、看截帧排序、决定下一步、写特效。
  **不要调用任何大模型 API**，也不要在代码里加 API 调用。
- **`animgen` 命令负责确定性的工具活**：把动作程序编译成 R15 动作、检索 Mixamo、Blender 读 FBX、重定向到 R15、在 Studio 里搭
  KeyframeSequence 并截帧、硬指标、拼联系表、记录人挑的结果。命令清单见 `src/animgen/cli.py` 开头。
  没装成命令时用 `PYTHONPATH=src python3 -m animgen ...`。

## 工作流程
按 skill 做：主入口 `animgen-auto`（一句话进、成品出，用 `animgen auto start/next/status` 状态机推进），动作默认由你自己写（`animgen-program`，不需要 Kimodo；用 Kimodo 时改配置），各步细节 `animgen-produce-clip`，评审 `animgen-critic`，用户要改已有动作的一处用 `animgen-revise`，特效 `animgen-vfx`，
rubric 整理 `animgen-curator`（草稿）。源文件在 `.agents/skills/`。
同时评审多个 clip 时，可以给每个 clip 派一个 `animgen-critic` 子代理（定义在 `agents/`）。

## 通用建模与 Benchmark
- [工具入口与数据格式](docs/game-toolkit.md) 说明了已有的造型、单部件改稿、玩法日志验收和配对实验工具。
  `animgen mesh` 支持具名装配，`animgen bench --help` 列出评测命令。
- 区分公开样例回归和独立模型实验。公开样例用于调试。比较模型收益时，在独立会话中使用相同任务、约束和预算，保留失败、超时和未完成的记录。

## 规矩
- Roblox Studio 只在**未发布的空 place** 里操作（命令会检查 PlaceId）；不打开、不修改、不发布游戏正式 place。
- `library/mixamo_raw/`（Mixamo 原始文件和换算缓存）不进 git，不放到公开的地方。
- HY-Motion 的产出在许可确认前不能进 `library/`。用到新模型或工具前先确认 license 能否商用。
- 回复用中文，结论先行，引用附来源。
- git 相关内容一律用英文：commit message、分支名、PR 标题和描述（Max 2026-12-20 定）。

## 改说明文件
只改源文件：本文件、`.agents/skills/`、`agents/`。改完运行 `python3 scripts/sync_agents.py`，
它会生成 Claude Code（`.claude/`）、Codex（`.codex/agents/`）和 Antigravity（`.agents/agents/`）各自的格式。
