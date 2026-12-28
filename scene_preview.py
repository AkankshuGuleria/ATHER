"""Read a small Godot text scene as data. Never instantiate a scene or run scripts."""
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


def geometry(shape, props):
    def num(key, default):
        value = float(props.get(key, default))
        if not 0 <= value <= 100:
            raise ValueError("Invalid geometry dimension.")
        return value

    extra = {}
    allowed = {"material", "resource_name"}
    if shape in ("PlaneMesh", "BoxMesh", "PrismMesh", "QuadMesh"):
        allowed.add("size")
        if shape in ("BoxMesh", "PrismMesh"):
            size = vector(props.get("size", "Vector3(1,1,1)"), "Vector3", 3)
        else:
            default = "Vector2(2,2)" if shape == "PlaneMesh" else "Vector2(1,1)"
            x, y = vector(props.get("size", default), "Vector2", 2)
            size = [x, 0.002, y] if shape == "PlaneMesh" else [x, y, 0.002]
    elif shape in ("SphereMesh", "CapsuleMesh", "CylinderMesh"):
        allowed.update({"height", "radial_segments", "rings"})
        h = num("height", 2 if shape != "SphereMesh" else 1)
        if shape == "CylinderMesh":
            allowed.update({"bottom_radius", "top_radius"})
            extra = {key: num(key, 0.5) for key in ("bottom_radius", "top_radius")}
            radius = max(extra.values())
        else:
            allowed.add("radius")
            radius = num("radius", 0.5)
            if shape == "CapsuleMesh" and 2 * radius > h:
                raise ValueError("Capsule height must cover both ends.")
        size = [radius*2, h, radius*2]
    else:
        raise ValueError("Use Box, Prism, Plane, Quad, Sphere, Capsule or Cylinder meshes.")
    if min(size) < 0.0001 or set(props) - allowed:
        raise ValueError("Unsupported mesh dimensions or properties.")
    return size, extra


def properties(lines, start, end):
    result = {}
    for key, entries in proposals.property_values(lines, start, end).items():
        if len(entries) != 1:
            raise ValueError("Duplicate property.")
        result[key.decode()] = entries[0][1].decode()
    return result


def external_material(path, attrs, dependencies):
    uri = attrs[b"path"].decode()
    root = next((p for p in path.parents if (p / "project.godot").is_file()), None)
    if not root or not re.fullmatch(r"res://(?:[\w -]+/)*[\w .-]+\.tres", uri):
        raise ValueError("Expected a project-local material .tres file.")
    # Windows can expose an 8.3 alias for a temporary directory above the project.
    # Compare canonical paths and reject links on every component below the root.
    target = root.resolve(strict=True)
    for part in uri[6:].split("/"):
        target = target / part
        if not target.exists() or project.is_link(target):
            raise ValueError("Missing or linked material path.")
    if (not target.is_file() or not target.resolve(strict=True).is_relative_to(root.resolve(strict=True))
            or len(dependencies) >= 48
            or target.stat().st_size > 65536):
        raise ValueError("Missing, linked or oversized material.")
    raw = target.read_bytes()
    lines = raw.removeprefix(b"\xef\xbb\xbf").splitlines()
    parts = proposals.sections(lines, headings={b"gd_resource", b"resource"})
    if ([p[0] for p in parts] != [b"gd_resource", b"resource"]
            or parts[0][1].get(b"type") != b"StandardMaterial3D"):
        raise ValueError("Expected a plain StandardMaterial3D resource.")
    dependencies[str(target)] = hashlib.sha256(raw).hexdigest()
    return uri, "StandardMaterial3D", properties(lines, *parts[1][2:])


def multiply(a, b):
    return [sum(a[3*r+k] * b[3*k+c] for k in range(3)) for r in range(3) for c in range(3)]


IDENTITY = [1, 0, 0, 0, 1, 0, 0, 0, 1]


