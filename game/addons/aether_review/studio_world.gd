extends SubViewportContainer
# Only these mesh constructors can create live objects. No model-supplied resource paths.
signal picked(id)
signal dragged(offset, finished)
signal part_picked(index)
var viewport = SubViewport.new()
var scene = Node3D.new()
var camera = Camera3D.new()
var objects = {}
var materials = {}
var active = ""
# The part of the active custom object that is being edited, or -1 for the whole object.
var active_part = -1
var hit_part = -1
var angle = 0.57
var pitch = 0.52
var pivot = Vector3.ZERO
var distance = 11.0
var marker = Node3D.new()
var sea = Node3D.new()
var grab = null
var drag_id = ""

func _ready():
    stretch = true
    size_flags_horizontal = SIZE_EXPAND_FILL
    size_flags_vertical = SIZE_EXPAND_FILL
    viewport.own_world_3d = true
    viewport.msaa_3d = Viewport.MSAA_2X
    add_child(viewport)
    viewport.add_child(scene)
    var env = Environment.new()
    env.background_mode = Environment.BG_COLOR
    env.background_color = Color("85c5d6")
    env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
    env.ambient_light_color = Color("e4e9ff")
    env.ambient_light_energy = 0.43
    camera.environment = env
    camera.projection = Camera3D.PROJECTION_ORTHOGONAL
    scene.add_child(camera)
    var sun = DirectionalLight3D.new()
    sun.rotation_degrees = Vector3(-48,-32,0)
    sun.light_color = Color("fff0d9")
    sun.light_energy = 0.73
    sun.shadow_enabled = true
    sun.directional_shadow_max_distance = 80
    scene.add_child(sun)
    scene.add_child(sea)
    part(sea,"box",Vector3(0,-0.42,0),Vector3(400,0.08,400),"388eac")
    var rng = RandomNumberGenerator.new()
    rng.seed = 317
    for i in 145:
        var pos = Vector3(rng.randf_range(-13,13),-0.37,rng.randf_range(-13,13))
        var glint = part(sea,"box",pos,Vector3(rng.randf_range(0.14,0.85),0.005,0.045),
                ["60b0c1","68b6c3","97d2d5"][i%3])
        glint.rotation.y = 0.57
        glint.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
    scene.add_child(marker)
    for i in 40:
        var a = TAU * i / 40
        var dash = part(marker,"box",Vector3(sin(a),0,cos(a)),Vector3(0.116,0.024,0.034),"ffdc68")
        dash.rotation.y = a
        dash.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
        dash.material_override.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
    resized.connect(place_camera)
    place_camera()

func place_camera():
    camera.size = distance * maxf(1.0, size.y / maxf(size.x,1.0))
    var axis = Vector3(sin(angle)*cos(pitch),sin(pitch),cos(angle)*cos(pitch))
    camera.look_at_from_position(pivot + axis*70.0,pivot,Vector3.UP)

func frame(items):
    var bounds = AABB()
    var first = true
    for data in items:
        var region = footprint(data)
        bounds = region if first else bounds.merge(region)
        first = false
    pivot = bounds.get_center()
    pivot.y -= bounds.size.y * 0.14
    distance = clampf(maxf(maxf(bounds.size.x,bounds.size.z)*0.95,bounds.size.y*1.6)+1.0,2,85)
    angle = 0.57
    pitch = 0.52
    place_camera()

func vector(values):
    return Vector3(values[0],values[1],values[2])

func part_bounds(data):
    var bounds
    for item in data.parts:
        var turn = Basis.from_euler(vector(item.rotation) * PI / 180.0)
        var size = vector(item.size)
        var box = Transform3D(turn,vector(item.position)) * AABB(-size / 2,size)
        bounds = box if bounds == null else bounds.merge(box)
    return bounds

func radius(data):
    if data.kind == "custom":
        var box = part_bounds(data)
        return maxf(0.1,[-box.position.x,-box.position.z,box.end.x,box.end.z].max())
    return {"tree":0.66,"lighthouse":0.96,"island":4.0,"boat":1.05,"pier":1.52}.get(data.kind,0.72)

func height(data):
    return {"tree":2.4,"lighthouse":4.7,"island":0.35,"boat":1.9}.get(data.kind,1.0)

