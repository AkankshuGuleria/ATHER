extends SceneTree
# Run by check_panel.py inside a temporary copy of the project.

var panel
var bad = 0
var count = 0

func _initialize():
    run.call_deferred()

func expect(label, condition):
    count += 1
    if not condition:
        bad += 1
        print("BAD ", label, " | ", panel.headline.text)

func shown(node, kind):
    var found = []
    for child in node.get_children():
        if is_instance_of(child, kind):
            found.append(child.text)
        found.append_array(shown(child, kind))
    return found

func offered():
    return [panel.check_button, panel.trust_button, panel.discard_button].filter(
            func(button): return button.is_visible_in_tree()).map(func(button): return button.text)

func settle():
    for i in 2400:
        if not panel.thread:
            return
        await create_timer(0.02).timeout
    expect("check finished in time", false)

func write(path, text):
    var file = FileAccess.open(path, FileAccess.WRITE)
    file.store_string(text)
    file.close()

func sample(status, reason, outcomes):
    var checks = []
    for i in 4:
        checks.append({"check": panel.ROWS[i][0], "stage": panel.ROWS[i][1],
                "outcome": outcomes[i], "detail": null})
    for row in checks:
        if row.outcome in ["passed", "failed"]:
            var passed = row.outcome == "passed"
            if row.check == "dock":
                row.detail = "3 of 3 stations" if passed else "0 of 3 stations"
            else:
                row.detail = "crossed crossed crossed" if passed else "fell fell fell"
    return {"schema": 1, "task": "review", "status": status, "reason": reason,
            "scene": "game/dock.tscn", "node": "Dock/Collision", "enabled": true,
            "base_hash": "a".repeat(64), "candidate_hash": "b".repeat(64),
            "op": "set_collision_enabled", "diff": "-disabled = true\n+disabled = false",
            "source_unchanged": true, "checks": checks}

