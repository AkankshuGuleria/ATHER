extends AcceptDialog
# Preview only data reconstructed from validated fields. Never instantiate a source scene.
var world = preload("studio_world.gd").new()
var list = OptionButton.new()
var details = Label.new()
var copy = Button.new()
var source = ""
var snapshot = {}
var stale = false
var elapsed = 0.0

func _ready():
    title = "Scene preview   /   Read only"
    get_ok_button().text = "Close"
    var row = HBoxContainer.new()
    add_child(row)
    row.add_child(world)
    world.sea.visible = false
    world.picked.connect(func(id): select(int(id)))
    var side = VBoxContainer.new()
    side.custom_minimum_size.x = 250
    side.add_theme_constant_override("separation",12)
    row.add_child(side)
    list.fit_to_longest_item = false
    list.item_selected.connect(select)
    side.add_child(list)
    details.clip_text = true
    side.add_child(details)
    copy.text = "Copy reference"
    copy.pressed.connect(copy_reference)
    side.add_child(copy)
    var hint = Label.new()
    hint.text = "Select a mesh to focus.\nRight drag to orbit.\nScroll to zoom.\n\nGeometry and solid colors only.\nScripts and physics are inactive."
    hint.add_theme_font_size_override("font_size",14)
    hint.add_theme_color_override("font_color",Color("a7bbce"))
    side.add_child(hint)

func show_scene(path, data):
    source = path
    snapshot = data
    stale = false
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
        holder.position = Vector3(item.position[0],item.position[1],item.position[2])
        var dims = Vector3(item.size[0],item.size[1],item.size[2])
        var paint = Color(item.color[0],item.color[1],item.color[2]).to_html(false)
        var center = Vector3.DOWN * 0.001 if item.shape == "PlaneMesh" else Vector3.ZERO
        world.part(holder,"box",center,dims,paint)
    popup_centered_ratio(0.88)
    select(0)
    check_source()

func select(index):
    list.select(index)
    var item = snapshot.meshes[index]
    world.pivot = world.objects[str(index)].position
    world.distance = clampf(item.size.max()*1.45,1.5,100)
    world.place_camera()
    details.text = "%s\n%s\n\n%s   /   %s\nMaterial   /   %s\n\nRevision   %s" % [
        snapshot.scene,item.node,item.shape,item.mesh,item.material if item.material else "Default",
        snapshot.revision.left(12)]
    details.tooltip_text = details.text
    if stale:
        details.text += "\n\nSource changed or moved.\nReopen the scene."

func check_source():
    if stale:
        return
    stale = not FileAccess.file_exists(source) or FileAccess.get_sha256(source) != snapshot.revision
    copy.disabled = stale
    if stale:
        select(list.selected)

func copy_reference():
    check_source()
    if not stale:
        DisplayServer.clipboard_set(JSON.stringify({"scene":snapshot.scene,"revision":snapshot.revision,
            "asset":snapshot.meshes[list.selected]}))

func _process(delta):
    if visible and not snapshot.is_empty() and not stale:
        elapsed += delta
        if elapsed >= 1.0:
            elapsed = 0
            check_source()
