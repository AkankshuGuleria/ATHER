extends SceneTree
# Trusted procedural workload. Keep this outside game/ so normal reviews never load it.

const SEED = 709
var rng = RandomNumberGenerator.new()
var scene
var camera
var view
var boats = []
var materials = {}

func _initialize():
    run.call_deferred()

func material(color):
    if not materials.has(color):
        var mat = StandardMaterial3D.new()
        mat.albedo_color = Color(color)
        materials[color] = mat
    return materials[color]

func mesh(parent, geometry, pos, size, color):
    var item = MeshInstance3D.new()
    item.mesh = geometry
    item.material_override = material(color)
    item.position = pos
    item.scale = size
    parent.add_child(item)
    return item

# One batch per island and material keeps distant islands separately cullable.
func tree_batch(geometry, color, transforms):
    var instances = MultiMesh.new()
    instances.transform_format = MultiMesh.TRANSFORM_3D
    instances.mesh = geometry
    instances.instance_count = transforms.size()
    for i in transforms.size():
        instances.set_instance_transform(i, transforms[i])
    var group = MultiMeshInstance3D.new()
    group.multimesh = instances
    group.material_override = material(color)
    scene.add_child(group)

func build():
    rng.seed = SEED
    scene = load("res://dock.tscn").instantiate()
    view.add_child(scene)
    camera = scene.get_node("Camera")
    camera.current = true
    camera.fov = 58
    var sky = Sky.new()
    sky.sky_material = ProceduralSkyMaterial.new()
    sky.sky_material.ground_horizon_color = sky.sky_material.sky_horizon_color
    sky.sky_material.ground_bottom_color = Color("428590")
    var env = Environment.new()
    env.background_mode = Environment.BG_SKY
    env.sky = sky
    env.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
    env.fog_enabled = true
    env.fog_mode = Environment.FOG_MODE_DEPTH
    env.fog_depth_begin = 48
    env.fog_depth_end = 85
    env.fog_light_color = Color("95b9c7")
    camera.environment = env
    scene.get_node("Sun").shadow_enabled = true
    var water = scene.get_node("Water")
    water.scale = Vector3(100, 1, 100)
    water.layers = 2
    water.material_override = material("126775")
    water.material_override.roughness = 0.13
    water.material_override.metallic = 0.45
    var probe = ReflectionProbe.new()
    probe.cull_mask = 1
    probe.size = Vector3(260, 80, 260)
    probe.box_projection = true
    probe.position = Vector3(0, 2, 0)
    scene.add_child(probe)
    var box = BoxMesh.new()
    var rock = SphereMesh.new()
    rock.radial_segments = 16
    rock.rings = 8
    var cone = CylinderMesh.new()
    cone.top_radius = 0
    cone.radial_segments = 9
    for island in [Vector3(0,-1,-16), Vector3(-19,-1,5), Vector3(20,-1,-8)]:
        mesh(scene, rock, island, Vector3(26, 4, 24), "d8b978")
        mesh(scene, rock, island + Vector3.UP * 0.5, Vector3(23, 4, 21), "72974c")
        var trunks = []
        var crowns = [[], [], []]
        var colors = ["205c49", "397654", "468c64"]
        for i in 65:
            var pos = island + Vector3(rng.randf_range(-7,7), 1.5, rng.randf_range(-6,6))
            var h = rng.randf_range(1.5, 5)
            trunks.append(Transform3D(Basis.from_scale(Vector3(0.2,h,0.2)), pos))
            var scale = Vector3(h*0.55,h*0.6,h*0.55)
            crowns[i % 3].append(Transform3D(Basis.from_scale(scale), pos + Vector3.UP * h * 0.55))
        tree_batch(box, "65492e", trunks)
        for i in colors.size():
            tree_batch(cone, colors[i], crowns[i])
    for plank in 25:
        mesh(scene, box, Vector3(0,0.205,plank*0.4-4.8), Vector3(4,0.03,0.38),
                ["a66c45","ad724a","b77d51"][plank%3])
    for side in [-1, 1]:
        for i in 6:
            mesh(scene, box, Vector3(side*1.92,0,-4.7+i*1.88), Vector3(0.22,2,0.22), "573624")
        for i in 12:
            var tiers = rng.randi_range(0, 3)
            for tier in tiers:
                var pos = Vector3(side*1.36,0.52+tier*0.6,i*0.76-4.18)
                var crate = mesh(scene, box, pos, Vector3(0.6,0.6,0.6), ["cb683c","c49554","986538"][(i+tier)%3])
                for strap in [-0.31,0.31]:
                    mesh(crate, box, Vector3(0,0,strap), Vector3(1.01,1.01,0.065), "614939")
        for i in 4:
            var hull = mesh(scene, box, Vector3(side*(4+i*2),-0.52,i*3-4), Vector3(1.4,0.65,3.3),
                    ["bf513a","195575"][i%2])
            mesh(hull, box, Vector3(0,0.55,0), Vector3(0.9,0.13,0.96), "ede2c0")
            mesh(hull, box, Vector3(0,1.1,-0.13), Vector3(0.7,1,0.38), "faf1d8")
            mesh(hull, box, Vector3(0,1.22,-0.13), Vector3(0.71,0.38,0.39), "254252")
            mesh(hull, box, Vector3(0,1.65,-0.13), Vector3(0.8,0.1,0.43), "f2dca8")
            boats.append(hull)

