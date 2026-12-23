"""Validate the public, data-only assembly format without importing Blender."""
from __future__ import annotations

import re

OPS = {"box": {"size"}, "lathe": {"profile"}, "extrude": {"polygon", "depth"},
       "sweep": {"polygon", "stations"}, "wire": {"points", "radius"}}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def number(n, lo=-1000, hi=1000):
    return type(n) in (int, float) and lo <= n <= hi


def identifier(key):
    return isinstance(key, str) and re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,39}", key)


def vector(row, length=3):
    return isinstance(row, list) and len(row) == length and all(number(n) for n in row)


def rows(data, length, minimum):
    return (isinstance(data, list) and minimum <= len(data) <= 128
            and all(vector(row, length) for row in data))


def convex(polygon):
    if not rows(polygon, 2, 3):
        return False
    for a, b in zip(polygon, polygon[1:] + polygon[:1]):
        dx, dz = b[0]-a[0], b[1]-a[1]
        if any(dx*(p[1]-a[1]) - dz*(p[0]-a[0]) <= 1e-10
               for p in polygon if p is not a and p is not b):
            return False
    return True


def primitive(part, label, cutter=False):
    op = part.get("op") if isinstance(part, dict) else None
    require(isinstance(op, str) and op in OPS, f"{label}: op must be one of {list(OPS)}")
    required = OPS[op] if cutter else OPS[op] | {"id", "material"}
    allowed = required | {"op", "rotation", "at"}
    if op == "lathe":
        allowed.add("sides")
    if not cutter and op != "wire":
        allowed.update(("cuts", "bevel"))
    require(required <= set(part) <= allowed,
            f"{label}: missing {sorted(required-set(part))}, unexpected {sorted(set(part)-allowed)}")
    for field in ("rotation", "at"):
        require(field not in part or vector(part[field]), f"{label}: invalid {field}")
    if "polygon" in part:
        require(convex(part["polygon"]), f"{label}: polygon must be strictly convex, counterclockwise")
    if op == "box":
        require(vector(part["size"]) and min(part["size"]) > 0, f"{label}: invalid size")
    elif op == "lathe":
        sides = part.get("sides", 12)
        profile = part["profile"]
        require(type(sides) is int and 3 <= sides <= 96, f"{label}: invalid sides")
        require(rows(profile, 2, 2) and all(r > 0 for _, r in profile)
                and all(a[0] < b[0] for a, b in zip(profile, profile[1:])),
                f"{label}: increasing heights and positive radii required")
    elif op == "extrude":
        require(number(part["depth"], .0001), f"{label}: invalid depth")
    elif op == "sweep":
        path = part["stations"]
        require(rows(path, 4, 2) and all(min(p[2:]) > 0 for p in path)
                and all(a[:2] != b[:2] for step in (1, 2) for a, b in zip(path, path[step:])),
                f"{label}: invalid sweep stations")
    elif op == "wire":
        require(not cutter and rows(part["points"], 4, 2) and all(p[3] > 0 for p in part["points"])
                and number(part["radius"], .0001), f"{label}: invalid wire")
    cuts = part.get("cuts", [])
    require(number(part.get("bevel", 0), 0) and isinstance(cuts, list) and len(cuts) <= 8,
            f"{label}: invalid bevel or cuts")
    for i, cut in enumerate(cuts):
        primitive(cut, f"{label}.cuts[{i}]", True)


def validate(spec: dict):
    require(isinstance(spec, dict) and set(spec) == {"kind", "id", "triangle_budget", "materials", "sockets", "parts"}
            and spec["kind"] == "assembly" and identifier(spec["id"]), "Invalid assembly fields or id")
    budget = spec["triangle_budget"]
    require(type(budget) is int and 1 <= budget <= 50000, "Invalid triangle_budget")
    mats, sockets, parts = spec["materials"], spec["sockets"], spec["parts"]
    require(isinstance(mats, dict) and 1 <= len(mats) <= 128, "Expected 1..128 materials")
    for name, m in mats.items():
        require(identifier(name) and isinstance(m, dict)
                and set(m) <= {"color", "metallic", "roughness", "glow"}
                and isinstance(m.get("color"), str) and re.fullmatch("#[a-fA-F0-9]{6}", m["color"])
                and all(number(m.get(k, 0), 0, 1) for k in ("metallic", "roughness", "glow")),
                f"Invalid material: {name}")
    require(isinstance(sockets, dict) and len(sockets) <= 128
            and all(identifier(k) and vector(v) for k, v in sockets.items()), "Invalid sockets")
    names = set(sockets)
    require(isinstance(parts, list) and 1 <= len(parts) <= 128, "Expected 1..128 parts")
    for i, part in enumerate(parts):
        primitive(part, f"parts[{i}]")
        key = part["id"]
        require(identifier(key) and key not in names, f"Invalid or duplicate id: {key}")
        require(isinstance(part["material"], str) and part["material"] in mats, f"{key}: unknown material")
        names.add(key)
    return spec


def apply_patch(spec: dict, patch: dict) -> dict:
    """Replace selected geometry fields of one named part, leaving the parent intact."""
    require(spec.get("kind") == "assembly", "Only assembly supports --patch")
    require(isinstance(patch, dict) and set(patch) == {"target", "set"}
            and identifier(patch["target"]), "Expected target and set")
    values = patch["set"]
    require(isinstance(values, dict) and values and not {"id", "material", "op"}.intersection(values),
            "Patch only geometry fields, keep id, material and op")
    parts = list(spec["parts"])
    for i, part in enumerate(parts):
        if part["id"] == patch["target"]:
            parts[i] = {**part, **values}
            require(parts[i] != part, "No geometry parameters changed")
            return validate({**spec, "parts": parts})
    raise ValueError(f"Unknown patch target: {patch['target']}")
