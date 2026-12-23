"""Start Godot. Every command goes through here, so all runs share the same safeguards."""
import os
import subprocess
import tempfile

# Where Godot keeps user:// files, editor settings and caches on each system.
USER_FOLDERS = ("APPDATA", "LOCALAPPDATA", "HOME", "XDG_DATA_HOME", "XDG_CONFIG_HOME",
                "XDG_CACHE_HOME")


class LoadFailed(RuntimeError):
    """Godot ran, but it could not open the scene."""


def run(folder, *arguments, timeout=30):
    """Run Godot on a project folder. Return its output and exit code.

    Each run gets an empty user folder that is deleted afterwards. A tested game can
    therefore neither read nor overwrite the developer's real saved games and settings.
    """
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as data:
        result = subprocess.run([os.getenv("GODOT", "godot"), "--headless", "--path", str(folder),
                                 *arguments], capture_output=True, encoding="utf-8",
                                errors="backslashreplace", timeout=timeout,
                                env={**os.environ, **dict.fromkeys(USER_FOLDERS, data)})
    return result.stdout + result.stderr, result.returncode


def check(folder, script):
    """Run one check script. Return its output and exit code."""
    # A fixed frame rate gives the same physics steps on any machine. The frame limit is
    # about twice the longest walk and ends a check whose script stopped on an error.
    log, code = run(folder, "--fixed-fps", "60", "--quit-after", "1200",
                    "--script", f"res://{script}")
    if "LOAD FAILED" in log.splitlines():
        raise LoadFailed(log.strip())
    return log, code
