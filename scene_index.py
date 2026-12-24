"""Build and query a fresh local index of saved Godot text scenes without running scripts."""
import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import tempfile

import project
import proposals
import verify

SCHEMA = """
PRAGMA user_version = 1;
CREATE TABLE files(path TEXT PRIMARY KEY, sha256 TEXT NOT NULL, unknown INTEGER NOT NULL);
CREATE TABLE nodes(scene TEXT, path TEXT, name TEXT, type TEXT, parent TEXT, locked INTEGER,
                   PRIMARY KEY(scene, path));
CREATE TABLE dependencies(source TEXT, target TEXT, PRIMARY KEY(source, target));
CREATE INDEX reverse_dependencies ON dependencies(target);
CREATE TABLE bindings(scene TEXT, node TEXT, property TEXT, target TEXT);
CREATE TABLE locks(scene TEXT, node TEXT, PRIMARY KEY(scene, node));
"""
REFERENCE = re.compile(rb'(\w+) *= *(ExtResource|SubResource)\("([^"]+)"\)')


def snapshot():
    """Read only project files. Configuration and locks participate in the same freshness check."""
    game = verify.GAME
    if project.is_link(game):
        raise project.ProjectError("project_has_links")
    digests, texts = {}, {}
    for path in sorted(project.files(game)):
        key = "game/" + path.relative_to(game).as_posix()
        digest = hashlib.sha256()
        if path.suffix in (".tscn", ".tres"):
            texts[key] = path.read_bytes()
            digest.update(texts[key])
        else:
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
        digests[key] = digest.hexdigest()
    return digests, texts, proposals.read_checks(), proposals.read_locks()


def resource_path(value):
    if not value.startswith("res://"):
        return None
    relative = value[6:]
    if "\\" in relative or any(p in ("", ".", "..") for p in relative.split("/")):
        return None
    return "game/" + relative


def index_text(db, scene, data, locks):
    lines = data.removeprefix(b"\xef\xbb\xbf").splitlines()
    is_scene = scene.endswith(".tscn")
    headings = proposals.HEADINGS if is_scene else {b"gd_resource", b"resource", b"ext_resource", b"sub_resource"}
    parts = proposals.sections(lines, headings=headings)
    if not parts or parts[0][0] != (b"gd_scene" if is_scene else b"gd_resource"):
        raise ValueError(f"invalid header in {scene}")
    resources = {}
    unknown = False
    for kind, attrs, _, _ in parts:
        if kind not in (b"ext_resource", b"sub_resource"):
            continue
        key = (b"ExtResource" if kind == b"ext_resource" else b"SubResource", attrs.get(b"id"))
        if not key[1] or key in resources:
            raise ValueError(f"ambiguous resource in {scene}")
        if kind == b"ext_resource":
            target = resource_path(attrs.get(b"path", b"").decode())
            if target:
                db.execute("INSERT OR IGNORE INTO dependencies VALUES (?, ?)", (scene, target))
            else:
                unknown = True
        else:
            target = "#" + key[1].decode()
            if attrs.get(b"type") == b"GDScript":
                unknown = True
        resources[key] = target

    paths, instances = set(), set()
    for kind, attrs, start, end in parts:
        if kind != b"node":
            continue
        path = proposals.node_path(attrs)
        parent = attrs[b"parent"].decode() if b"parent" in attrs else None
        if not attrs.get(b"name") or path in paths:
            raise ValueError(f"ambiguous node in {scene}")
        if parent is not None and parent not in paths:
            # An instantiated scene may own children absent from the local text.
            if not any(proposals.covers(root, parent) for root in instances):
                raise ValueError(f"missing parent in {scene}")
            unknown = True
        paths.add(path)
        locked = any(proposals.covers(lock, path) for lock in locks)
        db.execute("INSERT INTO nodes VALUES (?, ?, ?, ?, ?, ?)",
                   (scene, path, attrs[b"name"].decode(), attrs.get(b"type", b"unknown").decode(),
                    parent, locked))
        # Match only direct assignments, never reference-like text inside a string.
        instance = re.search(rb' instance=ExtResource\("([^"]+)"\)', lines[start])
        if instance:
            instances.add(path)
        elif b"instance=" in lines[start] or b"instance_placeholder=" in lines[start]:
            unknown = True
        refs = [(b"instance", b"ExtResource", instance[1])] if instance else []
        for line in lines[start + 1:end]:
            match = REFERENCE.fullmatch(line.strip())
            if match:
                refs.append(match.groups())
            elif b"Resource(" in proposals.unquoted(line):
                unknown = True
        for prop, resource, ident in refs:
            target = resources.get((resource, ident))
            if target is None:
                unknown = True
            db.execute("INSERT INTO bindings VALUES (?, ?, ?, ?)",
                       (scene, path, prop.decode(), target))
    if is_scene and "." not in paths:
        raise ValueError(f"missing root in {scene}")
    if set(locks) - paths:
        raise ValueError("invalid_locks")
    if unknown:
        db.execute("UPDATE files SET unknown=1 WHERE path=?", (scene,))


