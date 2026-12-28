# 环境搭建

**默认流程只需要一台装了 Roblox Studio 和 Blender 的 Mac（第 4 节），或一台没有 Studio 的云端 / Linux 机器（4.6 节，做到特效草稿为止）。不需要 GPU，不调任何大模型 API。**

带 NVIDIA 显卡的 PC（第 3 节）只在改用 Kimodo 生成动作时才需要。Kimodo 已在 PC 的 WSL 里用 pip 装好并跑通（2026-12-19）。
MotionBricks 和 HY-Motion 都没有装：前者没有接入，后者的许可不允许用在全球上线的游戏里（第 2 节）。

2026-12-17 首版，2026-12-28 按现状整理 · 立项书：[proposal.md](proposal.md)

## 1. 分工

| 机器 | 角色 | 装什么 |
| --- | --- | --- |
| Mac（默认） | agent 会话 + 引擎验证：写动作和特效、截帧、评审、发布 | agent（Claude Code 等）、Roblox Studio（开 MCP）、Blender、luau、Python |
| 云端 / Linux（可选） | 同一套流程，离线截帧和预览特效；特效打分和发布回到 Mac | `bash scripts/setup_offline.sh` |
| Windows PC（RTX 3090，可选） | 只在改用 Kimodo 时生成动作 | NVIDIA 驱动、WSL2 Ubuntu、Kimodo |

**本项目要商用（Max 2026-12-17 确认），只装可以商用的模型和权重。** 可以用的是 Kimodo 和 MotionBricks 的 SOMA 权重；Kimodo-SMPLX-RP 只许非商用研究，已排除。

## 2. 模型速查（2026-12-17 查证）

| 模型 | 用哪个权重 | 显存 | 系统 | 输出 | 商用 |
| --- | --- | --- | --- | --- | --- |
| **Kimodo** | `Kimodo-SOMA-RP-v1.2`（实际在用，2026-12-19）；查证时是 v1.1，备选 `Kimodo-SOMA-SEED-v1.1` | 约 17 GB 全 GPU；文本编码放 CPU 后 < 3 GB，但更慢 | 在 Linux 上开发；Windows "应该能用"，推荐 Docker | 自有 npz；可转 SOMA BVH；30 fps，最长 10 秒 | 代码 Apache-2.0；SOMA/G1 权重 NVIDIA Open Model License，可商用。**SMPLX-RP 权重是 R&D 许可，仅限非商用** |
| **MotionBricks** | `MotionBricks-SOMA-RP-v1` | 未公开；官方在 RTX 4090 上测试 | Windows 和 Linux x86-64 都测过；需要 NVIDIA GPU + TensorRT | 30 fps；官方示例动作是 BVH；生成结果的导出格式未写明 | 代码 Apache-2.0；权重 NVIDIA Open Model Agreement，允许商用；**示例动作只限评估**；TensorRT 有自己的许可 |
| **HY-Motion 1.0**（⏸ 暂缓，未装） | `HY-Motion-1.0-Lite`（先试）、`HY-Motion-1.0` | 官方最低：完整版 26 GB，Lite 24 GB（不含 prompt 改写 LLM） | macOS / Windows / Linux | SMPL-H 骨架 22 关节（不含手），30 fps | 腾讯 HY-Motion 社区许可：月活超过 100 万要另外申请；**许可地域不含欧盟、英国和韩国** |

