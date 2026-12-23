"""把 check_trial_art.py 回读的原创零件转为独立物体，保留模型组、挂点、原尺寸及材质。
Blender -b --factory-startup --python-exit-code 1 -P scripts/trial_blender.py -- models.json out/models
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

# 模型正面 -Z 转为 Blender 的 -Y。尺寸保持 1 stud = 1 场景单位。
BASIS = Matrix(((-1, 0, 0, 0), (0, 0, 1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))
LAYOUT = {"Armor": (-5.5, 0, 3.1), "Warden": (0, 0, 3.1), "SunShard": (5, 0, 3.1)}


def surface(row):
    key = row["material"] + "_" + row["color"]
    existing = bpy.data.materials.get(key)
    if existing:
        return existing
    mat = bpy.data.materials.new(key)
    mat.use_nodes = True
    bs = mat.node_tree.nodes.get("Principled BSDF")
    linear = []
    for channel in bytes.fromhex(row["color"]):
        f = channel / 255
        linear.append(f / 12.92 if f <= .04045 else ((f+.055)/1.055)**2.4)
    color = (*linear, 1)
    mat.diffuse_color = color
    bs.inputs["Base Color"].default_value = color
    bs.inputs["Roughness"].default_value = .38
    if row["material"] == "Metal":
        bs.inputs["Metallic"].default_value = .55
    if row["material"] == "Neon":
        bs.inputs["Emission Color"].default_value = color
        bs.inputs["Emission Strength"].default_value = 2.1
    return mat


def mesh_for(row):
    bm = bmesh.new()
    kind = row["shape"]
    if kind in ("CornerWedgePart", "WedgePart"):
        # 底面 y=-1。楔形顶边朝 +Z，角楔顶点朝 +X、-Z。
        coords = [(-1,-1,-1), (1,-1,-1), (1,-1,1), (-1,-1,1)]
        if kind == "CornerWedgePart":
            coords += [(1,1,-1)]
            faces = [(i,(i+1)%4,4) for i in range(4)]
        else:
            coords += [(-1,1,1), (1,1,1)]
            faces = [(0,1,5,4), (1,2,5), (2,3,4,5), (3,0,4)]
        verts = [bm.verts.new(v) for v in coords]
        for indices in [(0,1,2,3), *faces]:
            bm.faces.new([verts[i] for i in indices])
    elif kind == "Cylinder":
        bmesh.ops.create_cone(bm, cap_ends=True, segments=32, radius1=1, radius2=1, depth=2,
                              matrix=Matrix.Rotation(math.pi/2, 4, "Y"))
    elif kind == "Ball":
        bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=20, radius=1)
    elif kind == "Block":
        bmesh.ops.create_cube(bm, size=2)
    else:
        raise ValueError(f"未支持的形状 {kind}")
    bm.transform(Matrix.Diagonal(Vector(row["size"])*.5).to_4x4())
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.normal_update()
    if not all(e.is_manifold for e in bm.edges) or bm.calc_volume(signed=True) <= 0:
        raise ValueError(f"网格无效 {row['name']}")
    for face in bm.faces:
        face.smooth = kind == "Ball" or (kind == "Cylinder" and len(face.verts) == 4)
    mesh = bpy.data.meshes.new(row["name"])
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(surface(row))
    return mesh


def empty(name, collection, parent=None):
    obj = bpy.data.objects.new(name, None)
    collection.objects.link(obj)
    obj.parent = parent
    obj.empty_display_size = .15
    return obj


def assemble(name, rows, folder):
    group = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(group)
    origin = empty(name, group)
    mounts = {}
    for row in rows:
        obj = bpy.data.objects.new(row["name"], mesh_for(row))
        group.objects.link(obj)
        parent = origin
        if mount := row.get("mount"):
            if mount not in mounts:
                mounts[mount] = empty(mount, group, origin)
            parent = mounts[mount]
            obj["mount"] = mount
        obj.parent = parent
        f = row["frame"]
        rot = Matrix((f[3:6], f[6:9], f[9:12])).to_4x4()
        rot.translation = Vector(f[:3])
        obj.matrix_basis = BASIS @ rot
        obj["shape"] = row["shape"]
        obj["stud_size"] = row["size"]
    bpy.context.view_layer.update()
    # 每个 GLB 以自己的模型原点为中心；展台偏移只写进 .blend。
    bpy.ops.object.select_all(action="DESELECT")
    for obj in group.objects:
        obj.select_set(True)
    result = bpy.ops.export_scene.gltf(filepath=str(folder/(name+".glb")), export_format="GLB",
                                       use_selection=True, export_extras=True, export_yup=True)
    if "FINISHED" not in result:
        raise RuntimeError(f"导出失败 {name}")
    origin.location = LAYOUT[name]


def bounds(objects, offset):
    points = [obj.matrix_world @ v.co - offset for obj in objects if obj.type == "MESH" for v in obj.data.vertices]
    return [fn(p[i] for p in points) for fn in (min, max) for i in range(3)]


def main(source, folder):
    data = json.loads(source.read_text())
    if set(data) != set(LAYOUT):
        raise ValueError("模型清单不完整")
    folder.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for name, rows in data.items():
        assemble(name, rows, folder)
    bpy.ops.object.select_all(action="DESELECT")
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                space = area.spaces.active
                space.shading.color_type = "MATERIAL"
                space.overlay.show_overlays = False
                space.region_3d.view_location = Vector((-.5, 0, 3))
                space.region_3d.view_distance = 14
                space.region_3d.view_rotation = Vector((0,1,-.11)).to_track_quat("-Z","Y")
    bpy.context.preferences.filepaths.save_version = 0
    path = folder/"Emberfall.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(path))
    bpy.ops.wm.open_mainfile(filepath=str(path))
    for name, rows in data.items():
        meshes = [o for o in bpy.data.collections[name].objects if o.type == "MESH"]
        assert len(meshes) == len(rows) and all(o.data.materials for o in meshes)
    report = {}
    for name, rows in data.items():
        source_bounds = bounds(bpy.data.collections[name].objects, Vector(LAYOUT[name]))
        report[name] = {"meshes": len(rows), "bounds": source_bounds}
    for name in data:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=str(folder/(name+".glb")))
        meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
        assert len(meshes) == report[name]["meshes"] and all(o.data.materials for o in meshes)
        error = max(abs(a-b) for a,b in zip(bounds(meshes, Vector((0,0,0))),report[name]["bounds"]))
        if error > .001:
            raise ValueError(f"{name} 包围盒误差 {error}")
        report[name]["max_bounds_error"] = error
        report[name]["triangles"] = sum(len(poly.vertices)-2 for o in meshes for poly in o.data.polygons)
    (folder/"verify.json").write_text(json.dumps(report, indent=2)+"\n")
    print("Verified", path, sum(map(len, data.values())), "meshes")


if __name__ == "__main__":
    main(*(Path(x).resolve() for x in sys.argv[sys.argv.index("--")+1:]))
