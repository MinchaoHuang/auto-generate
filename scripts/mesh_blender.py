"""Build, inspect and re-import a mesh assembly in background Blender."""
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector, Matrix

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mesh_ops import assembly


def select(objects):
    bpy.ops.object.select_all(action="DESELECT")
    for ob in objects:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]


def game_copy(sources, name):
    """Evaluate the live modifiers only on the export copy, then make one UV set."""
    deps = bpy.context.evaluated_depsgraph_get()
    copies = []
    for src in sources:
        data = bpy.data.meshes.new_from_object(src.evaluated_get(deps), depsgraph=deps)
        data.transform(src.matrix_world)
        bm = bmesh.new()
        bm.from_mesh(data)
        bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=1e-6)
        bmesh.ops.triangulate(bm, faces=list(bm.faces))
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        if any(not e.is_manifold for e in bm.edges) or not bm.faces:
            raise ValueError(f"Open shell: {src.name}")
        bm.to_mesh(data)
        bm.free()
        ob = bpy.data.objects.new("Bake", data)
        bpy.context.collection.objects.link(ob)
        copies.append(ob)
    select(copies)
    if len(copies) > 1:
        bpy.ops.object.join()
    ob = copies[0]
    ob.name = name
    data = ob.data
    while data.uv_layers:
        data.uv_layers.remove(data.uv_layers[0])
    data.uv_layers.new(name="UVMap")
    # Keep the UV selection in sync with selected faces through projection and packing.
    bpy.context.scene.tool_settings.use_uv_select_sync = True
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(39), island_margin=.002, scale_to_bounds=True)
    # Smart Project already packs a single object's UVs. Reserve the expensive
    # second pass for a joined atlas, where disconnected pieces differ in scale.
    if len(copies) > 1:
        bpy.ops.uv.average_islands_scale()
        bpy.ops.uv.pack_islands(rotate=True, rotate_method="ANY", margin=.001, margin_method="FRACTION",
                                shape_method="CONCAVE")
    bpy.ops.mesh.select_mode(type="FACE")
    bpy.ops.mesh.select_all(action="DESELECT")
    bpy.ops.uv.select_overlap(extend=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    bad = sum(p.select for p in data.polygons)
    if bad:
        raise ValueError(f"Overlapping UV triangles: {bad}")
    return ob, bad


def pbr(mat):
    inputs = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs
    gain = inputs["Emission Strength"].default_value
    return {"base_color": [round(c, 5) for c in inputs["Base Color"].default_value],
            "metallic": round(inputs["Metallic"].default_value, 5),
            "roughness": round(inputs["Roughness"].default_value, 5),
            "emission": [round(c*gain, 5) for c in inputs["Emission Color"].default_value[:3]]}


def inspect(objects, sockets, budget):
    bpy.context.view_layer.update()
    triangles = bad_uv = bad_geo = 0
    areas = {}
    bounds = []
    materials = {}
    for ob in objects:
        mesh = ob.data
        area = 0
        if len(mesh.uv_layers) != 1:
            raise ValueError(f"{ob.name}: expected one UV map")
        uv = mesh.uv_layers.active.data
        bounds.extend(ob.matrix_world @ v.co for v in mesh.vertices)
        for t in mesh.loop_triangles:
            triangles += 1
            mat = mesh.materials[t.material_index]
            if mat.name not in materials:
                materials[mat.name] = pbr(mat)
            a, b, c = [uv[i].uv for i in t.loops]
            size = abs((b-a).cross(c-a))*.5
            area += size
            if size < 1e-14 or not all(-1e-6 <= x <= 1.000001 for v in (a, b, c) for x in v):
                bad_uv += 1
            if not t.area > 1e-11:
                bad_geo += 1
        areas[ob.name] = round(area, 5)
    if not 0 < triangles <= budget:
        raise ValueError(f"triangle count {triangles} outside budget 1..{budget}")
    if bad_uv or bad_geo:
        raise ValueError(f"Invalid triangles: UV={bad_uv}, geometry={bad_geo}")
    for name, pos in sockets.items():
        ob = bpy.context.scene.objects.get(name)
        if ob is None or (ob.matrix_world.translation - Vector(pos)).length > 1e-5:
            raise ValueError(f"Socket mismatch: {name}")
    return {"nodes": sorted(areas), "triangles": triangles, "materials": materials, "bad_uv": bad_uv,
            "bad_geometry": bad_geo, "uv_area": round(sum(areas.values()), 5), "uv_area_per_node": areas,
            "bounds": [[round(op(axis), 5) for axis in zip(*bounds)] for op in (min, max)]}


def main(folder, render):
    recipe = json.loads((folder/"recipe.json").read_text())
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0
    separate = recipe.get("kind") == "assembly"
    if separate:
        sockets = assembly(recipe)
        stem = "asset"
    else:
        from staff import make_staff
        sockets = make_staff(recipe)
        stem = "staff"
    sources = [o for o in bpy.context.scene.objects if not o.hide_render]
    anchors = []
    for name, loc in sockets.items():
        ob = bpy.data.objects.new(name, None)
        ob.empty_display_size = .25
        ob.location = loc
        bpy.context.collection.objects.link(ob)
        anchors.append(ob)
    bpy.context.view_layer.update()
    assets, overlap = [], 0
    groups = [(src.name, [src]) for src in sources] if separate else [(recipe["id"], sources)]
    for name, members in groups:
        if separate:
            members[0].name = "Source." + name
        asset, count = game_copy(members, name)
        assets.append(asset)
        overlap += count
    stats = inspect(assets, sockets, recipe["triangle_budget"])
    if separate and stats["nodes"] != sorted(p["id"] for p in recipe["parts"]):
        raise ValueError("Part names lost during conversion")
    select([*assets, *anchors])
    bpy.ops.export_scene.gltf(filepath=str(folder/f"{stem}.glb"), export_format="GLB", use_selection=True,
                              export_texcoords=True, export_yup=True, export_materials="EXPORT")
    # Keep the two representations separate so the artist can isolate either collection.
    def group(name, members):
        collection = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(collection)
        for obj in members:
            collection.objects.link(obj)
            bpy.context.scene.collection.objects.unlink(obj)
        return collection

    group("01 • Editable", sources)
    group("02 • Sockets", anchors)
    baked = group("03 • Game UV", assets)
    baked.hide_render = True
    bpy.context.view_layer.update()
    bpy.context.view_layer.layer_collection.children[baked.name].hide_viewport = True
    curves = sum(o.type == "CURVE" for o in sources)
    setup_studio(assets, folder, False, separate)
    bpy.ops.wm.save_as_mainfile(filepath=str(folder/f"{stem}.blend"))

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(folder/f"{stem}.glb"))
    imported = [ob for ob in bpy.context.scene.objects if ob.type == "MESH"]
    check = inspect(imported, sockets, recipe["triangle_budget"])
    if stats != check:
        raise ValueError(f"GLB round-trip mismatch: {stats} -> {check}")
    if render:
        # The previews show what survives the GLB, including the curves baked to triangles.
        setup_studio(imported, folder, True, separate)
    report = {"id": recipe["id"], "blender": bpy.app.version_string, "curves": curves,
              "source_parts": len(sources), "budget": recipe["triangle_budget"],
              "sockets_z_up": sockets, "glb_round_trip": True, "overlap_faces": overlap, **check}
    (folder/"report.json").write_text(json.dumps(report, indent=2) + "\n")


