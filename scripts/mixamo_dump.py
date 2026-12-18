"""Blender 无界面脚本：读 Mixamo FBX，导出每帧骨骼的世界变换（JSON）。

用法：
  blender -b --factory-startup -P scripts/mixamo_dump.py -- <in.fbx> <out.json>

输出（Blender 世界坐标，Z 朝上，单位米）：
  {"fps": 30, "frames": N, "source": "<文件名>",
   "rest":   {bone: {"head": [x,y,z], "tail": [x,y,z], "mat": 3x3}},
   "anim":   {bone: [{"head": [x,y,z], "mat": 3x3}, ...]}}
mat 是骨骼在世界空间里的旋转矩阵（行优先），后面的重定向只用它和关节位置。
只读骨架和动画曲线，不导出网格。
"""

import json
import sys

import bpy

argv = sys.argv[sys.argv.index("--") + 1:]
src, dst = argv[0], argv[1]

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=src, automatic_bone_orientation=False)

arm = next(o for o in bpy.context.scene.objects if o.type == "ARMATURE")
scene = bpy.context.scene
action = arm.animation_data.action if arm.animation_data else None
if action is None:
    raise SystemExit("FBX 里没有动画")
f0, f1 = (int(round(v)) for v in action.frame_range)
fps = scene.render.fps / scene.render.fps_base


def strip(name: str) -> str:
    # mixamorig:Hips / mixamorig1:Hips → Hips
    return name.split(":")[-1]


def m3(m):
    return [[round(m[r][c], 6) for c in range(3)] for r in range(3)]


def v3(v):
    return [round(v[0], 6), round(v[1], 6), round(v[2], 6)]


W = arm.matrix_world
rest = {}
for b in arm.data.bones:
    mw = W @ b.matrix_local
    rest[strip(b.name)] = {"head": v3(W @ b.head_local), "tail": v3(W @ b.tail_local),
                           "mat": m3(mw.to_3x3().normalized())}

anim = {strip(b.name): [] for b in arm.pose.bones}
for f in range(f0, f1 + 1):
    scene.frame_set(f)
    for pb in arm.pose.bones:
        mw = W @ pb.matrix
        anim[strip(pb.name)].append({"head": v3(W @ pb.head), "mat": m3(mw.to_3x3().normalized())})

with open(dst, "w") as fh:
    json.dump({"fps": fps, "frames": f1 - f0 + 1, "source": src.split("/")[-1],
               "rest": rest, "anim": anim}, fh)
print(f"[mixamo_dump] {src} → {dst}  frames={f1 - f0 + 1} fps={fps}")
