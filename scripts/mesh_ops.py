"""Reusable Blender solids and curves. Coordinates are Z-up with -Y facing front."""
from math import cos, radians, sin, tau

import bmesh
import bpy
from mathutils import Vector


def surface(name, color, metal, roughness, glow=0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    shader = mat.node_tree.nodes["Principled BSDF"]
    rgb = [i/255 for i in bytes.fromhex(color[1:])]
    rgba = (*(c/12.92 if c <= .04045 else ((c+.055)/1.055)**2.4 for c in rgb), 1)
    mat.diffuse_color = rgba
    shader.inputs["Base Color"].default_value = rgba
    shader.inputs["Metallic"].default_value = metal
    shader.inputs["Roughness"].default_value = roughness
    if glow:
        shader.inputs["Emission Color"].default_value = rgba
        shader.inputs["Emission Strength"].default_value = glow
    return mat


def link(name, data, materials):
    ob = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(ob)
    for mat in materials:
        data.materials.append(mat)
    return ob


def solid(name, rings, materials, bands=()):
    """Join closed profile loops. Each band can have a distinct metal or edge."""
    n = len(rings[0])
    end = n*(len(rings)-1)
    faces = [tuple(range(n)), tuple(range(end, end+n))]
    for base in range(0, end, n):
        for i in range(n):
            a, b = base+i, base+(i+1)%n
            faces.append((a, b, b+n, a+n))
    data = bpy.data.meshes.new(name)
    data.from_pydata([v for row in rings for v in row], [], faces)
    if bands:
        for face in list(data.polygons)[2:]:
            face.material_index = bands[(face.index-2) % n]
    bm = bmesh.new()
    bm.from_mesh(data)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(data)
    bm.free()
    return link(name, data, materials)


def lathe(name, mat, profile, sides=12):
    return solid(name, [[(r*cos(i*tau/sides), r*sin(i*tau/sides), z)
                         for i in range(sides)] for z, r in profile], [mat])


def bevel(ob, width):
    mod = ob.modifiers.new("Polished rim", "BEVEL")
    mod.width = width
    mod.segments = 2
    mod.limit_method = "ANGLE"
    mod.angle_limit = .6
    ob.modifiers.new("Face normals", "WEIGHTED_NORMAL")


def wire(name, mat, points, radius, resolution=2):
    data = bpy.data.curves.new(name, "CURVE")
    data.dimensions = "3D"
    data.resolution_u = resolution
    data.bevel_depth = radius
    data.bevel_resolution = 0
    data.use_fill_caps = True
    spline = data.splines.new("BEZIER")
    spline.bezier_points.add(len(points)-1)
    for p, (x, y, z, scale) in zip(spline.bezier_points, points):
        p.co = (x, y, z)
        p.handle_left_type = p.handle_right_type = "AUTO"
        p.radius = scale
    return link(name, data, [mat])


def extrude(name, mat, polygon, depth):
    return solid(name, [[(x, y, z) for x, z in polygon] for y in (-depth/2, depth/2)], [mat])


def sweep_rings(stations, profile, side=1):
    """Place a closed profile normal to a variable-width path on the XZ plane."""
    points = [Vector(row) for row in stations]
    rings = []
    for i, (x, z, width, depth) in enumerate(points):
        dx, dz, _, _ = points[min(i+1, len(points)-1)] - points[max(i-1, 0)]
        normal = Vector((dz, -dx)).normalized()
        rings.append([(side*(x+u*width*normal.x), v*depth, z+u*width*normal.y) for u, v in profile])
    return rings


def subtract(ob, cutter):
    mod = ob.modifiers.new("Through bore", "BOOLEAN")
    mod.operation = "DIFFERENCE"
    mod.solver = "EXACT"
    mod.object = cutter
    cutter.display_type = "WIRE"
    cutter.hide_render = True
    cutter.hide_set(True)


def primitive(part, mat, name):
    op = part["op"]
    if op == "box":
        x, y, z = [n/2 for n in part["size"]]
        ob = extrude(name, mat, [(-x, -z), (x, -z), (x, z), (-x, z)], 2*y)
    elif op == "extrude":
        ob = extrude(name, mat, part["polygon"], part["depth"])
    elif op == "lathe":
        ob = lathe(name, mat, part["profile"], part.get("sides", 12))
    elif op == "sweep":
        ob = solid(name, sweep_rings(part["stations"], part["polygon"]), [mat])
    elif op == "wire":
        ob = wire(name, mat, part["points"], part["radius"], 4)
    else:
        raise ValueError(f"Unknown operation: {op}")
    ob.rotation_euler = tuple(map(radians, part.get("rotation", (0, 0, 0))))
    ob.location = part.get("at", (0, 0, 0))
    return ob


def assembly(recipe):
    materials = {key: surface(key, m["color"], m.get("metallic", 0), m.get("roughness", .5),
                              m.get("glow", 0)) for key, m in recipe["materials"].items()}
    for part in recipe["parts"]:
        mat = materials[part["material"]]
        ob = primitive(part, mat, part["id"])
        for i, cut in enumerate(part.get("cuts", [])):
            subtract(ob, primitive(cut, mat, f"Cut.{part['id']}.{i}"))
        if part.get("bevel"):
            bevel(ob, part["bevel"])
    return recipe["sockets"]
