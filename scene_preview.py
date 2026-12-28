"""Read a small Godot text scene as data. Never load scripts or follow resource paths."""
import hashlib
import math
from pathlib import Path
import re

import project
import proposals


def vector(raw, name, count):
    match = re.fullmatch(name + r"\(([^()]+)\)", raw)
    if match:
        values = [float(v) for v in match[1].split(",")]
        if len(values) == count and all(math.isfinite(v) and abs(v) <= 100 for v in values):
            return values
    raise ValueError("Unsupported or out-of-range " + name)


def inspect_scene(filename):
    path = Path(filename)
    if path.suffix.lower() != ".tscn" or not path.is_file() or project.is_link(path):
        raise ValueError("Select a regular .tscn file.")
    with path.open("rb") as stream:
        data = stream.read(65537)
    if len(data) > 65536:
        raise ValueError("Preview supports scenes up to 64 KiB.")
    lines = data.removeprefix(b"\xef\xbb\xbf").splitlines()
    parts = proposals.sections(lines)
    if not parts or parts[0][0] != b"gd_scene":
        raise ValueError("Expected a Godot text scene.")
    resources, nodes, meshes = {}, {}, []

    def resolve(value):
        match = re.fullmatch(r'SubResource\("([^"]+)"\)', value)
        if not match or match[1] not in resources:
            raise ValueError("Preview requires embedded mesh and material references.")
        return match[1], *resources[match[1]]

    for kind, attrs, start, end in parts[1:]:
        if kind != b"node" and kind != b"sub_resource":
            raise ValueError("External resources and scene connections are unsupported.")
        props = {}
        for key, entries in proposals.property_values(lines, start, end).items():
            if len(entries) != 1:
                raise ValueError("Duplicate property.")
            props[key.decode()] = entries[0][1].decode()
        if b"type" not in attrs:
            raise ValueError("Only standalone typed nodes and resources are supported.")
        typ = attrs[b"type"].decode()
        if kind == b"sub_resource":
            rid = attrs[b"id"].decode()
            if not rid or rid in resources:
                raise ValueError("Ambiguous resource ID.")
            resources[rid] = typ, props
            continue
        node = proposals.node_path(attrs)
        parent = attrs.get(b"parent", b"").decode()
        name = attrs[b"name"].decode()
        if (not name or "/" in name or name in (".", "..") or node in nodes
                or (parent not in nodes if nodes else b"parent" in attrs)
                or b"instance=" in lines[start]):
            raise ValueError("Unsupported node hierarchy.")
        if typ in ("Node3D", "StaticBody3D", "MeshInstance3D"):
            allowed = {"position", "transform"}
            if typ == "MeshInstance3D":
                allowed.update({"mesh", "material_override", "surface_material_override/0"})
            if set(props) - allowed:
                raise ValueError("Preview supports translated meshes with simple material bindings only.")
        pos = vector(props.get("position", "Vector3(0,0,0)"), "Vector3", 3)
        if "transform" in props:
            transform = vector(props["transform"], "Transform3D", 12)
            if "position" in props or transform[:9] != [1, 0, 0, 0, 1, 0, 0, 0, 1]:
                raise ValueError("Only translation transforms are supported.")
            pos = transform[9:]
        pos = [a + b for a, b in zip(nodes.get(parent, [0]*3), pos)]
        if max(map(abs, pos)) > 100:
            raise ValueError("Scene position exceeds preview limits.")
        nodes[node] = pos
        if typ != "MeshInstance3D":
            if typ not in ("Node3D", "StaticBody3D", "CollisionShape3D", "Camera3D", "DirectionalLight3D"):
                raise ValueError("Unsupported scene node type.")
            continue
        mesh, shape, settings = resolve(props.get("mesh", ""))
        if shape == "BoxMesh":
            size = vector(settings.get("size", "Vector3(1,1,1)"), "Vector3", 3)
        elif shape == "PlaneMesh" and "orientation" not in settings:
            x, z = vector(settings.get("size", "Vector2(2,2)"), "Vector2", 2)
            size = [x, 0.002, z]
        else:
            raise ValueError("Preview supports embedded BoxMesh and horizontal PlaneMesh only.")
        if (min(size) < 0.0001 or len(meshes) >= 48
                or set(settings) - {"size", "material"}):
            raise ValueError("Use up to 48 centered meshes with positive dimensions.")
        material, color = "", [1, 1, 1, 1]
        ref = props.get("material_override", props.get("surface_material_override/0", settings.get("material")))
        if ref:
            material, mat_type, mat = resolve(ref)
            if mat_type != "StandardMaterial3D" or set(mat) - {"albedo_color"}:
                raise ValueError("Preview supports solid StandardMaterial3D colors only.")
            color = vector(mat.get("albedo_color", "Color(1,1,1,1)"), "Color", 4)
            if min(color) < 0 or max(color) > 1 or color[3] != 1:
                raise ValueError("Use opaque RGB colors.")
        meshes.append(dict(node=node, mesh=mesh, shape=shape, material=material,
                           color=color, position=pos, size=size))
    if not meshes:
        raise ValueError("No supported meshes found.")
    return dict(scene=path.name, revision=hashlib.sha256(data).hexdigest(), meshes=meshes)
