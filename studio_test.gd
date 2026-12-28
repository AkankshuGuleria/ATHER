extends SceneTree

var studio
var failures = 0

func _initialize():
    run.call_deferred()

func check(condition, label):
    if not condition:
        failures += 1
        print("FAILED ", label)

func mouse(point, down):
    var event = InputEventMouseButton.new()
    event.position = point
    event.global_position = point
    event.button_index = MOUSE_BUTTON_LEFT
    event.button_mask = MOUSE_BUTTON_MASK_LEFT if down else 0
    event.pressed = down
    root.push_input(event, true)

func wait_idle():
    for i in 500:
        if not studio.worker:
            return
        await create_timer(0.02).timeout
    check(false, "worker timeout")

func revision():
    # Ask the worker for the request, as Copy request does. Headless Godot has no clipboard.
    var command = studio.worker_command()
    var pipes = OS.execute_with_pipe(command[0],command[1],true)
    pipes.stdio.store_line(JSON.stringify({"objects":studio.objects,"selected":studio.selected,"part":studio.piece,
        "mode":studio.MODES[studio.mode.selected],"task":studio.task.text,"action":"copy","reply":""}))
    pipes.stdio.flush()
    var reply = JSON.parse_string(pipes.stdio.get_line())
    pipes.stdio.close()
    return reply.prompt.get_slice('"revision":"',1).get_slice('"',0)

func custom_objects(world):
    # An agent builds an object from exact parts. It joins the scene without covering anything.
    var before = studio.objects.duplicate(true)
    studio.mode.select(1)
    studio.task.text = "Make a lamp"
    studio.task.text_changed.emit("")
    studio.send("paste",JSON.stringify({"revision":revision(),"name":"lamp","parts":[
        {"name":"base","shape":"cylinder","position":[0,0.1,0],"size":[1,0.2,1],"color":"#333333"},
        {"name":"arm","shape":"box","position":[1,2,3],"size":[1,2,4],"rotation":[30,40,50],"color":"#aa2222"},
        {"name":"cap","shape":"wedge","position":[0,3,0],"size":[1,1,1],"color":"#2222aa"}]}))
    await wait_idle()
    check(studio.selected == "lamp" and studio.objects.size() == before.size() + 1,"built object " + studio.note.text)
    if studio.selected != "lamp":
        return
    check(studio.task.placeholder_text == "Make the lighthouse blue","hint follows the mode")
    check(studio.objects.slice(0,before.size()) == before,"building keeps the scene")
    for item in before:
        check(not world.footprint(item).intersects(world.footprint(studio.current())),"new object stands clear")
    var node = world.objects.lamp
    check(node.get_child_count() == 3 and node.get_child(2).mesh is PrismMesh,"parts drawn")
    var drawn
    for mesh in node.get_children():
        var box = mesh.transform * mesh.get_aabb()
        drawn = box if drawn == null else drawn.merge(box)
    var calculated = world.part_bounds(studio.current())
    check(drawn.is_equal_approx(calculated),"calculated bounds match Godot")
    check(absf(drawn.position.y) < 0.01 and absf(drawn.get_center().x) < 0.01,"stands on the ground")
    check(studio.piece_row.visible and studio.whole.visible and not studio.detail.visible,"whole object first")

    # Double-click selects the part under the pointer.
    var steps = studio.history.size()
    var point = world.global_position + world.camera.unproject_position(node.get_child(1).global_position)
    var event = InputEventMouseButton.new()
    event.position = point
    event.global_position = point
    event.button_index = MOUSE_BUTTON_LEFT
    event.pressed = true
    event.double_click = true
    root.push_input(event,true)
    await process_frame
    mouse(point,false)
    await process_frame
    check(studio.piece == 1 and studio.detail.visible,"double-click a part %d" % studio.piece)
    check(studio.history.size() == steps,"choosing a part changes nothing")
    check(world.objects.lamp.get_child(1).material_override.emission_enabled,"part highlighted")
    studio.select_piece(2)
    var others = studio.current().parts.slice(0,2).duplicate(true)
    studio.piece_fields[4].value = 2.5
    studio.piece_fields[8].value = 20
    studio.piece_tint.color_changed.emit(Color("#00ff00"))
    studio.piece_shape.item_selected.emit(3)
    var part = studio.current().parts[2]
    check(part.size[1] == 2.5 and part.rotation[2] == 20 and part.color == "#00ff00" and part.shape == "cone","part edited")
    check(studio.current().parts.slice(0,2) == others,"other parts untouched")
    check(world.objects.lamp.get_child(2).mesh is CylinderMesh,"new shape drawn")
    check(studio.history.size() == steps + 4,"one undo step for each part edit")
    studio.duplicate_asset()
    check(studio.current().parts.size() == 4 and studio.piece == 3,"part duplicated")
    studio.remove_asset()
    check(studio.current().parts.size() == 3 and studio.piece == -1,"part removed")
    for i in 6:
        studio.travel(false)
    check(studio.current().parts[2].shape == "wedge" and studio.current().parts.size() == 3,"undo part edits")

    # A reply written for one part cannot land on another one.
    studio.mode.select(0)
    studio.select_piece(0)
    var key = revision()
    studio.select_piece(1)
    studio.send("paste",JSON.stringify({"part":0,"color":"#ffffff","revision":key}))
    await wait_idle()
    check(studio.note.text.begins_with("Stale"),"stale part reply " + studio.note.text)
    studio.send("paste",JSON.stringify({"part":1,"color":"#ffffff","revision":revision()}))
    await wait_idle()
    check(studio.current().parts[1].color == "#ffffff" and studio.piece == 1,"agent edits one part " + studio.note.text)

    # Selecting something else leaves part editing. Custom objects can also be made by hand.
    studio.select("oak")
    check(studio.piece == -1 and studio.whole.visible and not studio.piece_row.visible,"leaves part editing")
    studio.add_asset(studio.KINDS.find("custom"))
    check(studio.current().kind == "custom" and studio.piece == 0,"custom object by hand")
    studio.remove_asset()
    check(studio.current().parts.size() == 1,"last part kept")
    for i in 40:
        studio.duplicate_asset()
    check(studio.current().parts.size() == studio.PART_LIMIT,"part limit")
    studio.select_piece(-1)
    for i in 8:
        studio.duplicate_asset()
    check(studio.part_total() <= studio.SCENE_PART_LIMIT and "200 parts" in studio.note.text,"scene part limit")
    check(studio.get_combined_minimum_size().y <= 565,"fits the smallest window")
    while studio.objects.size() > before.size():
        studio.select(studio.objects[-1].id)
        studio.remove_asset()
    studio.select("oak")

