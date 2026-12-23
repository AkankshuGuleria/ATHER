extends SceneTree

func _initialize():
    run.call_deferred()

func run():
    var lab = load("res://dock.tscn").instantiate()
    root.add_child(lab)
    await physics_frame
    await physics_frame
    var space = lab.get_world_3d().direct_space_state
    var count = 0
    for z in [-4, 0, 4]:
        var query = PhysicsRayQueryParameters3D.create(Vector3(0, 2, z), Vector3(0, -2, z))
        var hit = space.intersect_ray(query)
        if hit.get("collider") == lab.get_node("Dock") and abs(hit.position.y - 0.2) < 0.01:
            count += 1
    print("DOCK ", count, "/3")
    quit(0 if count == 3 else 1)
