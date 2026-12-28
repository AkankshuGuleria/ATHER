extends SceneTree
var panel

func _initialize():
    run.call_deferred()

func wait_idle():
    for i in 1500:
        if not panel.worker:
            return
        await create_timer(0.02).timeout

func run():
    panel = load("res://addons/aether_review/code_panel.gd").new()
    root.add_child(panel)
    await wait_idle()
    print("Loaded ", panel.status.text, " ", panel.draft.text)
    if not "Hello from ATHER" in panel.draft.text:
        quit(1)
        return
    panel.start("paste", panel.draft.text.replace("Hello from ATHER", "Test run"))
    await wait_idle()
    print("Preview ", panel.status.text, " ", panel.changes.text)
    if not "+    print" in panel.changes.text or panel.run_button.disabled:
        quit(1)
        return
    panel.request_run()
    if not panel.confirm.visible:
        quit(1)
        return
    panel.confirm.confirmed.emit()
    panel.confirm.hide()
    await wait_idle()
    print("Results ", panel.status.text, " ", panel.output.text)
    if not "Test run" in panel.output.text or not "Hello from ATHER" in panel.output.text:
        quit(1)
        return
    panel.draft.insert_text_at_caret("# edit\n")
    await process_frame
    if panel.output.text != "" or not panel.run_button.disabled:
        quit(1)
        return
    print("CODE PANEL OK")
    quit(0)