def related(db, path, reverse=False):
    """Transitive closure, including missing destinations. UNION terminates cycles."""
    source, target = ("target", "source") if reverse else ("source", "target")
    rows = db.execute(f"""WITH RECURSIVE reach(path) AS (
        SELECT ? UNION SELECT d.{target} FROM dependencies d JOIN reach r ON d.{source}=r.path
    ) SELECT path FROM reach WHERE path != ? ORDER BY path""", (path, path))
    return [row[0] for row in rows]


def build(db, inputs, path):
    digests, texts, checks, raw_locks = inputs
    selected = proposals.parse_checks(checks)["scene"]
    locks = set(proposals.parse_locks(raw_locks, selected))
    if selected not in texts or (path is not None and path not in digests):
        raise ValueError("file_not_found")
    path = path or selected
    db.executescript(SCHEMA)
    db.executemany("INSERT INTO files VALUES (?, ?, ?)",
                   ((name, digest, name.endswith((".gd", ".cs", ".scn", ".res")))
                    for name, digest in digests.items()))
    db.executemany("INSERT INTO locks VALUES (?, ?)", ((selected, node) for node in sorted(locks)))
    for name, data in texts.items():
        index_text(db, name, data, locks if name == selected else ())
    deps = related(db, path)
    unknown = {row[0] for row in db.execute("SELECT path FROM files WHERE unknown")}
    return {"file": path, "sha256": digests[path], "dependencies": deps,
            "dependents": related(db, path, reverse=True),
            "missing": sorted(set(deps) - digests.keys()),
            "unknown": sorted(unknown.intersection([path, *deps])),
            "nodes": [dict(row) for row in db.execute(
                "SELECT path, name, type, parent, locked FROM nodes WHERE scene=? ORDER BY path", (path,))],
            "bindings": [dict(row) for row in db.execute(
                "SELECT node, property, target FROM bindings WHERE scene=? ORDER BY node, property", (path,))]}


def refresh(path=None):
    """Replace the entire disposable database only after a consistent scan."""
    inputs = snapshot()
    folder = verify.RESULTS
    folder.mkdir(exist_ok=True)
    dest = folder / "scene-index.sqlite3"
    if project.is_link(folder) or (os.path.lexists(dest) and project.is_link(dest)):
        raise ValueError("linked_index")
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        database = Path(tmp) / dest.name
        with closing(sqlite3.connect(database)) as db:
            db.row_factory = sqlite3.Row
            result = build(db, inputs, path)
            db.commit()
        if snapshot() != inputs:
            raise ValueError("source_changed")
        os.replace(database, dest)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", nargs="?", help="game/ path, defaults to the configured scene")
    try:
        result = refresh(parser.parse_args().file)
    except (OSError, ValueError, sqlite3.Error, project.ProjectError) as error:
        parser.exit(1, f"Index unavailable: {error}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
