"""Walk a player over the trusted dock fixture and its faulty variants.

Run only on the bundled fixture. Temporary copies are not a sandbox.
"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from verify import GAME, proposal

OUTCOMES = {"crossed", "fell", "missed", "late"}
SIZE = (b'[sub_resource type="BoxShape3D" id="Collider"]\nsize = Vector3(', b"4, 0.4, 10")
BODY = b'[node name="Dock" type="StaticBody3D" parent="."]'
SHAPE = b'shape = SubResource("Collider")\ndisabled = false'


def swap(scene, old, new):
    if scene.count(old) != 1:
        raise ValueError("Expected the original dock fixture. Check your manual edits.")
    return scene.replace(old, new)


def resize(scene, size):
    return swap(scene, b"".join(SIZE), SIZE[0] + size)


def add_box(scene, name, parent, position, extra=b""):
    return scene + (b'\n[node name="%s" type="CollisionShape3D" parent="%s"]\n'
                    b'position = Vector3(%s)\nshape = SubResource("%s")\n'
                    % (name, parent, position, extra or b"Collider"))


def fixtures(source):
    """Map each name to a scene and the outcome expected in lanes x = -1.5, 0, 1.5."""
    fixed = proposal(source)
    pads = resize(fixed, b"0.2, 0.4, 0.2")
    for name, z in ((b"Near", b"4"), (b"Far", b"-4")):
        pads = add_box(pads, name, b"Dock", b"0, 0, " + z)
    # A second body just above the water catches the player under a broken dock.
    decoy = add_box(source + b'\n[node name="Decoy" type="StaticBody3D" parent="."]\n',
                    b"Shape", b"Decoy", b"0, -0.8, 0")
    wall = swap(fixed, b'[sub_resource type="PlaneMesh"',
                b'[sub_resource type="BoxShape3D" id="Wall"]\nsize = Vector3(4, 3, 0.2)\n\n'
                b'[sub_resource type="PlaneMesh"')
    return {
        "correct fix": (fixed, ("crossed",) * 3),
        "original, collider disabled": (source, ("fell",) * 3),
        "wrong collision layer": (swap(fixed, BODY, BODY + b"\ncollision_layer = 2"),
                                  ("fell",) * 3),
        "three small pads": (pads, ("fell",) * 3),
        "10 cm strip": (resize(fixed, b"0.1, 0.4, 10"), ("fell", "crossed", "fell")),
        "collider shifted 1.9 m": (swap(fixed, SHAPE, SHAPE + b"\nposition = Vector3(1.9, 0, 0)"),
                                   ("fell", "crossed", "crossed")),
        "caught by another body": (decoy, ("missed",) * 3),
        "wall across the deck": (add_box(wall, b"Barrier", b"Dock", b"0, 1.5, 0", b"Wall"),
                                 ("late",) * 3),
    }


def parse(log, returncode):
    """Return the lane outcomes. Raise unless the evidence is complete and consistent."""
    lines = [line.split()[1:] for line in log.splitlines() if line.startswith("WALK ")]
    if "ERROR:" in log or len(lines) != 1 or len(lines[0]) != 3 or set(lines[0]) - OUTCOMES:
        raise RuntimeError("Missing walk evidence or engine error\n" + log.strip())
    outcomes = tuple(lines[0])
    if returncode != (0 if outcomes == ("crossed",) * 3 else 1):
        raise RuntimeError(f"Exit code {returncode} contradicts {outcomes}")
    return outcomes


def walk(scene):
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for name in ("project.godot", "walk.gd"):
            shutil.copyfile(GAME / name, folder / name)
        (folder / "dock.tscn").write_bytes(scene)
        # A fixed frame rate gives one physics step per frame, independent of machine speed.
        result = subprocess.run([os.getenv("GODOT", "godot"), "--headless", "--fixed-fps", "60",
                                 "--path", str(folder), "--script", "res://walk.gd"],
                                capture_output=True, encoding="utf-8", errors="replace",
                                timeout=30)
    return parse(result.stdout + result.stderr, result.returncode)


def main():
    source = (GAME / "dock.tscn").read_bytes()
    wrong = 0
    for name, (scene, expected) in fixtures(source).items():
        actual = walk(scene)
        wrong += actual != expected
        print(f"{'ok ' if actual == expected else 'BAD'} | {name:<28} | {' '.join(actual)}"
              + ("" if actual == expected else f" | expected {' '.join(expected)}"))
    if source != (GAME / "dock.tscn").read_bytes():
        raise RuntimeError("Source changed during run")
    if wrong:
        print(f"FAIL | {wrong} unexpected | source unchanged")
        return 1
    print("PASS | fix crosses, every faulty dock detected | source unchanged")
    return 0


if __name__ == "__main__":
    sys.exit(main())
