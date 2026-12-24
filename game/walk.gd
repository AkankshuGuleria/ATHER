extends SceneTree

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
    var route = preload("res://dock_route.gd").new()
    var path = "dock.tscn"
    if args.size() == 6 and args[0] == "--aether-result":
        path = args[2]
        route.half_width = args[3].to_float() / 2
        route.half_length = args[4].to_float() / 2
        route.deck_top = args[5].to_float()
    var scene = load("res://" + path)
    if scene == null:
        report("LOAD FAILED")
        quit(2)
        return
    var lab = scene.instantiate()
    root.add_child(lab)
    var outcomes = await route.cross(lab)
    report("WALK " + " ".join(outcomes))
    quit(0 if outcomes.all(func(o): return o == "crossed") else 1)
