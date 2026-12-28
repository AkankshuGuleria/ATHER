extends AcceptDialog
# Only reconstruct bounded mesh data. Source resources are never instantiated.
var world = preload("studio_world.gd").new()
var list = OptionButton.new()
var details = Label.new()
var copy = Button.new()
var source = ""
var snapshot = {}
var stale = false
var elapsed = 0.0
var edits = []
var history = []
var future = []
var fields = []
var tint = ColorPickerButton.new()
var task = LineEdit.new()
var status = Label.new()
var picker = FileDialog.new()
var start = []
var dragging = false
var stamp = 0
var pending = -1
var undo_button
var redo_button
var actions = []
var last_edit = ""
var last_edit_ms = 0

func bar(parent):
    var row = HBoxContainer.new()
    parent.add_child(row)
    return row

func button(parent, caption, action):
    var b = Button.new()
    b.text = caption
    parent.add_child(b)
    b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    b.pressed.connect(action)
    return b

func _ready():
    title = "Imported draft   /   Original scene unchanged"
    get_ok_button().text = "Close"
    var row = bar(self)
    row.add_child(world)
    world.sea.visible = false
    world.picked.connect(func(id): select(int(id),false))
    world.dragged.connect(drag)
    var side = VBoxContainer.new()
    side.custom_minimum_size.x = 330
    side.add_theme_constant_override("separation",7)
    row.add_child(side)
    list.fit_to_longest_item = false
    list.item_selected.connect(select)
    side.add_child(list)
    details.clip_text = true
    details.add_theme_font_size_override("font_size",14)
    side.add_child(details)
    var tools = bar(side)
    undo_button = button(tools,"Undo",travel.bind(false))
    redo_button = button(tools,"Redo",travel.bind(true))
    button(tools,"Focus",focus_mesh)
    for names in [["X","Y","Z"],["Scale","Yaw"]]:
        var strip = bar(side)
        for caption in names:
            var box = SpinBox.new()
            var i = fields.size()
            box.prefix = caption
            box.min_value = [-100,-100,-100,0.1,-360][i]
            box.max_value = [100,100,100,5,360][i]
            box.step = 0.01
            box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
            box.value_changed.connect(update.bind(i))
            strip.add_child(box)
            fields.append(box)
    tint.edit_alpha = false
    tint.custom_minimum_size.y = 28
    tint.text = "Color"
    tint.color_changed.connect(func(c): update("#"+c.to_html(false),5))
    side.add_child(tint)
    copy.text = "Copy reference"
    copy.pressed.connect(copy_reference)
    side.add_child(copy)
    task.placeholder_text = "Describe a change to this mesh"
    task.max_length = 800
    task.text_changed.connect(func(_value): stamp += 1)
    side.add_child(task)
    actions.append(button(side,"Ask offline",request.bind("import_ask")))
    var agents = bar(side)
    actions.append(button(agents,"Copy request",request.bind("import_copy")))
    actions.append(button(agents,"Paste reply",func(): request("import_paste",DisplayServer.clipboard_get())))
    var files = bar(side)
    actions.append(button(files,"Save draft",request.bind("import_save")))
    actions.append(button(files,"Load draft",func(): picker.popup_centered_ratio(0.8)))
    status.clip_text = true
    status.add_theme_font_size_override("font_size",14)
    status.add_theme_color_override("font_color",Color("8cf4cf"))
    side.add_child(status)
    picker.access = FileDialog.ACCESS_FILESYSTEM
    picker.file_mode = FileDialog.FILE_MODE_OPEN_FILE
    picker.filters = PackedStringArray(["*.json ; Imported draft"])
    picker.file_selected.connect(load_draft)
    add_child(picker)
    visibility_changed.connect(func(): stamp += 1)

func message(text):
    status.text = text
    status.tooltip_text = text

func geometry(item):
    var mesh
    match item.shape:
        "SphereMesh":
            mesh = SphereMesh.new()
            mesh.radius = item.size[0]/2
            mesh.height = item.size[1]
        "CapsuleMesh":
            mesh = CapsuleMesh.new()
            mesh.radius = item.size[0]/2
            mesh.height = item.size[1]
        "CylinderMesh":
            mesh = CylinderMesh.new()
            mesh.top_radius = item.top_radius
            mesh.bottom_radius = item.bottom_radius
            mesh.height = item.size[1]
        _:
            mesh = PrismMesh.new() if item.shape == "PrismMesh" else BoxMesh.new()
            mesh.size = Vector3(item.size[0],item.size[1],item.size[2])
    return mesh

func show_scene(path, data):
    source = path
    snapshot = data
    stale = false
    task.clear()
    history.clear()
    future.clear()
    last_edit = ""
    edits.clear()
    list.clear()
    world.render([], "")
    world.sea.visible = false
    world.marker.visible = false
    for i in data.meshes.size():
        var item = data.meshes[i]
        list.add_item(item.node)
        var holder = Node3D.new()
        world.scene.add_child(holder)
        world.objects[str(i)] = holder
        var obj = MeshInstance3D.new()
        obj.mesh = geometry(item)
        obj.material_override = StandardMaterial3D.new()
        obj.material_override.roughness = item.roughness
        obj.material_override.metallic = item.metallic
        if item.shape == "PlaneMesh":
            obj.position.y = -0.001
        elif item.shape == "QuadMesh":
            obj.position.z = -0.001
        holder.add_child(obj)
        var paint = Color(item.color[0],item.color[1],item.color[2]).to_html(false)
        edits.append({"id":item.node,"position":item.position.duplicate(),"color":"#"+paint,"scale":1,"yaw":0})
        render(i)
    popup_centered_ratio(0.9)
    select(0)
    message("Drag to move  /  Right drag to orbit\nSave before closing. Source stays intact.")
    check_source()

