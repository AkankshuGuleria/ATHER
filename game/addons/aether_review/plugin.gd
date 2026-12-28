@tool
extends EditorPlugin

var dock
var code_dock

func _enter_tree():
    dock = EditorDock.new()
    dock.title = "AETHER Review"
    dock.default_slot = EditorDock.DOCK_SLOT_BOTTOM
    dock.available_layouts = EditorDock.DOCK_LAYOUT_ALL
    dock.add_child(preload("panel.gd").new())
    add_dock(dock)
    # The study packet deliberately contains only the original review panel.
    if FileAccess.file_exists("res://addons/aether_review/code_panel.gd"):
        code_dock = EditorDock.new()
        code_dock.title = "ATHER Code"
        code_dock.default_slot = EditorDock.DOCK_SLOT_BOTTOM
        code_dock.available_layouts = EditorDock.DOCK_LAYOUT_ALL
        code_dock.add_child(load("res://addons/aether_review/code_panel.gd").new())
        add_dock(code_dock)

func _exit_tree():
    if code_dock:
        remove_dock(code_dock)
        code_dock.queue_free()
    remove_dock(dock)
    dock.queue_free()
