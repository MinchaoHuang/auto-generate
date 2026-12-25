"""并排对比视频的逐帧渲染：blender -b --factory-startup -P scripts/compare_video.py -- job.json
job: {"out": 目录, "title": 字, "labels": [..], "font": ttc, "sizes", "ground", "frames": [[每个版本的 {部件: [R, p]}], ...]}
上排 3/4 视角，下排正侧面。"""
import json, math, sys
import bpy
from mathutils import Matrix, Vector
job = json.load(open(sys.argv[sys.argv.index("--") + 1]))
sizes, ground = job["sizes"], job["ground"]
COL = {"Left": (0.25, 0.5, 0.95, 1), "Right": (0.95, 0.45, 0.2, 1)}
STEP, ROW = 9.0, 7.6
B = Matrix(((1, 0, 0), (0, 0, -1), (0, 1, 0)))
bpy.ops.wm.read_homefile(use_empty=True)
sc = bpy.context.scene
sc.render.engine = "BLENDER_WORKBENCH"
sh = sc.display.shading
sh.light, sh.color_type, sh.show_cavity, sh.show_object_outline = "STUDIO", "OBJECT", True, True
sc.view_settings.view_transform = "Standard"
w = bpy.data.worlds.new("w"); sc.world = w; w.color = (0.85, 0.85, 0.85)
cube = bpy.data.meshes.new("cube")
cube.from_pydata([(x, y, z) for x in (-.5, .5) for y in (-.5, .5) for z in (-.5, .5)], [],
                 [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)])
n = len(job["labels"])
cd = bpy.data.cameras.new("c"); cd.type = "ORTHO"; cd.ortho_scale = n * STEP; cd.clip_end = 500
cam = bpy.data.objects.new("c", cd); sc.collection.objects.link(cam); sc.camera = cam
cam.rotation_euler = (math.radians(80), 0, 0)
H = 2 * ROW + 1.8
cen = Vector(((n - 1) * STEP / 2, 0, -ROW / 2 + 3.5))
cam.location = cen - cam.rotation_euler.to_matrix() @ Vector((0, 0, -1)) * 100
font = bpy.data.fonts.load(job["font"])
def text(s, x, z, size):
    t = bpy.data.curves.new("t", "FONT"); t.body = s; t.font = font; t.size = size; t.align_x = "CENTER"
    o = bpy.data.objects.new("t", t); o.color = (0.08, 0.08, 0.08, 1); sc.collection.objects.link(o)
    o.rotation_euler = cam.rotation_euler; o.location = (x, -6, z)
text(job["title"], (n - 1) * STEP / 2, 8.0, 0.8)
for k, s in enumerate(job["labels"]):
    text(s, k * STEP, 6.75, 0.62)
pool = []
def box(i, m, c):
    while len(pool) <= i:
        o = bpy.data.objects.new("b", cube); sc.collection.objects.link(o); pool.append(o)
    pool[i].matrix_world = m; pool[i].color = c
sc.render.resolution_x = 1280; sc.render.resolution_y = int(1280 * H / (n * STEP)) // 2 * 2
for f, arms in enumerate(job["frames"]):
    i = 0
    for row, turn in enumerate((-28.0, -90.0)):
        spin = Matrix.Rotation(math.radians(180 + turn), 3, "Z")
        for k, parts in enumerate(arms):
            org = Vector((k * STEP, 0, -row * ROW))
            for name, (R, p) in parts.items():
                if name == "HumanoidRootPart":
                    continue
                rot = spin @ B @ Matrix(R); pos = org + spin @ B @ Vector((p[0], p[1] - ground, p[2])); s = sizes[name]
                box(i, Matrix.Translation(pos) @ (rot @ Matrix.Diagonal(s)).to_4x4(),
                    COL.get(name[:4] if name.startswith("Left") else name[:5], (0.8, 0.8, 0.75, 1))); i += 1
                if name == "Head":
                    box(i, Matrix.Translation(pos + rot @ Vector((0, .05, -s[2] / 2))) @ (rot @ Matrix.Diagonal((.7, .35, .12))).to_4x4(), (.05, .05, .05, 1)); i += 1
            box(i, Matrix.Translation(org + Vector((0, 0, -.03))) @ Matrix.Diagonal((8.2, 6, .04, 1)), (.6, .62, .6, 1)); i += 1
    sc.render.filepath = f"{job['out']}/{f:04d}.png"
    bpy.ops.render.render(write_still=True)