来源：[Kimodo README](https://raw.githubusercontent.com/nv-tlabs/kimodo/58e781898b3d7e328a676a75d3e338c45dce3ad9/README.md)、[Kimodo 安装文档](https://research.nvidia.com/labs/sil/projects/kimodo/docs/getting_started/installation.html)、[Kimodo-SMPLX-RP-v1](https://huggingface.co/nvidia/Kimodo-SMPLX-RP-v1)、[Kimodo-SOMA-SEED-v1.1](https://huggingface.co/nvidia/Kimodo-SOMA-SEED-v1.1)、[Kimodo 格式转换](https://research.nvidia.com/labs/sil/projects/kimodo/docs/user_guide/motion_convert.html)、[MotionBricks GitHub](https://github.com/NVlabs/motionbricks)、[HY-Motion GitHub](https://github.com/Tencent-Hunyuan/HY-Motion-1.0)、[HY-Motion HF](https://huggingface.co/tencent/HY-Motion-1.0)、[HY-Motion 论文](https://arxiv.org/html/2512.23464)、[CGWORLD（月活条款）](https://cgworld.jp/flashnews/01-202601-HY-Motion.html)、[HY-Motion issue #49（地域限制）](https://github.com/Tencent-Hunyuan/HY-Motion-1.0/issues/49)

### 附带依赖的 license

| 依赖 | 谁用 | 商用结论 |
| --- | --- | --- |
| `meta-llama/Meta-Llama-3-8B-Instruct` | Kimodo 文本编码 | **可以商用，但有义务。** Meta Llama 3 社区许可：上月月活超过 7 亿才需要另找 Meta 授权；分发用到它的产品时要在网站、界面或文档里醒目标注 "Built with Meta Llama 3"；不能用它或它的输出去改进其他大语言模型；要遵守它的可接受使用政策（[HF 模型页](https://huggingface.co/meta-llama/Meta-Llama-3-8B-Instruct)）。我们只在内部用它把文本编码成向量，游戏里分发的是动画而不是模型。动画算不算"用到它的产品"、要不要标注，请法务一并确认；保守做法是在使用文档里写上这句标注 |
| Qwen3-8B | HY-Motion 文本编码 | Apache-2.0，可以商用（[HF 模型页](https://huggingface.co/Qwen/Qwen3-8B)） |
| CLIP-L | HY-Motion 文本编码 | license 待核对 |
| SMPL-H / SMPL-X 人体模型文件 | HY-Motion 输出骨架、可视化 | MPI 的人体模型文件通常有自己的非商用条款，**本清单未逐条核对**。管线里**不下载、不使用**这些模型文件；重定向只用关节旋转和我们自己定义的骨架 |
| Bones Rigplay 1 数据集 | Kimodo / MotionBricks 的 RP 权重 | Kimodo README 说它"商用友好"；以权重 HF 页面上的许可为准（SOMA 系列已写明可以商用） |

### 商用规则：哪些能用，哪些排除

| 状态 | 模型 / 资源 | 理由 |
| --- | --- | --- |
| ✅ 可用（还没试过） | Roblox `generate_animation` | 平台原生功能，产出直接是 R15。2026-12-21 起出现在 Studio MCP 里，还没调用过 |
| ✅ 可用 | `Kimodo-SOMA-RP-v1.2`、`Kimodo-SOMA-RP-v1.1`、`Kimodo-SOMA-SEED-v1.1`（及 v1） | NVIDIA Open Model License，HF 页面写明可以商用 |
| ✅ 可用 | `MotionBricks-SOMA-RP-v1` | NVIDIA Open Model Agreement，允许商用 |
| ✅ 可用 | Kimodo / MotionBricks 代码 | Apache-2.0 |
| ✅ 可用，有义务 | Llama-3-8B-Instruct（Kimodo 文本编码器） | 见上表：标注、用途限制、可接受使用政策 |
| ⛔ 排除 | `Kimodo-SMPLX-RP-v1` | NVIDIA R&D 许可，仅限非商用研究。**不下载** |
| ⛔ 排除 | MotionBricks 仓库里的示例动作（`assets/motions/`） | 只许可用于评估，不能当素材，也不能进范例库 |
| ⛔ 排除 | SMPL-H / SMPL-X 人体模型文件 | 见上表 |
| ⛔ 排除 | G1 系列权重 | license 可商用，但那是机器人骨架，和本项目无关，不用下 |
| ⏸ 暂缓 | HY-Motion 1.0 / Lite | 见下文。没有装；产出不能上线 |

### HY-Motion 的商用风险

**按许可原文，它不能用在全球上线的游戏里**（[License.txt](https://github.com/Tencent-Hunyuan/HY-Motion-1.0/blob/master/License.txt)，2026-12-26 核对，不是法律意见）：

1. **地域限制（§5c）。** 模型和它的产出都不能在欧盟、英国、韩国使用、分发或展示，而 Roblox 游戏面向全球。
2. **月活门槛（§4）。** 模型发布时，被许可方全部产品的月活超过 100 万，就要另外向腾讯申请。之前写的 1 亿是错的。

**处理方式：**
- 在拿到腾讯或法务的**书面**确认之前，HY-Motion 生成的动作不能发布，也不能进 `library/`。
- 代码里没有 HY-Motion 的生成器，`config/animgen.toml` 也没有它的选项。
- 立项书原来分给 HY-Motion 的"表情动作、庆祝、杂项"，现在由动作程序做。
- 是否发邮件问腾讯，由 Max 或游戏团队决定；这一步不会由 agent 自动去做。

## 3. PC 端（Windows + RTX 3090，只在改用 Kimodo 时需要）

### 3.1 基础环境

1. **更新 NVIDIA 驱动**（Windows 侧装最新 Game Ready 或 Studio 驱动即可，WSL2 共用这个驱动，WSL 里**不要**再装 Linux 驱动）。
2. **装 WSL2 + Ubuntu**（现在用的是 24.04）：管理员 PowerShell 里 `wsl --install -d Ubuntu-24.04`，重启。
3. 在 Ubuntu 里确认 GPU 可见：`nvidia-smi`。
4. Ubuntu 里装基础工具：
   ```bash
   sudo apt update && sudo apt install -y git git-lfs build-essential
   git lfs install
   # Python 环境：Kimodo 文档用 conda（Miniconda 按官网装）；现在这台 PC 用的是 venv ~/ml/kimodo/.venv，路径写在 config/animgen.pc.toml
   ```
5. 磁盘：文本编码器 Llama-3-8B 约 16 GB，权重另算。显存峰值约 16 GB（2026-12-19 实测）。

### 3.2 Kimodo

```bash
conda create -n kimodo python=3.10 && conda activate kimodo
# 先按 pytorch.org 装匹配 CUDA 的 PyTorch（>= 2.0 即可）
git clone https://github.com/nv-tlabs/kimodo.git && cd kimodo
pip install "kimodo[all] @ git+https://github.com/nv-tlabs/kimodo.git"
pip install --upgrade huggingface_hub
hf auth login          # 需先在 HF 申请 meta-llama/Meta-Llama-3-8B-Instruct 的访问权限
```

- 显存紧时设 `TEXT_ENCODER_DEVICE=cpu`（降到 < 3 GB，速度变慢）。
- 不用转 BVH：`scripts/kimodo_tools.py` 直接读 npz 里的关节世界旋转，换算成 R15，不经过 Blender。
- 装不上时改走官方 Docker 方案（文档里有单独页面）。
- **只下载 SOMA 系列权重**（在用的是 `Kimodo-SOMA-RP-v1.2`）。`Kimodo-SMPLX-RP-v1` 不能商用，已排除，不要下载。也不要用 SMPL-X 相关的格式转换（`AMASS .npz`），那条路要用到 SMPL-X 人体模型。
- 申请 Llama-3-8B-Instruct 访问权限时，需要同意 Meta Llama 3 社区许可（义务见第 2 节）。

### 3.3 没有安装的部分

- **MotionBricks**：没有接入，走跑和待机现在用动作程序的循环写法。真要装：`git clone https://github.com/NVlabs/motionbricks.git`、`git lfs pull`、`uv sync`，依赖 `tensorrt-cu12`；WSL2 下能否构建、能否离线批量导出都没验证。仓库里的示例动作（`assets/motions/`）只许评估，不能当素材。
- **HY-Motion**：许可不允许上线，不装。以前查到的显存数据见第 2 节：显存大头是文本编码器 Qwen3-8B（bf16 约 16 GB），24 GB 卡要量化或挪到 CPU 才放得下，没有实测。
- **HTTP 推理服务**：原计划在 PC 上包一层局域网接口，没有做，改用下面的 git 任务队列。

### 3.4 git 任务队列 worker（Mac 一条命令跑全流程）

Mac 和 PC 之间没有直连网络，改用 git 传任务：Mac 上 `[generators.kimodo]` 设 `mode = "queue"` 后，缺 Kimodo run 或局部修复结果时，
animgen 往 origin 上的孤儿分支 `animgen-queue` 提交任务（本地 worktree 在 `.animgen-queue/`，已 gitignore），
PC 上的 worker 认领、在 WSL 里跑 Kimodo，再把 `sample_*.json`、`meta.json`、`constraints*.json` 推回队列，Mac 自动拷到 `library/kimodo_runs/` 下。
原始 npz 和日志仍然只留在 PC 上（局部修复要用，所以修复任务也必须由生成它的那台 PC 处理）。

PC 上在仓库根目录（Windows 的 git-bash）开着这个进程：

```bash
PYTHONUTF8=1 PYTHONPATH=src python -m animgen --config config/animgen.pc.toml worker
```

- 先确认 PC 上能 `git push` 到 origin（凭据已保存，不会弹密码框）。第一次运行时如果远端还没有 `animgen-queue` 分支，会自动建。
- worker 每 10 秒拉一次队列，按提交顺序一个个做；单个任务出错只记成该任务的 error，Mac 那边会报出 worker 的错误信息。
- Mac 上等一个任务默认最多 30 分钟（`queue_timeout_s`）；超时多半是 PC worker 没开。
- worker 生成的文件也留在 PC 仓库的工作区里（未提交），和以前在 PC 上直接生成一样。

## 4. Mac 端

### 4.1 基础工具

```bash
xcode-select --install
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
brew install git luau ffmpeg          # luau：检查自造的特效画笔；ffmpeg：复核试玩录像（animgen dynamic play）
brew install --cask blender
```

### 4.2 agent

装 Claude Code（实测过）、Codex 或 Google Antigravity（没实测），在仓库根目录打开。说明文件和 skill 已经在仓库里，不用另外配置。

### 4.3 Roblox Studio + MCP

1. 安装最新版 Roblox Studio。
2. Studio 里打开 **Assistant → … → Manage MCP Servers**，打开 **Enable Studio as MCP server**。
3. 连接 Claude Code，三选一：
   - Studio 的 **Assistant Settings → MCP Servers → Quick connect** 里打开 Claude Code（没出现就装好 Claude Code 后重启 Studio）；
   - 或在 MCP 配置里加：
     ```json
     {
       "mcpServers": {
         "Roblox_Studio": {
           "command": "/Applications/RobloxStudio.app/Contents/MacOS/StudioMCP"
         }
       }
     }
     ```
4. 重启 Claude Code，在 Manage MCP Servers 里看到绿色指示灯即连接成功。
5. `animgen` 自己用 stdio 直接连 StudioMCP，只连 Studio 时上面第 3 步可以不做；开着一个**未发布的空 place**，跑 `animgen check` 看是否连上。

来源：[Studio MCP 文档](https://create.roblox.com/docs/studio/mcp)

### 4.4 Blender

用来离线画方块人自查图、没有 Studio 时截帧、读 Mixamo 的 FBX 和道具建模。本项目实测过 5.3.1。不在默认位置时在 `config/animgen.toml` 的 `[generators.mixamo] blender` 里写路径。

### 4.5 项目 Python 环境

需要 Python 3.10 以上（测试在 3.13 上跑）。在仓库根目录：

```bash
pip install -e .
animgen check
```

不想装成命令时，每条命令前加 `PYTHONPATH=src`，用 `python3 -m animgen`。离线预览特效要 `numpy` 和 `pillow`，跑测试再加 `pytest`、`pytest-xdist`。

### 4.6 没有 Studio 和 Blender 的机器（云端）

```bash
bash scripts/setup_offline.sh
```

它装系统的 EGL 库，并在 `.venv-bpy/` 里装 pip 上的 [`bpy`](https://pypi.org/project/bpy/)（Blender 官方的 Python 包，GPL，和 Blender 本体一样只当工具用，不随游戏分发），再把 [`luau`](https://github.com/luau-lang/luau/releases) 命令行（0.751，MIT）放进 `.tools/`，离线看特效用。
`[studio] client = "auto"` 时没装 Studio 就用离线渲染截帧，不用改配置。`bpy` 每个版本只支持一个 Python 小版本（5.3 是 3.13），报找不到包时用 `PYTHON=python3.13 bash scripts/setup_offline.sh`。

## 5. 装完的验收

| 检查 | 怎么测 | 通过标准 |
| --- | --- | --- |
| Studio、Blender | `animgen check` | 都打勾；没装 Studio 的机器显示用离线渲染 |
| 写动作 | `animgen program check library/specs/n1_ground_punch.json` | 没有 problems 和 errors，出两张方块人图 |
| Kimodo（可选） | PC 上 `animgen --config config/animgen.pc.toml preview <spec>` | `library/kimodo_runs/<clip>/r0/` 里有样本 |
| 任务队列（可选） | PC 上开 `worker`，Mac 上 `animgen auto start <kimodo 的 spec>` | Mac 自动拿到样本 |

## 6. 待确认

- [x] **HY-Motion 能否商用**：按许可原文不能用于全球上线的游戏；除非拿到腾讯书面许可
- [x] Kimodo 在 WSL2 下直接 pip 装可行，不用 Docker（2026-12-19）
- [ ] Llama 3 的 "Built with Meta Llama 3" 标注对我们是否必需（只在用 Kimodo 时有关；保守做法：先写进使用文档）
