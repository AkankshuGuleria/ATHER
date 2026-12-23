extends SceneTree
# Three stations along the dock. A station passes when every point on the deck
# holds the player at deck height and nothing solid sticks out past its edges.

const DECK_TOP = 0.2
const HALF_WIDTH = 2.0
const HALF_LENGTH = 5.0
const MARGIN = 0.1
# Matches walk.gd. Replace with the real player's mask when there is one.
const PLAYER_MASK = 1

func _initialize():
    run.call_deferred()

func run():
    var scene = load("res://dock.tscn")
    if scene == null:
        print("LOAD FAILED")
        quit(2)
        return
    var lab = scene.instantiate()
    root.add_child(lab)
    await physics_frame
    await physics_frame
    var space = lab.get_world_3d().direct_space_state
    var dock = lab.get_node("Dock")
    var count = 0
    for z in [-4.0, 0.0, 4.0]:
        if station(space, dock, z):
            count += 1
    print("DOCK ", count, "/3")
    quit(0 if count == 3 else 1)

func station(space, dock, z):
    var inside = [Vector2(0, z)]
    var outside = []
    for side in [-1, 1]:
        inside.append(Vector2(side * (HALF_WIDTH - MARGIN), z))
        outside.append(Vector2(side * (HALF_WIDTH + MARGIN), z))
    # The end stations also cover the near and far edges.
    if z != 0:
        inside.append(Vector2(0, sign(z) * (HALF_LENGTH - MARGIN)))
        outside.append(Vector2(0, sign(z) * (HALF_LENGTH + MARGIN)))
    for point in inside:
        var hit = cast(space, point)
        if hit.get("collider") != dock or abs(hit.position.y - DECK_TOP) >= 0.01:
            return false
    for point in outside:
        if cast(space, point).get("collider") == dock:
            return false
    return true

func cast(space, point):
    return space.intersect_ray(PhysicsRayQueryParameters3D.create(
        Vector3(point.x, 2, point.y), Vector3(point.x, -2, point.y), PLAYER_MASK))
