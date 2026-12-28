extends RefCounted
# Saves drawn objects as a new Godot scene. It only ever creates files in FOLDER. It never
# opens, changes or replaces an existing scene. The saved file uses no scripts or other files.

const FOLDER = "res://objects"
# Windows cannot use these as file names, whatever the extension.
const RESERVED = ["con","prn","aux","nul","com1","com2","com3","com4","com5","com6","com7","com8","com9",
    "lpt1","lpt2","lpt3","lpt4","lpt5","lpt6","lpt7","lpt8","lpt9"]

# One item becomes a scene that starts at its own origin. Several keep their places.
static func build(world, items, solid):
    if items.size() == 1:
        return owned(object_node(world,items[0],solid))
    var root = Node3D.new()
    root.name = "Draft"
    for item in items:
        var node = object_node(world,item,solid)
        node.position = Vector3(item.position[0],item.position[1],item.position[2])
        node.rotation_degrees.y = item.yaw
        root.add_child(node,true)
    return owned(root)

static func owned(root):
    for node in root.find_children("*","",true,false):
        node.owner = root
    return root

static func object_node(world, item, solid):
    var node = StaticBody3D.new() if solid else Node3D.new()
    node.name = item.id
    var parts = item.get("parts",[])
    var drawn = world.objects[item.id].get_children()
    for i in drawn.size():
        var title = "Part" if i >= parts.size() else parts[i].get("name",parts[i].shape)
        title = title.to_pascal_case().validate_node_name()
        # Physics shapes must not be scaled, so sizes go into the shapes themselves.
        var size = drawn[i].scale * item.scale
        var place = Transform3D(Basis.from_euler(drawn[i].rotation),drawn[i].position * item.scale)
        var part = MeshInstance3D.new()
        part.name = title
        part.mesh = sized(drawn[i].mesh,size)
        part.transform = place
        if part.mesh is CylinderMesh or part.mesh is SphereMesh:
            if not is_equal_approx(size.x,size.z):
                part.transform = place * Transform3D(Basis.from_scale(size),Vector3.ZERO)
        part.mesh.material = drawn[i].get_meta("plain",drawn[i].material_override)
        node.add_child(part,true)
        if solid:
            var collision = CollisionShape3D.new()
            collision.name = title + "Collision"
            collision.shape = outline(drawn[i].mesh,size)
            collision.transform = place
            node.add_child(collision,true)
    return node

static func sized(mesh, size):
    mesh = mesh.duplicate()
    if mesh is BoxMesh or mesh is PrismMesh:
        mesh.size = size
    elif is_equal_approx(size.x,size.z):
        # An oval keeps its unit mesh and is stretched by its node instead.
        mesh.height = size.y
        if mesh is SphereMesh:
            mesh.radius = size.x * 0.5
        else:
            mesh.top_radius *= size.x
            mesh.bottom_radius *= size.x
    return mesh

static func outline(mesh, size):
    if mesh is BoxMesh:
        var box = BoxShape3D.new()
        box.size = size
        return box
    if mesh is CylinderMesh:
        # Only the ends matter. Rings along the side would add points inside the hull.
        mesh = mesh.duplicate()
        mesh.rings = 0
    var points = {}
    for point in mesh.surface_get_arrays(0)[Mesh.ARRAY_VERTEX]:
        points[(point * size).snappedf(0.0001)] = true
    var hull = ConvexPolygonShape3D.new()
    hull.points = PackedVector3Array(points.keys())
    return hull

static func free_path(title):
    var stem = title.to_snake_case().validate_filename()
    if stem == "" or stem in RESERVED:
        stem = (stem + "_object").trim_prefix("_")
    var path = FOLDER.path_join(stem + ".tscn")
    var count = 2
    while FileAccess.file_exists(path) or DirAccess.dir_exists_absolute(path):
        path = FOLDER.path_join("%s_%d.tscn" % [stem,count])
        count += 1
    return path

# What a scene looks like and where it is solid, to compare the saved file with the original.
static func summary(node, place = Transform3D.IDENTITY, found = []):
    if node is Node3D:
        place = place * node.transform
    if node is MeshInstance3D:
        found.append(["mesh",place * node.get_aabb(),node.mesh.material.albedo_color])
    elif node is CollisionShape3D:
        found.append(["solid",place * node.shape.get_debug_mesh().get_aabb(),node.disabled])
    for child in node.get_children():
        summary(child,place,found)
    return found

static func same(a, b):
    if a.size() != b.size():
        return false
    for i in a.size():
        if a[i][0] != b[i][0] or not a[i][1].is_equal_approx(b[i][1]):
            return false
        if a[i][2] is Color and not a[i][2].is_equal_approx(b[i][2]) or a[i][2] is bool and a[i][2] != b[i][2]:
            return false
    return true

# Returns {"path"} after reading the file back, or {"error"}.
static func save(world, items, solid):
    var project = DirAccess.open("res://")
    if not project or project.is_link(FOLDER.trim_prefix("res://")):
        return {"error":"The objects folder is a link or cannot be opened. Nothing was saved."}
    if not project.dir_exists(FOLDER) and project.make_dir(FOLDER) != OK:
        return {"error":"Could not create the objects folder. Nothing was saved."}
    var root = build(world,items,solid)
    var expected = summary(root)
    var packed = PackedScene.new()
    var path = free_path(root.name)
    var failed = packed.pack(root) != OK or ResourceSaver.save(packed,path) != OK
    root.free()
    if not failed:
        var saved = ResourceLoader.load(path,"PackedScene",ResourceLoader.CACHE_MODE_IGNORE_DEEP)
        var copy = saved.instantiate() if saved else null
        failed = copy == null or not same(expected,summary(copy))
        if copy:
            copy.free()
    if failed:
        # This path was free a moment ago, so only our own unusable file can be here.
        if FileAccess.file_exists(path):
            DirAccess.remove_absolute(path)
        return {"error":"Godot could not write a correct scene. Nothing was saved."}
    return {"path":path}
