"""不开 Studio 的预览联系表：把 R15 方块人按帧排成一排，Blender Workbench 一次渲染出图（每个候选约 1 秒）。

  blender -b --factory-startup -P scripts/box_sheet.py -- <job.json>
job.json 由 animgen.tools.box_sheet 写：{"sheets": [{"out": png, "frames": [{部件: [旋转 3×3, 中心]}, ...]}], "sizes": {...}, "ground": y}
sheet 里可以另写自己的 sizes、ground，和 shapes：{部件: {"around": 每圈点数, "verts": [...]}}，写了就按外形画（真人体型）；turns：每行的视角。
versions：另外几个版本的 frames，和 frames 一样长；captions：[[每格的字]]，每个版本一行。
人物走开或跳开超过一格时，每格改成跟着人物居中，脚下标出离第 0 帧多远（stud）。
job 也可以给 shots：[{"eye", "look", "fov_deg", "size", "sizes", "ground", "shapes", "frames": [{"out", "parts"}]}]，
用透视相机逐帧出单张图（tools/offline_studio.py 的离线截帧），坐标以 HumanoidRootPart 为原点。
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
labels: list = []
TRAVEL = 1.2  # 画面上横移超过这么多 stud 就跟着人物居中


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


def draw_body(n, parts, sizes, shapes, place, spin):
    """画一个角色，place 把 Roblox 坐标换成场景坐标，spin 是整体转向。返回用到第几个物体。"""
    for name, (R, p) in parts.items():
        if name == "HumanoidRootPart":
            continue
        rot, pos, s, shape = spin @ B @ Matrix(R), place(p), sizes[name], shapes.get(name)
        m = Matrix.Translation(pos) @ (rot if shape else rot @ Matrix.Diagonal((s[0], s[1], s[2]))).to_4x4()
        box(n, m, COLORS.get(name[:4] if name.startswith("Left") else name[:5], (0.8, 0.8, 0.75, 1)), shape)
        n += 1
        if name == "Head":  # 脸朝前的小方块，看得出朝向
            face = pos + rot @ Vector((0, 0.05, -s[2] / 2))
            box(n, Matrix.Translation(face) @ (rot @ Matrix.Diagonal((0.6 * s[0], 0.3 * s[1], 0.12))).to_4x4(), (0.05, 0.05, 0.05, 1))
            n += 1
    return n


def label(text, at):
    c = bpy.data.curves.new("t", "FONT")
    c.body, c.size, c.align_x = text, 0.55, "CENTER"
    o = bpy.data.objects.new("t", c)
    o.location, o.rotation_euler, o.color = at, cam.rotation_euler, (0.05, 0.05, 0.05, 1)
    scene.collection.objects.link(o)
    labels.append(o)


for sheet in job.get("sheets", []):
    n, frames = 0, sheet["frames"]
    versions = [frames, *sheet.get("versions", [])]  # 几个版本对着看：同一视角的几版上下挨着
    sizes, ground = sheet.get("sizes", job["sizes"]), sheet.get("ground", job["ground"])
    shapes = {k: loft(k, v["around"], v["verts"]) for k, v in (sheet.get("shapes") or {}).items()}
    top = max(p[1] - ground + sizes[name][1] / 2 for fs in versions for parts in fs for name, (_, p) in parts.items())
    turns = sheet.get("turns", [-28.0, -90.0])
    ROW = max(8.0, top + 2.2) + (0.8 if sheet.get("captions") else 0)  # 跳得高时行距跟着加大，不切头
    rows = [(fs, turn, v) for turn in turns for v, fs in enumerate(versions)]
    for row, (frames, turn, version) in enumerate(rows):
        # 角色面朝 Blender +y，转 180° 朝相机，再偏一点
        spin = Matrix.Rotation(math.radians(180 + turn), 3, "Z")
        # 人物相对第 0 帧在地面上走了多远；横移大了会跑进隔壁格子甚至跑出画面，改成跟着人物
        hips = [spin @ B @ Vector((q[0], 0, q[2])) for q in (parts["LowerTorso"][1] for parts in frames)]
        q = versions[0][0]["LowerTorso"][1]  # 几个版本都从第一个版本的第一格量起
        start = spin @ B @ Vector((q[0], 0, q[2]))
        moved = [h - start for h in hips]
        follow = max(abs(m.x) for m in moved) > TRAVEL
        for k, parts in enumerate(frames):
            origin = Vector((k * STEP, 0, -row * ROW))
            off = hips[k] if follow else start
            n = draw_body(n, parts, sizes, shapes, lambda p: origin - off + spin @ B @ Vector((p[0], p[1] - ground, p[2])), spin)
            if sheet.get("captions"):
                label(sheet["captions"][version][k], origin + Vector((-1.2, -2.4, max(top, 5.0) + 1.3)))
            if follow:
                label(f"{moved[k].length:.1f}", origin + Vector((0, -2.4, -0.75)))
            box(n, Matrix.Translation(origin + Vector((0, 0, -0.03))) @ Matrix.Diagonal((4.6, 4.6, 0.04, 1)), (0.6, 0.62, 0.6, 1))
            n += 1
    for o in pool[n:]:
        o.hide_render = True
    w, h = len(frames) * STEP, len(rows) * ROW
    cam_data.ortho_scale = w
    cam_data.clip_end = 500
    center = Vector(((len(frames) - 1) * STEP / 2, 0, (max(top, 5.0) + (1.0 if sheet.get("captions") else 0) - (len(rows) - 1) * ROW) / 2))
    cam.location = center - cam.rotation_euler.to_matrix() @ Vector((0, 0, -1)) * 100
    scene.render.resolution_x = 2560
    scene.render.resolution_y = int(2560 * h / w)
    scene.render.resolution_percentage = 100
    scene.render.filepath = sheet["out"]
    bpy.ops.render.render(write_still=True)
    for o in labels:
        bpy.data.objects.remove(o)
    labels.clear()

if job.get("shots"):
    # 和 Studio 截帧一样的透视机位；地面画成 2 stud 的方格，看得出位移和脚离地
    tiles = []
    for even in (0, 1):
        m = bpy.data.meshes.new("floor")
        cells = [(x, y) for x in range(-40, 40, 2) for y in range(-40, 40, 2) if ((x + y) // 2) % 2 == even]
        m.from_pydata([(x + dx, y + dy, 0) for x, y in cells for dx, dy in ((0, 0), (2, 0), (2, 2), (0, 2))], [],
                      [tuple(range(4 * i, 4 * i + 4)) for i in range(len(cells))])
        o = bpy.data.objects.new("floor", m)
        o.color = ((0.62, 0.64, 0.62, 1), (0.54, 0.56, 0.54, 1))[even]
        scene.collection.objects.link(o)
        tiles.append(o)
    # 臀部正下方的圆影：看得出腾空多高、重心在哪（Workbench 的阴影会把整块地面压暗，不用）
    blob = bpy.data.objects.new("blob", bpy.data.meshes.new("blob"))
    blob.data.from_pydata([(0.9 * math.cos(math.tau * i / 32), 0.9 * math.sin(math.tau * i / 32), 0) for i in range(32)], [], [tuple(range(32))])
    blob.color = (0.3, 0.31, 0.3, 1)
    scene.collection.objects.link(blob)
    scene.render.image_settings.compression = 15
    cam_data.type, cam_data.sensor_fit, cam_data.clip_end = "PERSP", "VERTICAL", 300
    I = Matrix.Identity(3)
    for shot in job["shots"]:
        shapes = {k: loft(k, v["around"], v["verts"]) for k, v in (shot.get("shapes") or {}).items()}
        for o in tiles:
            o.location.z = shot["ground"]
        eye, look = B @ Vector(shot["eye"]), B @ Vector(shot["look"])
        cam.location, cam.rotation_euler = eye, (look - eye).to_track_quat("-Z", "Y").to_euler()
        cam_data.angle_y = math.radians(shot["fov_deg"])
        scene.render.resolution_x, scene.render.resolution_y = shot["size"]
        scene.render.resolution_percentage = 100
        for frame in shot["frames"]:
            x, _, z = frame["parts"]["LowerTorso"][1]
            blob.location = B @ Vector((x, shot["ground"] + 0.01, z))
            n = draw_body(0, frame["parts"], shot["sizes"], shapes, lambda p: B @ Vector(p), I)
            for o in pool[n:]:
                o.hide_render = True
            scene.render.filepath = frame["out"]
            bpy.ops.render.render(write_still=True)
