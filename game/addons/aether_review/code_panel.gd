@tool
extends VBoxContainer
# Drafts stay in a text buffer. Only an explicit confirmation starts Godot on copies.
const MODES = ["script", "scene", "walk"]
var target = LineEdit.new()
var mode = OptionButton.new()
var task = LineEdit.new()
var draft = CodeEdit.new()
var changes = CodeEdit.new()
var output = CodeEdit.new()
var tabs = TabContainer.new()
var status = Label.new()
var usage = Label.new()
var run_button
var worker
var stamp = ""
var controls = []
var confirm = ConfirmationDialog.new()
var picker = FileDialog.new()
var last_draft = ""

func button(row, caption, action):
    var item = Button.new()
    item.text = caption
    item.pressed.connect(action)
    row.add_child(item)
    controls.append(item)
    return item

func _ready():
    name = "AetherCode"
    var row = HBoxContainer.new()
    add_child(row)
    target.text = "scratch.gd"
    target.placeholder_text = "Path under game/"
    target.tooltip_text = "scratch.gd or a saved script such as dock_route.gd. Use Load base after changing."
    target.size_flags_horizontal = SIZE_EXPAND_FILL
    row.add_child(target)
    for caption in ["Standalone", "Main scene", "Dock walk"]:
        mode.add_item(caption)
    row.add_child(mode)
    controls.append(mode)
    button(row, "Load base", start.bind("load"))
    button(row, "Open file", func(): picker.popup_centered_ratio(0.65))
    button(row, "Paste", paste)
    button(row, "Copy draft", copy_draft)
    button(row, "Undo import", restore)
    var actions = HBoxContainer.new()
    add_child(actions)
    task.placeholder_text = "Describe a change for your agent"
    task.size_flags_horizontal = SIZE_EXPAND_FILL
    actions.add_child(task)
    button(actions, "Copy prompt", start.bind("prompt")).tooltip_text = "Includes the current draft. Review before sharing."
    button(actions, "Ask offline", start.bind("ask")).tooltip_text = "Send this task and draft to Agent_Orch local-ask."
    button(actions, "Preview diff", start.bind("preview"))
    run_button = button(actions, "Run copies", request_run)
    usage.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    usage.visible = false
    add_child(usage)
    var body = HSplitContainer.new()
    body.size_flags_vertical = SIZE_EXPAND_FILL
    add_child(body)
    draft.gutters_draw_line_numbers = true
    draft.placeholder_text = "Paste or edit a full GDScript file"
    draft.size_flags_horizontal = SIZE_EXPAND_FILL
    draft.custom_minimum_size = Vector2(230, 170)
    body.add_child(draft)
    tabs.size_flags_horizontal = SIZE_EXPAND_FILL
    tabs.custom_minimum_size.x = 260
    body.add_child(tabs)
    changes.name = "Changes"
    output.name = "Output"
    for pane in [changes, output]:
        pane.editable = false
        pane.wrap_mode = TextEdit.LINE_WRAPPING_BOUNDARY
        tabs.add_child(pane)
    status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    add_child(status)
    picker.access = FileDialog.ACCESS_FILESYSTEM
    picker.file_mode = FileDialog.FILE_MODE_OPEN_FILE
    picker.filters = PackedStringArray(["*.gd,*.txt,*.md ; Script or model reply"])
    picker.file_selected.connect(open_file)
    add_child(picker)
    confirm.title = "Run reviewed scripts?"
    confirm.ok_button_text = "Run this revision"
    confirm.confirmed.connect(func():
        if stamp != "":
            start("run-reviewed"))
    add_child(confirm)
    target.text_changed.connect(func(_value): invalidate())
    mode.item_selected.connect(func(_index): invalidate())
    draft.text_changed.connect(invalidate)
    invalidate()
    start("load")

func invalidate():
    stamp = ""
    changes.text = ""
    output.text = ""
    tabs.current_tab = 0
    run_button.disabled = true
    status.text = "Draft only. Preview the diff after editing. No changes are applied to the project."

