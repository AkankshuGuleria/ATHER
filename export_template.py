"""One-time download of the native release template. The export check itself stays offline."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile
import zlib

import verify

ARCHIVE = "Godot_v4.8-stable_export_templates.tpz"
SHA256 = "b8469c093e25fab3b78c8e3e12474cd962550116ba363eac7bb83adc9c730c78"
URL = "https://github.com/godotengine/godot-builds/releases/download/4.8-stable/" + ARCHIVE
NAMES = {"win32": "windows_release_x86_64.exe", "linux": "linux_release.x86_64"}
# Inclusive byte ranges of the raw DEFLATE streams inside the pinned ZIP, and their digests.
STREAMS = {
    "win32": ("1313683759-1351034594", "fb10a7ce8db077dfc50e344eb49544dd1a40bfa62cca638813d3892a4f8b2fe1"),
    "linux": ("818517778-848789083", "8186b76855a3be93d1e0a02610a7fc349004223b1aed1640b9dbe65cfa4ccba9"),
}
BINARIES = {
    "win32": "582330ed96d4981bc408e6db5cf2c46033c5e46c43254f229a6ab1ee1711f9eb",
    "linux": "b82e14a8372e07ac58abf333459175bbe2c156e2c66258390dcc7adb4900a535",
}


def native_name():
    if sys.platform not in NAMES:
        raise ValueError("The smoke test supports Windows and Linux x86-64")
    return NAMES[sys.platform]


def from_archive(path):
    with path.open("rb") as stream:
        digest = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
        if digest.hexdigest() != SHA256:
            raise ValueError("Godot 4.8 template archive checksum mismatch")
        with ZipFile(stream) as package:
            return package.read("templates/" + native_name())


def check(data):
    if hashlib.sha256(data).hexdigest() != BINARIES[sys.platform]:
        raise ValueError("Native release template checksum mismatch")


def verified(folder):
    """Verify again and stage the exact bytes read, with no network fallback."""
    name = native_name()
    archive = os.environ.get("GODOT_TEMPLATES")
    if archive:
        data = from_archive(Path(archive))
    else:
        cached = verify.RESULTS / name
        if not cached.is_file():
            raise ValueError("Run python export_template.py once before the offline test")
        data = cached.read_bytes()
    check(data)
    target = folder / name
    target.write_bytes(data)
    return target


def prepare():
    target = verify.RESULTS / native_name()
    verify.RESULTS.mkdir(exist_ok=True)
    if verify.RESULTS.resolve() != verify.RESULTS or target.resolve() != target:
        raise ValueError("Linked template destination")
    if target.exists():
        check(target.read_bytes())
        return target
    span, digest = STREAMS[sys.platform]
    result = subprocess.run(["curl", "-fsSL", "--retry", "3", "--range", span,
                             "--max-filesize", "40000000", URL], capture_output=True, timeout=300, check=True)
    if hashlib.sha256(result.stdout).hexdigest() != digest:
        raise ValueError("Compressed template checksum mismatch")
    data = zlib.decompress(result.stdout, -15)
    check(data)
    with target.open("xb") as file:
        file.write(data)
    return target


if __name__ == "__main__":
    try:
        print(f"Verified {prepare().name}")
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(f"Template preparation failed: {error}")
