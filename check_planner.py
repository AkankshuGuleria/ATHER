"""Compare a manual fixture with both offline planners in temporary project copies."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from check_panel import copy
from verify import proposal


def run(folder, *args):
    command = [sys.executable, "-B", "review.py", *args, "--trust"]
    result = subprocess.run(command, cwd=folder, capture_output=True, text=True, timeout=180)
    if not result.stdout:
        raise RuntimeError(result.stderr)
    evidence = json.loads(result.stdout)
    if result.returncode != int(evidence["status"] != "passed"):
        raise RuntimeError("Exit status disagrees with evidence")
    return evidence


def main():
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "lab"
        game = copy(folder)
        dock = game / "dock.tscn"
        source = dock.read_bytes()
        manual = run(folder, "examples/enable-dock.json")
        if (manual["status"] != "passed" or manual["source_unchanged"] is not True
                or [c["outcome"] for c in manual["checks"]] != ["failed", "failed", "passed", "passed"]):
            raise RuntimeError("Unexpected fixture evidence")
        fields = ("scene", "node", "op", "enabled", "base_hash", "candidate_hash", "diff",
                  "geometry", "source_unchanged", "checks", "status", "reason")
        for name in ("rule", "mock"):
            planned = run(folder, "--planner", name)
            if (planned["planner"] != name or not planned["rationale"] or dock.read_bytes() != source
                    or any(planned[key] != manual[key] for key in fields)):
                raise RuntimeError(f"{name} disagrees with the manual fixture")
            print(f"ok | {name} matched the fixture diff and all four Godot results")

        (folder / "local-trust.json").unlink()
        ambiguous = source + b'[node name="Dock" type="StaticBody3D" parent="."]\n'
        for saved, reason in ((proposal(source), "planner_abstained"), (ambiguous, "index_unavailable")):
            dock.write_bytes(saved)
            for name in ("rule", "mock"):
                result = run(folder, "--planner", name)
                if (result["status"] != "rejected" or result["reason"] != reason
                        or any(row["outcome"] != "skipped" for row in result["checks"])
                        or (folder / "local-trust.json").exists() or dock.read_bytes() != saved):
                    raise RuntimeError(f"{name} did not stop safely on {reason}")
        print("PASS | both planners matched the fixture and stopped on healthy and ambiguous scenes")


if __name__ == "__main__":
    main()
