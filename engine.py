"""Start Godot. Every command goes through here, so all runs share the same safeguards."""
import os
from pathlib import Path
import re
import subprocess
import tempfile

# Where Godot keeps user:// files, editor settings and caches on each system.
USER_FOLDERS = ("APPDATA", "LOCALAPPDATA", "HOME", "XDG_DATA_HOME", "XDG_CONFIG_HOME",
                "XDG_CACHE_HOME")


class LoadFailed(RuntimeError):
    """Godot ran, but it could not open the scene."""


def run(folder, *arguments, timeout=30, stderr_only=False, rendered=False):
    """Run Godot on a project folder. Return its output and exit code.

    Each run gets an empty user folder that is deleted afterwards. A tested game can
    therefore neither read nor overwrite the developer's real saved games and settings.
    """
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as data:
        display = (["--audio-driver", "Dummy", "--rendering-method", "mobile", "--disable-vsync",
                    "--resolution", "800x450"] if rendered else ["--headless"])
        result = subprocess.run([os.getenv("GODOT", "godot"), *display, "--path", str(folder),
                                 *arguments], capture_output=True, encoding="utf-8",
                                errors="backslashreplace", timeout=timeout,
                                env={**os.environ, **dict.fromkeys(USER_FOLDERS, data)})
    if stderr_only:
        return result.stderr, result.returncode
    return result.stdout + result.stderr, result.returncode


def private_result(folder, script, spec, limit):
    """Run a script that answers through its own file. Return that file, stderr and exit code."""
    with tempfile.TemporaryDirectory() as tmp:
        result = Path(tmp) / "result"
        args = ["--aether-result", result.as_posix(), spec["scene"].removeprefix("game/"),
                str(spec["width"]), str(spec["length"]), str(spec["deck_top"])]
        errors, code = run(folder, *check_args(script), "--", *args, stderr_only=True)
        try:
            with result.open("rb") as stream:
                data = stream.read(limit + 1)
        except OSError as error:
            raise RuntimeError("Missing or unreadable result") from error
    if len(data) > limit:
        raise RuntimeError("Oversized result")
    return data, errors, code


def record(folder, spec):
    """Return an unchecked recording for viewing. It is never evidence."""
    data, _, code = private_result(folder, "playtest.gd", spec, 1024 * 1024)
    if code:
        raise RuntimeError("Recording failed")
    return data


def review_check(folder, script, spec):
    """Only the check's private result file supplies evidence, never console output."""
    data, errors, code = private_result(folder, script, spec, 4096)
    try:
        message = data.decode("ascii")
    except UnicodeError as error:
        raise RuntimeError("Missing or unreadable result") from error
    if message == "LOAD FAILED" and code == 2:
        raise LoadFailed(message)
    # Godot 4.8 identifies explicit push_error calls on the following line.
    # Keep resource, script and engine failures fatal even if physics completed.
    lines = errors.splitlines() + [""]
    for index, line in enumerate(lines):
        if line.startswith("ERROR:") and lines[index + 1].strip().startswith("at: push_error ("):
            continue
        if line.startswith(("ERROR:", "SCRIPT ERROR:")):
            raise RuntimeError("Godot check failed")
    pattern = r"DOCK [0-3]/3" if script == "check.gd" else r"WALK [a-z]+ [a-z]+ [a-z]+"
    if not re.fullmatch(pattern, message):
        raise RuntimeError("Invalid result")
    return message, code


def check_args(script):
    return ("--fixed-fps", "60", "--quit-after", "1200", "--script", f"res://{script}")


def check(folder, script):
    """Run one check script. Return its output and exit code."""
    # A fixed frame rate gives the same physics steps on any machine. The frame limit is
    # about twice the longest walk and ends a check whose script stopped on an error.
    log, code = run(folder, *check_args(script))
    if "LOAD FAILED" in log.splitlines():
        raise LoadFailed(log.strip())
    return log, code


def run_release(binary):
    """Launch the native package directly, without an editor, project path or script override."""
    with tempfile.TemporaryDirectory() as data:
        result = Path(data) / "lanes"
        # No project variables, credentials, Python environment or editor path are needed.
        env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR", "LANG") if k in os.environ}
        env.update(dict.fromkeys((*USER_FOLDERS, "USERPROFILE", "TEMP", "TMP", "TMPDIR"), data))
        process = subprocess.run([binary, "--headless", "--fixed-fps", "60", "--quit-after", "1200",
                                  "--", result.as_posix()], cwd=binary.parent, env=env,
                                 capture_output=True, timeout=30)
        if b"ERROR:" in process.stdout + process.stderr:
            raise RuntimeError("Packaged game logged an error")
        try:
            message = result.read_bytes().decode("ascii")
        except (OSError, UnicodeError) as error:
            raise RuntimeError("Missing release evidence") from error
        if not re.fullmatch(r"RELEASE WALK [a-z]+ [a-z]+ [a-z]+", message):
            raise RuntimeError("Invalid release evidence")
        return message.removeprefix("RELEASE "), process.returncode
