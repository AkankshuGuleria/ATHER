@tool
extends VBoxContainer
# Read-only view of review.py. It runs the command, shows the evidence and
# forgets it on Discard. It has no way to change the scene. The first check of a
# project waits for the developer to trust it, because its scripts will run.

const SCENE = "res://dock.tscn"
const PROPOSAL = "examples/enable-dock.json"
const ROWS = [["dock", "baseline"], ["walk", "baseline"], ["dock", "candidate"], ["walk", "candidate"]]
const OUTCOMES = ["passed", "failed", "timed_out", "error", "skipped"]
const NAMES = {"dock": "Dock check", "walk": "Player walk"}

# playtest_panel.gd runs a command that adds a recording to the same evidence.
var command = "review.py"
var evidence = {}
var problem = ""
var seen = {}
var thread
var monitor
var revision = 0
var displayed_stale = false
# Used only by the background scan. A result itself always rests on full hashes.
var known = {}
var scans = 0
var discarded = false

var mode = OptionButton.new()
var path_edit = LineEdit.new()
var check_button = Button.new()
var discard_button = Button.new()
var trust_button = Button.new()
var headline = Label.new()
var facts = Label.new()
var results = GridContainer.new()
var diff = TextEdit.new()

func _ready():
    name = "AetherReview"
    var bar = HBoxContainer.new()
    for label in ["Proposal file", "Enable shape", "Add player layer"]:
        mode.add_item(label)
    mode.item_selected.connect(select_mode)
    path_edit.text = PROPOSAL
    path_edit.text_changed.connect(func(_text): discard())
    path_edit.size_flags_horizontal = SIZE_EXPAND_FILL
    path_edit.tooltip_text = "Relative to the AETHER folder, or a full path"
    check_button.pressed.connect(start)
    trust_button.text = "Trust project and check"
    trust_button.tooltip_text = "Remembered for this project folder. Delete local-trust.json to undo."
    trust_button.pressed.connect(start.bind(true))
    discard_button.text = "Discard"
    discard_button.tooltip_text = "Clear this result. A running check still finishes. Project trust is unchanged."
    discard_button.pressed.connect(discard)
    for item in [mode, path_edit, check_button, trust_button, discard_button]:
        bar.add_child(item)
    add_child(bar)
    headline.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    add_child(headline)
    facts.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    add_child(facts)

    var body = HSplitContainer.new()
    body.size_flags_vertical = SIZE_EXPAND_FILL
    # The table keeps its full width, so neither outcome can be cut off.
    results.columns = 3
    results.add_theme_constant_override("h_separation", 24)
    diff.editable = false
    diff.size_flags_horizontal = SIZE_EXPAND_FILL
    diff.custom_minimum_size = Vector2(200, 120)
    diff.placeholder_text = "The proposed change appears here"
    body.add_child(results)
    body.add_child(diff)
    add_child(body)

    var timer = Timer.new()
    timer.timeout.connect(poll_inputs)
    add_child(timer)
    timer.start(1.0)
    refresh()

func select_mode(index):
    mode.select(index)
    path_edit.visible = index == 0
    discard()

func selection():
    return [absolute(path_edit.text), "enable", "layer"][mode.selected]

func poll_inputs():
    if monitor or evidence.is_empty():
        return
    monitor = Thread.new()
    var proposal = selection()
    if monitor.start(scan.bind(proposal, revision)) != OK:
        monitor = null
        refresh({})

func scan(proposal, version):
    # Rereading a large project every second would keep the disk busy. Unchanged times and
    # sizes are enough between full scans, which still catch edits that hide both.
    scans += 1
    if scans % 30 == 0:
        known.clear()
    scanned.call_deferred(snapshot(proposal, known), version)

