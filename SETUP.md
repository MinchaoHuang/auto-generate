# 环境安装清单：PC 推理服务 + Mac 编排

> **2026-12-26 更新**：默认流程由 agent 自己写动作，只需要第 4 节的 Mac 部分（Studio、Blender、Python）。
> PC、CUDA 和各模型（第 3 节）只在改用 Kimodo 时才装。Kimodo 已在 PC 的 WSL 里用 pip 装好并跑通；
> MotionBricks、HY-Motion 和 3.5 的 HTTP 服务没有装。项目依赖用 `pip install -e .`，不用 4.5 的 `uv init`。

2026-12-17 · 配套立项书：[proposal.md](proposal.md)

## 结论先行

- **3090 能跑三个模型，但一次只能放一个。** Kimodo 全 GPU 运行约需 17 GB，HY-Motion 官方最低 26 GB（Lite 版 24 GB），三者不能同时常驻显存。推理服务要按需加载、用完释放。
- **HY-Motion 在 24 GB 上也不是开箱即用**（如果做内部对比的话）。 显存大头是文本编码器 Qwen3-8B，要靠量化、把文本编码挪到 CPU 或换 Lite 版才放得下，需要实测（见第 4 节）。
- **PC 建议用 WSL2 + Ubuntu 22.04，不直接在 Windows 上装。** Kimodo 官方只在 Linux 上开发和测试，Windows 推荐走 Docker；统一用 WSL2 最省事。
- **本项目要商用（Max 于 2026-12-17 确认），所以只装可以商用的模型和权重。** 可以直接用的是 Kimodo 的 SOMA 权重和 MotionBricks 的 SOMA 权重。**Kimodo-SMPLX-RP 只许非商用研究，已排除。** HY-Motion 列为**暂缓**：可以装在 PC 上做内部对比，但在法务书面确认之前，它生成的动作一律不能上线（见第 2 节）。

## 1. 分工

| 机器 | 角色 | 装什么 |
| --- | --- | --- |
| Windows PC（RTX 3090, 24 GB） | 局域网推理服务 | NVIDIA 驱动、WSL2 Ubuntu 22.04、CUDA（随 PyTorch）、Python、三个模型、一个 HTTP 服务包装层 |
| Mac | Agent 编排 + 引擎验证 | Claude Code、Roblox Studio（开 MCP）、Blender（无界面跑 bpy）、Python 工具链、Git LFS |

调用链：Mac 上的 agent → HTTP 调 PC 生成动作（npz / BVH）→ Mac 上 Blender 重定向到 R15 → Studio MCP `execute_luau` 搭 KeyframeSequence 预览。

## 2. 模型速查（2026-12-17 查证）

| 模型 | 用哪个权重 | 显存 | 系统 | 输出 | 商用 |
| --- | --- | --- | --- | --- | --- |
| **Kimodo** | `Kimodo-SOMA-RP-v1.1`（主）、`Kimodo-SOMA-SEED-v1.1`（备） | 约 17 GB 全 GPU；文本编码放 CPU 后 < 3 GB，但更慢 | 在 Linux 上开发；Windows "应该能用"，推荐 Docker | 自有 npz；可转 SOMA BVH；30 fps，最长 10 秒 | 代码 Apache-2.0；SOMA/G1 权重 NVIDIA Open Model License，可商用。**SMPLX-RP 权重是 R&D 许可，仅限非商用** |
| **MotionBricks** | `MotionBricks-SOMA-RP-v1` | 未公开；官方在 RTX 4090 上测试 | Windows 和 Linux x86-64 都测过；需要 NVIDIA GPU + TensorRT | 30 fps；官方示例动作是 BVH；生成结果的导出格式未写明 | 代码 Apache-2.0；权重 NVIDIA Open Model Agreement，允许商用；**示例动作只限评估**；TensorRT 有自己的许可 |
| **HY-Motion 1.0**（⏸ 暂缓） | `HY-Motion-1.0-Lite`（先试）、`HY-Motion-1.0` | 官方最低：完整版 26 GB，Lite 24 GB（不含 prompt 改写 LLM） | macOS / Windows / Linux | SMPL-H 骨架 22 关节（不含手），30 fps | 腾讯 HY-Motion 社区许可：一般公司和个人可免费商用，月活超过 1 亿的平台除外；**许可地域不含欧盟、英国和韩国** |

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
| ✅ 可用 | Roblox `generate_animation` | 平台原生功能，产出直接是 R15 |
| ✅ 可用 | `Kimodo-SOMA-RP-v1.1`、`Kimodo-SOMA-SEED-v1.1`（及 v1） | NVIDIA Open Model License，HF 页面写明可以商用 |
| ✅ 可用 | `MotionBricks-SOMA-RP-v1` | NVIDIA Open Model Agreement，允许商用 |
| ✅ 可用 | Kimodo / MotionBricks 代码 | Apache-2.0 |
| ✅ 可用，有义务 | Llama-3-8B-Instruct（Kimodo 文本编码器） | 见上表：标注、用途限制、可接受使用政策 |
| ⛔ 排除 | `Kimodo-SMPLX-RP-v1` | NVIDIA R&D 许可，仅限非商用研究。**不下载** |
| ⛔ 排除 | MotionBricks 仓库里的示例动作（`assets/motions/`） | 只许可用于评估，不能当素材，也不能进范例库 |
| ⛔ 排除 | SMPL-H / SMPL-X 人体模型文件 | 见上表 |
| ⛔ 排除 | G1 系列权重 | license 可商用，但那是机器人骨架，和本项目无关，不用下 |
| ⏸ 暂缓 | HY-Motion 1.0 / Lite | 见下文。只能装来做内部对比，产出不能上线 |

