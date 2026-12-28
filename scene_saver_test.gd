extends SceneTree
# Run by check_studio.py inside a temporary copy of the project.
const Saver = preload("res://addons/aether_review/scene_saver.gd")
var studio
var failures = 0

func _initialize():
    run.call_deferred()

func check(condition, label):
    if not condition:
        failures += 1
        print("FAILED ", label)

func show(items):
    studio.objects = items
    studio.selected = items[0].id
    studio.piece = -1
    studio.repaint()

func item(id, kind, extra = {}):
    var result = {"id":id,"kind":kind,"position":[2,1,-3],"color":"#c08040","scale":1.0,"yaw":30.0}
    result.merge(extra,true)
    return result

func save(index = 0):
    studio.note.text = ""
    studio.save_scene(index)
    return studio.note.text.get_slice("Saved ",1).get_slice(". In",0)

# Drop a player onto the saved scene and return the height at which it comes to rest.
func landing(path, x = 0.0, z = 0.0):
    var world = Node3D.new()
    root.add_child(world)
    world.add_child(load(path).instantiate())
    var player = CharacterBody3D.new()
    var body = CollisionShape3D.new()
    body.shape = CapsuleShape3D.new()
    body.shape.radius = 0.2
    body.shape.height = 1.0
    body.position.y = 0.5
    player.add_child(body)
    player.position = Vector3(x,5,z)
    world.add_child(player)
    for i in 90:
        await physics_frame
        player.velocity = Vector3.DOWN * 8
        player.move_and_slide()
    var height = player.position.y
    world.queue_free()
    await physics_frame
    return height

func run():
    studio = load("res://addons/aether_review/studio.gd").new()
    root.add_child(studio)
    await process_frame
    var dock = FileAccess.get_sha256("res://dock.tscn")
    check(not DirAccess.dir_exists_absolute("res://objects"),"starts without the folder")

    # Every shape Studio can draw is solid exactly where it is visible.
    for kind in studio.KINDS:
        var extra = {}
        if kind == "custom":
            extra = {"parts":[]}
            for shape in studio.SHAPES:
                for size in [[1,2,1],[1,0.5,3]]:
                    extra.parts.append({"name":shape,"shape":shape,"position":[1,0.5,-1],"size":size,
                        "rotation":[20,30,40],"color":"#3060c0"})
        show([item(kind,kind,extra.merged({"scale":1.7}))])
        var scene = Saver.build(studio.world,studio.objects,true)
        var found = Saver.summary(scene)
        check(found.size() == 2 * studio.world.objects[kind].get_child_count(),"every part of " + kind)
        for i in range(0,found.size(),2):
            check(found[i][1].grow(0.002).encloses(found[i + 1][1]) and found[i + 1][1].grow(0.002).encloses(found[i][1]),
                "solid where visible %s %d" % [kind,i])
        # The saved size must match the picture, with its place in the draft removed.
        var drawn
        var node = studio.world.objects[kind]
        for mesh in node.get_children():
            var box = Transform3D(Basis.from_scale(node.scale),Vector3.ZERO) * mesh.transform * mesh.get_aabb()
            drawn = box if drawn == null else drawn.merge(box)
        var saved = found[0][1]
        for i in range(2,found.size(),2):
            saved = saved.merge(found[i][1])
        check(drawn.grow(0.01).encloses(saved) and saved.grow(0.01).encloses(drawn),"same size as the picture " + kind)
        for part in scene.find_children("*","CollisionShape3D",true,false):
            check(part.transform.basis.is_conformal() and is_equal_approx(part.transform.basis.x.length(),1),"unscaled physics " + kind)
        scene.free()

    # Players stand on the saved object at its real height, and fall through one that is not solid.
    show([item("Table","custom",{"scale":2.0,"parts":[
        {"name":"top","shape":"box","position":[0,1,0],"size":[2,0.2,1],"rotation":[0,0,0],"color":"#a06030"},
        {"name":"round stool","shape":"cylinder","position":[3,0.25,0],"size":[1,0.5,1],"rotation":[0,0,0]}]})])
    studio.select_piece(0)
    var table = save()
    check(table == "res://objects/table.tscn","saved " + studio.note.text)
    check(absf(await landing(table) - 2.2) < 0.05,"stands on the table top")
    check(absf(await landing(table,6.0) - 1.0) < 0.05,"stands on the stool")
    var first = load(table).instantiate()
    check(first is StaticBody3D and first.position == Vector3.ZERO and first.has_node("RoundStoolCollision"),"clear names at the origin")
    check(not first.get_node("Top").mesh.material.emission_enabled,"selection highlight is not saved")
    check(first.get_node("Top").mesh.material.albedo_color.is_equal_approx(Color("#a06030")),"part color")
    check(first.get_node("RoundStool").mesh.material.albedo_color.is_equal_approx(Color("#c08040")),"main color")
    first.free()
    var text = FileAccess.get_file_as_string(table)
    check(ResourceLoader.get_dependencies(table).is_empty() and not "script" in text and not "ext_resource" in text,"needs no other file")

    # Studio can open what it saved, including wedges.
    show([item("Roof","custom",{"parts":[{"name":"roof","shape":"wedge","position":[0,1,0],"size":[2,1,3],"rotation":[0,45,0]}]})])
    studio.open_file(ProjectSettings.globalize_path(save()))
    while studio.worker:
        await process_frame
    check(studio.preview.visible and studio.preview.snapshot.meshes[0].shape == "PrismMesh","reopens in Studio " + studio.note.text)
    check(studio.preview.world.objects["0"].get_child(0).mesh is PrismMesh,"wedge drawn again")
    studio.preview.hide()
    DirAccess.remove_absolute("res://objects/roof.tscn")
    show([item("Table","custom",{"parts":[{"name":"top","shape":"box","position":[0,1,0],"size":[2,0.2,1],"rotation":[0,0,0]}]})])

    # A second save makes a second file. Nothing is replaced.
    var hash = FileAccess.get_sha256(table)
    studio.save_scene(3)
    var open = save()
    check(open == "res://objects/table_2.tscn" and FileAccess.get_sha256(table) == hash,"never replaces " + open)
    check(await landing(open) < 0,"not solid when switched off")
    studio.save_scene(3)

    # Several objects keep their places.
    show([item("Left","box",{"position":[-3,0,0],"yaw":0.0}),item("Right","box",{"position":[3,1,0],"yaw":0.0})])
    var draft = save(1)
    check(draft == "res://objects/draft.tscn","whole draft " + studio.note.text)
    check(absf(await landing(draft,-3.0) - 1) < 0.05 and absf(await landing(draft,3.0) - 2) < 0.05 and await landing(draft) < 0,"places kept")

    # Windows cannot open files with these names.
    show([item("Con","box")])
    check(save() == "res://objects/con_object.tscn","reserved file name " + studio.note.text)
    check(FileAccess.get_sha256("res://dock.tscn") == dock,"existing scene untouched")
    check(DirAccess.get_files_at("res://objects").size() == 4,"only new files")

    # A file in place of the folder is left alone.
    for name in DirAccess.get_files_at("res://objects"):
        DirAccess.remove_absolute("res://objects/" + name)
    DirAccess.remove_absolute("res://objects")
    var file = FileAccess.open("res://objects",FileAccess.WRITE)
    file.store_string("mine")
    file.close()
    save()
    check("Nothing was saved" in studio.note.text and FileAccess.get_file_as_string("res://objects") == "mine","blocked folder " + studio.note.text)
    DirAccess.remove_absolute("res://objects")
    print("SAVER TEST ", failures)
    studio.queue_free()
    await process_frame
    quit(1 if failures else 0)
