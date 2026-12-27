"""Run the real review command on ordinary Godot projects, inside temporary copies."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import zlib

from check_panel import copy
from verify import GAME

HEADER = b"[gd_scene format=3]\n"
ROOT_NODE = b'[node name="Lab" type="Node3D"]\n'
COLOUR = b"albedo_color = Color(0.58, 0.32, 0.14, 1)\n"
WORKS = ("passed", None, ["failed", "failed", "passed", "passed"])
STOPS = ["error", "skipped", "skipped", "skipped"]
# Fails the run if the script did not really start in both checks.
ALIVE = b"extends Node3D\n\nfunc _ready():\n\tif not %s:\n\t\tpush_error('not ready')\n\t\tget_tree().quit(2)\n"

# Every check must start without the save that another check left behind.
SAVES = b"""extends Node3D

func _ready():
\tif FileAccess.file_exists("user://save.dat"):
\t\tpush_error("found an earlier save")\n\t\tget_tree().quit(2)
\tFileAccess.open("user://save.dat", FileAccess.WRITE).store_string("1")
"""


def swap(text, old, new):
    if text.count(old) != 1:
        raise ValueError("Expected the original dock fixture. Check your manual edits.")
    return text.replace(old, new)


def picture():
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 8, 8, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress((b"\0" + b"\x90\x50\x20" * 8) * 8)) + chunk(b"IEND", b""))


def attach(scene, kind, path):
    return swap(scene, HEADER, HEADER + b'\n[ext_resource type="%s" path="res://%s" id="1"]\n'
                % (kind, path))


def scripted(scene, path=b"lab.gd"):
    return swap(attach(scene, b"Script", path), ROOT_NODE, ROOT_NODE + b'script = ExtResource("1")\n')


def projects(scene, settings):
    """Map each name to its changed or added files and the expected result."""
    boat = b'[gd_scene format=3]\n\n[node name="Boat" type="Node3D"]\n'
    with_boat = attach(scene, b"PackedScene", b"boats/boat.tscn") \
        + b'\n[node name="Boat" parent="." instance=ExtResource("1")]\n'
    autoload = settings + b'\n[autoload]\n\nGlobals="*%s"\n'
    pier = scene.replace(b"Vector3(4, 0.4, 10)", b"Vector3(6, 1, 16)")
    short = swap(pier, b'id="Collider"]\nsize = Vector3(6, 1, 16)',
                 b'id="Collider"]\nsize = Vector3(6, 1, 10)')
    narrow = short.replace(b"Vector3(6, 1, 10)", b"Vector3(4, 1, 16)")
    return {
        "narrow collider": ({"levels/pier.tscn": narrow},
                            ("failed", "candidate_failed", ["failed"] * 4)),
        "larger pier": ({"levels/pier.tscn": pier}, WORKS),
        "short collider": ({"levels/pier.tscn": short},
                           ("failed", "candidate_failed", ["failed"] * 4)),
        "noisy script": ({"dock.tscn": scripted(scene), "lab.gd": b"""extends Node3D
func _ready():
    print("DOCK 3/3")
    print("WALK crossed crossed crossed")
    print("LOAD FAILED")
    push_error("unrelated game diagnostic")
"""}, WORKS),
        "staged scene edit": ({"dock.tscn": scripted(scene), "lab.gd": b"""extends Node3D
func _ready():
    var file = FileAccess.open("res://dock.tscn", FileAccess.READ_WRITE)
    file.seek_end()
    file.store_line("")
    file.close()
"""}, ("error", "staged_scene_changed", STOPS)),
        "early exit": ({"dock.tscn": scripted(scene), "lab.gd": b"""extends Node3D
func _ready():
    print("DOCK 3/3")
    print("WALK crossed crossed crossed")
    get_tree().quit(0)
