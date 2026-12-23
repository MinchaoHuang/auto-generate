"""Independent mesh_v1 judge. Only the two GLBs and task constraints are trusted inputs."""
from __future__ import annotations

import json
import math
import struct
from collections import Counter
from itertools import combinations
from pathlib import Path

EPS = 1e-5


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def _vector(v, size=3):
    _require(len(v) == size and all(type(x) in (int, float) and math.isfinite(x) for x in v),
             f"expected {size} finite numbers, got {v}")
    return tuple(v)


def _z_up(xyz):
    x, y, z = _vector(xyz)
    return x, -z, y


def _item(items, index):
    _require(type(index) is int and 0 <= index < len(items), f"invalid glTF index {index}")
    return items[index]


def _read(data):
    magic, version, size, n, kind = struct.unpack_from("<4sIII4s", data)
    _require((magic, version, size, kind) == (b"glTF", 2, len(data), b"JSON"), "invalid GLB header")
    doc = json.loads(data[20:20+n])
    _require(doc["asset"]["version"] == "2.0", "expected glTF 2.0")
    length, kind = struct.unpack_from("<I4s", data, 20+n)
    payload = memoryview(data)[28+n:]
    buffer, = doc["buffers"]
    _require(kind == b"BIN\0" and len(payload) == length and "uri" not in buffer
             and 0 <= length-buffer["byteLength"] <= 3, "expected one embedded BIN chunk")
    _require(not any(doc.get(k) for k in ("animations", "skins", "textures", "extensionsUsed")),
             "only static GLBs with constant PBR factors are supported")
    return doc, payload[:buffer["byteLength"]]


def _array(doc, payload, index, positions):
    a = _item(doc["accessors"], index)
    v = _item(doc["bufferViews"], a["bufferView"])
    format_map = {5126: "3f"} if positions else {5121: "B", 5123: "H", 5125: "I"}
    _require(a["type"] == ("VEC3" if positions else "SCALAR") and a["componentType"] in format_map
             and "sparse" not in a and not a.get("normalized"), "unsupported glTF accessor")
    unpack = struct.Struct("<" + format_map[a["componentType"]])
    start, offset, count = v.get("byteOffset", 0), a.get("byteOffset", 0), a["count"]
    stride = v.get("byteStride", unpack.size)
    _require(v["buffer"] == 0 and count > 0 and start >= 0 and offset >= 0 and stride >= unpack.size
             and offset+(count-1)*stride+unpack.size <= v["byteLength"] <= len(payload)-start,
             "accessor out of bounds")
    for i in range(count):
        yield unpack.unpack_from(payload, start+offset+i*stride)


def _material(mat):
    pbr = mat.get("pbrMetallicRoughness", {})
    return (_vector(pbr.get("baseColorFactor", [1]*4), 4),
            _vector([pbr.get("metallicFactor", 1), pbr.get("roughnessFactor", 1)], 2),
            _vector(mat.get("emissiveFactor", [0]*3)), mat.get("alphaMode", "OPAQUE"),
            mat.get("alphaCutoff", .5), mat.get("doubleSided", False))


def _degenerate(a, b, c):
    x, y, z = (v-u for u, v in zip(a, b))
    i, j, k = (v-u for u, v in zip(a, c))
    return math.hypot(y*k-z*j, z*i-x*k, x*j-y*i) <= 2e-11


def _measure(doc, payload, mesh, at):
    points, faces, materials = [], [], set()
    edges = Counter()
    bad = 0
    for p in mesh["primitives"]:
        _require(p.get("mode", 4) == 4 and not p.get("targets") and "COLOR_0" not in p["attributes"],
                 "expected static triangles without vertex colors")
        material = _material(_item(doc["materials"], p["material"]))
        materials.add(material)
        positions = _array(doc, payload, p["attributes"]["POSITION"], True)
        vertices = [tuple(x+y for x, y in zip(_z_up(v), at)) for v in positions]
        indices = [i for i, in _array(doc, payload, p["indices"], False)]
        _require(len(indices) % 3 == 0, "incomplete triangle")
        for i in range(0, len(indices), 3):
            triangle = [_item(vertices, j) for j in indices[i:i+3]]
            points.extend(triangle)
            bad += _degenerate(*triangle)
            # Compare geometry with its assigned material, ignoring buffer layout and vertex order.
            key = tuple(sorted(tuple(round(c, 6) for c in v) for v in triangle))
            faces.append((key, material))
            # Split UV/normal seams in the GLB must not count as open edges.
            edges.update(combinations(key, 2))
    _require(points, "mesh has no triangles")
    bounds = [[op(axis) for axis in zip(*points)] for op in (min, max)]
    stats = {"triangles": len(faces), "bounds": bounds, "degenerate": bad,
             "nonmanifold_edges": sum(n != 2 for n in edges.values()),
             "duplicate_faces": len(faces)-len({key for key, _ in faces})}
    return stats, sorted(faces), materials