func request_run():
    if stamp == "" or worker:
        return
    confirm.dialog_text = ("Review the complete draft and original first. Run only trusted code.\n"
        + "Godot runs both versions on temporary copies with your account permissions.\n"
        + "Scripts can access files and the network. These copies are not a sandbox.\n\n"
        + target.text + "   /   " + mode.get_item_text(mode.selected) + "   /   " + stamp.left(12))
    confirm.popup_centered()

func copy_draft():
    DisplayServer.clipboard_set(draft.text)
    status.text = "Draft copied. The saved file is unchanged."

func restore():
    if last_draft != "":
        var previous = last_draft
        last_draft = draft.text
        draft.text = previous
        invalidate()
        usage.visible = false

func paste():
    start("paste", DisplayServer.clipboard_get())

func open_file(path):
    var file = FileAccess.open(path, FileAccess.READ)
    if not file or file.get_length() > 65536:
        status.text = "Choose a readable UTF-8 file up to 64 KiB."
        return
    start("paste", file.get_as_text())

func busy(value):
    for item in controls:
        item.disabled = value
    run_button.disabled = value or stamp == ""
    for item in [target, task, draft]:
        item.editable = not value

func start(action, pasted = ""):
    if worker:
        return
    var data = {"target": target.text, "mode": MODES[mode.selected], "task": task.text,
                "draft": pasted if action == "paste" else draft.text, "revision": stamp}
    if action in ["preview", "load", "ask", "paste"]:
        invalidate()
    if action == "run-reviewed":
        output.text = ""
        stamp = ""
    busy(true)
    status.text = "Working locally..." if action != "ask" else "Waiting for Agent_Orch local inference..."
    var root = ProjectSettings.globalize_path("res://").path_join("..").simplify_path()
    var python = OS.get_environment("AETHER_PYTHON")
    var args = ["-B", root.path_join("code_lab.py"), action]
    if python == "":
        python = "py" if OS.get_name() == "Windows" else "python3"
        if python == "py":
            args.push_front("-3")
    worker = Thread.new()
    if worker.start(execute.bind(python, args, JSON.stringify(data), action)) != OK:
        worker = null
        busy(false)
        status.text = "Could not start the code worker."

func execute(python, args, payload, action):
    OS.set_environment("GODOT", OS.get_executable_path())
    var pipes = OS.execute_with_pipe(python, args, true)
    var reply = ""
    if pipes.has("stdio"):
        var channel = pipes.stdio
        channel.store_line(payload)
        channel.flush()
        reply = channel.get_line()
        channel.close()
    finish.call_deferred(action, reply)

func summary(label, run):
    return "%s   /   %s   /   exit %s   /   %s ms\n%s" % [
        label, run.status, run.exit, run.get("ms", "-"), run.output.strip_edges()]

func finish(action, reply):
    if not worker:
        return
    worker.wait_to_finish()
    worker = null
    var json = JSON.new()
    if json.parse(reply) != OK or not json.data is Dictionary:
        status.text = "No worker response. Check AETHER_PYTHON and code_lab.py."
        busy(false)
        return
    var result = json.data
    if result.has("error"):
        status.text = result.error
    elif action == "prompt":
        DisplayServer.clipboard_set(result.prompt)
        status.text = "Task and draft copied. Review for private data before sharing with an agent."
    elif action == "preview":
        changes.text = result.diff if result.diff != "" else "Draft matches base."
        stamp = result.revision
        status.text = "Review all code before running. Only copies are tested. Revision " + stamp.left(12)
    elif action == "run-reviewed":
        output.text = summary("BASE", result.before) + "\n\n" + summary("DRAFT", result.after)
        tabs.current_tab = 1
        status.text = "Base: %s   /   Draft: %s   /   Console output only. No edits applied." % [
            result.before.status, result.after.status]
    else:
        last_draft = draft.text
        draft.text = result.draft
        invalidate()
        usage.visible = result.has("usage")
        if usage.visible:
            usage.text = "Last generation   /   %s   /   %s input + %s output tokens   /   %s ms" % [
                result.usage.model, result.usage.prompt_tokens, result.usage.completion_tokens, result.elapsed_ms]
        if action != "load":
            start("preview")
            return
    busy(false)

func _exit_tree():
    if worker:
        worker.wait_to_finish()
        worker = null
