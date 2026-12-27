"""按网格渲染 R15 方块人，每格有帧号，可带轨迹线（Blender Workbench 正交相机）。

  blender -b --factory-startup -P scripts/strike_sheet.py -- <job.json>
job.json 由 animgen.tools.strike_sheet 写：{"sheets": [{"out", "cols", "cell": [宽, 高], "cells":
  [{"parts": {部件: [旋转 3×3, 中心]}, "yaw": 度, "label", "trails": {部件: [点, ...]}}]}], "sizes", "ground"}
yaw：0 是正面，正数把相机绕到角色右手那侧，90 是正侧面。坐标是 Roblox 的（x 右、y 上、-z 前）。
同一张图里所有格子共用一个比例，同一视角共用一个中心，所以位移、下蹲和腾空都看得出来。
"""
import json
import math
import sys

import bpy
from mathutils import Matrix, Vector

job = json.load(open(sys.argv[sys.argv.index("--") + 1]))
sizes, ground = job["sizes"], job["ground"]
BLUE, ORANGE, GREY = (0.25, 0.5, 0.95, 1), (0.95, 0.45, 0.2, 1), (0.8, 0.8, 0.75, 1)
TRAIL = {"LeftHand": (0.0, 0.1, 0.6, 1), "RightHand": (0.75, 0.0, 0.0, 1), "LowerTorso": (0.0, 0.45, 0.1, 1),
         "LeftFoot": (0.6, 0.0, 0.6, 1), "RightFoot": (0.6, 0.0, 0.6, 1)}
B = Matrix(((1, 0, 0), (0, 0, -1), (0, 1, 0)))  # Roblox (x, y, z) → Blender (x, -z, y)
LABEL_PX, PAD = 44, 0.25  # 每格底部留给标签的高度（像素）；四周留白（stud）

bpy.ops.wm.read_homefile(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "BLENDER_WORKBENCH"
shading = scene.display.shading
shading.light = "STUDIO"
shading.color_type = "OBJECT"
shading.show_cavity = True
shading.show_object_outline = True
scene.view_settings.view_transform = "Standard"
scene.world = bpy.data.worlds.new("w")
scene.world.color = (0.85, 0.85, 0.85)
cube = bpy.data.meshes.new("cube")
cube.from_pydata([(x, y, z) for x in (-0.5, 0.5) for y in (-0.5, 0.5) for z in (-0.5, 0.5)], [],
                 [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)])
cam_data = bpy.data.cameras.new("c")
cam_data.type = "ORTHO"
cam_data.clip_end = 1000
cam = bpy.data.objects.new("c", cam_data)
scene.collection.objects.link(cam)
scene.camera = cam
cam.rotation_euler = (math.radians(82), 0, 0)
CR = cam.rotation_euler.to_matrix()
RIGHT, UP, BACK = CR @ Vector((1, 0, 0)), CR @ Vector((0, 1, 0)), CR @ Vector((0, 0, 1))  # BACK 朝向相机
CORNERS = [Vector((x, y, z)) for x in (-0.5, 0.5) for y in (-0.5, 0.5) for z in (-0.5, 0.5)]
made: list = []


def add(data, mat, color):
    o = bpy.data.objects.new("o", data)
    o.matrix_world = mat
    o.color = color
    scene.collection.objects.link(o)
    made.append(o)


def rod(a, b, r, color):
    d = b - a
    if d.length < 1e-4:
        return
    rot = d.to_track_quat("Z", "Y").to_matrix()
    add(cube, Matrix.Translation((a + b) / 2) @ (rot @ Matrix.Diagonal((r, r, d.length + r))).to_4x4(), color)