func footprint(data):
    var r = data.scale * radius(data)
    var low = 0.0
    var high = data.scale * height(data)
    if data.kind == "custom":
        var box = part_bounds(data)
        low = data.scale * box.position.y
        high = data.scale * box.end.y
    return AABB(vector(data.position) + Vector3(-r,low,-r),Vector3(r * 2,high - low,r * 2))

func free_spot(items, data):
    # To the right of everything else, so a new object never starts inside another one.
    if items.is_empty():
        return [0,0,0]
    var edge = -INF
    for item in items:
        edge = maxf(edge,footprint(item).end.x)
    return [snappedf(clampf(edge + 0.5 + data.scale * radius(data),-20,20),0.05),0,0]

func part(parent, shape, pos, dimensions, paint, top = 1.0):
    var mesh = MeshInstance3D.new()
    var geometry
    match shape:
        "box":
            geometry = BoxMesh.new()
        "ball":
            geometry = SphereMesh.new()
            geometry.radial_segments = 9
            geometry.rings = 4
            geometry.is_hemisphere = false
            geometry.radius = 0.5
            geometry.height = 1
        "wedge":
            geometry = PrismMesh.new()
        _:
            geometry = CylinderMesh.new()
            geometry.radial_segments = 8 if shape == "cone" else 16
            geometry.bottom_radius = 0.5
            geometry.top_radius = top * 0.5
            geometry.height = 1
    if not materials.has(paint):
        var mat = StandardMaterial3D.new()
        mat.albedo_color = Color(paint)
        mat.roughness = 0.86
        materials[paint] = mat
    mesh.mesh = geometry
    mesh.material_override = materials[paint]
    mesh.position = pos
    mesh.scale = dimensions
    parent.add_child(mesh)
    return mesh

func make(data):
    var n = Node3D.new()
    scene.add_child(n)
    objects[data.id] = n
    var color = data.color
    var cream = "fff1ca"
    var wood = "985233"
    var ink = "29354a"
    match data.kind:
        "island":
            part(n,"round",Vector3(0,-0.65,0),Vector3(7.1,0.75,6.0),"225b70",1.12)
            part(n,"round",Vector3(0,-0.22,0),Vector3(8,0.42,6.7),"eab87b",0.92)
            part(n,"round",Vector3(0,-0.03,0),Vector3(7.35,0.10,6.12),color,0.98)
        "tree":
            part(n,"round",Vector3(0,0.42,0),Vector3(0.21,0.84,0.21),wood)
            for i in 3:
                var w = 1.3-i*0.23
                part(n,"cone",Vector3(0,0.93+i*0.47,0),Vector3(w,1.13,w),Color(color).lightened(i*0.06).to_html(false),0)
        "lighthouse":
            part(n,"round",Vector3(0,0.14,0),Vector3(1.8,0.28,1.8),ink,0.92)
            for i in 5:
                var w = 1.55-i*0.12
                part(n,"round",Vector3(0,0.56+i*0.56,0),Vector3(w,0.56,w),cream if i%2==0 else color,(w-0.12)/w)
            part(n,"box",Vector3(0,0.68,0.73),Vector3(0.42,0.82,0.13),ink)
            part(n,"box",Vector3(0,0.78,0.81),Vector3(0.21,0.21,0.04),"ffbd55")
            part(n,"round",Vector3(0,3.17,0),Vector3(1.65,0.18,1.65),ink)
            part(n,"round",Vector3(0,3.65,0),Vector3(0.99,0.8,0.99),"ffcb51")
            for i in 8:
                var a = i*TAU/8
                part(n,"box",Vector3(cos(a)*0.51,3.65,sin(a)*0.51),Vector3(0.065,0.8,0.065),ink)
                part(n,"box",Vector3(cos(a)*0.77,3.44,sin(a)*0.77),Vector3(0.05,0.38,0.05),ink)
            part(n,"cone",Vector3(0,4.3,0),Vector3(1.62,0.58,1.62),color,0.08)
            part(n,"ball",Vector3(0,4.65,0),Vector3.ONE*0.2,ink)
        "boat":
            part(n,"round",Vector3(0,0.16,0),Vector3(1.45,0.32,0.66),color,1.32)
            part(n,"box",Vector3(0,1.02,0),Vector3(0.06,1.44,0.06),wood)
            part(n,"cone",Vector3(-0.29,1.05,0),Vector3(0.7,1.19,0.14),cream,0).rotation.z = -0.33
            part(n,"cone",Vector3(0.26,0.88,0),Vector3(0.52,0.9,0.12),color,0).rotation.z = 0.32
        "pier":
            for i in 9:
                part(n,"box",Vector3(0,0.05,i*0.32-1.28),Vector3(1.15,0.14,0.30),color)
            for x in [-0.51,0.51]:
                for z in [-1.22,0,1.22]:
                    part(n,"round",Vector3(x,-0.11,z),Vector3(0.14,1,0.14),wood)
        "rock":
            part(n,"ball",Vector3(0,0.25,0),Vector3(1.3,1,1.05),color).rotation.z = 0.26
        "custom":
            for item in data.parts:
                var shape = "ball" if item.shape == "sphere" else item.shape
                var mesh = part(n,shape,vector(item.position),vector(item.size),item.get("color",color),
                    0 if shape == "cone" else 1)
                mesh.rotation_degrees = vector(item.rotation)
            if active == data.id and active_part >= 0 and active_part < n.get_child_count():
                var mesh = n.get_child(active_part)
                mesh.set_meta("plain",mesh.material_override)
                mesh.material_override = mesh.material_override.duplicate()
                mesh.material_override.emission_enabled = true
                mesh.material_override.emission = Color("4a3d10")
        _:
            var kind = "ball" if data.kind == "sphere" else data.kind
            part(n,kind,Vector3.UP*0.5,Vector3.ONE,color,0 if kind=="cone" else 1)
    move_item(data)

