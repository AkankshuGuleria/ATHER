extends SceneTree
# Records where the route's three players go, so that a person can watch the run later.
# It never decides whether a change passes. check.gd and walk.gd do that in their own runs.

const SAMPLE_SECONDS = 0.05
const NODE_LIMIT = 200
var nodes = []
var truncated = false

func _initialize():
    run.call_deferred()

func run():
    var args = OS.get_cmdline_user_args()
    if args.size() != 6 or args[0] != "--aether-result":
        print("Run playtest.py instead")
        quit(2)
        return
    var scene = load("res://" + args[2])
    if scene == null:
        quit(2)
        return
    var route = preload("res://dock_route.gd").new()
    route.half_width = args[3].to_float() / 2
    route.half_length = args[4].to_float() / 2
    route.deck_top = args[5].to_float()
    var lab = scene.instantiate()
    root.add_child(lab)
    await physics_frame
    describe(lab, lab)
    var every = maxi(1, roundi(Engine.physics_ticks_per_second * SAMPLE_SECONDS))
    var bodies = []
    var lanes = [[], [], []]
    var tick = [0]
    physics_frame.connect(func():
        if bodies.size() == 3 and tick[0] % every == 0:
            for i in 3:
                lanes[i].append(numbers(bodies[i].global_position))
        tick[0] += 1)
    var outcomes = await route.cross(lab, func(body): bodies.append(body))
    var file = FileAccess.open(args[1], FileAccess.WRITE)
    if file:
        file.store_string(JSON.stringify({"step": float(every) / Engine.physics_ticks_per_second,
            "outcomes": outcomes, "lanes": lanes, "nodes": nodes, "truncated": truncated}))
        file.close()
    quit(0)

func numbers(vector):
    return [snappedf(vector.x, 0.001), snappedf(vector.y, 0.001), snappedf(vector.z, 0.001)]

func describe(lab, node):
    if node is Node3D:
        if nodes.size() >= NODE_LIMIT:
            truncated = true
            return
        var basis = node.global_transform.basis
        var item = {"path": str(lab.get_path_to(node)), "type": node.get_class(),
            "position": numbers(node.global_position), "visible": node.is_visible_in_tree(),
            "basis": numbers(basis.x) + numbers(basis.y) + numbers(basis.z)}
        if node is CollisionObject3D:
            item.layer = node.collision_layer
            item.mask = node.collision_mask
        if node is CollisionShape3D:
            item.disabled = node.disabled
            if node.shape:
                item.solid = outline(node.shape.get_debug_mesh())
        if node is MeshInstance3D and node.mesh:
            item.solid = outline(node.mesh)
            var material = node.get_active_material(0) if node.mesh.get_surface_count() else null
            if material is BaseMaterial3D:
                item.color = "#" + material.albedo_color.to_html(false)
        nodes.append(item)
    for child in node.get_children():
        describe(lab, child)

func outline(mesh):
    var bounds = mesh.get_aabb()
    return {"shape": mesh.get_class(), "center": numbers(bounds.get_center()), "size": numbers(bounds.size)}
