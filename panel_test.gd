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
    return {"schema": 1, "task": "review", "status": status, "reason": reason,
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
    expect("no button beyond the known ones", shown(panel, Button).size() == 3)
    expect("trust asked first", panel.headline.text.begins_with("TRUST NEEDED"))
    expect("change shown before trusting", "-disabled = true\n+disabled = false" in panel.diff.text)
    expect("nothing ran untrusted", shown(panel.results, Label).count("skipped") == 4)
    expect("trust offered", offered() == ["Recheck", "Trust project and check", "Discard"])
    panel.start()
    await settle()
    expect("checking again does not trust", panel.headline.text.begins_with("TRUST NEEDED"))
    panel.trust_button.pressed.emit()
    await settle()
    expect("trust button gone", offered() == ["Recheck", "Discard"])
    panel.start()
    await settle()
    expect("real pass", panel.headline.text.begins_with("PASSED"))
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

    # Any change to the scene, the locks or the proposal makes it stale.
    write(scene, original + "\n")
    panel.refresh()
    expect("stale scene", panel.headline.text.begins_with("STALE"))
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
