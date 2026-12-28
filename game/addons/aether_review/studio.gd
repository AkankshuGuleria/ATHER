extends VBoxContainer
const World = preload("studio_world.gd")
const MODES = ["edit","add","new"]
var world = World.new()
var objects = []
var selected = "Beacon"
var history = []
var future = []
var inspector = OptionButton.new()
var fields = []
var tint = ColorPickerButton.new()
var mode = OptionButton.new()
var task = LineEdit.new()
var note = Label.new()
var info = Label.new()
var undo_button
var redo_button
var picker = FileDialog.new()
var preview = preload("scene_preview.gd").new()
var worker
var version = 0
var start_pos = []
var drag_version = -1
var updating = false
var last_edit = ""
var last_edit_ms = 0
var drag_saved = false
var add_menu = MenuButton.new()
const KINDS = ["box","sphere","cylinder","cone","tree","lighthouse","boat","rock","island","pier"]

func example():
    var result = []
    for row in [
        ["Cove","island",0,0,0,"#a2c267",1,0],
        ["Beacon","lighthouse",-0.45,0,0.05,"#ea5443",1,15],
        ["Jetty","pier",1.1,0,3.33,"#c38553",1,0],
        ["Skipper","boat",3.1,-0.32,4,"#f1593f",1.15,-12],
        ["West","tree",-2.55,0,0.34,"#176750",0.89,0],
        ["Pine","tree",-2.23,0,-1.05,"#238060",1.21,0],
        ["North","tree",0.97,0,-1.68,"#18785d",1.12,0],
        ["Spruce","tree",2,0,-0.65,"#237459",0.81,0],
        ["Sapling","tree",2.6,0,0.23,"#3b9860",0.57,0],
        ["Boulder","rock",-1.8,0,1.5,"#8090a3",0.94,0],
        ["Pebble","rock",-1.1,0,1.82,"#a3a9ad",0.53,0],
        ["Reef","rock",-3.4,-0.45,2.48,"#697d92",0.96,0],
        ["Shoal","rock",-2.95,-0.46,3.16,"#8499a2",0.5,0]]:
        result.append({"id":row[0],"kind":row[1],"position":[row[2],row[3],row[4]],"color":row[5],"scale":row[6],"yaw":row[7]})
    return result

func row(parent):
    var bar = HBoxContainer.new()
    bar.add_theme_constant_override("separation",6)
    parent.add_child(bar)
    return bar

func label(parent, caption):
    var item = Label.new()
    item.text = caption
    item.add_theme_color_override("font_color",Color("adbdce"))
    item.add_theme_font_size_override("font_size",14)
    parent.add_child(item)
    return item

func button(parent, caption, action):
    var item = Button.new()
    item.text = caption
    item.pressed.connect(action)
    item.size_flags_horizontal = SIZE_EXPAND_FILL
    parent.add_child(item)
    return item

