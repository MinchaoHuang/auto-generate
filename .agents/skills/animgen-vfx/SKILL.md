---
name: animgen-vfx
description: 给选定的 R15 动作配特效和程序化修饰：在关键帧放 KeyframeMarker，选特效模板写 vfx.json，用 animgen vfx 在 Studio 里看特效截帧、查 marker 同步和锁脚/看向效果，导出给游戏用的特效计划。人挑完动作（或排名出来后）需要配特效时使用。
---

# 给动作配特效

动作已经选定（`out/<clip>/picked.json`；没有的话用排名第一）。你是特效师：判断放在哪一帧、用什么效果，
确定性的活交给 `animgen vfx`。

## 0. 先让工具出草稿：`animgen vfx-auto <clip>`
- 读 `out/<clip>/selected.json`（全流程写的；没有就按 picked.json → ranking.json 找选定候选），用 FK 找节拍
  （windup 蓄力、release 出手、impact 受击、peak 高潮、hold_start/hold_end 定格、airborne 离地、land 落地），
  按动作类型（strike / jump / cheer / aura / hit / sad / gesture，从需求原句关键词和 category 判断）选配方，
  写 `library/vfx_plans/<clip>.json` 和 `out/<clip>/vfx.json`。草稿里的 `auto` 块写了每个 marker 的来由。
- 已有定稿计划（没有 `auto` 块）时不覆盖，草稿另存 `out/<clip>/vfx.auto.json`；要替换加 `--force`。
- 你的工作是**审草稿**：对照截帧和下面第 1 节的 FK 方法确认帧对不对、配方合不合动作的意思，按 design.md 的规则改，
  改完把 `auto` 块删掉（表示已定稿），再跑第 3 步。草稿明显对的话可以直接用。
- 同时审多个 clip 时，每个 clip 派一个子代理（只改计划，不碰 Studio），Studio 步骤由主会话串行跑。

## 1. 找关键帧
- 看 `out/<clip>/captures/<候选>/sheet.png` 和 `out/<clip>/candidates/<候选>.json`。
- 用 FK 量手、脚的轨迹最准（正面截图看不出前后）：
  `PYTHONPATH=src python3 -c "from animgen.tools.motion_ops import fk_frame; ..."`，`fk_frame(cand, f)["RightHand"][1]` 是手在根坐标系里的位置（y 向上，-z 向前）。
- 常见放法：蓄力 = 手举到最高或收到最近；释放 / 命中 = 手推到最远的那一帧；庆祝高潮 = 双手到顶。

## 2. 写 `out/<clip>/vfx.json`
先读 [design.md](design.md)（特效设计分册：动作节点 → 配方、光影分层、元素风格、性能预算、自检清单）。
优先用**配方**（`library/vfx_recipes/`：`windup` 蓄力、`swing` 挥动、`impact` 释放/命中、`peak` 高潮/定格、
`aura_reveal` 光环亮相），一个节点一条；需要微调时直接写模板条目，两种可以混用。
```json
{
  "candidate": "<候选 id，可省略>",
  "note": "为什么这么放",
  "markers": [{"name": "raise", "frame": 9}, {"name": "cast", "frame": 34}],
  "effects": [
    {"marker": "raise", "recipe": "swing", "attach": "$hands"},
    {"marker": "cast", "recipe": "impact", "attach": "RightHand", "intensity": 1.2, "skip": ["post_fx"]},
    {"marker": "cast", "template": "shockwave", "params": {"parts": ["ring"], "radius": 6}, "delay": 0.05, "min_quality": 0.5}
  ],
  "procedural": [{"layer": "foot_plant"}, {"layer": "look_at", "params": {"weight": 0.5, "offset": [-4, 0.5, -7]}}]
}
```
- 配方条目：`recipe`、`attach`（替换配方里的 `$attach`；`$hands`、`$feet` 展开成左右两个）、`intensity`（乘到每层）、
  `params`（`{模板名: {参数: 值}}` 覆盖）、`skip`（不要的模板）、`delay`。`animgen vfx` 先展开配方再验证、导出。
