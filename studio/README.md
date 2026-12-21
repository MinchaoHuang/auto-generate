# Studio 端（Luau）

这些脚本由 `animgen` 命令通过 Studio 自带的 StudioMCP（stdio）用 `execute_luau` 执行，Studio 必须开着。BuildKeyframeSequence 和 PlayAndCapture 已在 Studio 0.751 实测可用，其余未实测。


| 文件 | 作用 | 对应 Python |
| --- | --- | --- |
| `src/R15Hierarchy.luau` | R15 关节父子层级，和 `src/animgen/r15.py` 一致 | `r15.py` |
| `src/BuildKeyframeSequence.luau` | 关节旋转 JSON → KeyframeSequence（含 KeyframeMarker）→ 临时动画 ID | `StudioClient.build_keyframe_sequence` |
| `src/PlayAndCapture.luau` | 在 Masculine / Feminine 测试角色上播放，编辑模式下用 `Animator:StepAnimations` 逐帧推进，配合 MCP `screen_capture` 截帧 | `StudioClient.capture` |
| `src/VfxRuntime.luau` | 运行时用 `AnimationTrack:GetMarkerReachedSignal` 触发特效模板 | `VfxArtist.make_vfx` |
| `src/ProceduralLayers.luau` | 运行时程序化修饰：脚贴地（锁脚、补步、贴合不平地面）、看向目标、手部到位；`bind(track, character, layers, opts)` 挂到动作轨道上。已在 Studio 0.751 playtest 实测（2026-12-21） | `animgen vfx --playtest`（`MCPStudio.procedural_check`） |
| `src/ViewerClient.luau` | 候选查看器（LocalScript）：playtest 里按数字键在自己角色和三个测试体型上切换播放候选，E 换特效元素，R 重新摆放测试体型 | `animgen viewer` |

临时 ID 来自 `KeyframeSequenceProvider:RegisterKeyframeSequence`，只在 Studio 里有效，不产生线上资产。
正式发布由动画师审核后 Save to Roblox。

参考：
- Studio MCP：https://create.roblox.com/docs/studio/mcp
- KeyframeSequenceProvider：https://create.roblox.com/docs/reference/engine/classes/KeyframeSequenceProvider
- Animator（StepAnimations）：https://create.roblox.com/docs/reference/engine/classes/Animator