func run():
    root.size = Vector2i(1120,670)
    studio = load("res://addons/aether_review/studio.gd").new()
    root.add_child(studio)
    studio.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    await process_frame
    await process_frame
    var world = studio.world
    var point = world.camera.unproject_position(Vector3(-0.45,2,0.05))
    check(world.pick(point) == "Beacon","mesh pick")
    world.pitch = 0.12
    world.distance = 80
    world.place_camera()
    var low = world.plane_point(Vector2(world.size.x / 2,world.size.y - 1))
    check(low is Vector3 and is_zero_approx(low.y),"low camera drag projection")
    world.frame(studio.objects)
    studio.select("West")
    var click = world.global_position + point
    mouse(click,true)
    await process_frame
    check(studio.selected == "Beacon","viewport click")
    mouse(click+Vector2(55,0),false)
    await process_frame
    check(studio.current().position[0] != -0.45,"move by pointer")
    studio.travel(false)
    check(is_equal_approx(studio.current().position[0],-0.45),"undo drag")
    studio.fields[3].value = 1.3
    check(is_equal_approx(world.objects.Beacon.scale.x,1.3),"inspector")
    studio.travel(false)
    studio.travel(true)
    check(is_equal_approx(studio.current().scale,1.3),"redo")
    studio.add_asset(0)
    check(studio.current().kind=="box","manual creation")
    studio.duplicate_asset()
    check(studio.selected=="Box_2","unique duplicate")
    studio.remove_asset()
    check(not world.objects.has("Box_2"),"remove")
    # Many small edits to one field are one undo step and keep the current view.
    var steps = studio.history.size()
    var count = studio.objects.size()
    world.angle = 2.0
    world.place_camera()
    for i in 100:
        studio.tint.color_changed.emit(Color(i / 100.0,0.2,0.3))
    check(studio.history.size() == steps + 1,"color drag is one undo step")
    studio.select("Pine")
    studio.fields[0].value = 3
    check(studio.history.size() == steps + 2,"another field is another step")
    studio.travel(false)
    check(is_equal_approx(world.angle,2.0),"undo keeps the view")
    studio.travel(false)
    check(studio.history.size() == steps and studio.objects.size() == count,"earlier work can still be undone")
    studio.select("Skipper")
    check(is_equal_approx(studio.fields[1].value,-0.32),"exact position shown")
    steps = studio.history.size()
    for distance in [1,0,1]:
        studio.drag(Vector3(distance,0,0),false)
    check(studio.history.size() == steps + 1,"one drag is one undo step")
    studio.drag(Vector3.ZERO,true)
    check(studio.history.size() == steps,"drag back leaves nothing to undo")
    studio.send("paste","not json")
    await wait_idle()
    check(studio.note.text == "The text is not one valid JSON object.","readable error " + studio.note.text)
    studio.send("open",'{"objects":[{"id":"oak","kind":"tree","position":[1,0,1],"color":"#008800"}]}')
    await wait_idle()
    check(studio.selected=="oak" and world.objects.has("oak"),"validated import " + studio.note.text)
    studio.send("open",'{"objects":[]}')
    await wait_idle()
    check(studio.selected=="oak","invalid import preserves draft")
    studio.send("open",'{"objects":[{"id":"boat","kind":"boat","position":[1,0,1],"color":"#aa3333"}]}')
    studio.fields[3].value = 2
    await wait_idle()
    check(studio.selected=="oak" and studio.current().scale==2,"late worker dropped")
    await custom_objects(world)
    studio.send("export")
    await wait_idle()
    check("Exported snapshot" in studio.note.text,"draft export " + studio.note.text)
    var source = ProjectSettings.globalize_path("res://dock.tscn")
    studio.open_file(source)
    await wait_idle()
    var preview = studio.preview
    check(preview.visible and not preview.stale, "dock preview " + studio.note.text)
    check(studio.selected=="oak","preview preserves live draft")
    if preview.visible:
        check(preview.world.objects.size() == 2,"reconstructed meshes")
        check(preview.snapshot.meshes[0].node == "Dock/Surface","node identity")
        var other = preview.edits[1].duplicate(true)
        preview.fields[0].value = 2
        preview.fields[3].value = 1.5
        preview.fields[4].value = 30
        preview.update("#11aaff",5)
        check(preview.world.objects["0"].position.x == 2,"import position")
        check(preview.edits[1] == other,"unaffected material and transform")
        preview.travel(false)
        check(preview.edits[0].color != "#11aaff","undo import")
        preview.travel(true)
        check(preview.edits[0].color == "#11aaff","redo import")
        var before = preview.history.size()
        for i in 100:
            preview.tint.color_changed.emit(Color(i / 100.0,0.2,0.3))
        check(preview.history.size() == before + 1,"import color drag is one undo step")
        preview.travel(false)
        check(preview.edits[0].color == "#11aaff","import color drag undone")
        preview.request("import_save")
        await wait_idle()
        check("Saved under" in preview.status.text,"save import " + preview.status.text)
        var saved = preview.status.text.get_slice("\n",1)
        preview.fields[0].value = -5
        preview.load_draft(source.get_base_dir().get_base_dir().path_join("local-results").path_join(saved))
        await wait_idle()
        check(preview.edits[0].position[0] == 2 and preview.edits[0].yaw == 30,"reopen saved edits " + preview.status.text)
        preview.select(1)
        check("Sea" in preview.details.text,"material identity")
        check(preview.size.y <= root.size.y,"preview fits window")
        preview.hide()
        var temp = source.get_base_dir().path_join("preview-test.tscn")
        check(DirAccess.copy_absolute(source,temp) == OK,"copy test fixture")
        studio.open_file(temp)
        await wait_idle()
        check(preview.visible and not preview.copy.disabled,"fresh reference")
        var file = FileAccess.open(temp,FileAccess.WRITE)
        file.store_string("changed")
        file.close()
        preview.check_source()
        check(preview.stale and preview.copy.disabled,"stale reference blocked")
        preview.hide()
        DirAccess.remove_absolute(temp)
        studio.open_file(source)
        await wait_idle()
        check(not preview.stale and not preview.copy.disabled,"reopen restores copy")
        preview.hide()
    print("STUDIO TEST ", failures)
    quit(1 if failures else 0)