- 模板条目通用字段：`delay`（marker 后再等几秒，同节点错开层次）、`min_quality`（画质低于它跳过）。
- 模板在 `library/vfx_templates/`（小写文件名；参数写在每个文件开头）：
  - 高级层：`particle_burst`（多层粒子：闪光、火花、余烬、冲击环、烟雾）、`trail_layers`（三层拖尾 + 火花）、
    `light_rig`（动态打光：主光、顶部勾边、脚下打光，带包络和闪烁）、`post_fx`（Bloom / 调色 / 白闪 / SunRays / 景深，
    拉起后复原）、`highlight`（全身轮廓光）、`camera_impulse`（震动 + FOV 冲击，复原）、`shockwave`（地面冲击环、光柱、尘浪）、
    `aura_field`（持续光环场）。
  - 基础层（老计划还在用）：`element_burst`、`glow`、`trail`、`camera_shake`、`sound`（Audio API，需要音频资产 id，没有就别加）。
- 首字母大写的是共享模块：`Elements.luau`（元素风格表）、`FxKit.luau`（画质、包络、借用复原、内置贴图）。
- 颜色不要写死：元素由运行时传入（玩家当前光环）。
- 挂点用 R15 部件名（RightHand、LeftHand、Head、UpperTorso、HumanoidRootPart……）；省略 = HumanoidRootPart。
- 程序化修饰：`foot_plant`（锁脚，站着的脚在淡入淡出和原地动作里不滑）基本都加；`look_at`（头和上身转向目标）
  只在动作有朝向对象时加。

## 3. 运行
`PYTHONPATH=src python3 -m animgen vfx <clip> --playtest`
- 编辑模式下挂特效逐帧播放，每个 marker 截 3 张（当帧、+3、+8 帧），火和水两种元素 × Masculine 和 Block，
  拼成 `out/<clip>/vfx/sheet.png`。特效按 0.2 倍慢放截图，和动画时间对得上（编辑模式下粒子不到 1 秒就不画了）。
- 记录每个 marker 实际触发的时间，`max_sync_error_frames` 应 ≤ 1。
- `--playtest` 会启动并停止 playtest（只在测试 place 里），从默认 idle 淡入播放两遍（不加 / 加程序化修饰），
  比较脚底最低高度、接触时脚滑和头朝目标的程度。IKControl 在编辑模式下不生效，所以这一步必须在 playtest 里。
- 看 sheet：按 design.md 第 6 节的自检清单过。不满意就改 vfx.json 再跑。
- 编辑模式截图里看得到后期（挂在 Studio 镜头上），看不到镜头冲击（只在 playtest 生效）。镜头冲击、复原和画质降级
  用 `animgen viewer <clip>` 在 playtest 里看：按 1–N 播放，E 换元素，Q 切画质（自动 / 手机 0.5 / 极简 0.3）。

## 4. 交付
`out/<clip>/export/` 里有 `<clip>.vfx.luau`（特效计划 + marker + 建议淡入淡出时间，游戏里交给
`studio/src/VfxRuntime.luau` 的 `bind(track, character, plan, aura, templates, Elements, onFire, FxKit)`；
游戏里把 `library/vfx_templates/` 的模板、Elements、FxKit 都放成 ReplicatedStorage 下的 ModuleScript，在客户端绑定）和 `<clip>.keyframes.json`（带 marker 的动作数据）。
连同 sheet 一起给人审核。程序化修饰的运行时代码在 `studio/src/ProceduralLayers.luau`。

## 规矩
- 只在测试 place 里跑（命令会检查 PlaceId）。不发布、不上传资产。
- 特效风格最终要和游戏现有 VFX 对齐（负责人 ADAMmrkeks），现在的模板和调色板是占位。
