extends VBoxContainer
const World = preload("studio_world.gd")
const Saver = preload("scene_saver.gd")
const MODES = ["edit","build","add","new"]
const SHAPES = ["box","sphere","cylinder","cone","wedge"]
const PART_LIMIT = 32
const SCENE_PART_LIMIT = 200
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
var save_menu = MenuButton.new()
# A custom object is made of parts. This is the part being edited, or -1 for the whole object.
var piece = -1
var piece_row = HBoxContainer.new()
var piece_list = OptionButton.new()
var piece_shape = OptionButton.new()
var piece_tint = ColorPickerButton.new()
var piece_fields = []
var whole = VBoxContainer.new()
var detail = VBoxContainer.new()
const KINDS = ["box","sphere","cylinder","cone","tree","lighthouse","boat","rock","island","pier","custom"]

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
    save_menu.text = "Save to Godot"
    save_menu.tooltip_text = "Create a new scene file in the objects folder of this project"
    var choices = save_menu.get_popup()
    choices.add_item("Selected object as a new scene")
    choices.add_item("Whole draft as a new scene")
    choices.add_separator()
    choices.add_check_item("Solid, so players can stand on it")
    choices.set_item_checked(3,true)
    choices.hide_on_checkable_item_selection = false
    choices.index_pressed.connect(save_scene)
    tools.add_child(save_menu)
    left.add_child(world)
    label(left,"Left drag to move    /    Right drag to orbit    /    Scroll to zoom    /    Double-click a part to edit it")
    world.picked.connect(select)
    world.dragged.connect(drag)
    world.part_picked.connect(select_piece)
    var side = VBoxContainer.new()
    side.custom_minimum_size.x = 318
    side.add_theme_constant_override("separation",8)
    body.add_child(side)
    label(side,"SELECTED OBJECT")
    inspector.fit_to_longest_item = false
    inspector.item_selected.connect(func(idx): select(objects[idx].id))
    side.add_child(inspector)
    build_piece_editor(side)
    side.add_child(whole)
    side.add_child(detail)
    for captions in [["X","Y","Z"],["Size","Yaw"]]:
        var bar = row(whole)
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
        note.text = "Selected object copied as JSON, with all its parts." if current().has("parts") else "Selected object copied as JSON.")
    side.add_child(HSeparator.new())
    label(side,"AGENT_ORCH   /   LOCAL")
    for caption in ["Edit selection","Build an object","Add ready-made objects","New ready-made scene"]:
        mode.add_item(caption)
    side.add_child(mode)
    task.placeholder_text = "Make the lighthouse blue"
    task.max_length = 800
    side.add_child(task)
    task.text_changed.connect(func(_text): version += 1)
    mode.item_selected.connect(func(_idx):
        version += 1
        hint())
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

func build_piece_editor(side):
    piece_list.fit_to_longest_item = false
    piece_list.clip_text = true
    piece_list.size_flags_horizontal = SIZE_EXPAND_FILL
    piece_list.item_selected.connect(func(index): select_piece(index - 1))
    piece_row.add_child(piece_list)
    for shape in SHAPES:
        piece_shape.add_item(shape.capitalize())
    piece_shape.item_selected.connect(func(index): update_piece(SHAPES[index],"shape"))
    piece_row.add_child(piece_shape)
    piece_tint.custom_minimum_size = Vector2(46,31)
    piece_tint.edit_alpha = false
    piece_tint.color_changed.connect(func(color): update_piece("#"+color.to_html(false),"color"))
    piece_row.add_child(piece_tint)
    side.add_child(piece_row)
    for line in [["position",["X","Y","Z"],"center"],["size",["W","H","D"],"width, height and depth"],
            ["rotation",["X°","Y°","Z°"],"tilt in degrees"]]:
        var bar = row(detail)
        for axis in 3:
            var field = SpinBox.new()
            field.prefix = line[1][axis]
            field.tooltip_text = "Part " + line[2]
            field.size_flags_horizontal = SIZE_EXPAND_FILL
            field.min_value = {"position":-10,"size":0.01,"rotation":-360}[line[0]]
            field.max_value = {"position":10,"size":20,"rotation":360}[line[0]]
            field.step = 0.01
            field.custom_arrow_step = 5 if line[0] == "rotation" else 0.05
            field.value_changed.connect(update_piece.bind(line[0],axis))
            piece_fields.append(field)
            bar.add_child(field)

func hint():
    task.placeholder_text = ["Make the lighthouse blue","A house with a red roof and a door",
        "Two trees and a red boat","A lighthouse on an island"][mode.selected]
    if mode.selected == 0 and piece >= 0:
        task.placeholder_text = "Make this part red"

func select_piece(index):
    var count = current().get("parts",[]).size()
    index = index if index >= 0 and index < count else -1
    if index != piece:
        piece = index
        repaint()

func update_piece(value, key, axis = -1):
    if updating or piece < 0:
        return
    remember("%s/%d/%s/%d" % [selected,piece,key,axis])
    var item = current().parts[piece]
    if axis < 0:
        item[key] = value
    else:
        item[key][axis] = value
    repaint()

func part_total():
    return objects.reduce(func(total,item): return total + item.get("parts",[]).size(),0)

func room_for_parts(extra):
    if part_total() + extra <= SCENE_PART_LIMIT:
        return true
    note.text = "This draft has reached its limit of %d parts in custom objects." % SCENE_PART_LIMIT
    return false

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
    if selected != state[1]:
        piece = -1
    selected = state[1]
    repaint()
    # Keep the developer's view unless objects appeared or disappeared.
    if world.objects.keys() != before:
        world.frame(objects)
    note.text = "Redone." if forward else "Undone."

