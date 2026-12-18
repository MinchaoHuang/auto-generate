"""外部模型输出（SOMA 等标准人体）→ R15。实现走 Blender 无界面模式（bpy）。

R15 没有脊柱中段和手指，重定向后要检查扭曲。
TODO（MVP 第 4 步）：写 scripts/retarget_r15.py，用 `blender -b -P` 调用。
"""

from __future__ import annotations

from animgen.datatypes import Candidate


def retarget_r15(cand: Candidate) -> Candidate:
    if cand.rig == "R15":
        return cand
    raise NotImplementedError(f"{cand.rig} → R15 重定向还没实现（需要 Blender bpy）")
