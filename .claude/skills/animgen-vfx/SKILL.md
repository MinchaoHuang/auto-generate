---
name: animgen-vfx
description: 给选定的 R15 动作配特效和程序化修饰：在关键帧放 KeyframeMarker，选特效模板写 vfx.json，用 animgen vfx 在 Studio 里看特效截帧、查 marker 同步和锁脚/看向效果，导出给游戏用的特效计划。人挑完动作（或排名出来后）需要配特效时使用。
---

# 给动作配特效

动作已经选定（`out/<clip>/picked.json`；没有的话用排名第一）。你是特效师：判断放在哪一帧、用什么效果，
确定性的活交给 `animgen vfx`。

## 1. 找关键帧
- 看 `out/<clip>/captures/<候选>/sheet.png` 和 `out/<clip>/candidates/<候选>.json`。
- 用 FK 量手、脚的轨迹最准（正面截图看不出前后）：
  `PYTHONPATH=src python3 -c "from animgen.tools.motion_ops import fk_frame; ..."`，`fk_frame(cand, f)["RightHand"][1]` 是手在根坐标系里的位置（y 向上，-z 向前）。
- 常见放法：蓄力 = 手举到最高或收到最近；释放 / 命中 = 手推到最远的那一帧；庆祝高潮 = 双手到顶。

## 2. 写 `out/<clip>/vfx.json`
```json
{
  "candidate": "<候选 id，可省略>",
  "note": "为什么这么放",
  "markers": [{"name": "cast", "frame": 34}],
  "effects": [
    {"marker": "cast", "template": "element_burst", "attach": "RightHand", "params": {"count": 70}},
    {"marker": "cast", "template": "glow", "attach": "RightHand", "params": {"duration": 0.5}},
    {"marker": "cast", "template": "camera_shake", "params": {"amplitude": 0.25}}
  ],
  "procedural": [{"layer": "foot_plant"}, {"layer": "look_at", "params": {"weight": 0.5, "offset": [-4, 0.5, -7]}}]
}
```
- 模板在 `library/vfx_templates/`，参数写在每个文件开头：`element_burst`（粒子爆发）、`glow`（闪光）、
  `trail`（拖尾，挂在会挥动的部件上，持续 duration 秒）、`camera_shake`（只在本地玩家客户端生效）、
  `sound`（Audio API，需要音频资产 id，没有就别加）。
- 颜色不要写死：元素由运行时传入（玩家当前光环），调色板在 `Elements.luau`。
- 挂点用 R15 部件名（RightHand、LeftHand、Head、UpperTorso、HumanoidRootPart……）。
- 程序化修饰：`foot_plant`（锁脚，站着的脚在淡入淡出和原地动作里不滑）基本都加；`look_at`（头和上身转向目标）
  只在动作有朝向对象时加。

## 3. 运行
`PYTHONPATH=src python3 -m animgen vfx <clip> --playtest`
- 编辑模式下挂特效逐帧播放，每个 marker 截 3 张（当帧、+3、+8 帧），火和水两种元素 × Masculine 和 Block，
  拼成 `out/<clip>/vfx/sheet.png`。特效按 0.2 倍慢放截图，和动画时间对得上（编辑模式下粒子不到 1 秒就不画了）。
- 记录每个 marker 实际触发的时间，`max_sync_error_frames` 应 ≤ 1。
- `--playtest` 会启动并停止 playtest（只在测试 place 里），从默认 idle 淡入播放两遍（不加 / 加程序化修饰），
  比较脚底最低高度、接触时脚滑和头朝目标的程度。IKControl 在编辑模式下不生效，所以这一步必须在 playtest 里。
- 看 sheet：特效位置对不对、大小是否盖住角色、两种元素是否都看得清。不满意就改 vfx.json 再跑。

## 4. 交付
`out/<clip>/export/` 里有 `<clip>.vfx.luau`（特效计划 + marker + 建议淡入淡出时间，游戏里交给
`studio/src/VfxRuntime.luau` 的 `bind`）和 `<clip>.keyframes.json`（带 marker 的动作数据）。
连同 sheet 一起给人审核。程序化修饰的运行时代码在 `studio/src/ProceduralLayers.luau`。

## 规矩
- 只在测试 place 里跑（命令会检查 PlaceId）。不发布、不上传资产。
- 特效风格最终要和游戏现有 VFX 对齐（负责人 ADAMmrkeks），现在的模板和调色板是占位。
