"""Export the trusted dock fixture and prove the route in a standalone native release."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import engine
import export_template
import proposals
import verify
import walk

TRIALS = 10
CROSSED = ("crossed",) * 3
FELL = ("fell",) * 3
PRESET = """[preset.0]
name="AETHER"
platform="{platform}"
runnable=true
export_filter="all_resources"
include_filter=""
exclude_filter=""
export_path=""
script_export_mode=2

[preset.0.options]
custom_template/release={template}
binary_format/architecture="x86_64"
binary_format/embed_pck=false
application/modify_resources=false
debug/export_console_wrapper=0
"""


def inputs():
    files = {name: (verify.GAME / name).read_bytes()
             for name in ("project.godot", "dock.tscn", "dock_route.gd", "walk.gd")}
    files["export_probe.gd"] = (verify.ROOT / "export_probe.gd").read_bytes()
    return files


def stage(folder, files, scene, template):
    """Copy only fixture resources. Replace the editor plugin with the smoke-test autoload."""
    config = files["project.godot"].decode().replace("\r\n", "\n")
    plugin = '[editor_plugins]\n\nenabled=PackedStringArray("res://addons/aether_review/plugin.cfg")'
    if config.count(plugin) != 1 or 'run/main_scene="res://dock.tscn"' not in config:
        raise ValueError("Expected the original dock project settings")
    config = config.replace(plugin, '[autoload]\n\nExportProbe="*res://export_probe.gd"')
    (folder / "project.godot").write_text(config, encoding="utf-8", newline="\n")
    (folder / "dock.tscn").write_bytes(scene)
    for name in ("dock_route.gd", "export_probe.gd"):
        (folder / name).write_bytes(files[name])
    preset = PRESET.format(platform="Windows Desktop" if sys.platform == "win32" else "Linux",
                           template=json.dumps(template.as_posix(), ensure_ascii=False))
    (folder / "export_presets.cfg").write_text(preset, encoding="utf-8", newline="\n")


def build(destination, files, scene, template):
    name = "dock.exe" if sys.platform == "win32" else "dock.x86_64"
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        source = folder / "project"
        source.mkdir()
        stage(source, files, scene, template)
        output = folder / name
        log, code = engine.run(source, "--export-release", "AETHER", output.as_posix(), timeout=120)
        if code or "ERROR:" in log:
            raise RuntimeError(f"Godot export failed ({code})\n{log[-1800:]}")
        for item in (output, output.with_suffix(".pck")):
            if not item.is_file() or not item.stat().st_size:
                raise RuntimeError(f"Export missing {item.name}")
            shutil.copyfile(item, destination / item.name)
    # The export workspace and its editor cache are gone before the first launch.
    binary = destination / name
    binary.chmod(0o755)
    return binary


def trials(record, kind, expected, count, launch):
    for number in range(1, count + 1):
        row = {"kind": kind, "trial": number, "outcome": "error"}
        record["trials"].append(row)
        lanes = walk.parse(*launch())
        row.update(lanes=list(lanes), outcome="passed" if lanes == expected else "failed")
        print(f"{kind} {number}/{count} | {' '.join(lanes)}", flush=True)
        if lanes != expected:
            raise RuntimeError(f"{kind} trial {number} did not match expected lanes")


def run(record):
    with tempfile.TemporaryDirectory() as tmp:
        template = export_template.verified(Path(tmp))
        check(record, template)


def check(record, template):
    files = inputs()
    original = files["dock.tscn"]
    fixed = verify.proposal(original)
    record["template"] = template.name
    record["source_sha256"] = hashlib.sha256(original).hexdigest()
    record["candidate_sha256"] = hashlib.sha256(fixed).hexdigest()
    try:
        with verify.isolated(fixed, "walk.gd") as folder:
            trials(record, "editor", CROSSED, TRIALS,
                   lambda: engine.review_check(folder, "walk.gd", proposals.DEFAULT_CHECKS))
        for kind, scene, expected, count in (("disabled_release", original, FELL, 1),
                                             ("release", fixed, CROSSED, TRIALS)):
            with tempfile.TemporaryDirectory() as tmp:
                binary = build(Path(tmp), files, scene, template)
                trials(record, kind, expected, count, lambda: engine.run_release(binary))
    finally:
        record["source_unchanged"] = inputs() == files
    if not record["source_unchanged"]:
        raise RuntimeError("Export inputs changed during verification")
    record["status"] = "passed"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", help="new JSON file inside local-results")
    args = parser.parse_args(argv)
    if args.report is not None:
        try:
            verify.report_path(args.report)
        except (OSError, ValueError) as error:
            parser.error(str(error))
    record = {"schema": 1, "task": "export", "platform": sys.platform, "status": "error",
              "started_utc": datetime.now(timezone.utc).isoformat(), "trials": [],
              "source_unchanged": None}
    try:
        run(record)
    except (RuntimeError, ValueError, OSError, subprocess.TimeoutExpired) as error:
        record.update(status="error", reason=type(error).__name__)
        if any(row["outcome"] == "failed" for row in record["trials"]):
            record["status"] = "failed"
        print(f"FAIL | {error}", file=sys.stderr)
    if args.report is not None:
        verify.save(record, args.report)
    if record["status"] != "passed":
        return 1
    print("PASS | disabled release fell | 10 editor and 10 release crossings | source unchanged")
    return 0


if __name__ == "__main__":
    sys.exit(main())
