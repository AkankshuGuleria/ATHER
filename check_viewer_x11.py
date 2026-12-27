"""Exercise real native viewer windows on a dedicated X11 test display."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

import prepare_viewer


def xdo(*args):
    return subprocess.check_output(["xdotool", *args], text=True, timeout=40).strip()


def trial(folder, expected):
    binary = folder / "dock.x86_64"
    with tempfile.TemporaryDirectory() as tmp:
        log = Path(tmp) / "viewer.log"
        env = {key: os.environ[key] for key in ("DISPLAY", "XAUTHORITY") if key in os.environ}
        env.update(HOME=tmp, AETHER_FRAME_LOG="1", LIBGL_ALWAYS_SOFTWARE="1")
        with log.open("wb") as output:
            proc = subprocess.Popen(["/usr/bin/stdbuf", "-oL", binary, "--display-driver", "x11",
                                     "--audio-driver", "Dummy", "--resolution", "800x600"],
                                    cwd=folder, env=env, stdout=output, stderr=subprocess.STDOUT)
            try:
                window = xdo("search", "--sync", "--onlyvisible", "--name", "Dock traversal").splitlines()[0]
                xdo("windowfocus", "--sync", window)
                xdo("key", "space")
                xdo("windowsize", window, "480", "800")
                deadline = time.monotonic() + 60
                while proc.poll() is None and time.monotonic() < deadline:
                    if any(line.startswith("VIEWER {") and line.endswith("}")
                           for line in log.read_text(errors="replace").splitlines()):
                        break
                    time.sleep(0.2)
                else:
                    raise RuntimeError("No completed graphical traversal")
                xdo("key", "Escape")
                proc.wait(timeout=10)
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
                lines = log.read_text(errors="replace").splitlines()
                for line in lines:
                    print(line[:160])
        records = [json.loads(line[7:]) for line in lines if line.startswith("VIEWER {")]
        if proc.returncode or len(records) != 1 or any("ERROR:" in line for line in lines):
            raise RuntimeError("Native viewer failed")
        result = records[0]
        frames = result["frame_us"]
        if (result["editor"] is not False or result["lanes"] != [expected] * 3
                or result["size"] != [480, 800] or len(frames) < 3 or min(frames) <= 0):
            raise RuntimeError("Incorrect native viewer evidence")
        print(f"PASS | {folder.name} | {expected} | {len(frames)} process intervals | resize and exit")


if __name__ == "__main__":
    builds = prepare_viewer.prepare()
    trial(builds / "repaired", "crossed")
    trial(builds / "disabled", "fell")
