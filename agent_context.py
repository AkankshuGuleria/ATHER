"""Bounded read-only project context for agent handoffs. Never execute project files."""
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from contextlib import closing

import project
import scene_index


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def snapshot(filename, source):
    path = Path(filename).absolute()
    root = next((p for p in path.parents if (p / "project.godot").is_file()), None)
    files = {}
    if root is not None:
        pending = [root]
        visited = total = 0
        while pending:
            folder = pending.pop()
            for entry in folder.iterdir():
                visited += 1
                if visited > 4096:
                    raise ValueError("Project exceeds the context scan limit.")
                if entry.name.startswith(".") or project.is_link(entry):
                    continue
                if entry.is_dir():
                    if not (entry / "project.godot").is_file():
                        pending.append(entry)
                    continue
                if entry.name != "project.godot" and entry.suffix not in (".tscn", ".tres", ".gd", ".cs"):
                    continue
                if not entry.is_file():
                    continue
                total += entry.stat().st_size
                if len(files) >= 256 or total > 8*1024*1024:
                    raise ValueError("Project exceeds 256 context files or 8 MiB.")
                files[entry.relative_to(root).as_posix()] = entry.read_bytes()
    else:
        files[source["scene"]] = path.read_bytes()
    hashes = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
    scene = source["scene"]
    if hashes.get(scene) != source["revision"]:
        raise ValueError("Source changed or is outside the project context.")
    main = re.search(rb'^run/main_scene="([^"]+)"', files.get("project.godot", b""), re.M)
    selected = "game/" + scene
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript(scene_index.SCHEMA)
        skipped = 0
        for name, data in sorted(files.items()):
            if not name.endswith((".tscn", ".tres")):
                continue
            try:
                with db:
                    scene_index.index_text(db, "game/" + name, data, ())
            except (ValueError, sqlite3.Error, KeyError):
                if name == scene:
                    raise ValueError("Cannot safely index the selected scene.") from None
                skipped += 1
        deps = [p[5:] for p in scene_index.related(db, selected)]
        users = [p[5:] for p in scene_index.related(db, selected, reverse=True)]
        types = db.execute("SELECT type,count(*) FROM nodes WHERE scene=? GROUP BY type", (selected,))
        return {"revision": digest(hashes), "scene": scene, "files": len(files),
                "main": main[1].decode() if main else None, "nodes": dict(types),
                "dependencies": deps[:8], "used_by": users[:8], "unindexed": skipped,
                "scenes": sorted(n for n in files if n.endswith(".tscn"))[:8],
                "scripts": sorted(n for n in files if n.endswith((".gd", ".cs")))[:8]}


def handoff(data, source):
    context = snapshot(data["path"], source)
    index = data["index"]
    selection = source["meshes"][index]
    info = {"project": context, "mesh": selection["mesh"], "material": selection["material"],
            "size": selection["size"], "neighbors": [v for i, v in enumerate(data["edits"]) if i != index][:5]}
    key = digest([context["revision"], source["fingerprint"], data["edits"], index, data["task"]])
    return info, key
