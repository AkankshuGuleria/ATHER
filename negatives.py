"""Prove that the dock check rejects faulty docks and accepts healthy ones.

Run only on the bundled fixture. Temporary copies are not a sandbox.
"""
import contextlib
import io
from pathlib import Path
import shutil
import sys
import tempfile

import verify
from walk import BODY, add_box, fixtures, resize, swap


def table(source):
    """Map each name to a scene and the number of stations that should pass."""
    walks = {name: scene for name, (scene, _) in fixtures(source).items()}
    fixed = walks["correct fix"]

    def second_body(scene, position):
        return add_box(scene + b'\n[node name="Decoy" type="StaticBody3D" parent="."]\n',
                       b"Shape", b"Decoy", position)

    def moved(position):
        return swap(fixed, BODY, BODY + b"\nposition = Vector3(%s)" % position)

    return {
        "correct fix": (fixed, 3),
        "healthy dock above another body": (second_body(fixed, b"0, -0.8, 0"), 3),
        "original, collider disabled": (source, 0),
        "wrong collision layer": (walks["wrong collision layer"], 0),
        "three small pads": (walks["three small pads"], 0),
        "10 cm strip": (walks["10 cm strip"], 0),
        "collider shifted 1.9 m": (walks["collider shifted 1.9 m"], 0),
        "another body below": (walks["caught by another body"], 0),
        "another body in the dock's place": (second_body(source, b"0, 0, 0"), 0),
        "whole dock moved 0.5 m sideways": (moved(b"0.5, 0, 0"), 0),
        "whole dock moved 0.5 m along": (moved(b"0, 0, 0.5"), 1),
        "whole dock raised 5 cm": (moved(b"0, 0.05, 0"), 0),
        "collider 1 m too short": (resize(fixed, b"4, 0.4, 9"), 1),
        "collider wider than the deck": (resize(fixed, b"5, 0.4, 10"), 0),
        # Rays point down, so they cannot see this fault. walk.py reports it as late.
        "wall across the deck (walk.py only)": (walks["wall across the deck"], 3),
    }


def stations(scene):
    """Return how many stations pass, judged by the same code as verify.py."""
    record = verify.new_record()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for name in ("project.godot", "check.gd"):
            shutil.copyfile(verify.GAME / name, folder / name)
        (folder / "dock.tscn").write_bytes(scene)
        with contextlib.redirect_stdout(io.StringIO()):
            try:
                verify.test(folder, "candidate", record)
            except RuntimeError:
                # An engine error is not evidence that the fault was detected.
                if record["reason"] != "candidate_mismatch":
                    raise
    return record["checks"][0]["hits"]


def main():
    source = (verify.GAME / "dock.tscn").read_bytes()
    wrong = 0
    for name, (scene, expected) in table(source).items():
        actual = stations(scene)
        wrong += actual != expected
        print(f"{'ok ' if actual == expected else 'BAD'} | {name:<35} | {actual}/3"
              + ("" if actual == expected else f" | expected {expected}/3"))
    if source != (verify.GAME / "dock.tscn").read_bytes():
        raise RuntimeError("Source changed during run")
    if wrong:
        print(f"FAIL | {wrong} unexpected | source unchanged")
        return 1
    print("PASS | every dock judged as expected | source unchanged")
    return 0


if __name__ == "__main__":
    sys.exit(main())