func route(t):
    var angle = t * TAU
    for i in boats.size():
        boats[i].position.y = -0.52 + 0.08 * sin(angle * 8 + i)
        boats[i].rotation.z = 0.04 * cos(angle * 8 + i)
    var u = fmod(t * 3, 1.0)
    if t < 1.0/3:
        camera.look_at_from_position(Vector3(34*cos(u*2),18,34*sin(u*2)), Vector3(0,0,-5))
    elif t < 2.0/3:
        camera.look_at_from_position(Vector3(-13+u*23,0.15,10), Vector3(0,-0.5,1))
    else:
        camera.look_at_from_position(Vector3(0,2.2,7-u*10), Vector3(0,0.8,2-u*10))

func show_preview(stage):
    # Display the existing viewport without creating a second camera or 3D pass.
    root.title = "AETHER benchmark  /  " + stage.capitalize()
    var preview = TextureRect.new()
    preview.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
    preview.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
    preview.texture = view.get_texture()
    root.add_child(preview)
    preview.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)

func run():
    var args = OS.get_cmdline_user_args()
    var rendered = DisplayServer.get_name() != "headless"
    var warm = int(args[2]) * 1000
    var duration = int(args[3]) * 1000
    var start = Time.get_ticks_usec()
    view = SubViewport.new()
    view.size = Vector2i(1920,1080)
    view.scaling_3d_scale = 1.0 if args[1] == "baseline" else 0.75
    view.render_target_update_mode = SubViewport.UPDATE_ALWAYS
    root.add_child(view)
    var rid = view.get_viewport_rid()
    if rendered:
        show_preview(args[1])
        RenderingServer.viewport_set_measure_render_time(rid, true)
    build()
    route(0.0)
    await process_frame
    await process_frame
    var load_us = Time.get_ticks_usec() - start
    var t0 = Time.get_ticks_usec()
    while Time.get_ticks_usec() - t0 < warm:
        route(float(Time.get_ticks_usec() - t0) / warm)
        await process_frame
    var warm_us = Time.get_ticks_usec() - t0
    var frames = PackedInt64Array()
    var cpu = PackedFloat32Array()
    var gpu = PackedFloat32Array()
    var ram = 0
    var vram = 0
    t0 = Time.get_ticks_usec()
    var previous = t0
    while previous - t0 < duration:
        route(float(previous - t0) / duration)
        await process_frame
        var now = Time.get_ticks_usec()
        frames.append(now - previous)
        previous = now
        ram = maxi(ram, OS.get_static_memory_usage())
        if rendered:
            cpu.append(RenderingServer.viewport_get_measured_render_time_cpu(rid))
            gpu.append(RenderingServer.viewport_get_measured_render_time_gpu(rid))
            vram = maxi(vram, RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_VIDEO_MEM_USED))
    # Read back matching views after timing so capture stalls cannot affect the measurements.
    if rendered and args.size() > 4:
        for i in 3:
            route((i + 0.5) / 3.0)
            await RenderingServer.frame_post_draw
            var image = view.get_texture().get_image()
            image.resize(640, 360, Image.INTERPOLATE_LANCZOS)
            if image.save_png(args[4] + str(i) + ".png") != OK:
                quit(2)
                return
    var result = {"stage":args[1], "rendered":rendered, "seed":SEED, "scale":view.scaling_3d_scale,
        "viewport":[view.size.x,view.size.y], "engine":Engine.get_version_info().string,
        "device":RenderingServer.get_video_adapter_name(), "renderer":RenderingServer.get_current_rendering_method(),
        "driver":RenderingServer.get_current_rendering_driver_name(), "cpu":OS.get_processor_name(),
        "warmup_us":warm_us, "warmup_ms":int(args[2]), "sample_ms":int(args[3]), "load_us":load_us,
        "frame_us":frames, "render_cpu_ms":cpu, "render_gpu_ms":gpu,
        "peak_static_bytes":ram, "peak_video_bytes":vram}
    var file = FileAccess.open(args[0], FileAccess.WRITE)
    file.store_string(JSON.stringify(result))
    file.close()
    quit(0)
