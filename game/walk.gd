extends SceneTree
# Walks three players along the dock and prints one outcome per lane:
# crossed, fell (below the water), missed (not standing on Dock at a
# checkpoint) or late (no finish within ten seconds).

var half_width = 2.0
var half_length = 5.0
var deck_top = 0.2
var checkpoints = []
const SPEED = 3.0
const GRAVITY = 9.8
const SETTLE_SECONDS = 0.5
const LIMIT_SECONDS = 10.0
const RADIUS = 0.4
const HEIGHT = 1.8
# The fixture has no player scene. Replace with the real player's mask when it does.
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
    var dock = lab.get_node("Dock")
    var water = lab.get_node("Water").global_position.y
    var players = []
    checkpoints = [half_length - 1.0, 0.0, 1.0 - half_length]
    for x in [0.5 - half_width, 0.0, half_width - 0.5]:
        players.append({"body": spawn(x), "next": 0, "outcome": ""})
    await physics_frame
    var step = 1.0 / Engine.physics_ticks_per_second
    for tick in int((SETTLE_SECONDS + LIMIT_SECONDS) / step):
        await physics_frame
        var speed = 0.0 if tick * step < SETTLE_SECONDS else SPEED
        for player in players:
            if player.outcome == "":
                player.outcome = advance(player, speed, step, dock, water)
    var outcomes = players.map(func(p): return p.outcome if p.outcome != "" else "late")
    report("WALK " + " ".join(outcomes))
    quit(0 if outcomes.all(func(o): return o == "crossed") else 1)

# The node origin sits at the player's feet.
func spawn(x):
    var shape = CapsuleShape3D.new()
    shape.radius = RADIUS
    shape.height = HEIGHT
    var collision = CollisionShape3D.new()
    collision.shape = shape
    collision.position.y = HEIGHT / 2
    var body = CharacterBody3D.new()
    body.collision_layer = 0
    body.collision_mask = PLAYER_MASK
    body.add_child(collision)
    body.position = Vector3(x, deck_top + 0.1, half_length - 0.5)
    root.add_child(body)
    return body

func advance(player, speed, step, dock, water):
    var body = player.body
    body.velocity = Vector3(0, body.velocity.y - GRAVITY * step, -speed)
    body.move_and_slide()
    if body.global_position.y < water:
        return "fell"
    if player.next < checkpoints.size() and body.global_position.z <= checkpoints[player.next]:
        if not stands_on(body, dock):
            return "missed"
        player.next += 1
    if body.global_position.z <= 0.5 - half_length:
        return "crossed" if player.next == checkpoints.size() else "missed"
    return ""

func stands_on(body, dock):
    if not body.is_on_floor():
        return false
    for i in body.get_slide_collision_count():
        if body.get_slide_collision(i).get_collider() == dock:
            return true
    return false
