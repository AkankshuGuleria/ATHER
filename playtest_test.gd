extends SceneTree
# Run by check_studio.py inside a temporary copy of the project.
var panel
var failures = 0

func _initialize():
    run.call_deferred()

func check(condition, label):
    if not condition:
        failures += 1
        print("FAILED ", label, " | ", panel.headline.text, " | ", panel.captions.values().map(func(c): return c.text))

func settle():
    for i in 2400:
        if not panel.thread:
            return
        await create_timer(0.02).timeout
    check(false, "finished in time")

func item(path):
    for i in panel.instances.item_count:
        if panel.instances.get_item_metadata(i) == path:
            return panel.instances.get_item_text(i)
    return ""

func write(path, text):
    var file = FileAccess.open(path, FileAccess.WRITE)
    file.store_string(text)
    file.close()

func run():
    root.size = Vector2i(1010, 640)
    panel = load("res://addons/aether_review/playtest_panel.gd").new()
    root.add_child(panel)
    panel.size = Vector2(978, 565)
    await process_frame
    var scene = ProjectSettings.globalize_path("res://dock.tscn")
    var original = FileAccess.get_file_as_string(scene)
    check(panel.play_button.disabled and panel.instances.disabled, "nothing to play yet")

    panel.start()
    await settle()
    check(panel.headline.text.begins_with("TRUST NEEDED"), "trust asked first")
    check(panel.recordings.is_empty() and panel.play_button.disabled, "nothing recorded without trust")
    panel.start(true)
    await settle()
    check(panel.headline.text.begins_with("PASSED"), "checks pass")
    check("0 of 3" in panel.captions.baseline.text and "3 of 3" in panel.captions.candidate.text, "both recorded")
    check(item("Dock/Collision").ends_with("(changed)") and item("Dock/Surface") == "Dock/Surface", "only the change is marked")
    check("Collision disabled: true  ->  false" in panel.details.text, "change selected and explained")

    # The same moment in both versions.
    check(panel.playing, "plays at once")
    panel.playing = false
    panel.seek(panel.length)
    for i in 3:
        check(panel.players.baseline[i].position.y < 0.9 - 0.7, "saved player fell")
        check(panel.players.candidate[i].position.z < -4.4, "changed player crossed")
    panel.toggle()
    check(panel.playing and panel.time == 0.0, "replay starts again")
    panel.playing = false
    await process_frame
    await process_frame

    # Pick an object in the picture. Both cameras stay together.
    var world = panel.worlds.candidate
    panel.choose("Water")
    var hit = world.pick(world.camera.unproject_position(Vector3(0, 0.2, 0)))
    check(hit == "Dock/Collision", "pick " + hit)
    world.picked.emit(hit)
    check(panel.details.text.begins_with("Dock/Collision"), "picked object shown")
    panel.worlds.baseline.angle = 1.7
    await process_frame
    await process_frame
    check(is_equal_approx(world.angle, 1.7), "cameras linked")
    check(panel.get_combined_minimum_size().y <= 565 and panel.get_combined_minimum_size().x <= 978, "fits the smallest window")

    # A recording that contradicts the checks is called out. It never changes the verdict.
    var forged = panel.evidence.duplicate(true)
    forged.observation.agrees = false
    panel.evidence = forged
    panel.refresh()
    check("DISAGREES" in panel.captions.candidate.text and panel.headline.text.begins_with("PASSED"), "disagreement shown")
    forged = forged.duplicate(true)
    forged.observation.candidate = {"error": "The recording is damaged."}
    panel.evidence = forged
    panel.refresh()
    check("damaged" in panel.captions.candidate.text and panel.recordings.size() == 1, "missing recording explained")
    check(not "changed" in item("Dock/Collision"), "no comparison without both")

    # Edited files make the pictures stale too.
    panel.start()
    await settle()
    write(scene, original + "\n")
    panel.refresh()
    check(panel.headline.text.begins_with("STALE") and "STALE" in panel.captions.candidate.text, "stale")

    # The other change: a dock on the wrong layer.
    write(scene, original.replace("disabled = true", "disabled = false").replace(
        'type="StaticBody3D" parent="."]\n', 'type="StaticBody3D" parent="."]\ncollision_layer = 2\n'))
    panel.select_mode(2)
    check(panel.recordings.is_empty(), "choosing another change clears the pictures")
    panel.start()
    await settle()
    check(panel.headline.text.begins_with("PASSED"), "layer change passes")
    check("Collision layer: 2  ->  3" in panel.details.text, "layer explained " + panel.details.text)
    write(scene, original)
    panel.discard()
    check(panel.recordings.is_empty() and panel.instances.item_count == 0, "discard clears everything")
    print("PLAYTEST TEST ", failures)
    panel.queue_free()
    await process_frame
    quit(1 if failures else 0)