func run():
    panel = load("res://addons/aether_review/panel.gd").new()
    root.add_child(panel)
    var scene = ProjectSettings.globalize_path(panel.SCENE)
    var example = panel.absolute(panel.PROPOSAL)
    var locks = panel.folder().path_join("locks.json")
    var original = FileAccess.get_file_as_string(scene)
    var proposal = FileAccess.get_file_as_string(example)

    expect("starts empty", panel.headline.text.begins_with("No result"))
    expect("only check and discard", offered() == ["Check", "Discard"])

    # Evidence that is missing, damaged or contradicts itself is never shown.
    var good = sample("passed", null, ["failed", "failed", "passed", "passed"])
    expect("accepts good evidence", not panel.read_evidence(0, "note\n" + JSON.stringify(good) + "\n").is_empty())
    expect("passed with bad exit", panel.read_evidence(1, JSON.stringify(good)).is_empty())
    for text in ["", "null", "[]", "{}", JSON.stringify(good).left(50)]:
        expect("damaged evidence", panel.read_evidence(0, text).is_empty())
    for change in [["schema", 2], ["task", "dock"], ["status", "fine"], ["checks", []], ["source_unchanged", false]]:
        var data = good.duplicate(true)
        data[change[0]] = change[1]
        expect("wrong " + change[0], panel.read_evidence(0, JSON.stringify(data)).is_empty())
    expect("passed without proof", panel.read_evidence(0, JSON.stringify(
            sample("passed", null, ["failed", "failed", "passed", "skipped"]))).is_empty())

    expect("missing baseline", panel.read_evidence(0, JSON.stringify(
            sample("passed", null, ["skipped", "skipped", "passed", "passed"]))).is_empty())
    expect("pass with failure reason", panel.read_evidence(0, JSON.stringify(
            sample("passed", "engine_error", ["failed", "failed", "passed", "passed"]))).is_empty())

    var damaged = good.duplicate(true)
    damaged.erase("base_hash")
    expect("missing target hashes rejected", panel.read_evidence(0, JSON.stringify(damaged)).is_empty())
    damaged = good.duplicate(true)
    damaged.checks[3].detail = 4
    expect("non-text lane detail rejected", panel.read_evidence(0, JSON.stringify(damaged)).is_empty())

    for value in [null, "late late late", "crossed crossed", "crossed crossed invalid"]:
        damaged = good.duplicate(true)
        damaged.checks[3].detail = value
        expect("contradictory walk detail", panel.read_evidence(0, JSON.stringify(damaged)).is_empty())
    damaged = good.duplicate(true)
    damaged.checks[0].detail = "3 of 3 stations"
    expect("contradictory station detail", panel.read_evidence(0, JSON.stringify(damaged)).is_empty())
    damaged = good.duplicate(true)
    damaged.erase("node")
    expect("missing target", panel.read_evidence(0, JSON.stringify(damaged)).is_empty())

    # Explicit labels for results that did not finish.
    panel.seen = panel.fingerprint()
    panel.evidence = sample("error", "engine_timeout", ["failed", "timed_out", "skipped", "skipped"])
    panel.refresh()
    expect("timed out headline", panel.headline.text.begins_with("TIMED OUT"))
    expect("timed out label", "timed out" in shown(panel.results, Label))
    expect("skipped label", "skipped" in shown(panel.results, Label))

    # A real check of the example.
    panel.start()
    expect("busy", panel.headline.text.begins_with("CHECKING") and panel.check_button.disabled)
    await settle()
    expect("no button beyond the known ones", shown(panel, Button) == [
            "Proposal file", "Recheck", "Trust project and check", "Discard"])
    expect("only supported proposal modes", panel.mode.item_count == 3
            and panel.mode.get_item_text(1) == "Enable shape"
            and panel.mode.get_item_text(2) == "Add player layer")
    expect("trust asked first", panel.headline.text.begins_with("TRUST NEEDED"))
    expect("trust scope explicit", "does not approve" in panel.headline.text)
    expect("change shown before trusting", "-disabled = true\n+disabled = false" in panel.diff.text)
    expect("nothing ran untrusted", shown(panel.results, Label).count("skipped") == 4)
    expect("trust offered", offered() == ["Recheck", "Trust project and check", "Discard"])
    panel.start()
    await settle()
    expect("checking again does not trust", panel.headline.text.begins_with("TRUST NEEDED"))
    panel.select_mode(1)
    panel.start()
    await settle()
    expect("generated preview requires trust", panel.needs_trust())
    write(scene, original + "\n")
    panel.trust_button.pressed.emit()
    await settle()
    expect("changed preview blocks trust", "Inputs changed" in panel.headline.text
            and not FileAccess.file_exists(panel.folder().path_join("local-trust.json")))
    write(scene, original)
    panel.select_mode(0)
    panel.start()
    await settle()
    panel.trust_button.pressed.emit()
    await settle()
    expect("trust button gone", offered() == ["Recheck", "Discard"])
    panel.start()
    await settle()
    expect("real pass", panel.headline.text.begins_with("PASSED"))
    expect("preservation visible", "Saved inputs unchanged" in panel.facts.text)
    expect("target shown", "Dock/Collision in game/dock.tscn" in panel.facts.text)
    expect("diff shown", "-disabled = true\n+disabled = false" in panel.diff.text)
    var cells = shown(panel.results, Label)
    expect("before and after", "failed (0 of 3 stations)" in cells and "passed (3 of 3 stations)" in cells)
    expect("walk lanes", "failed (0 of 3 lanes)" in cells and "passed (3 of 3 lanes)" in cells)
    # The dock can be narrow. Both outcome columns must still fit.
    root.size = Vector2i(760, 320)
    panel.size = Vector2(740, 300)
    await process_frame
    await process_frame
    for cell in panel.results.get_children():
        expect("cell fits: " + cell.text, panel.get_global_rect().encloses(cell.get_global_rect()))
    var first = panel.diff.get_first_visible_line()
    expect("changed line in view", first <= 7 and panel.diff.get_last_full_visible_line() >= 8)
    expect("counts", "0 of 2" in cells and "2 of 2" in cells)
    expect("recheck offered", panel.check_button.text == "Recheck")
    expect("scene untouched", FileAccess.get_file_as_string(scene) == original)

    var first_cell = panel.results.get_child(0)
    panel.poll_inputs()
    while panel.monitor:
        await process_frame
    expect("unchanged scan keeps result widgets", panel.results.get_child(0) == first_cell)

    var nested = panel.folder().path_join("game/addons/aether_review/plugin.gd")
    var script = FileAccess.get_file_as_string(nested)
    write(nested, script + "\n")
    panel.poll_inputs()
    while panel.monitor:
        await process_frame
    expect("background stale warning", panel.headline.text.begins_with("STALE"))
    expect("edited nested script", panel.is_stale())
    write(nested, script)
    expect("restored script", not panel.is_stale())
    var added = panel.folder().path_join("game/boat.tscn")
    write(added, "[gd_scene format=3]\n")
    expect("new sub-scene", panel.is_stale())
    DirAccess.remove_absolute(added)
    expect("restored file set", not panel.is_stale())

    var config = panel.folder().path_join("checks.json")
    write(config, "{}")
    expect("changed check file", panel.is_stale())
    DirAccess.remove_absolute(config)
    expect("restored default checks", not panel.is_stale())

    # The background scan skips unchanged files, but never misses a changed one.
    var cache = {}
    var full = panel.snapshot(example)
    expect("cached scan agrees", panel.snapshot(example, cache) == full)
    var old = panel.folder().path_join("game/old.txt")
    write(old, "aaaa")
    panel.snapshot(example, cache)
    expect("fresh file is not cached", not cache.has(old))
    write(old, "bbbb")
    expect("same size in the same second", panel.snapshot(example, cache) == panel.snapshot(example))
    cache[old] = [[FileAccess.get_modified_time(old), 4], "known"]
    expect("unchanged file is skipped", panel.snapshot(example, cache)[old] == "known")
    write(old, "longer")
    expect("changed file is read again", panel.snapshot(example, cache) == panel.snapshot(example))
    DirAccess.remove_absolute(old)

    # Any change to the scene, the locks or the proposal makes it stale.
    write(scene, original + "\n")
    panel.refresh()
    expect("stale scene", panel.headline.text.begins_with("STALE"))
    expect("stale suppresses unchanged claim", "Saved inputs unchanged" not in panel.facts.text)
    expect("stale label", "stale (was passed)" in shown(panel.results, Label))
    expect("no stale count", not "2 of 2" in shown(panel.results, Label))
    write(scene, original)
    panel.refresh()
    expect("same bytes are current", panel.headline.text.begins_with("PASSED"))
    write(example, proposal + "\n")
    panel.refresh()
    expect("stale proposal", panel.headline.text.begins_with("STALE"))
    write(example, proposal)
    write(locks, '{"schema": 1, "locked": {"game/dock.tscn": ["Dock"]}}')
    panel.refresh()
    expect("stale locks", panel.headline.text.begins_with("STALE"))
    panel.start()
    await settle()
    expect("rejected", panel.headline.text == "REJECTED: locked. No checks were run.")
    DirAccess.remove_absolute(locks)

    var pier = panel.folder().path_join("game/pier.tscn")
    write(pier, original.replace("Vector3(4, 0.4, 10)", "Vector3(6, 1, 16)"))
    write(config, '{"schema":1,"scene":"game/pier.tscn","width":6,"length":16,"deck_top":0.5}')
    var custom = JSON.parse_string(proposal)
    custom.schema = 1
    custom.scene = "game/pier.tscn"
    custom.base_hash = FileAccess.get_sha256(pier)
    panel.path_edit.text = "examples/pier.json"
    write(panel.absolute(panel.path_edit.text), JSON.stringify(custom))
    panel.start()
    await settle()
    expect("configured pier passes", panel.headline.text.begins_with("PASSED"))
    expect("geometry shown", "game/pier.tscn" in panel.facts.text and "Deck 6" in panel.facts.text
            and "top 0.5 m" in panel.facts.text)
    panel.select_mode(1)
    expect("generated mode hides file", not panel.path_edit.visible and panel.evidence.is_empty())
    panel.check_button.pressed.emit()
    await settle()
    expect("generated enable passes", panel.headline.text.begins_with("PASSED")
            and "game/pier.tscn" in panel.facts.text and "+disabled = false" in panel.diff.text)
    DirAccess.remove_absolute(config)
    expect("deleted configuration", panel.is_stale())
    DirAccess.remove_absolute(pier)

    panel.select_mode(2)
    var layered = original.replace("disabled = true\n", "").replace(
            'type="StaticBody3D" parent="."]', 'type="StaticBody3D" parent="."]\ncollision_layer = 6')
    write(scene, layered)
    panel.check_button.pressed.emit()
    await settle()
    expect("generated layer passes", panel.headline.text.begins_with("PASSED")
            and "Add layer 1 on Dock" in panel.facts.text
            and "-collision_layer = 6\n+collision_layer = 7" in panel.diff.text)
    expect("layer baseline fails", panel.evidence.checks[0].outcome == "failed"
            and panel.evidence.checks[1].outcome == "failed")
    expect("layer unchanged", FileAccess.get_file_as_string(scene) == layered)
    write(scene, original)
    expect("generated stale", panel.is_stale())
    panel.start()
    await settle()
    expect("already on layer", panel.evidence.reason == "no_change")
    panel.select_mode(0)

    # A valid proposal that breaks a healthy dock.
    var healthy = original.replace("disabled = true", "disabled = false")
    write(scene, healthy)
    var wrong = JSON.parse_string(proposal)
    wrong.schema = 1
    wrong.enabled = false
    wrong.base_hash = FileAccess.get_sha256(scene)
    write(panel.folder().path_join("examples/wrong.json"), JSON.stringify(wrong))
    panel.path_edit.text = "examples/wrong.json"
    panel.start()
    await settle()
    expect("wrong repair fails", panel.headline.text == "FAILED: candidate failed.")
    expect("wrong repair not written", FileAccess.get_file_as_string(scene) == healthy)
    write(scene, original)
    panel.path_edit.text_changed.emit("new.json")
    expect("path edit clears old evidence", panel.evidence.is_empty() and panel.diff.text == "")

    panel.discard()
    expect("discarded", panel.headline.text.begins_with("No result") and panel.diff.text == "")
    expect("nothing left to show", shown(panel.results, Label).is_empty())
    panel.path_edit.text = panel.PROPOSAL
    panel.start()
    panel.discard()
    await settle()
    expect("late result ignored", panel.headline.text.begins_with("No result"))

    OS.set_environment("AETHER_PYTHON", "no-such-python")
    panel.start()
    await settle()
    expect("missing Python explained", panel.headline.text.begins_with("ERROR: Python did not start"))
    expect("scene untouched at the end", FileAccess.get_file_as_string(scene) == original)
    print("PANEL ", count - bad, "/", count)
    panel.queue_free()
    await process_frame
    quit(1 if bad else 0)
