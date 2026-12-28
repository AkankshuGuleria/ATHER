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
