"""外部模型输出 → R15。

Kimodo（SOMA 骨架）：npz 里已经有每个关节的世界旋转，不需要 Blender。scripts/kimodo_tools.py 在 PC 上把 npz
转成和 Mixamo dump 同格式的 JSON，tools/mixamo.dump_to_candidate(rig="soma") 换算成 R15（2026-12-19 接通）。
Blender（bpy）只在读 FBX（Mixamo）时用。R15 没有脊柱中段和手指，重定向后要检查扭曲。
"""

from __future__ import annotations

from animgen.datatypes import Candidate


def retarget_r15(cand: Candidate) -> Candidate:
    if cand.rig == "R15":
        return cand
    raise NotImplementedError(f"{cand.rig} → R15：生成器应在 generate() 里用 dump_to_candidate 完成重定向")
