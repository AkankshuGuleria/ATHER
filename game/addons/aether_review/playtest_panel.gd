extends "panel.gd"
# Watch the saved scene and the changed one side by side. The game itself never runs in
# this window. playtest.py runs both on copies and returns the checks and a recording.
# The checks decide. The recording only shows what happened.

const World = preload("studio_world.gd")
const STAGES = {"baseline": "SAVED SCENE", "candidate": "WITH THE CHANGE"}
const LEGEND = "Green: active collision\nRed: disabled collision\nRight drag to orbit both, scroll to zoom"
const LANE_COLORS = ["f2994a", "f6d365", "9b7ede"]
const FACTS = {"disabled": "Collision disabled", "layer": "Collision layer", "mask": "Collision mask",
    "position": "Position", "visible": "Visible", "color": "Color"}

var worlds = {}
var captions = {}
var players = {}
var recordings = {}
var shown = null
var view = []
var time = 0.0
var length = 0.0
var playing = false
var play_button = Button.new()
var timeline = HSlider.new()
var clock = Label.new()
var instances = OptionButton.new()
var details = Label.new()

func _ready():
    command = "playtest.py"
    super()
    var stage_row = HBoxContainer.new()
    stage_row.size_flags_vertical = SIZE_EXPAND_FILL
    stage_row.size_flags_stretch_ratio = 2.2
    stage_row.add_theme_constant_override("separation", 10)
    add_child(stage_row)
    move_child(stage_row, results.get_parent().get_index())
    for stage in STAGES:
        var column = VBoxContainer.new()
        column.size_flags_horizontal = SIZE_EXPAND_FILL
        stage_row.add_child(column)
        captions[stage] = Label.new()
        captions[stage].clip_text = true
        column.add_child(captions[stage])
        var world = World.new()
        column.add_child(world)
        world.sea.visible = false
        world.marker.visible = false
        world.picked.connect(choose)
        worlds[stage] = world
        players[stage] = []
    var side = VBoxContainer.new()
    side.custom_minimum_size.x = 270
    stage_row.add_child(side)
    instances.fit_to_longest_item = false
    instances.clip_text = true
    instances.item_selected.connect(func(index): choose(instances.get_item_metadata(index)))
    side.add_child(instances)
    details.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    details.add_theme_font_size_override("font_size", 14)
    details.size_flags_vertical = SIZE_EXPAND_FILL
    side.add_child(details)
    var legend = Label.new()
    legend.text = LEGEND
    legend.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    legend.add_theme_font_size_override("font_size", 13)
    legend.add_theme_color_override("font_color", Color("adbdce"))
    side.add_child(legend)
    var bar = HBoxContainer.new()
    add_child(bar)
    move_child(bar, stage_row.get_index() + 1)
    play_button.custom_minimum_size.x = 80
    play_button.pressed.connect(toggle)
    timeline.step = 0.01
    timeline.size_flags_horizontal = SIZE_EXPAND_FILL
    timeline.size_flags_vertical = SIZE_SHRINK_CENTER
    timeline.value_changed.connect(seek)
    for item in [play_button, timeline, clock]:
        bar.add_child(item)
    load_recordings({})
    select_mode(1)

func refresh(current = null):
    super(current)
    if worlds.is_empty():
        return
    check_button.text = "Run again" if evidence or problem else "Run both versions"
    var data = evidence.get("observation")
    if not is_same(data, shown):
        shown = data
        load_recordings(data if data is Dictionary else {})
    if results.get_child_count():
        results.get_child(0).text = "Checks decide"
    for stage in STAGES:
        captions[stage].text = STAGES[stage] + "   /   " + caption(stage)

func caption(stage):
    if evidence.is_empty() or shown == null:
        return "nothing recorded"
    if not recordings.has(stage):
        return shown.get(stage, {}).get("error", "nothing recorded")
    if displayed_stale:
        return "STALE recording"
    var crossed = recordings[stage].outcomes.count("crossed")
    return "recorded %d of 3 crossing" % crossed + ("" if shown.get("agrees") else ", DISAGREES WITH THE CHECKS")

func headline_text(stale):
    if thread and not discarded:
        return "RUNNING both versions on temporary copies..."
    if evidence.is_empty() and not problem and not thread:
        return "Run the saved scene and the changed one on copies, then watch both. Your scene is never changed."
    return super(stale)

func load_recordings(data):
    recordings.clear()
    playing = false
    length = 0.0
    for stage in STAGES:
        for player in players[stage]:
            player.queue_free()
        players[stage] = []
        worlds[stage].render([], "")
        worlds[stage].marker.visible = false
        var recording = data.get(stage)
        if recording is Dictionary and recording.has("nodes"):
            recordings[stage] = recording
            length = maxf(length, (recording.lanes[0].size() - 1) * recording.step)
            build(stage, recording)
    timeline.max_value = maxf(length, 0.01)
    timeline.editable = length > 0
    play_button.disabled = length <= 0
    list_instances()
    frame_route()
    seek(0.0)
    if length > 0:
        playing = true

func vector(values):
    return Vector3(values[0], values[1], values[2])