def setup_studio(assets, folder, render, separate):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 12
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 4
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    world = bpy.data.worlds.new("Cobalt")
    scene.world = world
    world.color = (.21, .26, .4)
    camera = bpy.data.objects.new("Catalogue", bpy.data.cameras.new("Catalogue"))
    bpy.context.collection.objects.link(camera)
    camera.data.type = "ORTHO"
    scene.camera = camera
    coords = [ob.matrix_world @ v.co for ob in assets for v in ob.data.vertices]
    box = [Vector([fn(axis) for axis in zip(*coords)]) for fn in (min, max)]
    subject = (box[0] + box[1])/2 if separate else Vector((0, 0, 1.1))
    scale = max(box[1] - box[0])/4 if separate else 1
    for name, loc, color, power, size in [
        ("Silk", (-3, -4, 5), (1, .87, .69), 490, 4),
        ("Ice", (4, -2, 1), (.43, .72, 1), 315, 3),
        ("Sun", (-2, 1.5, 3), (1, .56, .26), 530, 2.5),
        ("Bounce", (-1, -3, -3), (.55, .77, 1), 155, 2),
    ]:
        light = bpy.data.lights.new(name, "AREA")
        light.color, light.energy, light.size = color, power, size
        ob = bpy.data.objects.new(name, light)
        bpy.context.collection.objects.link(ob)
        if separate:
            ob.location = subject + Vector(loc)*scale
            light.energy *= scale**2
            light.size *= scale
        else:
            ob.location = loc
        ob.rotation_euler = (subject - ob.location).to_track_quat("-Z", "Y").to_euler()
        ob.hide_set(True)

    backdrop = subject + Vector((0, 5*scale, 0)) if separate else (0, 3.4, 0)
    bpy.ops.mesh.primitive_plane_add(size=80*scale, location=backdrop, rotation=(math.pi/2, 0, 0))
    plane = bpy.context.object
    plane.name = "Seamless"
    mat = bpy.data.materials.new("Backdrop")
    mat.use_nodes = True
    bs = mat.node_tree.nodes["Principled BSDF"]
    bs.inputs["Base Color"].default_value = (.009, .017, .038, 1)
    bs.inputs["Roughness"].default_value = 1
    bs.inputs["Specular IOR Level"].default_value = 0
    plane.data.materials.append(mat)
    plane.hide_set(True)
    for detail in ((True, False) if render else (False,)):
        width, height = (1000, 1000) if detail else (1440, 1080)
        scene.render.resolution_x, scene.render.resolution_y = width, height
        angle = math.radians(12 if detail else 52)
        aim = Vector((-.42 if detail else -.18, 1, -.15))
        if separate:
            angle = 0
            aim = Vector((.7, 1, -.45) if detail else (-.55, 1, -.36))
        rot = aim.to_track_quat("-Z", "Y").to_matrix() @ Matrix.Rotation(angle, 3, "Z")
        local = [rot.transposed() @ p for p in coords if separate or not detail or p.z >= 1]
        lo = Vector([min(axis) for axis in zip(*local)])
        hi = Vector([max(axis) for axis in zip(*local)])
        camera.data.ortho_scale = max(hi.x-lo.x, (hi.y-lo.y)*width/height)*1.1
        camera.rotation_euler = rot.to_euler()
        camera.data.clip_start = .005*scale
        camera.data.clip_end = 100*scale
        camera.location = rot @ ((lo+hi)/2 + Vector((0, 0, 12*scale)))
        if render:
            scene.render.filepath = str(folder/("detail.png" if detail else "preview.png"))
            bpy.ops.render.render(write_still=True)
    scene.render.filepath = "//preview.png"
    bpy.ops.object.select_all(action="DESELECT")
    for area in bpy.context.screen.areas:
        if area.type == "VIEW_3D":
            area.spaces.active.region_3d.view_perspective = "CAMERA"
            area.spaces.active.overlay.show_overlays = False
            area.spaces.active.shading.color_type = "MATERIAL"


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--")+1:]
    main(Path(args[0]), "--no-render" not in args)