func move_item(data):
    var n = objects[data.id]
    n.position = Vector3(data.position[0],data.position[1],data.position[2])
    n.rotation_degrees.y = data.yaw
    n.scale = Vector3.ONE * data.scale
    if active == data.id:
        marker.position = n.position + Vector3.UP * 0.08
        marker.scale = Vector3.ONE * radius(data) * data.scale

func render(items, selected):
    for n in objects.values():
        scene.remove_child(n)
        n.queue_free()
    objects.clear()
    materials.clear()
    sea.visible = items.any(func(x): return x.kind == "island" or x.kind == "boat")
    var level = -0.38 if items.any(func(x): return x.kind == "island") else -0.01
    for item in items:
        if item.kind != "boat":
            level = minf(level,item.position[1] - 0.01)
    sea.position.y = level + 0.38
    active = selected
    marker.visible = active != ""
    for data in items:
        make(data)

func pick(point):
    var origin = camera.project_ray_origin(point)
    var dir = camera.project_ray_normal(point)
    var best = INF
    var hit_id = ""
    for id in objects:
        for mesh in objects[id].get_children():
            var inv = mesh.global_transform.affine_inverse()
            var hit = mesh.get_aabb().intersects_ray(inv * origin, inv.basis * dir)
            if hit != null:
                var dist = origin.distance_squared_to(mesh.global_transform * hit)
                if dist < best:
                    best = dist
                    hit_id = id
                    hit_part = mesh.get_index()
    return hit_id

func plane_point(point):
    # Orthographic drag needs the line even when the near plane starts below ground.
    # Orbit pitch is clamped above zero, so the direction always crosses Y = 0.
    var origin = camera.project_ray_origin(point)
    var direction = camera.project_ray_normal(point)
    var ground = origin - direction * (origin.y / direction.y)
    ground.y = 0.0
    return ground

func _gui_input(event):
    if event is InputEventMouseButton:
        if event.button_index == MOUSE_BUTTON_LEFT:
            if event.pressed:
                drag_id = pick(event.position)
                if drag_id != "":
                    picked.emit(drag_id)
                    if event.double_click:
                        part_picked.emit(hit_part)
                    grab = plane_point(event.position)
            elif grab != null:
                dragged.emit(plane_point(event.position)-grab,true)
                grab = null
        elif event.pressed and event.button_index in [MOUSE_BUTTON_WHEEL_UP,MOUSE_BUTTON_WHEEL_DOWN]:
            distance = clampf(distance * (0.9 if event.button_index == MOUSE_BUTTON_WHEEL_UP else 1.1),1.5,100)
            place_camera()
    elif event is InputEventMouseMotion:
        if grab != null and event.button_mask & MOUSE_BUTTON_MASK_LEFT:
            dragged.emit(plane_point(event.position)-grab,false)
        elif event.button_mask & MOUSE_BUTTON_MASK_RIGHT:
            angle -= event.relative.x*0.009
            pitch = clampf(pitch + event.relative.y*0.007,0.12,1.47)
            place_camera()
    accept_event()