for sheet in job["sheets"]:
    for o in made:
        bpy.data.objects.remove(o)
    made.clear()
    cells, cols, (cw, ch) = sheet["cells"], sheet["cols"], sheet["cell"]
    rows = -(-len(cells) // cols)
    placed, bounds = [], {}
    for c in cells:
        spin = Matrix.Rotation(math.radians(180 + c["yaw"]), 3, "Z") @ B
        pt = lambda p, s=spin: s @ Vector((p[0], p[1] - ground, p[2]))  # noqa: E731
        boxes = []
        b = bounds.setdefault(c["yaw"], [1e9, -1e9, 1e9, -1e9])
        for name, (R, p) in c["parts"].items():
            if name == "HumanoidRootPart":
                continue
            rot, pos, s = spin @ Matrix(R), pt(p), sizes[name]
            m = Matrix.Translation(pos) @ (rot @ Matrix.Diagonal(s)).to_4x4()
            boxes.append((name, m, rot, pos))
            for k in CORNERS:
                q = m @ k
                x, y = q.dot(RIGHT), q.dot(UP)
                b[:] = [min(b[0], x), max(b[1], x), min(b[2], y), max(b[3], y)]
        placed.append((c, boxes, {j: [pt(p) for p in ps] for j, ps in c.get("trails", {}).items()}))
    w = max(b[1] - b[0] for b in bounds.values()) + 2 * PAD
    h = max(b[3] - b[2] for b in bounds.values()) + 2 * PAD
    unit = max(w / cw, h / (ch - LABEL_PX))  # 每像素多少 stud
    W, H = cols * cw * unit, rows * ch * unit
    for i, (c, boxes, trails) in enumerate(placed):
        b = bounds[c["yaw"]]
        x0, y1 = (i % cols) * cw * unit, -(i // cols) * ch * unit  # 这一格的左上角
        bottom = y1 - (ch - LABEL_PX) * unit
        off = RIGHT * (x0 + cw * unit / 2 - (b[0] + b[1]) / 2) + UP * (bottom + PAD - b[2])
        move = Matrix.Translation(off)
        for name, m, rot, pos in boxes:
            add(cube, move @ m, BLUE if name.startswith("Left") else ORANGE if name.startswith("Right") else GREY)
            if name == "Head":  # 脸朝前的小方块，看得出朝向
                face = pos + rot @ Vector((0, 0.05, -sizes[name][2] / 2))
                add(cube, move @ Matrix.Translation(face) @ (rot @ Matrix.Diagonal((0.7, 0.35, 0.12))).to_4x4(),
                    (0.05, 0.05, 0.05, 1))
        # 轨迹、标签和格线往相机方向挪：正交投影下画面位置不变，又不会被身体挡住
        for j, ps in trails.items():
            ps = [p + off + BACK * 30 for p in ps]
            for a, z in zip(ps, ps[1:]):
                rod(a, z, 0.07, TRAIL.get(j, TRAIL["LeftFoot"]))
            for p in ps:
                add(cube, Matrix.Translation(p) @ (CR @ Matrix.Diagonal((0.17, 0.17, 0.17))).to_4x4(), TRAIL.get(j, TRAIL["LeftFoot"]))
        ground_y = UP * bottom + UP * (PAD - 0.05)
        rod(RIGHT * (x0 + 6 * unit) + ground_y - BACK * 30, RIGHT * (x0 + (cw - 6) * unit) + ground_y - BACK * 30,
            2 * unit, (0.45, 0.47, 0.45, 1))
        t = bpy.data.curves.new("t", "FONT")
        t.body, t.size = c["label"], 38 * unit
        add(t, Matrix.Translation(RIGHT * (x0 + 14 * unit) + UP * (bottom - 32 * unit) + BACK * 30) @ CR.to_4x4(),
            (0.7, 0.0, 0.0, 1))
    line = (0.5, 0.5, 0.5, 1)
    for k in range(1, cols):
        rod(RIGHT * (k * cw * unit) + BACK * 30, RIGHT * (k * cw * unit) - UP * H + BACK * 30, 2 * unit, line)
    for k in range(1, rows):
        rod(-UP * (k * ch * unit) + BACK * 30, RIGHT * W - UP * (k * ch * unit) + BACK * 30, 2 * unit, line)
    scene.render.resolution_x, scene.render.resolution_y = cols * cw, rows * ch
    scene.render.resolution_percentage = 100
    cam_data.ortho_scale = max(W, H)
    cam.location = RIGHT * (W / 2) - UP * (H / 2) + BACK * 200
    scene.render.filepath = sheet["out"]
    bpy.ops.render.render(write_still=True)
