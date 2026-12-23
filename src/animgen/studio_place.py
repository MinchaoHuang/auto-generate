"""组装独立、未发布的本地空场景，不读取或修改已有 place。"""
import xml.etree.ElementTree as ET


def instance(parent, kind, name=None, source=None):
    obj = ET.SubElement(parent, "Item", {"class": kind, "referent": "RBX" + (name or kind)})
    props = ET.SubElement(obj, "Properties")
    ET.SubElement(props, "string", name="Name").text = name or kind
    if source is not None:
        ET.SubElement(props, "ProtectedString", name="Source").text = source
    return obj


def empty_place(size, center, spawn):
    root = ET.Element("roblox", version="4")
    for key in ("null", "nil"):
        ET.SubElement(root, "External").text = key

    workspace = instance(root, "Workspace")
    for kind, name, dimensions, xyz in (("Part", "Baseplate", size, center),
                                  ("SpawnLocation", "Arrival", (2, .1, 2), spawn)):
        p = instance(workspace, kind, name).find("Properties")
        ET.SubElement(p, "bool", name="Anchored").text = "true"
        ET.SubElement(p, "float", name="Transparency").text = "1"
        if kind == "SpawnLocation":
            ET.SubElement(p, "int", name="Duration").text = "0"
            ET.SubElement(p, "bool", name="CanCollide").text = "false"
        dim = ET.SubElement(p, "Vector3", name="size")
        cf = ET.SubElement(p, "CoordinateFrame", name="CFrame")
        for axis, length, pos in zip("XYZ", dimensions, xyz):
            ET.SubElement(dim, axis).text = str(length)
            ET.SubElement(cf, axis).text = str(pos)
        for i in range(3):
            for j in range(3):
                ET.SubElement(cf, f"R{i}{j}").text = "1" if i == j else "0"
    return root
