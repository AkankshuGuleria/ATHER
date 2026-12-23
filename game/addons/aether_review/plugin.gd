@tool
extends EditorPlugin

var dock

func _enter_tree():
    dock = EditorDock.new()
    dock.title = "AETHER Review"
    dock.default_slot = EditorDock.DOCK_SLOT_BOTTOM
    dock.available_layouts = EditorDock.DOCK_LAYOUT_ALL
    dock.add_child(preload("panel.gd").new())
    add_dock(dock)

func _exit_tree():
    remove_dock(dock)
    dock.queue_free()