func repaint():
    version += 1
    drag_version = -1
    if piece >= current().get("parts",[]).size():
        piece = -1
    world.active_part = piece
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
    var parts = obj.get("parts",[])
    piece_row.visible = not parts.is_empty()
    whole.visible = piece < 0
    detail.visible = piece >= 0
    piece_shape.visible = piece >= 0
    piece_tint.visible = piece >= 0
    piece_list.clear()
    piece_list.add_item("Whole object, %d part%s" % [parts.size(),"" if parts.size() == 1 else "s"])
    for i in parts.size():
        piece_list.add_item("%d   %s" % [i + 1,parts[i].get("name",parts[i].shape)])
    piece_list.select(piece + 1)
    if piece >= 0:
        var item = parts[piece]
        piece_shape.select(SHAPES.find(item.shape))
        piece_tint.color = Color(item.get("color",obj.color))
        var numbers = item.position + item.size + item.rotation
        for i in piece_fields.size():
            piece_fields[i].set_value_no_signal(numbers[i])
    hint()
    undo_button.disabled = history.is_empty()
    redo_button.disabled = future.is_empty()
    updating = false

func select(id):
    if not world.objects.has(id):
        return
    if selected != id:
        version += 1
        if piece >= 0:
            piece = -1
            selected = id
            repaint()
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
    var kind = KINDS[index]
    if kind == "custom" and not room_for_parts(1):
        return
    remember()
    piece = -1
    selected = kind.capitalize()
    var i = 2
    while world.objects.has(selected):
        selected = kind.capitalize() + "_" + str(i)
        i += 1
    objects.append({"id":selected,"kind":kind,"position":[1,0,1],"color":"#d58b52","scale":1,"yaw":0})
    if kind == "custom":
        objects[-1].parts = [{"name":"part","shape":"box","position":[0,0.5,0],"size":[1,1,1],"rotation":[0,0,0]}]
        piece = 0
    repaint()
    world.frame(objects)
    note.text = "Added " + selected + ". Drag it into place."
    if kind == "custom":
        note.text = "Added one part. Shape it above, then use Duplicate to add more."

func duplicate_asset():
    if piece >= 0:
        var parts = current().parts
        if parts.size() >= PART_LIMIT:
            note.text = "A custom object holds up to %d parts." % PART_LIMIT
        elif room_for_parts(1):
            remember()
            var copy = parts[piece].duplicate(true)
            copy.position[1] = minf(copy.position[1] + copy.size[1],10)
            parts.append(copy)
            piece = parts.size() - 1
            repaint()
        return
    if objects.size() >= 48:
        note.text = "This draft has reached its 48 object limit."
        return
    if not room_for_parts(current().get("parts",[]).size()):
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
    if piece >= 0:
        if current().parts.size() == 1:
            note.text = "Keep one part, or choose the whole object to remove it."
            return
        remember()
        current().parts.remove_at(piece)
        piece = -1
        repaint()
        return
    if objects.size() == 1:
        note.text = "Keep one object or start a new scene."
        return
    remember()
    objects.erase(current())
    selected = objects[0].id
    repaint()

func save_scene(index):
    var choices = save_menu.get_popup()
    if index == 3:
        choices.set_item_checked(3,not choices.is_item_checked(3))
        return
    var result = Saver.save(world,[current()] if index == 0 else objects,choices.is_item_checked(3))
    note.text = result.get("error","")
    if result.has("path"):
        note.text = "Saved %s. In Godot, drag it from the FileSystem dock into a scene." % result.path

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
                "task":task.text,"action":action,"reply":reply,"part":piece}
    if action.begins_with("import_"):
        data.merge(preview.payload(),true)
    note.text = "Generating locally..." if action == "ask" else "Checking draft..."
    var command = worker_command()
    worker = Thread.new()
    if worker.start(exchange.bind(command[0],command[1],JSON.stringify(data),version,data.mode,action)) != OK:
        worker = null
        note.text = "Could not start local worker."

func worker_command():
    var root = ProjectSettings.globalize_path("res://").path_join("..").simplify_path()
    var python = OS.get_environment("AETHER_PYTHON")
    var args = ["-B",root.path_join("studio_agent.py")]
    if python == "":
        python = "py" if OS.get_name() == "Windows" else "python3"
        if python == "py":
            args.push_front("-3")
    return [python,args]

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
        var built = request_mode == "build" and action != "open"
        if built:
            data.objects[-1].position = world.free_spot(objects,data.objects[-1])
        objects = data.objects
        if request_mode != "edit" or action == "open":
            piece = -1
            selected = objects[count if request_mode in ["add","build"] and action != "open" else 0].id
            # Look closely at a new object. Frame all shows the whole scene again.
            world.frame([current()] if built else objects)
        repaint()
        mode.select(0)
        hint()
        task.clear()
        note.text = "Updated draft. Use Undo to restore the previous version."
        if built:
            note.text = "Built %s from %d parts. Check it, then adjust any part." % [selected,current().parts.size()]
        info.text = ""
        if data.get("usage") is Dictionary:
            info.text = "%s   /   %d in, %d out   /   %.1f s" % [data.usage.model,data.usage.prompt_tokens,
                data.usage.completion_tokens,data.ms/1000.0]

func _exit_tree():
    if worker:
        worker.wait_to_finish()
        worker = null
