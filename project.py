"""Copy a whole Godot project so that a scene can be tested away from the original.

The copy protects the project's files. It is not a sandbox: the project's own scripts run
with the permissions of the current user, so the developer has to trust them first.
"""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile

import engine
import verify

TRUST = verify.ROOT / "local-trust.json"
SKIP = {".godot", ".git"}
# Godot reads these file types directly. Any other type may need its import step.
PLAIN = {".gd", ".uid", ".tscn", ".tres", ".godot", ".cfg"}
JUNCTION = 0xA0000003


class ProjectError(Exception):
    """The message is a stable reason code."""


def trusted(game):
    try:
        if is_link(TRUST) or TRUST.stat().st_nlink != 1:
            return False

        def unique(items):
            fields = dict(items)
            if len(fields) != len(items):
                raise ValueError("Duplicate trust field")
            return fields

        record = json.loads(TRUST.read_text(encoding="utf-8"), object_pairs_hook=unique)
        return (isinstance(record, dict) and len(record) == 2 and type(record["schema"]) is int
                and record["schema"] == 1 and record["trusted"] == str(game))
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return False


def trust(game):
    """Remember this folder. A project that is moved or copied has to be trusted again."""
    if os.path.lexists(TRUST) and (is_link(TRUST) or TRUST.stat().st_nlink != 1):
        raise OSError("Linked trust record")
    # Replace the directory entry atomically. Never truncate an existing file in place.
    with tempfile.TemporaryDirectory(dir=TRUST.parent) as folder:
        record = Path(folder) / TRUST.name
        record.write_text(json.dumps({"schema": 1, "trusted": str(game)}) + "\n", encoding="utf-8")
        os.replace(record, TRUST)


def is_link(path):
    info = os.lstat(path)
    return stat.S_ISLNK(info.st_mode) or getattr(info, "st_reparse_tag", 0) == JUNCTION


def files(game):
    """List the project's files. Refuse links, which could pull in unrelated folders."""
    def stop(error):
        raise error
    if is_link(game):
        raise ProjectError("project_has_links")
    found = []
    for folder, folders, names in os.walk(game, onerror=stop):
        folders[:] = [name for name in folders if name not in SKIP]
        if any(is_link(os.path.join(folder, name)) for name in folders + names):
            raise ProjectError("project_has_links")
        found += [Path(folder, name) for name in names]
    return found


def digest(path):
    """Hash assets without holding an entire texture or audio file in memory."""
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.digest()


def needs_import(found):
    """Images, sounds, named classes and uid:// paths work only after Godot's import step."""
    for path in found:
        if path.suffix not in PLAIN:
            return True
        if path.suffix in {".gd", ".godot"}:
            text = path.read_bytes()
            if b"class_name" in text or b"uid://" in text:
                return True
    return False


@contextmanager
def staged(game, scene, versions):
    """Yield a separate project copy for each named version of the scene."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        folders = {name: Path(tmp) / name for name in versions}
        first, *others = folders.values()
        try:
            found = files(game)
            for path in found:
                target = first / path.relative_to(game)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, target)
            wanted = needs_import(found)
        except OSError:
            raise ProjectError("project_copy_failed") from None
        if wanted:
            try:
                _, code = engine.run(first, "--import", timeout=120)
                if code:
                    raise ProjectError("import_failed")
            except subprocess.TimeoutExpired:
                raise ProjectError("import_timeout") from None
            except OSError:
                raise ProjectError("engine_unavailable") from None
        try:
            for folder in others:
                shutil.copytree(first, folder, copy_function=shutil.copyfile)
            # Written last, so that the import step cannot alter the tested bytes.
            for name, content in versions.items():
                (folders[name] / scene).write_bytes(content)
        except OSError:
            raise ProjectError("project_copy_failed") from None
        yield folders