func build(stage, recording):
    var world = worlds[stage]
    for node in recording.nodes:
        var holder = Node3D.new()
        world.scene.add_child(holder)
        world.objects[node.path] = holder
        var b = node.basis
        holder.transform = Transform3D(Vector3(b[0], b[1], b[2]), Vector3(b[3], b[4], b[5]),
            Vector3(b[6], b[7], b[8]), vector(node.position))
        var collision = node.has("disabled")
        if not node.has("solid") or not (node.visible or collision):
            continue
        var part = MeshInstance3D.new()
        part.mesh = shape(node.solid)
        part.position = vector(node.solid.center)
        var material = StandardMaterial3D.new()
        material.albedo_color = Color(node.get("color", "#b8c4d0"))
        material.roughness = 0.86
        if collision:
            # The change under test is usually invisible in a game, so draw it.
            material.albedo_color = Color("ff4d4d8c" if node.disabled else "2fe0a870")
            material.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
            material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
            part.scale = Vector3.ONE * 1.02
            part.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
        part.material_override = material
        holder.add_child(part)
    for i in 3:
        var body = MeshInstance3D.new()
        body.mesh = CapsuleMesh.new()
        body.mesh.radius = 0.4
        body.mesh.height = 1.8
        body.material_override = StandardMaterial3D.new()
        body.material_override.albedo_color = Color(LANE_COLORS[i])
        world.scene.add_child(body)
        players[stage].append(body)

func shape(solid):
    var size = vector(solid.size).max(Vector3.ONE * 0.002)
    var mesh
    match solid.shape:
        "SphereMesh":
            mesh = SphereMesh.new()
            mesh.radius = size.x / 2
            mesh.height = size.y
        "CylinderMesh":
            mesh = CylinderMesh.new()
            mesh.top_radius = size.x / 2
            mesh.bottom_radius = size.x / 2
            mesh.height = size.y
        "CapsuleMesh":
            mesh = CapsuleMesh.new()
            mesh.radius = size.x / 2
            mesh.height = size.y
        _:
            mesh = BoxMesh.new()
            mesh.size = size
    return mesh

func frame_route():
    var spec = evidence.get("geometry")
    if not spec is Dictionary:
        return
    for world in worlds.values():
        world.pivot = Vector3(0, spec.deck_top, 0)
        world.distance = maxf(spec.length * 0.8, spec.width * 1.6) + 2.0
        world.angle = 0.9
        world.pitch = 0.45
        world.place_camera()
    view = camera_view(worlds.baseline)

func camera_view(world):
    return [world.angle, world.pitch, world.distance, world.pivot]

func link_cameras():
    # Orbiting either picture moves both, so they always show the same angle.
    for stage in STAGES:
        var now = camera_view(worlds[stage])
        if now != view:
            view = now
            for world in worlds.values():
                world.angle = view[0]
                world.pitch = view[1]
                world.distance = view[2]
                world.pivot = view[3]
                world.place_camera()
            return

func toggle():
    if not playing and time >= length:
        seek(0.0)
    playing = not playing
    play_button.text = "Pause" if playing else "Play"

func seek(value):
    time = clampf(value, 0.0, length)
    timeline.set_value_no_signal(time)
    clock.text = "%.1f / %.1f s" % [time, length]
    for stage in recordings:
        var recording = recordings[stage]
        for i in 3:
            var lane = recording.lanes[i]
            var at = minf(time / recording.step, lane.size() - 1)
            var from = vector(lane[int(at)])
            var to = vector(lane[mini(int(at) + 1, lane.size() - 1)])
            # A recorded position is at the player's feet.
            players[stage][i].position = from.lerp(to, at - int(at)) + Vector3.UP * 0.9

func _process(delta):
    if worlds.is_empty() or not is_visible_in_tree():
        return
    link_cameras()
    if playing:
        seek(time + delta)
        if time >= length:
            playing = false
    play_button.text = "Pause" if playing else ("Replay" if length > 0 and time >= length else "Play")

func find_node_data(stage, path):
    if recordings.has(stage):
        for node in recordings[stage].nodes:
            if node.path == path:
                return node
    return {}

func changed(path):
    var before = find_node_data("baseline", path)
    var after = find_node_data("candidate", path)
    return before != after

func list_instances():
    instances.clear()
    var paths = []
    for stage in recordings:
        for node in recordings[stage].nodes:
            if not node.path in paths:
                paths.append(node.path)
    var first = ""
    for path in paths:
        var differs = recordings.size() == 2 and changed(path)
        instances.add_item(path + ("   (changed)" if differs else ""))
        instances.set_item_metadata(instances.item_count - 1, path)
        if differs and first == "":
            first = path
    instances.disabled = paths.is_empty()
    if paths.is_empty():
        details.text = ""
    else:
        choose(first if first != "" else paths[0])

func value_text(value):
    if value is Array:
        return ", ".join(value.map(func(v): return str(snappedf(v, 0.01))))
    return str(int(value)) if value is float else str(value)

func choose(path):
    for i in instances.item_count:
        if instances.get_item_metadata(i) == path:
            instances.select(i)
    var before = find_node_data("baseline", path)
    var after = find_node_data("candidate", path)
    var known = before if not before.is_empty() else after
    if known.is_empty():
        return
    var lines = [path, known.type]
    if before.is_empty() != after.is_empty():
        lines.append("Only in: " + ("with the change" if before.is_empty() else "saved scene"))
    for key in FACTS:
        if not before.has(key) and not after.has(key):
            continue
        var old = value_text(before.get(key, "-"))
        var new = value_text(after.get(key, "-"))
        lines.append(FACTS[key] + ": " + (old if old == new or recordings.size() < 2 else old + "  ->  " + new))
    details.text = "\n".join(lines)
    for world in worlds.values():
        for id in world.objects:
            for part in world.objects[id].get_children():
                part.material_override.emission_enabled = id == path
                part.material_override.emission = Color("3a3a20")

func paint_for(tone):
    return {"error_color": Color("ff7b72"), "success_color": Color("67ebc6"),
        "warning_color": Color("ffd166")}.get(tone)
