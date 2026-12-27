"""Build clean study packets and rehearse fixture outcomes. Never conduct a session."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

import verify
import walk

STUDY = verify.ROOT / "study"
CASES = ("Harbor", "Inlet")
RUNNER = ("engine.py", "project.py", "proposals.py", "review.py", "verify.py", "walk.py")
PROJECT = ("project.godot", "check.gd", "walk.gd", "dock_route.gd", "addons/aether_review/plugin.cfg",
           "addons/aether_review/plugin.gd", "addons/aether_review/panel.gd")
IDS = tuple(f"P{i:02d}" for i in range(1, 6))


def order(index):
    return CASES if index % 2 == 0 else CASES[::-1]


def participant():
    """Use an allowlist so caches, earlier trust, study records and secrets never enter the ZIP."""
    contents = {name: (STUDY / "participant" / name).read_bytes()
                for name in ("START.md", "TASKS.md", "FEEDBACK.md", "integrity.py")}
    original = (verify.GAME / "dock.tscn").read_bytes()
    wall, _ = walk.fixtures(original)["wall across the deck"]
    inlet = walk.swap(wall, b"disabled = false", b"disabled = true")
    references = {}
    for case, scene in zip(CASES, (original, inlet)):
        for name in RUNNER:
            contents[f"{case}/{name}"] = (verify.ROOT / name).read_bytes()
        for name in PROJECT:
            contents[f"{case}/game/{name}"] = (verify.GAME / name).read_bytes()
        contents[f"{case}/game/dock.tscn"] = scene
        references[case] = hashlib.sha256(scene).hexdigest()
        example = json.loads((verify.ROOT / "examples/enable-dock.json").read_bytes())
        example["base_hash"] = references[case]
        contents[f"{case}/examples/enable-dock.json"] = (json.dumps(example, indent=2) + "\n").encode()
    contents["references.json"] = json.dumps(references, indent=2).encode()
    return contents


def table(header, rows):
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(header.split())
    writer.writerows(rows)
    return buffer.getvalue().encode()


def facilitator():
    files = {name: (STUDY / "facilitator" / name).read_bytes()
             for name in ("PROTOCOL.md", "OBSERVATION.md", "timer.html")}
    rows = []
    for i, code in enumerate(IDS):
        sequence = order(i)
        files[f"sheets/{code}.md"] = files["OBSERVATION.md"].replace(
            b"ID ____", f"ID {code}".encode()).replace(b"ORDER ____", " then ".join(sequence).encode())
        for position, case in enumerate(sequence, 1):
            rows.append([code, position, case] + [""] * 18)
    files["results.csv"] = table(
        "id position case status purpose diagnosis proposal evidence decision justified trust preservation "
        "independent_check cleared unassisted seconds_to_preview seconds_to_evidence seconds_to_decision "
        "total_seconds assistance notes", rows)
    files["events.csv"] = table("id case elapsed_s task category observation recovery help severity", [])
    files["feedback.csv"] = table(
        "id purpose diagnosis proposal evidence confidence preservation independence comments",
        [[code] + [""] * 8 for code in IDS])
    files["summary.csv"] = table(
        "completed_sessions unassisted_both incorrect_recommendations writes unsafe_actions "
        "unresolved_safety_issues median_harbor_s median_inlet_s exclusions decision", [])
    return files


def archive(path, files):
    with zipfile.ZipFile(path, "x") as z:
        for name, data in sorted(files.items()):
            z.writestr(zipfile.ZipInfo(name), data, compress_type=zipfile.ZIP_DEFLATED)


def rehearse(packet):
    """Exercise the generated files only in a disposable extraction."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        with zipfile.ZipFile(packet) as z:
            z.extractall(root)
        for case in CASES:
            folder = root / case
            command = [sys.executable, "-B", "review.py", "examples/enable-dock.json"]
            for trusted in (False, True):
                proc = subprocess.run(command + (["--trust"] if trusted else []), cwd=folder,
                                      capture_output=True, text=True, timeout=240)
                result = json.loads(proc.stdout)
                if not trusted:
                    if (result["reason"] != "untrusted_project" or proc.returncode != 1
                            or any(row["outcome"] != "skipped" for row in result["checks"])):
                        raise RuntimeError(f"Bad trust preview in {case}")
                    continue
                expected = "passed" if case == "Harbor" else "failed"
                details = [row["detail"] for row in result["checks"]]
                lanes = "crossed crossed crossed" if case == "Harbor" else "late late late"
                print(case, result["status"], details, flush=True)
                if (result["status"] != expected or result["source_unchanged"] is not True
                        or proc.returncode != int(expected == "failed")
                        or details != ["0 of 3 stations", "fell fell fell", "3 of 3 stations", lanes]):
                    raise RuntimeError(f"Unexpected evidence in {case}")
        subprocess.run([sys.executable, "-B", "integrity.py"], cwd=root, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rehearse", action="store_true", help="verify both examples on temporary copies")
    args = parser.parse_args()
    verify.RESULTS.mkdir(exist_ok=True)
    if verify.RESULTS.resolve() != verify.RESULTS:
        raise ValueError("Linked results folder")
    path = Path(tempfile.mkdtemp(prefix="study-", dir=verify.RESULTS))
    print(path, flush=True)
    packet = path / "participant.zip"
    archive(packet, participant())
    if args.rehearse:
        rehearse(packet)
    files = facilitator()
    files["participant.sha256"] = (hashlib.sha256(packet.read_bytes()).hexdigest() + "  participant.zip\n").encode()
    archive(path / "facilitator.zip", files)
    print("Prepared blank packets. No participant observations collected.")


if __name__ == "__main__":
    main()
