"""Test the editor panel in real Godot, inside a temporary copy of the project."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import shutil
import sys
import tempfile

import engine
from verify import ROOT


def copy(folder):
    """Copy AETHER without editor caches, saved reports or earlier trust."""
    folder.mkdir()
    for file in ROOT.glob("*.py"):
        shutil.copyfile(file, folder / file.name)
    shutil.copytree(ROOT / "examples", folder / "examples")
    shutil.copytree(ROOT / "game", folder / "game", ignore=shutil.ignore_patterns(".godot"))
    return folder / "game"


def behaviour(folder):
    game = copy(folder)
    shutil.copyfile(ROOT / "panel_test.gd", game / "panel_test.gd")
    log, code = engine.run(game, "--script", "res://panel_test.gd", timeout=120)
    # The final case starts a missing program on purpose, so only script errors count.
    score = re.findall(r"^PANEL (\d+)/(\d+)$", log, re.MULTILINE)
    good = code == 0 and len(score) == 1 and score[0][0] == score[0][1] and "SCRIPT ERROR" not in log
    return good, log


def loads(folder):
    """Open the real editor. The added script proves that the dock was created."""
    game = copy(folder)
    before = (game / "dock.tscn").read_bytes()
    plugin = game / "addons" / "aether_review" / "plugin.gd"
    text = plugin.read_text(encoding="utf-8")
    plugin.write_text(text.replace("    add_dock(dock)\n", "    add_dock(dock)\n"
                                   "    print(\"DOCK ADDED \", dock.is_inside_tree())\n"),
                      encoding="utf-8", newline="\n")
    log, code = engine.run(game, "--editor", "--quit-after", "60", timeout=120)
    good = (code == 0 and "DOCK ADDED true" in log and "ERROR" not in log
            and before == (game / "dock.tscn").read_bytes())
    return good, log


def main():
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor() as pool:
        jobs = {"panel behaviour": pool.submit(behaviour, Path(tmp) / "a"),
                "editor loads the panel": pool.submit(loads, Path(tmp) / "b")}
        results = {name: job.result() for name, job in jobs.items()}
    for name, (good, log) in results.items():
        print(f"{'ok ' if good else 'BAD'} | {name}")
        if not good:
            print(log.strip())
    if not all(good for good, _ in results.values()):
        print("FAIL | panel")
        return 1
    print("PASS | panel is read-only and labels every result")
    return 0


if __name__ == "__main__":
    sys.exit(main())
