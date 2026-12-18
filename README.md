# auto-generate：Infinity Elements 动作量产工具链

立项书见 [proposal.md](proposal.md)，环境搭建见 [SETUP.md](SETUP.md)。

**不调用任何大模型 API。** 写 spec、看截帧排序、决定下一步这些判断，由在本仓库里运行的 agent 会话完成
（Claude Code、Codex 或 Google Antigravity，说明见 [AGENTS.md](AGENTS.md) 和 `.agents/skills/`）。
Python 只提供确定性的工具命令。

## 用法

在仓库里打开 agent，说“做一个……的动作”，它会按 `animgen-produce-clip` skill 调用下面的命令。手动跑也可以：

```bash
pip install -e .                                   # 或者每条命令前加 PYTHONPATH=src，用 python3 -m animgen
animgen check                                      # Blender、Mixamo 库、Studio 连接
animgen context "左右出拳连击"                      # 写 spec 的参考
animgen preview library/specs/mvp1_punch_combo.json # 出候选 → Studio 截帧 → 联系表 → out/<clip>/critic_task.md
# agent 看联系表，写 out/<clip>/reviews.json
animgen rank mvp1_punch_combo                      # 出 ranking.json 和 review.md
animgen pick mvp1_punch_combo mvp1_punch_combo_r0_c2
python3 -m unittest discover -s tests              # 测试（用 config/animgen.fake.toml，不连 Studio）
```

前提：Roblox Studio 开着一个**未发布的空 place**，并在 Assistant 设置里打开 “Enable Studio as MCP server”；
装了 Blender（`brew install --cask blender`）；Mixamo FBX 放在 `library/mixamo_raw/`（不进 git）。

## 目录

| 位置 | 内容 |
| --- | --- |
| `AGENTS.md`、`CLAUDE.md` | 给 agent 的仓库说明（CLAUDE.md 只引用 AGENTS.md） |
| `.agents/skills/` | skill 源文件：主流程、评审、特效（草稿）、rubric 整理（草稿） |
| `agents/` | 子代理源文件（现在只有 `animgen-critic`） |
| `.claude/`、`.codex/agents/`、`.agents/agents/` | `python3 scripts/sync_agents.py` 生成的各家格式，不要手改 |
| `src/animgen/steps.py`、`cli.py` | 命令行各步骤 |
| `src/animgen/tools/` | Mixamo 检索和重定向、Studio MCP 客户端（stdio）、硬指标、动作库 |
| `scripts/` | Blender 无界面脚本（读 FBX、拼联系表）、说明同步脚本 |
| `studio/src/*.luau` | Studio 端：搭 KeyframeSequence、逐帧截图、特效运行时、IK |
| `library/` | spec、姿势库、rubric、特效模板；`mixamo_raw/` 不进 git |
| `config/animgen.toml` | 动作来源、Studio、目录、硬指标阈值（没有模型配置） |