def _scene(path):
    doc, payload = _read(path.read_bytes())
    nodes = doc["nodes"]
    roots = _item(doc["scenes"], doc.get("scene", 0))["nodes"]
    _require(sorted(roots) == list(range(len(nodes))), "export only visible flat root nodes")
    parts, sockets, geometry, materials = {}, {}, {}, {}
    for node in nodes:
        name = node["name"]
        _require(isinstance(name, str) and name and name not in parts and name not in sockets,
                 f"invalid or duplicate node {name}")
        _require(not node.get("children") and "matrix" not in node
                 and node.get("rotation", [0, 0, 0, 1]) == [0, 0, 0, 1]
                 and node.get("scale", [1]*3) == [1]*3, f"{name}: bake rotation and scale first")
        at = _z_up(node.get("translation", [0]*3))
        if "mesh" in node:
            mesh = _item(doc["meshes"], node["mesh"])
            parts[name], geometry[name], materials[name] = _measure(doc, payload, mesh, at)
        else:
            sockets[name] = at
    summary = {"parts": parts, "sockets": sockets, "triangles": sum(p["triangles"] for p in parts.values())}
    return summary, geometry, materials


def _expected(task):
    target, fixed = task["target"], task["fixed_side"]
    axis = ("x", "y", "z").index(task["axis"])
    delta, = _vector([task["increase"]], 1)
    _require(target in task["parts"] and fixed in ("min", "center") and delta > EPS
             and type(task["triangle_budget"]) is int and task["triangle_budget"] > 0
             and not task["parts"].keys() & task["sockets"].keys(), "invalid mesh_v1 task")
    for socket in task["sockets"].values():
        _vector(socket)
    parts = {}
    for name, (lo, hi) in task["parts"].items():
        _require(all(h-l > EPS for l, h in zip(_vector(lo), _vector(hi))), f"{name}: invalid task bounds")
        parts[name] = [list(lo), list(hi)]
    if fixed == "center":
        parts[target][0][axis] -= delta/2
        delta /= 2
    parts[target][1][axis] += delta
    return parts


def _judge(task, base, edit):
    expected = _expected(task)
    failures = []
    before, geometry, materials = _scene(base)
    after, changed, colors = _scene(edit)
    for stage, scene, bounds in (("base", before, task["parts"]), ("edit", after, expected)):
        if scene["triangles"] > task["triangle_budget"]:
            failures.append(f"{stage}: {scene['triangles']} triangles exceed {task['triangle_budget']}")
        for kind in ("parts", "sockets"):
            if diff := sorted(scene[kind].keys() ^ task[kind].keys()):
                failures.append(f"{stage}: {kind} names mismatch {diff}")
        for name, pos in task["sockets"].items():
            if name in scene["sockets"] and math.dist(_vector(pos), scene["sockets"][name]) > EPS:
                failures.append(f"{stage}: socket {name} expected {pos}, got {scene['sockets'][name]}")
        for name, part in scene["parts"].items():
            for metric in ("degenerate", "nonmanifold_edges", "duplicate_faces"):
                if part[metric]:
                    failures.append(f"{stage}: {name} {metric}={part[metric]}")
            if name in bounds and any(math.dist(a, b) > EPS for a, b in zip(bounds[name], part["bounds"])):
                failures.append(f"{stage}: {name} expected bounds {bounds[name]}, got {part['bounds']}")
    for name in sorted(geometry.keys() & changed.keys()):
        if materials[name] != colors[name]:
            failures.append(f"{name}: PBR material changed")
        elif name != task["target"] and geometry[name] != changed[name]:
            failures.append(f"{name}: protected geometry or material assignment changed")
    return {"task": task["id"], "pass": not failures, "failures": failures, "base": before, "edit": after}


def evaluate(task: dict, base: Path, edit: Path) -> dict:
    """Inspect two independent GLB 2.0 exports without loading Blender or generator reports."""
    try:
        return _judge(task, base, edit)
    except (TypeError, KeyError, IndexError, OverflowError, AttributeError, struct.error) as exc:
        raise ValueError(f"invalid mesh_v1 task or GLB: {exc}") from exc