func _ready():
    objects = example()
    var body = HBoxContainer.new()
    body.add_theme_constant_override("separation",16)
    body.size_flags_vertical = SIZE_EXPAND_FILL
    add_child(body)
    var left = VBoxContainer.new()
    left.size_flags_horizontal = SIZE_EXPAND_FILL
    body.add_child(left)
    var tools = row(left)
    add_menu.text = "+ Object"
    for kind in KINDS:
        add_menu.get_popup().add_item(kind.capitalize())
    add_menu.get_popup().index_pressed.connect(add_asset)
    tools.add_child(add_menu)
    undo_button = button(tools,"Undo",travel.bind(false))
    redo_button = button(tools,"Redo",travel.bind(true))
    button(tools,"Frame all",func(): world.frame(objects))
    button(tools,"Open scene",func(): picker.popup_centered_ratio(0.7))
    button(tools,"Export draft",send.bind("export"))
    left.add_child(world)
    label(left,"Left drag to move    /    Right drag to orbit    /    Scroll to zoom")
    world.picked.connect(select)
    world.dragged.connect(drag)
    var side = VBoxContainer.new()
    side.custom_minimum_size.x = 318
    side.add_theme_constant_override("separation",8)
    body.add_child(side)
    label(side,"SELECTED OBJECT")
    inspector.fit_to_longest_item = false
    inspector.item_selected.connect(func(idx): select(objects[idx].id))
    side.add_child(inspector)
    for captions in [["X","Y","Z"],["Size","Yaw"]]:
        var bar = row(side)
        for caption in captions:
            var col = VBoxContainer.new()
            col.size_flags_horizontal = SIZE_EXPAND_FILL
            bar.add_child(col)
            label(col,caption)
            var field = SpinBox.new()
            var i = fields.size()
            field.min_value = [-20,-20,-20,0.1,-360][i]
            field.max_value = [20,20,20,5,360][i]
            # Show the stored value. The arrows still move in useful steps.
            field.step = 0.01
            field.custom_arrow_step = 1 if i == 4 else 0.05
            field.value_changed.connect(update_field.bind(i))
            fields.append(field)
            col.add_child(field)
        if fields.size() == 5:
            var col = VBoxContainer.new()
            bar.add_child(col)
            label(col,"Color")
            tint.custom_minimum_size = Vector2(85,32)
            tint.edit_alpha = false
            tint.color_changed.connect(func(color): update_field("#"+color.to_html(false),5))
            col.add_child(tint)
    var edit_bar = row(side)
    button(edit_bar,"Duplicate",duplicate_asset)
    button(edit_bar,"Remove",remove_asset)
    button(edit_bar,"Copy asset",func():
        DisplayServer.clipboard_set(JSON.stringify(current()))
        note.text = "Selected object copied as JSON.")
    side.add_child(HSeparator.new())
    label(side,"AGENT_ORCH   /   LOCAL")
    for caption in ["Edit selection","Add objects","New scene"]:
        mode.add_item(caption)
    side.add_child(mode)
    task.placeholder_text = "Make the lighthouse blue"
    task.max_length = 800
    side.add_child(task)
    task.text_changed.connect(func(_text): version += 1)
    mode.item_selected.connect(func(_idx): version += 1)
    task.text_submitted.connect(func(_s): send("ask"))
    var generate = button(side,"Ask offline",send.bind("ask"))
    generate.add_theme_color_override("font_color",Color("67ebc6"))
    var links = row(side)
    button(links,"Copy request",send.bind("copy"))
    button(links,"Paste reply",func(): send("paste",DisplayServer.clipboard_get()))
    for item in [note,info]:
        item.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
        item.add_theme_font_size_override("font_size",14)
        side.add_child(item)
    info.add_theme_color_override("font_color",Color("75d8c7"))
    note.text = "Select an object, then describe your change. Edits stay in this draft."
    picker.access = FileDialog.ACCESS_FILESYSTEM
    picker.file_mode = FileDialog.FILE_MODE_OPEN_FILE
    add_child(preview)
    picker.filters = PackedStringArray(["*.json,*.tscn ; Draft or Godot preview","*.json ; ATHER visual draft","*.tscn ; Editable import"])
    picker.file_selected.connect(open_file)
    add_child(picker)
    repaint()
    world.frame(objects)

func current() -> Dictionary:
    for item in objects:
        if item.id == selected:
            return item
    return {}

# Dragging in the color picker or holding an arrow sends many small edits to one field.
# Those share an undo step, so they cannot push older work out of the history.
func remember(edit = ""):
    var now = Time.get_ticks_msec()
    var same = edit != "" and edit == last_edit and now - last_edit_ms < 700
    last_edit = edit
    last_edit_ms = now
    if same:
        return
    history.append([objects.duplicate(true),selected])
    if history.size() > 60:
        history.pop_front()
    future.clear()

func travel(forward):
    var stack = future if forward else history
    if stack.is_empty():
        return
    var other = history if forward else future
    other.append([objects.duplicate(true),selected])
    var state = stack.pop_back()
    var before = world.objects.keys()
    last_edit = ""
    objects = state[0]
    selected = state[1]
    repaint()
    # Keep the developer's view unless objects appeared or disappeared.
    if world.objects.keys() != before:
        world.frame(objects)
    note.text = "Redone." if forward else "Undone."

func repaint():
    version += 1
    drag_version = -1
    world.render(objects, selected)
    inspector.clear()
    for obj in objects:
        inspector.add_item(obj.id + "   /   " + obj.kind)
    sync()

func sync():
    updating = true
    var obj = current()
    inspector.select(objects.find(obj))
    tint.color = Color(obj.color)
    var values = obj.position + [obj.scale,obj.yaw]
    for i in fields.size():
        fields[i].set_value_no_signal(values[i])
    undo_button.disabled = history.is_empty()
    redo_button.disabled = future.is_empty()
    updating = false

func select(id):
    if not world.objects.has(id):
        return
    if selected != id:
        version += 1
    selected = id
    world.active = id
    world.move_item(current())
    sync()
    start_pos = current().position.duplicate()
    drag_version = version
    drag_saved = false

func drag(delta, finished):
    if version != drag_version:
        return
    var next = [snappedf(clampf(start_pos[0]+delta.x,-20,20),0.05),start_pos[1],
                snappedf(clampf(start_pos[2]+delta.z,-20,20),0.05)]
    if delta.length_squared() < 0.0001:
        next = start_pos
    if next != current().position:
        if not drag_saved:
            remember()
            drag_saved = true
        current().position = next
        world.move_item(current())
        sync()
    if finished:
        if current().position != start_pos:
            version += 1
        elif drag_saved:
            # Dropped where it started, so there is nothing to undo.
            history.pop_back()
            sync()
        drag_version = -1