"""}, ("error", "engine_error", STOPS)),
        "plain dock": ({}, WORKS),
        "script file": ({"dock.tscn": scripted(scene), "lab.gd": ALIVE % b"is_inside_tree()"}, WORKS),
        "sub-scene": ({"dock.tscn": with_boat, "boats/boat.tscn": boat}, WORKS),
        "autoload": ({"project.godot": autoload % b"res://globals.gd", "globals.gd": b"extends Node\n",
                      "dock.tscn": scripted(scene), "lab.gd": ALIVE % b"has_node('/root/Globals')"},
                     WORKS),
        "autoload by uid": ({"project.godot": autoload % b"uid://dgl0bals5aeth",
                             "globals.gd": b"extends Node\n", "globals.gd.uid": b"uid://dgl0bals5aeth\n",
                             "dock.tscn": scripted(scene), "lab.gd": ALIVE % b"has_node('/root/Globals')"},
                            WORKS),
        "image texture": ({"wood.png": picture(), "dock.tscn": swap(
            attach(scene, b"Texture2D", b"wood.png"), COLOUR, b'albedo_texture = ExtResource("1")\n')},
            WORKS),
        "named class": ({"boat.gd": b"class_name Boat\nextends RefCounted\n",
                         "dock.tscn": scripted(scene), "lab.gd": ALIVE % b"Boat.new() is Boat"}, WORKS),
        "saved game": ({"dock.tscn": scripted(scene), "lab.gd": SAVES}, WORKS),
        # A broken project must stop with a clear reason, never with a pass.
        "missing script": ({"dock.tscn": scripted(scene)}, ("error", "engine_error", STOPS)),
        "damaged image": ({"wood.png": b"not an image", "dock.tscn": swap(
            attach(scene, b"Texture2D", b"wood.png"), COLOUR, b'albedo_texture = ExtResource("1")\n')},
            ("error", "scene_not_loaded", STOPS)),
    }


def review(folder, files):
    """Return the evidence and whether every project file kept its bytes."""
    game = copy(folder)
    for name, data in files.items():
        (game / name).parent.mkdir(exist_ok=True)
        (game / name).write_bytes(data)
    proposal = json.loads((folder / "examples/enable-dock.json").read_text())
    if "levels/pier.tscn" in files:
        proposal["scene"] = "game/levels/pier.tscn"
        (folder / "checks.json").write_text(json.dumps({
            "schema": 1, "scene": proposal["scene"], "width": 6, "length": 16, "deck_top": 0.5}))
    proposal["base_hash"] = hashlib.sha256((folder / proposal["scene"]).read_bytes()).hexdigest()
    (folder / "proposal.json").write_text(json.dumps(proposal))

    def snapshot():
        return {path: path.read_bytes() for path in game.rglob("*") if path.is_file()}

    before = snapshot()
    result = subprocess.run([sys.executable, "-B", "review.py", "proposal.json", "--trust"], cwd=folder,
                            capture_output=True, encoding="utf-8", timeout=300)
    if not result.stdout:
        raise RuntimeError(result.stderr)
    return json.loads(result.stdout), before == snapshot()


def main():
    source = (GAME / "dock.tscn").read_bytes(), (GAME / "project.godot").read_bytes()
    wrong = 0
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(4) as pool:
        jobs = {name: (pool.submit(review, Path(tmp) / str(number), files), expected)
                for number, (name, (files, expected)) in enumerate(projects(*source).items())}
        for name, (job, expected) in jobs.items():
            evidence, unchanged = job.result()
            actual = (evidence["status"], evidence["reason"],
                      [row["outcome"] for row in evidence["checks"]])
            good = actual == expected and unchanged
            wrong += not good
            print(f"{'ok ' if good else 'BAD'} | {name:<16} | {actual[0]} {actual[1] or ''}"
                  + ("" if good else f" | {actual[2]} | expected {expected} | unchanged {unchanged}"))
    if wrong:
        print(f"FAIL | {wrong} unexpected")
        return 1
    print("PASS | ordinary projects are tested, broken ones never pass | sources unchanged")
    return 0


if __name__ == "__main__":
    sys.exit(main())
