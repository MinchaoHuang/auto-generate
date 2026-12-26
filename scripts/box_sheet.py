"""不开 Studio 的预览联系表：把 R15 方块人按帧排成一排，Blender Workbench 一次渲染出图（每个候选约 1 秒）。

  blender -b --factory-startup -P scripts/box_sheet.py -- <job.json>
job.json 由 animgen.tools.box_sheet 写：{"sheets": [{"out": png, "frames": [{部件: [旋转 3×3, 中心]}, ...]}], "sizes": {...}, "ground": y}
sheet 里可以另写自己的 sizes、ground，和 shapes：{部件: {"around": 每圈点数, "verts": [...]}}，写了就按外形画（真人体型）；turns：每行的视角。
第一行是正面偏右的 3/4 视角，第二行是正侧面。坐标是 Roblox 的（x 右、y 上、-z 前）。
"""
import json
import math
import sys

import bpy
from mathutils import Matrix, Vector

job = json.load(open(sys.argv[sys.argv.index("--") + 1]))
COLORS = {"Left": (0.25, 0.5, 0.95, 1), "Right": (0.95, 0.45, 0.2, 1)}  # 左蓝右橙，好分辨左右手脚
STEP = 5.2
# Roblox (x, y, z) → Blender (x, -z, y)
B = Matrix(((1, 0, 0), (0, 0, -1), (0, 1, 0)))

scene = bpy.context.scene
bpy.ops.wm.read_homefile(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "BLENDER_WORKBENCH"
scene.display.shading.light = "STUDIO"
scene.display.shading.color_type = "OBJECT"
scene.display.shading.show_cavity = True
scene.display.shading.show_object_outline = True
scene.view_settings.view_transform = "Standard"
world = bpy.data.worlds.new("w")
scene.world = world
world.color = (0.85, 0.85, 0.85)
cube = bpy.data.meshes.new("cube")
v = [(x, y, z) for x in (-0.5, 0.5) for y in (-0.5, 0.5) for z in (-0.5, 0.5)]
cube.from_pydata(v, [], [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)])
cam_data = bpy.data.cameras.new("c")
cam_data.type = "ORTHO"
cam = bpy.data.objects.new("c", cam_data)
scene.collection.objects.link(cam)
scene.camera = cam
cam.rotation_euler = (math.radians(80), 0, 0)  # 从 -y 往 +y 看，略俯视

pool: list = []


def loft(name, around, verts):
    """一圈一圈的点连成封闭的外形。"""
    n = len(verts) // around
    faces = [(r * around + k, r * around + (k + 1) % around, (r + 1) * around + (k + 1) % around, (r + 1) * around + k)
             for r in range(n - 1) for k in range(around)]
    m = bpy.data.meshes.new(name)
    m.from_pydata(verts, [], faces + [tuple(range(around))[::-1], tuple(range((n - 1) * around, n * around))])
    return m


def box(i, mat, color, mesh=None):
    while len(pool) <= i:
        o = bpy.data.objects.new("b", cube)
        scene.collection.objects.link(o)
        pool.append(o)
    pool[i].data = mesh or cube
    pool[i].matrix_world = mat
    pool[i].color = color
    pool[i].hide_render = False


for sheet in job["sheets"]:
    n, frames = 0, sheet["frames"]
    sizes, ground = sheet.get("sizes", job["sizes"]), sheet.get("ground", job["ground"])
    shapes = {k: loft(k, v["around"], v["verts"]) for k, v in (sheet.get("shapes") or {}).items()}
    top = max(p[1] - ground + sizes[name][1] / 2 for parts in frames for name, (_, p) in parts.items())
    turns = sheet.get("turns", [-28.0, -90.0])
    ROW = max(8.0, top + 2.2)  # 跳得高时行距跟着加大，不切头
    for row, turn in enumerate(turns):
        # 角色面朝 Blender +y，转 180° 朝相机，再偏一点
        spin = Matrix.Rotation(math.radians(180 + turn), 3, "Z")
        for k, parts in enumerate(frames):
            origin = Vector((k * STEP, 0, -row * ROW))
            for name, (R, p) in parts.items():
                if name == "HumanoidRootPart":
                    continue
                rot = spin @ B @ Matrix(R)
                pos = origin + spin @ B @ Vector((p[0], p[1] - ground, p[2]))
                s = sizes[name]
                shape = shapes.get(name)
                m = Matrix.Translation(pos) @ (rot if shape else rot @ Matrix.Diagonal((s[0], s[1], s[2]))).to_4x4()
                box(n, m, COLORS.get(name[:4] if name.startswith("Left") else name[:5], (0.8, 0.8, 0.75, 1)), shape)
                n += 1
                if name == "Head":  # 脸朝前的小方块，看得出朝向
                    face = pos + rot @ Vector((0, 0.05, -s[2] / 2))
                    box(n, Matrix.Translation(face) @ (rot @ Matrix.Diagonal((0.6 * s[0], 0.3 * s[1], 0.12))).to_4x4(), (0.05, 0.05, 0.05, 1))
                    n += 1
            box(n, Matrix.Translation(origin + Vector((0, 0, -0.03))) @ Matrix.Diagonal((4.6, 4.6, 0.04, 1)), (0.6, 0.62, 0.6, 1))
            n += 1
    for o in pool[n:]:
        o.hide_render = True
    w, h = len(frames) * STEP, len(turns) * ROW
    cam_data.ortho_scale = w
    cam_data.clip_end = 500
    center = Vector(((len(frames) - 1) * STEP / 2, 0, (max(top, 5.0) - (len(turns) - 1) * ROW) / 2))
    cam.location = center - cam.rotation_euler.to_matrix() @ Vector((0, 0, -1)) * 100
    scene.render.resolution_x = 2560
    scene.render.resolution_y = int(2560 * h / w)
    scene.render.resolution_percentage = 100
    scene.render.filepath = sheet["out"]
    bpy.ops.render.render(write_still=True)