func update_field(value, index):
    if updating:
        return
    remember("%s/%d" % [selected,index])
    var item = current()
    if index < 3:
        item.position[index] = value
    else:
        var key = ["scale","yaw","color"][index-3]
        item.set(key,value)
    repaint()

func add_asset(index):
    if objects.size() >= 48:
        note.text = "This draft has reached its 48 object limit."
        return
    remember()
    var kind = KINDS[index]
    selected = kind.capitalize()
    var i = 2
    while world.objects.has(selected):
        selected = kind.capitalize() + "_" + str(i)
        i += 1
    objects.append({"id":selected,"kind":kind,"position":[1,0,1],"color":"#d58b52","scale":1,"yaw":0})
    repaint()
    world.frame(objects)
    note.text = "Added " + selected + ". Drag it into place."

func duplicate_asset():
    if objects.size() >= 48:
        note.text = "This draft has reached its 48 object limit."
        return
    remember()
    var item = current().duplicate(true)
    var count = 2
    while world.objects.has(item.id):
        item.id = selected.left(26) + "_" + str(count)
        count += 1
    item.position[0] = clampf(item.position[0]+1,-20,20)
    objects.append(item)
    selected = item.id
    repaint()

func remove_asset():
    if objects.size() == 1:
        note.text = "Keep one object or start a new scene."
        return
    remember()
    objects.erase(current())
    selected = objects[0].id
    repaint()

func open_file(path):
    if path.get_extension().to_lower() == "tscn":
        send("inspect",path)
        return
    var file = FileAccess.open(path,FileAccess.READ)
    if not file or file.get_length() > 65536:
        note.text = "Choose a readable scene JSON under 64 KiB."
        return
    send("open",file.get_as_text())

func send(action, reply = ""):
    if worker:
        note.text = "Waiting for the current request."
        return
    if reply.to_utf8_buffer().size() > 65536:
        note.text = "Reply exceeds 64 KiB."
        return
    var data = {"objects":objects,"selected":selected,"mode":MODES[mode.selected],
                "task":task.text,"action":action,"reply":reply}
    if action.begins_with("import_"):
        data.merge(preview.payload(),true)
    note.text = "Generating locally..." if action == "ask" else "Checking draft..."
    var root = ProjectSettings.globalize_path("res://").path_join("..").simplify_path()
    var python = OS.get_environment("AETHER_PYTHON")
    var args = ["-B",root.path_join("studio_agent.py")]
    if python == "":
        python = "py" if OS.get_name() == "Windows" else "python3"
        if python == "py":
            args.push_front("-3")
    worker = Thread.new()
    if worker.start(exchange.bind(python,args,JSON.stringify(data),version,data.mode,action)) != OK:
        worker = null
        note.text = "Could not start local worker."

func exchange(python,args,payload,request_version,request_mode,action):
    var pipes = OS.execute_with_pipe(python,args,true)
    var reply = ""
    if pipes.has("stdio"):
        var channel = pipes.stdio
        channel.store_line(payload)
        channel.flush()
        reply = channel.get_line()
        channel.close()
    receive.call_deferred(reply,request_version,request_mode,action)

func receive(reply,request_version,request_mode,action):
    if not worker:
        return
    worker.wait_to_finish()
    worker = null
    if action.begins_with("import_"):
        preview.finish(reply)
        note.text = "Source project unchanged."
        return
    var parser = JSON.new()
    if parser.parse(reply) != OK or not parser.data is Dictionary:
        note.text = "No worker response. Check the Python launcher."
        return
    var data = parser.data
    if data.has("error"):
        note.text = data.error
    elif data.has("preview"):
        preview.show_scene(data.path,data.preview)
        note.text = "Editing a separate import. Your live draft is unchanged."
    elif data.has("saved"):
        note.text = "Exported snapshot to local-results/" + data.saved
    elif request_version != version or request_mode != MODES[mode.selected] or world.grab != null:
        note.text = "Request or scene changed. Ask again."
    elif data.has("prompt"):
        DisplayServer.clipboard_set(data.prompt)
        note.text = "Request copied. Send it to your agent, then paste its JSON reply."
    elif data.has("objects"):
        remember()
        var count = objects.size()
        objects = data.objects
        if request_mode != "edit" or action == "open":
            selected = objects[count if request_mode == "add" and action != "open" else 0].id
            world.frame(objects)
        repaint()
        mode.select(0)
        task.clear()
        note.text = "Updated draft. Use Undo to restore the previous version."
        info.text = ""
        if data.get("usage") is Dictionary:
            info.text = "%s   /   %d in, %d out   /   %.1f s" % [data.usage.model,data.usage.prompt_tokens,
                data.usage.completion_tokens,data.ms/1000.0]

func _exit_tree():
    if worker:
        worker.wait_to_finish()
        worker = null
