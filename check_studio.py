"""Exercise the studio panels in disposable projects without models or a GPU."""
from pathlib import Path
import shutil
import tempfile

import check_panel
import engine
import project
import verify


def run():
    for name, marker in (("studio_test.gd", "STUDIO TEST 0"), ("code_panel_test.gd", "CODE PANEL OK"),
                         ("scene_saver_test.gd", "SAVER TEST 0"),
                         ("playtest_test.gd", "PLAYTEST TEST 0")):
        with tempfile.TemporaryDirectory() as tmp:
            game = check_panel.copy(Path(tmp) / "studio")
            shutil.copyfile(verify.ROOT / name, game / name)
            before = {p: project.digest(p) for p in project.files(game)}
            log, code = engine.run(game, "--script", "res://" + name, timeout=75)
            if code or marker not in log.splitlines() or "ERROR:" in log:
                raise RuntimeError(log[-2500:])
            if before != {p: project.digest(p) for p in project.files(game)}:
                raise RuntimeError("Project files changed")
            print("PASS", name)


if __name__ == "__main__":
    run()