def inspect_scene(filename):
    path = Path(filename).absolute()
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
    resources, nodes, meshes, dependencies = {}, {}, [], {}

    def resolve(value):
        match = re.fullmatch(r'(SubResource|ExtResource)\("([^"]+)"\)', value)
        if not match or match.groups() not in resources:
            raise ValueError("Missing mesh or material reference.")
        return resources[match.groups()]

    for kind, attrs, start, end in parts[1:]:
        if kind not in (b"node", b"sub_resource", b"ext_resource"):
            raise ValueError("Scene connections are unsupported.")
        props = properties(lines, start, end)
        if b"type" not in attrs:
            raise ValueError("Only standalone typed nodes and resources are supported.")
        typ = attrs[b"type"].decode()
        if kind != b"node":
            rid = attrs[b"id"].decode()
            external = kind == b"ext_resource"
            key = ("ExtResource" if external else "SubResource", rid)
            if not rid or key in resources:
                raise ValueError("Ambiguous resource ID.")
            if external and typ not in ("Material", "StandardMaterial3D"):
                raise ValueError("Only external solid materials are supported.")
            resources[key] = external_material(path, attrs, dependencies) if external else (rid, typ, props)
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
        basis = IDENTITY
        if "transform" in props:
            transform = vector(props["transform"], "Transform3D", 12)
            if "position" in props:
                raise ValueError("Conflicting transforms.")
            basis, pos = transform[:9], transform[9:]
        origin, base = nodes.get(parent, ([0]*3, IDENTITY))
        pos = [origin[r] + sum(base[r*3+k]*pos[k] for k in range(3)) for r in range(3)]
        basis = multiply(base, basis)
        a, b, c, d, e, f, g, h, i = basis
        if (max(map(abs, pos + basis)) > 100
                or abs(a*(e*i-f*h)-b*(d*i-f*g)+c*(d*h-e*g)) < 1e-8):
            raise ValueError("Singular or oversized scene transform.")
        nodes[node] = pos, basis
        if typ != "MeshInstance3D":
            if typ not in ("Node3D", "StaticBody3D", "CollisionShape3D", "Camera3D", "DirectionalLight3D"):
                raise ValueError("Unsupported scene node type.")
            continue
        mesh, shape, settings = resolve(props.get("mesh", ""))
        size, extra = geometry(shape, settings)
        if len(meshes) >= 48:
            raise ValueError("Use up to 48 meshes.")
        material, color, mat = "", [1, 1, 1, 1], {}
        ref = props.get("material_override", props.get("surface_material_override/0", settings.get("material")))
        if ref:
            material, mat_type, mat = resolve(ref)
            if mat_type != "StandardMaterial3D" or set(mat) - {"albedo_color", "resource_name", "roughness", "metallic"}:
                raise ValueError("Preview supports solid StandardMaterial3D colors only.")
            color = vector(mat.get("albedo_color", "Color(1,1,1,1)"), "Color", 4)
            if min(color) < 0 or max(color) > 1 or color[3] != 1:
                raise ValueError("Use opaque RGB colors.")
        for key, default in (("roughness", 1), ("metallic", 0)):
            extra[key] = float(mat.get(key, default))
            if not 0 <= extra[key] <= 1:
                raise ValueError("Material values must be between 0 and 1.")
        meshes.append(dict(node=node, mesh=mesh, shape=shape, material=material,
                           color=color, position=pos, size=size, basis=basis, **extra))
    if not meshes:
        raise ValueError("No supported meshes found.")
    digest = hashlib.sha256(data).hexdigest()
    root = next((p for p in path.parents if (p / "project.godot").is_file()), path.parent)
    identity = path.relative_to(root).as_posix()
    key = hashlib.sha256((identity + ":" + digest + "".join(dependencies.values())).encode()).hexdigest()
    return dict(scene=identity, revision=digest, fingerprint=key, meshes=meshes, dependencies=dependencies)
