"""Run only on the trusted bundled fixture. Temporary copies are not a sandbox."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import difflib
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

import engine

ROOT = Path(__file__).resolve().parent
GAME = ROOT / "game"
RESULTS = ROOT / "local-results"
EXPECTED = {"baseline": 0, "candidate": 3}


def proposal(source):
    old = b'parent="Dock"]\nshape = SubResource("Collider")\ndisabled = true'
    if source.count(old) != 1 or source.count(b'disabled = true') != 1:
        raise ValueError("Expected the original dock fixture. Check your manual edits.")
    return source.replace(old, old[:-4] + b"false")


def new_record():
    """Start as an error so that only a completed run can become passed."""
    return {"schema": 1, "task": "dock",
            "started_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "engine": None, "fixture": "game/dock.tscn",
            "source_hash": None, "candidate_hash": None, "source_unchanged": None,
            "checks": [], "status": "error", "reason": "runner_error"}


def report_path(text):
    """Return a new .json path below local-results. Raise ValueError for anything else."""
    path = Path(text)
    if not re.fullmatch(r"\w[\w.-]*\.json", path.name):
        raise ValueError("report name must be a plain .json file name")
    # Resolving first means a link that leads outside, even local-results itself, is refused.
    folder = path.parent.resolve()
    if folder != RESULTS and RESULTS not in folder.parents:
        raise ValueError("report must be inside local-results")
    if folder != RESULTS and not folder.is_dir():
        raise ValueError("report folder does not exist")
    target = folder / path.name
    if os.path.lexists(target):
        raise ValueError("report already exists")
    if target.resolve() != target:
        raise ValueError("report name is reserved")
    return target


def save(record, text, indent=2):
    # Check again because the folder may have changed while the engine ran.
    target = report_path(text)
    data = (json.dumps(record, indent=indent) + "\n").encode()
    RESULTS.mkdir(exist_ok=True)
    with open(target, "xb") as file:
        file.write(data)


@contextmanager
def isolated(scene, script):
    """Yield a copy that holds only this scene and one check. It has no other project files."""
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        files = ["project.godot", script]
        if script == "walk.gd":
            files.append("dock_route.gd")
        for name in files:
            shutil.copyfile(GAME / name, folder / name)
        (folder / "dock.tscn").write_bytes(scene)
        yield folder


def parse(log, code):
    """Return the passing stations. Raise unless the evidence is complete and consistent."""
    hits = re.findall(r"^DOCK ([0-3])/3$", log, re.MULTILINE)
    if "ERROR:" in log or len(hits) != 1 or code != (0 if hits[0] == "3" else 1):
        raise RuntimeError("Unexpected physics result or engine error")
    return int(hits[0])


def test(folder, stage, record):
    check = {"stage": stage, "hits": None, "exit": None}
    record["checks"].append(check)
    try:
        log, code = engine.check(folder, "check.gd")
    except subprocess.TimeoutExpired:
        record["reason"] = "engine_timeout"
        raise
    except OSError:
        record["reason"] = "engine_unavailable"
        raise
    except engine.LoadFailed:
        record["reason"] = "engine_error"
        raise
    print(log.strip())
    check["exit"] = code
    version = re.search(r"^Godot Engine v([\w.]+)", log, re.MULTILINE)
    if version:
        record["engine"] = version[1]
    try:
        check["hits"] = parse(log, code)
    except RuntimeError:
        record["reason"] = "engine_error"
        raise
    if check["hits"] != EXPECTED[stage]:
        record.update(status="failed", reason=f"{stage}_mismatch")
        raise RuntimeError("Unexpected physics result or engine error")


def run(record):
    source = (GAME / "dock.tscn").read_bytes()
    record["source_hash"] = hashlib.sha256(source).hexdigest()
    try:
        candidate = proposal(source)
    except ValueError:
        record["reason"] = "unexpected_fixture"
        raise
    record["candidate_hash"] = hashlib.sha256(candidate).hexdigest()
    try:
        with isolated(source, "check.gd") as folder:
            test(folder, "baseline", record)
        print("".join(difflib.unified_diff(source.decode().splitlines(True),
                        candidate.decode().splitlines(True), "baseline", "candidate")))
        with isolated(candidate, "check.gd") as folder:
            test(folder, "candidate", record)
    finally:
        record["source_unchanged"] = source == (GAME / "dock.tscn").read_bytes()
    if not record["source_unchanged"]:
        record.update(status="failed", reason="source_changed")
        raise RuntimeError("Source changed during run")
    record.update(status="passed", reason=None)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Verify the bundled dock repair.")
    parser.add_argument("--report", metavar="PATH",
                        help="write a new JSON record below local-results")
    args = parser.parse_args(argv)
    if args.report is not None:
        try:
            report_path(args.report)
        except (OSError, ValueError) as error:
            parser.error(str(error))
    record = new_record()
    try:
        run(record)
    finally:
        if args.report is not None:
            save(record, args.report)
    print("PASS | candidate verified | source unchanged")


if __name__ == "__main__":
    # Engine text may contain characters that the console cannot show.
    sys.stdout.reconfigure(errors="backslashreplace")
    main()