static func digest(path, cache):
    if cache == null:
        return FileAccess.get_sha256(path)
    var file = FileAccess.open(path, FileAccess.READ)
    if not file:
        return ""
    var stamp = [FileAccess.get_modified_time(path), file.get_length()]
    file.close()
    if cache.has(path) and cache[path][0] == stamp:
        return cache[path][1]
    var value = FileAccess.get_sha256(path)
    # Times have whole seconds, so a file that was just written may still change unseen.
    if Time.get_unix_time_from_system() - stamp[0] > 3:
        cache[path] = [stamp, value]
    else:
        cache.erase(path)
    return value

func scanned(current, version):
    if monitor:
        monitor.wait_to_finish()
        monitor = null
        if version == revision and not evidence.is_empty() and is_stale(current) != displayed_stale:
            refresh(current)

func _exit_tree():
    if monitor:
        monitor.wait_to_finish()
        monitor = null
    if thread:
        thread.wait_to_finish()
        thread = null

func start(trust = false):
    if thread:
        return
    evidence = {}
    problem = ""
    discarded = false
    revision += 1
    thread = Thread.new()
    if thread.start(run.bind(selection(), trust, seen)) != OK:
        thread = null
        problem = "Could not start the review worker. Try again."
    refresh()

func discard():
    revision += 1
    evidence = {}
    problem = ""
    discarded = true
    refresh()

func run(proposal, trust, preview):
    var initial = snapshot(proposal)
    # The user may press Trust between a file change and the next background scan.
    if trust and (initial.is_empty() or initial != preview):
        finish.call_deferred(-2, "", preview, initial)
        return
    var python = OS.get_environment("AETHER_PYTHON")
    var arguments = ["-B", folder().path_join(command)]
    if trust:
        arguments.append("--trust")
    if proposal in ["enable", "layer"]:
        arguments.append_array(["--suggest", proposal])
    else:
        arguments.append_array(["--", proposal])
    if python == "":
        python = "py" if OS.get_name() == "Windows" else "python3"
        if python == "py":
            arguments.push_front("-3")
    # Test with the same Godot that shows the result.
    OS.set_environment("GODOT", OS.get_executable_path())
    var output = []
    var code = OS.execute(python, arguments, output)
    finish.call_deferred(code, "".join(output), initial, snapshot(proposal))

func finish(code, text, initial, current):
    if not thread:
        return
    thread.wait_to_finish()
    thread = null
    if not discarded:
        if code == -2:
            problem = "Inputs changed since preview. Recheck before trusting the project."
            refresh(current)
            return
        seen = initial
        evidence = read_evidence(code, text)
        if evidence.is_empty():
            problem = ("Python did not start. Set AETHER_PYTHON to its full path and restart Godot."
                    if code in [-1, 126, 127] else "%s returned no usable evidence (exit code %d)." % [command, code])
    refresh(current)

