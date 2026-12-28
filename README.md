# auto-generate：Infinity Elements 动作量产工具链

给一句话，产出能在 Roblox 里播放的 R15 人形动作，带上挂在动作事件上的特效和脚贴地等程序化修饰。
动作和特效由在本仓库里运行的 agent 会话（Claude Code、Codex 或 Google Antigravity）自己写成程序，
`animgen` 命令负责编译、质检、截帧、组织评审和导出。**不调用任何大模型 API，默认流程不需要 GPU。**

立项书和全部实验结果见 [proposal.md](proposal.md)，给 agent 的规矩见 [AGENTS.md](AGENTS.md)，环境搭建见 [SETUP.md](SETUP.md)。

## 用法

在仓库里打开 agent，说“做一个……的动作”。它按 [`animgen-auto`](.agents/skills/animgen-auto/SKILL.md) skill 走完：
写动作程序 → 编译和硬指标 → 截帧（Studio，没有就离线渲染）→ 看图核对、选一版（不打分）→ 写特效 → 两位独立评审（平均 0.7 过线，没过返工）→ 导出。中间不需要人挑选。

```bash
pip install -e .                          # 或者每条命令前加 PYTHONPATH=src，用 python3 -m animgen
animgen check                             # Blender、Studio 连接，截帧用哪种方式
animgen program check library/specs/n1_ground_punch.json   # 离线自查动作程序，不需要 Studio
animgen auto start library/specs/<clip>.json             # 开始；之后按 next_action 做
animgen auto next <clip>                  # 核对、评审或改稿写好后推进
animgen auto status                       # 各动作的状态和下一步
animgen auto resume <clip>.json           # 在 Mac 上接着做云端选定的动作
animgen revise open <来源> "<要改什么>"    # 局部改稿：只动该动的部位和帧，再用 revise check 核对别处没变
animgen dynamic motion <候选.json> --out out/replay      # 逐帧回放，标出单帧跳变，不需要 Studio
```

全部命令见 [`src/animgen/cli.py`](src/animgen/cli.py) 开头。成品在 `out/<clip>/export/`。

**没有 Studio 也能做动作**（云端、Linux）：先跑 `bash scripts/setup_offline.sh`，之后写动作、看图核对都离线完成，特效也能离线边看边写（形状和时机与 Studio 一致，粒子和材质近似）。特效打分、脚滑实测和发布仍要 Studio。

**特效打分和发布的前提**：Roblox Studio 开着一个**未发布的空 place**，并在 Assistant 设置里打开 “Enable Studio as MCP server”；
装了 Blender（`brew install --cask blender`）。改用 Kimodo 生成时才需要带 NVIDIA 显卡的 PC，见 [SETUP.md](SETUP.md)。

## 测试

不需要 Studio 和 Blender。整套串行跑要好几分钟，按文件并行快得多：

```bash
ls tests/test_*.py | xargs -n1 basename | PYTHONPATH=src xargs -P4 -I{} python3 -m unittest discover -s tests -p {}
```

每个 PR 和 main 的每次提交，GitHub 都会自动跑一遍（[tests.yml](.github/workflows/tests.yml)）。

## 目录

| 位置 | 内容 |
| --- | --- |
| `AGENTS.md`、`CLAUDE.md` | 给 agent 的仓库说明（CLAUDE.md 只引用 AGENTS.md） |
| `.agents/skills/`、`agents/` | skill 和子代理的源文件，只改这里 |
| `.claude/`、`.codex/agents/`、`.agents/agents/` | `python3 scripts/sync_agents.py` 生成的各家格式，不要手改 |
| `src/animgen/` | `auto.py`、`rework.py`、`vfx_review.py` 是流程状态机，`steps.py`、`cli.py` 是各步命令，`revise.py` 是局部改稿，`fx_program.py`、`fx_brush.py` 是特效程序和自造画笔 |
| `src/animgen/tools/` | 动作程序编译、硬指标、关键姿势保护、Studio 客户端、各种动作来源和修法 |
| `studio/` | Studio 端和游戏运行时：搭动画、截帧、特效、IK 修饰、播放器；`offline/` 是离线预览用的仿 Roblox API。见 [studio/README.md](studio/README.md) |
| `scripts/` | Blender 渲染、离线特效画图、Kimodo 工具、环境安装 |
| `library/` | spec、动作程序、rubric、特效模板和自造画笔、考试记录，见 [library/README.md](library/README.md) |
| `docs/`、`benchmarks/` | [建模和评测工具](docs/game-toolkit.md)、[逐帧复核](docs/dynamic-review.md)、研究附件和证据 |
| `config/animgen.toml` | 动作来源、Studio、目录、硬指标阈值（没有模型配置） |