func render(i):
    var edit = edits[i]
    var b = snapshot.meshes[i].basis
    var holder = world.objects[str(i)]
    var basis = Basis(Vector3(b[0],b[3],b[6]),Vector3(b[1],b[4],b[7]),Vector3(b[2],b[5],b[8]))
    holder.basis = Basis(Vector3.UP,deg_to_rad(edit.yaw))*basis*edit.scale
    holder.position = Vector3(edit.position[0],edit.position[1],edit.position[2])
    holder.get_child(0).material_override.albedo_color = Color(edit.color)

func focus_mesh():
    var holder = world.objects[str(list.selected)]
    world.pivot = holder.position
    var bounds = holder.transform * holder.get_child(0).get_aabb()
    world.distance = clampf(bounds.size.length()*1.25,1.5,100)
    world.place_camera()

func select(index, focus = true):
    stamp += 1
    list.select(index)
    var item = snapshot.meshes[index]
    if focus:
        focus_mesh()
    details.text = "%s   /   %s\n%s   /   %s\nMaterial   /   %s" % [
        snapshot.scene,snapshot.revision.left(12),item.shape,item.mesh,item.material if item.material else "Default"]
    details.tooltip_text = details.text
    start = edits[index].position.duplicate()
    dragging = false
    sync()

func sync():
    var item = edits[list.selected]
    var values = item.position + [item.scale,item.yaw]
    for i in fields.size():
        fields[i].set_value_no_signal(values[i])
    tint.color = Color(item.color)
    undo_button.disabled = history.is_empty()
    redo_button.disabled = future.is_empty()

# As in studio.gd, a stream of small edits to one field is a single undo step.
func remember(edit = ""):
    stamp += 1
    var now = Time.get_ticks_msec()
    var same = edit != "" and edit == last_edit and now - last_edit_ms < 700
    last_edit = edit
    last_edit_ms = now
    if same:
        return
    history.append([edits.duplicate(true),list.selected])
    if history.size() > 60:
        history.pop_front()
    future.clear()

func travel(forward):
    var stack = future if forward else history
    if stack.is_empty():
        return
    var other = history if forward else future
    other.append([edits.duplicate(true),list.selected])
    var state = stack.pop_back()
    last_edit = ""
    edits = state[0]
    for i in edits.size():
        render(i)
    select(state[1],state[1] != list.selected)

func update(value, index):
    remember("%d/%d" % [list.selected,index])
    var obj = edits[list.selected]
    if index < 3:
        obj.position[index] = value
    else:
        obj[["scale","yaw","color"][index-3]] = value
    render(list.selected)
    sync()

func drag(offset, done):
    if not dragging and offset.length_squared() < 0.0001:
        return
    if not dragging:
        remember()
        dragging = true
    edits[list.selected].position = [clampf(start[0]+offset.x,-100,100),start[1],clampf(start[2]+offset.z,-100,100)]
    render(list.selected)
    sync()
    dragging = not done
    stamp += 1

func check_source():
    if stale:
        return
    var hashes = snapshot.dependencies.duplicate()
    hashes[source] = snapshot.revision
    for path in hashes:
        var file = FileAccess.open(path,FileAccess.READ)
        if not file or file.get_length() > 65536 or FileAccess.get_sha256(path) != hashes[path]:
            stale = true
            message("Source changed or moved.\nReopen the scene.")
            break
    copy.disabled = stale
    for action in actions:
        action.disabled = stale or pending >= 0

func copy_reference():
    check_source()
    if not stale:
        DisplayServer.clipboard_set(JSON.stringify({"scene":snapshot.scene,"revision":snapshot.fingerprint,
            "asset":snapshot.meshes[list.selected],"draft":edits[list.selected]}))
        message("Selected asset and draft copied.")

func payload():
    return {"path":source,"fingerprint":snapshot.fingerprint,"edits":edits,"index":list.selected,"task":task.text}

func load_draft(path):
    var file = FileAccess.open(path,FileAccess.READ)
    if not file or file.get_length() > 65536:
        message("Choose an import JSON under 64 KiB.")
        return
    request("import_load",file.get_as_text())

func request(action, reply = ""):
    check_source()
    if stale or get_parent().worker:
        return
    pending = stamp
    message("Waiting for Agent_Orch..." if action == "import_ask" else "Checking draft...")
    get_parent().send(action,reply)
    if not get_parent().worker:
        pending = -1
        message("Could not start the worker.")
    check_source()

func finish(reply):
    var expected = pending
    pending = -1
    check_source()
    if stale:
        return
    var result = JSON.parse_string(reply)
    if not result is Dictionary:
        message("No response from import worker.")
    elif result.has("error"):
        message(result.error)
    elif result.has("saved"):
        message("Saved under local-results\n"+result.saved)
    elif expected != stamp or world.grab != null:
        message("Draft changed. Try again.")
    elif result.has("prompt"):
        DisplayServer.clipboard_set(result.prompt)
        message("Request copied. Review before sharing.")
    else:
        remember()
        edits = result.edits
        for i in edits.size():
            render(i)
        select(list.selected)
        message("Draft updated. Undo to compare.")

func _process(delta):
    if visible and not snapshot.is_empty() and not stale:
        elapsed += delta
        if elapsed >= 1.0:
            elapsed = 0
            check_source()