# Returns an empty dictionary unless the evidence is complete and agrees with itself.
static func read_evidence(code, text):
    var json = JSON.new()
    if json.parse(text.strip_edges().get_slice("\n", text.strip_edges().get_slice_count("\n") - 1)) != OK:
        return {}
    var data = json.data
    if not data is Dictionary or data.get("schema") != 1.0 or data.get("task") != "review":
        return {}
    if not data.get("status") in ["passed", "failed", "rejected", "error"]:
        return {}
    if data.status == "passed" or data.get("reason") == "untrusted_project":
        if not data.get("node") is String or not data.get("diff") is String or data.diff.is_empty():
            return {}
    if data.get("diff") != null and not data.diff is String:
        return {}
    if data.get("node") != null:
        for field in ["node", "scene", "base_hash", "candidate_hash"]:
            if not data.get(field) is String or data[field].is_empty():
                return {}
        for field in ["base_hash", "candidate_hash"]:
            if data[field].length() != 64 or not data[field].is_valid_hex_number(false):
                return {}
        if data.base_hash == data.candidate_hash:
            return {}
        if data.get("op") == "add_player_layer":
            if data.node != "Dock":
                return {}
        elif data.get("op") != "set_collision_enabled" or data.node != "Dock/Collision" or not data.get("enabled") is bool:
            return {}
    var checks = data.get("checks")
    if not checks is Array or checks.size() != ROWS.size():
        return {}
    for i in ROWS.size():
        var row = checks[i]
        if not row is Dictionary or [row.get("check"), row.get("stage")] != ROWS[i]:
            return {}
        if not row.has("detail") or (row.detail != null and not row.detail is String):
            return {}
        if not row.get("outcome") in OUTCOMES:
            return {}
        if row.outcome in ["passed", "failed"]:
            if not row.detail is String:
                return {}
            if row.check == "walk":
                var lanes = row.detail.split(" ")
                if lanes.size() != 3 or (row.outcome == "passed") != (lanes.count("crossed") == 3):
                    return {}
                for lane in lanes:
                    if not lane in ["crossed", "fell", "missed", "late"]:
                        return {}
            elif not row.detail in ["0 of 3 stations", "1 of 3 stations", "2 of 3 stations", "3 of 3 stations"]:
                return {}
            elif (row.outcome == "passed") != (row.detail == "3 of 3 stations"):
                return {}
        elif row.detail != null:
            return {}
        if data.status == "rejected" and row.outcome != "skipped":
            return {}
    if data.get("reason") == "untrusted_project" and data.status != "rejected":
        return {}
    var proven = (data.get("reason") == null
            and checks[0].outcome in ["passed", "failed"] and checks[1].outcome in ["passed", "failed"]
            and checks[2].outcome == "passed" and checks[3].outcome == "passed"
            and data.get("source_unchanged") == true)
    if (data.status == "passed") != (code == 0) or (data.status == "passed" and not proven):
        return {}
    return data

func folder():
    return ProjectSettings.globalize_path("res://").path_join("..").simplify_path()

func absolute(path):
    return folder().path_join(path) if path.is_relative_path() else path

# Everything that decides a result. Any change makes the evidence stale.
func project_files(path, found, cache = null):
    var directory = DirAccess.open(path)
    if not directory:
        return false
    directory.include_hidden = true
    for name in directory.get_directories():
        if name in [".godot", ".git"]:
            continue
        if directory.is_link(name) or not project_files(path.path_join(name), found, cache):
            return false
    for name in directory.get_files():
        if directory.is_link(name):
            return false
        var file = path.path_join(name)
        found[file] = digest(file, cache)
        if found[file] == "":
            return false
    return true

func fingerprint():
    return snapshot(selection())

func snapshot(proposal, cache = null):
    var found = {"proposal_path": proposal}
    if not project_files(ProjectSettings.globalize_path("res://"), found, cache):
        return {}
    var files = [folder().path_join("locks.json"), folder().path_join("checks.json")]
    if not proposal in ["enable", "layer"]:
        files.append(proposal)
    for path in files:
        found[path] = FileAccess.get_sha256(path) if FileAccess.file_exists(path) else ""
    return found

func is_stale(current = null):
    return not evidence.is_empty() and (seen.is_empty()
            or seen.get("proposal_path") != selection()
            or (fingerprint() if current == null else current) != seen
            or evidence.get("reason") == "source_changed")

func needs_trust():
    return evidence.get("reason") == "untrusted_project"

func refresh(current = null):
    var stale = is_stale(current)
    displayed_stale = stale
    check_button.text = "Recheck" if evidence or problem else "Check"
    check_button.disabled = thread != null
    mode.disabled = thread != null
    path_edit.editable = thread == null
    trust_button.visible = needs_trust() and not stale
    discard_button.disabled = evidence.is_empty() and problem == "" and (thread == null or discarded)
    headline.text = headline_text(stale)
    colour(stale)
    facts.text = facts_text(stale)
    facts.visible = facts.text != ""
    var change = evidence.diff if evidence.get("diff") else ""
    if diff.text != change:
        diff.text = change
        show_change()
    for child in results.get_children():
        results.remove_child(child)
        child.queue_free()
    if evidence.is_empty():
        return
    for text in ["", "Saved scene", "With the change"]:
        add_cell(text)
    for check in NAMES:
        add_cell(NAMES[check])
        for stage in ["baseline", "candidate"]:
            var row = evidence.checks[ROWS.find([check, stage])]
            add_cell(outcome_text(row, stale), "Left, centre, right: %s" % row.detail
                    if check == "walk" and row.get("detail") else "")
    add_cell("Checks passed")
    for stage in ["baseline", "candidate"]:
        var rows = evidence.checks.filter(func(row): return row.stage == stage)
        var good = rows.filter(func(row): return row.outcome == "passed").size()
        add_cell("stale" if stale else "%d of %d" % [good, rows.size()])

