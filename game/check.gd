extends SceneTree
# Three stations along the dock. A station passes when every point on the deck
# holds the player at deck height and nothing solid sticks out past its edges.

var deck_top = 0.2
var half_width = 2.0
var half_length = 5.0
const MARGIN = 0.1
# Matches walk.gd. Replace with the real player's mask when there is one.
const PLAYER_MASK = 1

func report(message):
    var args = OS.get_cmdline_user_args()
    if args.size() != 6 or args[0] != "--aether-result":
        print(message)
        return
    var file = FileAccess.open(args[1], FileAccess.WRITE)
    if file:
        file.store_string(message)
        file.close()

func _initialize():
    run.call_deferred()

func run():
    var args = OS.get_cmdline_user_args()
    var path = "dock.tscn"
    if args.size() == 6 and args[0] == "--aether-result":
        path = args[2]
        half_width = args[3].to_float() / 2
        half_length = args[4].to_float() / 2
        deck_top = args[5].to_float()
    var scene = load("res://" + path)
    if scene == null:
        report("LOAD FAILED")
        quit(2)
        return
    var lab = scene.instantiate()
    root.add_child(lab)
    await physics_frame
    await physics_frame
    var space = lab.get_world_3d().direct_space_state
    var dock = lab.get_node("Dock")
    var count = 0
    for z in [1.0 - half_length, 0.0, half_length - 1.0]:
        if station(space, dock, z):
            count += 1
    report("DOCK %d/3" % count)
    quit(0 if count == 3 else 1)

func station(space, dock, z):
    var inside = [Vector2(0, z)]
    var outside = []
    for side in [-1, 1]:
        inside.append(Vector2(side * (half_width - MARGIN), z))
        outside.append(Vector2(side * (half_width + MARGIN), z))
    # The end stations also cover the near and far edges.
    if z != 0:
        inside.append(Vector2(0, sign(z) * (half_length - MARGIN)))
        outside.append(Vector2(0, sign(z) * (half_length + MARGIN)))
    for point in inside:
        var hit = cast(space, point)
        if hit.get("collider") != dock or abs(hit.position.y - deck_top) >= 0.01:
            return false
    for point in outside:
        if cast(space, point).get("collider") == dock:
            return false
    return true

func cast(space, point):
    return space.intersect_ray(PhysicsRayQueryParameters3D.create(
        Vector3(point.x, deck_top + 1.8, point.y), Vector3(point.x, deck_top - 2.2, point.y), PLAYER_MASK))
