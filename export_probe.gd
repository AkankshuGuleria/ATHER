extends Node
# Autoload only in the disposable export. Start after the real main scene loads.

func _ready():
    run.call_deferred()

func run():
    var args = OS.get_cmdline_user_args()
    var lab = get_tree().current_scene
    if (args.size() != 1 or lab == null or lab.scene_file_path != "res://dock.tscn"
            or OS.has_feature("editor") or not OS.has_feature("release")
            or not OS.has_feature("template") or Engine.physics_ticks_per_second != 60):
        get_tree().quit(2)
        return
    var route = preload("res://dock_route.gd").new()
    var outcomes = await route.cross(lab)
    var file = FileAccess.open(args[0], FileAccess.WRITE)
    if not file:
        get_tree().quit(2)
        return
    file.store_string("RELEASE WALK " + " ".join(outcomes))
    file.close()
    get_tree().quit(0 if outcomes.all(func(o): return o == "crossed") else 1)
