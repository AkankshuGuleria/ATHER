extends SceneTree

func _initialize():
    Engine.max_fps = 60
    root.title = "ATHER Studio"
    root.min_size = Vector2i(1010, 640)
    var bg = ColorRect.new()
    bg.color = Color("101923")
    root.add_child(bg)
    bg.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    var margin = MarginContainer.new()
    root.add_child(margin)
    margin.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    for side in ["left", "top", "right", "bottom"]:
        margin.add_theme_constant_override("margin_" + side, 16)
    var column = VBoxContainer.new()
    column.add_theme_constant_override("separation",12)
    margin.add_child(column)
    var bar = HBoxContainer.new()
    bar.add_theme_constant_override("separation",12)
    column.add_child(bar)
    var title = Label.new()
    title.text = "ATHER   /   Studio"
    title.add_theme_font_size_override("font_size",21)
    title.add_theme_color_override("font_color",Color("8cf4cf"))
    title.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    bar.add_child(title)
    var studio = preload("studio.gd").new()
    var code = preload("code_panel.gd").new()
    var playtest = preload("playtest_panel.gd").new()
    var tabs = {"Live scene":studio,"Playtest":playtest,"Code lab":code}
    var group = ButtonGroup.new()
    for caption in tabs:
        var b = Button.new()
        b.text = caption
        b.toggle_mode = true
        b.button_group = group
        b.button_pressed = caption == "Live scene"
        b.pressed.connect(func():
            for key in tabs:
                tabs[key].visible = key == caption)
        bar.add_child(b)
    for caption in tabs:
        tabs[caption].size_flags_vertical = Control.SIZE_EXPAND_FILL
        column.add_child(tabs[caption])
        tabs[caption].visible = caption == "Live scene"
