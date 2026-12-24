"""Exercise an external Godot resave on a trusted, disposable two-scene project."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import engine
from verify import ROOT

RESAVE = '''extends SceneTree

func _initialize():
    var scene = load("res://dock.tscn")
    var lab = scene.instantiate()
    lab.get_node("Dock").name = "Pier"
    lab.get_node("Boat").free()
    var saved = PackedScene.new()
    var error = saved.pack(lab)
    if error == OK:
        error = ResourceSaver.save(saved, "res://dock.tscn")
    lab.free()
    quit(error)
'''


def query(folder, name):
    result = subprocess.run([sys.executable, "-B", "scene_index.py", name], cwd=folder,
                            capture_output=True, text=True, timeout=30)
    if result.returncode:
        raise RuntimeError(result.stderr)
    return json.loads(result.stdout)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        game = folder / "game"
        game.mkdir()
        for name in ("scene_index.py", "engine.py", "verify.py", "project.py", "proposals.py"):
            (folder / name).write_bytes((ROOT / name).read_bytes())
        (game / "project.godot").write_text("config_version=5\n")
        (game / "resave.gd").write_text(RESAVE)
        (game / "boat.tscn").write_text('[gd_scene format=3]\n[node name="Boat" type="Node3D"]\n')
        dock = game / "dock.tscn"
        dock.write_text('[gd_scene format=3]\n'
                        '[ext_resource type="PackedScene" path="res://boat.tscn" id="1"]\n'
                        '[node name="Lab" type="Node3D"]\n'
                        '[node name="Dock" type="StaticBody3D" parent="."]\n'
                        '[node name="Boat" parent="." instance=ExtResource("1")]\n')
        before = query(folder, "game/dock.tscn")
        if (before["dependencies"] != ["game/boat.tscn"]
                or query(folder, "game/boat.tscn")["dependents"] != ["game/dock.tscn"]):
            raise RuntimeError("Missing original sub-scene relation")
        log, code = engine.run(game, "--script", "res://resave.gd")
        if code or "ERROR:" in log:
            raise RuntimeError(log)
        saved = dock.read_bytes()
        after = query(folder, "game/dock.tscn")
        if (after["sha256"] == before["sha256"] or after["dependencies"] or after["bindings"]
                or {node["path"] for node in after["nodes"]} != {".", "Pier"}
                or query(folder, "game/boat.tscn")["dependents"] or dock.read_bytes() != saved):
            raise RuntimeError("Stale index or modified scene after resave")
        print("PASS | Godot resave replaced node paths and removed both directions of the dependency")


if __name__ == "__main__":
    main()
