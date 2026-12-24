"""Prepare one native Godot 4.8 release template from the official verified archive."""
import hashlib
import os
from pathlib import Path
import sys
from zipfile import ZipFile

import verify

ARCHIVE = "Godot_v4.8-stable_export_templates.tpz"
SHA256 = "b8469c093e25fab3b78c8e3e12474cd962550116ba363eac7bb83adc9c730c78"
NAMES = {"win32": "windows_release_x86_64.exe", "linux": "linux_release.x86_64"}


def verified(folder):
    if sys.platform not in NAMES:
        raise ValueError("The smoke test supports Windows and Linux x86-64")
    archive = Path(os.environ.get("GODOT_TEMPLATES", verify.RESULTS / ARCHIVE))
    target = folder / NAMES[sys.platform]
    with archive.open("rb") as stream:
        digest = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
        if digest.hexdigest() != SHA256:
            raise ValueError("Godot 4.8 template archive checksum mismatch")
        with ZipFile(stream) as package:
            data = package.read("templates/" + target.name)
    print(f"Verified {target.name} {hashlib.sha256(data).hexdigest()}", flush=True)
    target.write_bytes(data)
    return target