func show_change():
    # Scrolling works only after the new text has been laid out.
    for frame in 2:
        await get_tree().process_frame
    # Skip the two file lines and find the changed property.
    for line in range(2, diff.get_line_count()):
        if diff.get_line(line).begins_with("-"):
            diff.set_line_as_center_visible(line)
            return

func add_cell(text, tip = ""):
    var label = Label.new()
    label.text = text
    if tip:
        label.tooltip_text = tip
        label.mouse_filter = Control.MOUSE_FILTER_STOP
    results.add_child(label)

# Colour only repeats what the text already says.
func colour(stale):
    var tone = ""
    if problem or evidence.get("status") in ["failed", "error"]:
        tone = "error_color"
    elif evidence.get("status") == "passed":
        tone = "success_color"
    if stale or evidence.get("status") == "rejected":
        tone = "warning_color"
    var paint = paint_for(tone)
    if paint != null:
        headline.add_theme_color_override("font_color", paint)
    else:
        headline.remove_theme_color_override("font_color")

func paint_for(tone):
    return get_theme_color(tone, "Editor") if tone and has_theme_color(tone, "Editor") else null

func headline_text(stale):
    if thread:
        return "Result discarded. The check is still running on copies." if discarded else "CHECKING on temporary copies..."
    if problem:
        return "ERROR: " + problem
    if evidence.is_empty():
        if mode.selected != 0:
            return "No result. Press Check to generate and test a change on a copy of the saved scene."
        return "No result. Press Check to test the proposal on a copy. Your scene is never changed."
    if stale:
        return "STALE: project inputs changed or could not be read. Recheck before relying on this."
    var reason = str(evidence.get("reason")).replace("_", " ")
    match evidence.status:
        "passed":
            return "PASSED: the proposed change passes every check. It has not been applied."
        "failed":
            return "FAILED: %s." % reason
        "rejected" when needs_trust():
            return ("TRUST NEEDED: scripts run with your permissions on a copy. Trust is remembered for this "
                    + "folder. It does not approve the repair. No checks have run.")
        "rejected":
            return "REJECTED: %s. No checks were run." % reason
    return ("TIMED OUT: Godot did not finish." if reason == "engine timeout" else "ERROR: %s." % reason)

func facts_text(stale = false):
    if evidence.is_empty() or not evidence.get("node"):
        return ""
    var action = "Add layer 1" if evidence.get("op") == "add_player_layer" else (
            "Enable collision" if evidence.enabled else "Disable collision")
    var summary = "%s on %s in %s\nRevision %s, proposed %s" % [
        action, evidence.node, evidence.scene,
        evidence.base_hash.left(12), evidence.candidate_hash.left(12)]
    var spec = evidence.get("geometry")
    if spec is Dictionary and spec.has_all(["width", "length", "deck_top"]):
        summary += "  |  Deck %s x %s m, top %s m" % [spec.width, spec.length, spec.deck_top]
    if not stale and evidence.get("source_unchanged") == true:
        summary += "  |  Saved inputs unchanged"
    return summary

func outcome_text(row, stale):
    var text = row.outcome.replace("_", " ")
    if stale:
        return "stale (was %s)" % text
    if row.get("detail"):
        text += " (%s)" % ("%d of 3 lanes" % row.detail.count("crossed") if row.check == "walk" else row.detail)
    return text
