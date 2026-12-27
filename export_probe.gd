extends Node
# Autoload only in the disposable export. Start after the real main scene loads.

var lab
var status
var bodies = []
var running = false
var last_frame = 0
var intervals = PackedInt64Array()

func _ready():
    set_process(false)
    run.call_deferred()

func run():
    var args = OS.get_cmdline_user_args()
    lab = get_tree().current_scene
    if lab == null or lab.scene_file_path != "res://dock.tscn" or Engine.physics_ticks_per_second != 60:
        get_tree().quit(2)
        return
    if args.is_empty() and DisplayServer.get_name() != "headless":
        show_viewer()
        return
    if (args.size() != 1 or OS.has_feature("editor") or not OS.has_feature("release")
            or not OS.has_feature("template")):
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

# The viewer never writes automated pass evidence or changes a saved scene.
func show_viewer():
    var window = get_window()
    window.title = "AETHER  /  Dock traversal"
    window.min_size = Vector2i(400, 320)
    var layer = CanvasLayer.new()
    add_child(layer)
    var panel = PanelContainer.new()
    layer.add_child(panel)
    panel.position = Vector2(16, 16)
    var style = StyleBoxFlat.new()
    style.bg_color = Color("091e2cec")
    style.set_corner_radius_all(8)
    style.set_content_margin_all(14)
    panel.add_theme_stylebox_override("panel", style)
    var stack = VBoxContainer.new()
    panel.add_child(stack)
    status = Label.new()
    status.add_theme_font_size_override("font_size", 19)
    status.text = "Dock traversal   /   Ready"
    stack.add_child(status)
    var help = Label.new()
    help.text = "Space   Run or repeat       Esc   Exit"
    help.add_theme_color_override("font_color", Color("b3d8e8"))
    stack.add_child(help)
    # Preserve the saved camera pose. Widen the field of view for narrow windows.
    window.size_changed.connect(frame_dock)
    frame_dock()
    print("VIEWER READY ", Engine.get_version_info().string)

func frame_dock():
    var size = get_window().size
    if size.x > 0 and size.y > 0:
        var aspect = float(size.x) / size.y
        lab.get_node("Camera").fov = rad_to_deg(2 * atan(tan(deg_to_rad(37.5)) * maxf(1.0, 0.85 / aspect)))

func _unhandled_key_input(event):
    if status == null or not event.pressed or event.echo:
        return
    if event.keycode == KEY_ESCAPE:
        get_tree().quit()
    elif event.keycode == KEY_SPACE and not running:
        replay()

func mark_body(body):
    var marker = MeshInstance3D.new()
    var shape = body.get_child(0)
    var capsule = CapsuleMesh.new()
    capsule.radius = shape.shape.radius
    capsule.height = shape.shape.height
    marker.mesh = capsule
    marker.position = shape.position
    var paint = StandardMaterial3D.new()
    paint.albedo_color = Color(["64def3", "fff5d6", "ffc052"][bodies.size()])
    marker.material_override = paint
    body.add_child(marker)
    bodies.append(body)

func _process(_delta):
    var now = Time.get_ticks_usec()
    if last_frame:
        intervals.append(now - last_frame)
    last_frame = now

func replay():
    running = true
    for body in bodies:
        body.queue_free()
    bodies.clear()
    status.text = "Dock traversal   /   Running"
    intervals.clear()
    last_frame = 0
    set_process(true)
    var route = preload("res://dock_route.gd").new()
    var lanes = await route.cross(lab, mark_body)
    set_process(false)
    status.text = "Lanes   /   " + "   ".join(lanes)
    running = false
    if OS.get_environment("AETHER_FRAME_LOG") != "1":
        return
    print("VIEWER ", JSON.stringify({"lanes": lanes, "frame_us": intervals,
            "editor": OS.has_feature("editor"), "size": [get_window().size.x, get_window().size.y],
            "end_positions": bodies.map(func(b): return str(b.global_position))}))