### HY-Motion 的商用风险

**按许可原文，它不能用在全球上线的游戏里**（[License.txt](https://github.com/Tencent-Hunyuan/HY-Motion-1.0/blob/master/License.txt)，2026-12-26 核对，不是法律意见）：

1. **地域限制（§5c）。** 模型和它的产出都不能在欧盟、英国、韩国使用、分发或展示，而 Roblox 游戏面向全球。
2. **月活门槛（§4）。** 模型发布时，被许可方全部产品的月活超过 100 万，就要另外向腾讯申请。之前写的 1 亿是错的。

**处理方式：**
- 在拿到腾讯或法务的**书面**确认之前，HY-Motion 生成的动作不能进审核队列的发布环节，也不能进范例库和姿势库（否则会经过检索复用"洗"进其他动作）。
- 管线里每个 clip 都记录 `source_model`；`submit` 遇到许可状态为暂缓的来源，直接拦截。
- 立项书原来分给 HY-Motion 的"表情动作、庆祝、杂项"，现在由动作程序做。
- 是否发邮件问腾讯，由 Max 或游戏团队决定；这一步不会由 agent 自动去做。

## 3. PC 端（Windows + RTX 3090）

### 3.1 基础环境

1. **更新 NVIDIA 驱动**（Windows 侧装最新 Game Ready 或 Studio 驱动即可，WSL2 共用这个驱动，WSL 里**不要**再装 Linux 驱动）。
2. **装 WSL2 + Ubuntu 22.04**：管理员 PowerShell 里 `wsl --install -d Ubuntu-22.04`，重启。
3. 在 Ubuntu 里确认 GPU 可见：`nvidia-smi`。
4. **局域网访问**：Windows 11 可在 `%UserProfile%\.wslconfig` 里设 `[wsl2]` `networkingMode=mirrored`，让 WSL 里的服务直接用 PC 的局域网 IP；再在 Windows 防火墙放行服务端口（比如 8000）。只对局域网开放，不要暴露到公网。
5. Ubuntu 里装基础工具：
   ```bash
   sudo apt update && sudo apt install -y git git-lfs build-essential
   git lfs install
   # Python 环境管理：Kimodo 文档用 conda，MotionBricks 用 uv，两样都装
   curl -LsSf https://astral.sh/uv/install.sh | sh
   # Miniconda 按官网说明安装
   ```
6. 磁盘：三个模型连同文本编码器，预留 **至少 100 GB**（Llama-3-8B 和 Qwen3-8B 各约 16 GB，权重和 TensorRT 缓存另算；此数为估算）。内存建议 32 GB 以上，文本编码器放 CPU 时会吃内存。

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
- 转 BVH 交给 Blender：`kimodo_convert motion_kimodo.npz motion.bvh --bvh_standard_tpose`（默认 rest pose 是 BONES-SEED 姿势，加这个参数改成标准 T-pose，重定向更省事）。
- 装不上时改走官方 Docker 方案（文档里有单独页面）。
- **只下载 SOMA 系列权重**（`Kimodo-SOMA-RP-v1.1`、`Kimodo-SOMA-SEED-v1.1`）。`Kimodo-SMPLX-RP-v1` 不能商用，已排除，不要下载。也不要用 SMPL-X 相关的格式转换（`AMASS .npz`），那条路要用到 SMPL-X 人体模型。
- 申请 Llama-3-8B-Instruct 访问权限时，需要同意 Meta Llama 3 社区许可（义务见第 2 节）。

### 3.3 MotionBricks

```bash
git clone https://github.com/NVlabs/motionbricks.git && cd motionbricks
git lfs pull
uv sync
uv run python -m app.inbetweener_demo   # 首次会构建 TensorRT plan，要几分钟，缓存在 .trt-cache/
```

- 依赖 `tensorrt-cu12`，WSL2 下 TensorRT 能否顺利构建需要实测；不行就在 Windows 原生装（官方在 Windows 上测过）。
- **待验证**：MotionBricks 定位是实时生成，官方没写离线批量导出接口。Runtime API 文档里有两个不带界面的生成脚本，要看能否改造成"输入目标姿势和根轨迹 → 输出 BVH"。
- 不要把仓库里的示例动作（`assets/motions/`）当素材用，它们只许可用于评估。

### 3.4 HY-Motion 1.0（⏸ 暂缓：只用于内部对比）

> **商用状态：暂缓。** 法务书面确认前，HY-Motion 的产出不能上线，也不能进范例库和姿势库（原因见第 2 节）。这一节可以先跳过；要装也只是为了和其他生成器比质量。权重下载页会要求同意腾讯的社区许可，下载前先通读 `License.txt`。

```bash
conda create -n hymotion python=3.10 && conda activate hymotion   # Python 版本官方未写，3.10 为假设
# 先按 pytorch.org 装 PyTorch（官方未指定版本）
git clone https://github.com/Tencent-Hunyuan/HY-Motion-1.0.git && cd HY-Motion-1.0
git lfs pull
pip install -r requirements.txt
# 权重按 ckpts/README.md 从 huggingface.co/tencent/HY-Motion-1.0 下载到 ckpts/tencent/
python3 local_infer.py --model_path ckpts/tencent/HY-Motion-1.0-Lite
```

**24 GB 显存的应对顺序（需要实测，以下按改动从小到大排）：**

1. 先跑 Lite 版（官方最低 24 GB，正好卡线）。
2. 关掉 prompt 改写：`DISABLE_PROMPT_ENGINEERING=True`。改写模型是从 Qwen3-30B-A3B 微调的，24 GB 上肯定放不下，改写这一步交给 Mac 上的 agent 自己做。
3. 官方省显存建议：`--num_seeds=1`、prompt 少于 30 词、动作短于 5 秒。
4. 文本编码器 Qwen3-8B 在 bf16 下约 16 GB，是显存大头。可以把它 8-bit/4-bit 量化或放到 CPU 先算 embedding，再把 DiT 放 GPU。**这需要改代码，官方没提供开关**。
5. 半精度（fp16/bf16）：官方未写明默认精度。一篇第三方部署教程用了 fp16 + batch 1 + 单 seed（[CSDN](https://tencentcloud.csdn.net/69eaf43754b52172bc6fb180.html)），但它的目标卡也是 26 GB 以上，24 GB 能否跑通没有说。
6. 都不行再考虑临时租一张 48 GB 卡跑完整版。

多采样排序时，每个候选单独跑一次（`num_seeds=1` 循环），不要一次出 N 个。

### 3.5 推理服务包装

三个模型环境各不相同（Python 版本、TensorRT），建议**每个模型一个独立进程**，前面放一个很薄的调度服务：

- 对外接口：`POST /generate {model, spec}` → 返回 npz/BVH 文件；`GET /health`。
- 调度服务保证同一时间只有一个模型占显存：收到请求时卸载其他模型，加载目标模型。同类请求攒批，减少来回切换。
- 实现用 FastAPI 即可，这部分代码进项目仓库，不在本清单范围。

### 3.6 git 任务队列 worker（Mac 一条命令跑全流程）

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
brew install git git-lfs uv
git lfs install
```

### 4.2 Claude Code

按官方说明安装 Claude Code，作为 agent 的 MCP 客户端。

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
5. 本项目要用的工具：`execute_luau`、`generate_animation`、`start_stop_play`、`screen_capture`、`insert_asset`。`save_place` 不会发布，可以放心用。

来源：[Studio MCP 文档](https://create.roblox.com/docs/studio/mcp)

### 4.4 Blender（无界面重定向）

1. 从 blender.org 装 Blender（Apple Silicon 版）。版本选当前 LTS，具体版本号待定，**全项目固定一个版本**，bpy 脚本对版本敏感。
2. 无界面运行：`/Applications/Blender.app/Contents/MacOS/Blender -b -P retarget_r15.py -- 参数`
3. 准备官方 R15 mannequin 作为重定向目标，从 Roblox 官方资源下载（[Maya 导出指南](https://create.roblox.com/docs/art/characters/export-avatar-animations-from-maya) 里给出了关节层级要求）。
4. 输入：Kimodo 的 SOMA BVH（标准 T-pose）、HY-Motion 的 SMPL-H 22 关节数据、MotionBricks 的 BVH。三种骨架各写一份到 R15 的映射表。

### 4.5 项目 Python 环境

```bash
cd ~/Documents/GitHub/auto-generate
uv init && uv add numpy scipy requests fastapi
```

硬指标脚本（脚滑、穿模、循环接缝）和调 PC 的客户端都放这里。

### 4.6 没有 Studio 和 Blender 的机器（云端）

```bash
bash scripts/setup_offline.sh
```

它装系统的 EGL 库，并在 `.venv-bpy/` 里装 pip 上的 [`bpy`](https://pypi.org/project/bpy/)（Blender 官方的 Python 包，GPL，和 Blender 本体一样只当工具用，不随游戏分发），再把 [`luau`](https://github.com/luau-lang/luau/releases) 命令行（0.751，MIT）放进 `.tools/`，离线看特效用。
`[studio] client = "auto"` 时没装 Studio 就用离线渲染截帧，不用改配置。`bpy` 每个版本只支持一个 Python 小版本（5.3 是 3.13），报找不到包时用 `PYTHON=python3.13 bash scripts/setup_offline.sh`。

## 5. 装完的验收

| 检查 | 怎么测 | 通过标准 |
| --- | --- | --- |
| PC GPU | WSL 里 `nvidia-smi` | 看到 3090 和 24 GB |
| Kimodo | 跑官方 quick start 生成一段动作 | 出 npz，能转 BVH |
| MotionBricks | `uv run python -m app.inbetweener_demo` | demo 能跑，TensorRT plan 构建成功 |
| HY-Motion（可选，仅内部对比） | Lite 版 + 关 prompt 改写，生成 3 秒动作 | 不 OOM；记录峰值显存 |
| 局域网 | Mac 上 `curl http://<PC 的 IP>:8000/health` | 返回 OK |
| Studio MCP | Claude Code 里调 `get_studio_state` | 有返回，Studio 显示已连接 |
| Blender | `Blender -b --python-expr "import bpy; print(bpy.app.version)"` | 打印版本号 |

## 6. 待确认 / 不确定项

- [x] **HY-Motion 能否商用**：按许可原文不能用于全球上线的游戏；除非拿到腾讯书面许可
- [ ] Llama 3 的 "Built with Meta Llama 3" 标注对我们是否必需（保守做法：先写进使用文档）
- [ ] CLIP-L 的 license（只在 HY-Motion 用到）
- [ ] HY-Motion 在 3090 上能否跑通，用哪套省显存组合（第 3.4 节；只在决定做内部对比时才需要）
- [ ] MotionBricks 能否离线批量导出，TensorRT 在 WSL2 下是否正常
- [x] Kimodo 在 WSL2 下直接 pip 装可行，不用 Docker（2026-12-19）
- [ ] Blender 固定哪个版本
- [ ] HY-Motion 输出的具体文件格式（论文只写了 SMPL-H 22 关节 + 30 fps，仓库没写导出格式）
