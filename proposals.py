"""Validate one typed collision proposal against the saved scene. Never writes."""
import argparse
import difflib
import hashlib
import json
from pathlib import Path
import re
import sys

import project
from verify import GAME, ROOT

LOCKS = ROOT / "locks.json"
SCENE = "game/dock.tscn"
CHECKS = ROOT / "checks.json"
DEFAULT_CHECKS = {"schema": 1, "scene": SCENE, "width": 4, "length": 10, "deck_top": 0.2}
FIELDS = {"schema": int, "op": str, "scene": str, "node": str, "enabled": bool, "base_hash": str}
ALLOWED = {"schema": 1, "op": "set_collision_enabled", "scene": SCENE, "node": "Dock/Collision"}
MAX_BYTES = 65536
HEADINGS = {b"gd_scene", b"ext_resource", b"sub_resource", b"node", b"connection", b"editable"}


class Rejected(ValueError):
    """Carries a stable reason code as its message."""


def strict_json(data):
    def pairs(items):
        keys = [key for key, _ in items]
        if len(set(keys)) != len(keys):
            raise Rejected("duplicate_key")
        return dict(items)

    if len(data) > MAX_BYTES:
        raise Rejected("invalid_json")
    try:
        value = json.loads(data, object_pairs_hook=pairs)
    except Rejected:
        raise
    except (ValueError, RecursionError):
        raise Rejected("invalid_json") from None
    if not isinstance(value, dict):
        raise Rejected("invalid_json")
    return value


def read_checks():
    try:
        if project.is_link(CHECKS):
            raise Rejected("invalid_checks")
        return CHECKS.read_bytes()
    except FileNotFoundError:
        return None
    except OSError:
        raise Rejected("invalid_checks") from None


def parse_checks(data):
    """Only project-owned data can select a scene or set expected geometry."""
    if data is None:
        return DEFAULT_CHECKS.copy()
    try:
        spec = strict_json(data)
    except Rejected:
        raise Rejected("invalid_checks") from None
    if (spec.keys() != DEFAULT_CHECKS.keys() or type(spec["schema"]) is not int
            or spec["schema"] != 1 or not isinstance(spec["scene"], str)
            or not re.fullmatch(r"game/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+\.tscn", spec["scene"])):
        raise Rejected("invalid_checks")
    reserved = r"(?i:con|prn|aux|nul|com[0-9]|lpt[0-9])"
    if any(re.fullmatch(reserved, part.split(".")[0]) for part in spec["scene"].split("/")):
        raise Rejected("invalid_checks")
    # Leave room for three capsule lanes, end checkpoints and the ten-second walk.
    for name, low, high in (("width", 3, 100), ("length", 4, 24), ("deck_top", 0, 10)):
        if type(spec[name]) not in (int, float) or not low <= spec[name] <= high:
            raise Rejected("invalid_checks")
    return spec


def parse(data, scene=SCENE):
    """Return the proposal, or raise Rejected unless every field is expected and typed."""
    proposal = strict_json(data)
    if set(proposal) - set(FIELDS):
        raise Rejected("unknown_field")
    if set(FIELDS) - set(proposal):
        raise Rejected("missing_field")
    for name, kind in FIELDS.items():
        # An exact type, because True is an int in Python.
        if type(proposal[name]) is not kind:
            raise Rejected("wrong_type")
    for name, value in {**ALLOWED, "scene": scene}.items():
        if proposal[name] != value:
            raise Rejected(f"unsupported_{name}")
    return proposal


def parse_locks(data, scene=SCENE):
    """Return the locked node paths for the scene. No file means no locks."""
    if data is None:
        return []
    try:
        locks = strict_json(data)
    except Rejected:
        raise Rejected("invalid_locks") from None
    if set(locks) != {"schema", "locked"} or type(locks["schema"]) is not int or locks["schema"] != 1:
        raise Rejected("invalid_locks")
    locked = locks["locked"]
    if (not isinstance(locked, dict) or set(locked) - {scene}
            or not all(isinstance(nodes, list) and all(isinstance(node, str) for node in nodes)
                       for nodes in locked.values())):
        raise Rejected("invalid_locks")
    return locked.get(scene, [])


def unquoted(line):
    return re.sub(rb'"(?:\\.|[^"\\])*"', b'""', line)


def sections(lines, headings=HEADINGS):
    """Return (kind, attributes, first line, end line) for each section of a text scene."""
    found = []
    for number, line in enumerate(lines):
        # A string that spans lines could hide a fake heading, so refuse it.
        if re.sub(rb"\\.", b"", line).count(b'"') % 2:
            raise Rejected("unsupported_scene_text")
        heading = re.fullmatch(rb"\[(\w+)(.*)\]\s*", line)
        if line.lstrip().startswith(b"[") and (not heading or heading[1] not in headings):
            raise Rejected("unsupported_scene_text")
        if heading:
            keys = re.findall(rb"(\w+)=", unquoted(line))
            if len(set(keys)) != len(keys) or re.search(rb"\s=|=\s", unquoted(line)):
                raise Rejected("unsupported_scene_text")
            attributes = dict(re.findall(rb'(\w+)="([^"]*)"', heading[2]))
            found.append([heading[1], attributes, number, len(lines)])
            if len(found) > 1:
                found[-2][3] = number
    return found


def node_path(attributes):
    name, parent = attributes.get(b"name", b""), attributes.get(b"parent")
    if parent is None:
        return "."
    return (name if parent == b"." else parent + b"/" + name).decode()


def covers(lock, node):
    return lock == "." or node == lock or node.startswith(lock + "/")


def property_values(lines, start, end):
    """Collect plain assignments with their line numbers, preserving duplicates."""
    found = {}
    for number in range(start + 1, end):
        line = lines[number]
        if not line.strip():
            continue
        # Quoted, indented or same-line settings could override the edited one.
        if not re.fullmatch(rb"\w[\w/]* = [^=]+", unquoted(line)):
            raise Rejected("unsupported_property")
        name, value = line.split(b" = ", 1)
        found.setdefault(name, []).append((number, value.strip()))
    return found


def disabled_property(values):
    disabled = values.get(b"disabled", [])
    if not disabled:
        return None, b"false"  # Godot default
    if len(disabled) != 1 or disabled[0][1] not in (b"true", b"false"):
        raise Rejected("unsupported_property")
    return disabled[0]


def candidate(source, proposal, locked=()):
    """Return the scene bytes with the one property changed, or raise Rejected."""
    if hashlib.sha256(source).hexdigest() != proposal["base_hash"]:
        raise Rejected("stale_base")
    try:
        source.decode()
    except UnicodeDecodeError:
        raise Rejected("unsupported_scene_text") from None
    lines = source.splitlines(keepends=True)
    parts = sections(lines)
    nodes = [(node_path(part[1]), part) for part in parts if part[0] == b"node"]
    # A unique child path is meaningless when its parent is absent or ambiguous.
    for ancestor in (".", "Dock"):
        count = sum(path == ancestor for path, _ in nodes)
        if count != 1:
            raise Rejected("ambiguous_node" if count else "node_not_found")
    # A lock on a renamed or misspelled node protects nothing, so stop instead.
    if set(locked) - {path for path, _ in nodes}:
        raise Rejected("invalid_locks")
    if any(covers(lock, proposal["node"]) for lock in locked):
        raise Rejected("locked")
    matches = [part for path, part in nodes if path == proposal["node"]]
    if len(matches) != 1:
        raise Rejected("ambiguous_node" if matches else "node_not_found")
    _, attributes, start, end = matches[0]
    layer = proposal["op"] == "add_player_layer"
    if attributes.get(b"type") != (b"StaticBody3D" if layer else b"CollisionShape3D"):
        raise Rejected("wrong_node_type")

    values = property_values(lines, start, end)
    if layer:
        # Only add the player's bit. Preserve every other layer and the collision mask.
        layers = values.get(b"collision_layer", [])
        if not layers:
            raise Rejected("no_change")  # Godot defaults to layer 1.
        if len(layers) != 1 or not re.fullmatch(rb"0|[1-9][0-9]{0,9}", layers[0][1]):
            raise Rejected("unsupported_property")
        number, old = layers[0]
        mask = int(old)
        if mask > 0xffffffff:
            raise Rejected("unsupported_property")
        if mask & 1:
            raise Rejected("no_change")
        lines[number] = lines[number].replace(old, str(mask | 1).encode(), 1)
        return b"".join(lines)

    shapes = [re.fullmatch(rb'SubResource\("([^"]+)"\)', value) for _, value in values.get(b"shape", [])]
    if len(shapes) != 1 or not shapes[0]:
        raise Rejected("shape_missing")
    kinds = [part[1].get(b"type", b"") for part in parts
             if part[0] == b"sub_resource" and part[1].get(b"id") == shapes[0][1]]
    if len(kinds) != 1 or not kinds[0].endswith(b"Shape3D"):
        raise Rejected("shape_missing")
    number, old = disabled_property(values)
    if number is None:
        raise Rejected("no_change" if proposal.get("generated") else "unsupported_property")
    # The proposal says enabled. Godot stores the opposite.
    new = b"false" if proposal["enabled"] else b"true"
    if new == old:
        raise Rejected("no_change")
    lines[number] = lines[number].replace(old, new)
    return b"".join(lines)


def check(data):
    """Return the proposal, the saved scene and its candidate."""
    return check_inputs(data)[:3]


def read_locks():
    try:
        if project.is_link(LOCKS):
            raise Rejected("invalid_locks")
        return LOCKS.read_bytes()
    except FileNotFoundError:
        return None
    except OSError:
        raise Rejected("invalid_locks") from None


def read_scene(scene):
    """Read a validated game/ scene path without following project links."""
    try:
        path = GAME
        if project.is_link(path):
            raise Rejected("project_has_links")
        for part in scene.split("/")[1:]:
            path = path / part
            if project.is_link(path):
                raise Rejected("project_has_links")
        return path.read_bytes()
    except OSError:
        raise Rejected("unreadable_scene") from None


def check_inputs(data, suggest=None):
    """Keep the exact configuration and lock bytes for freshness checks."""
    raw = read_checks()
    spec = parse_checks(raw)
    proposal = parse(data, spec["scene"]) if suggest is None else None
    locks = read_locks()
    source = read_scene(spec["scene"])
    if suggest is not None:
        proposal = {**ALLOWED, "scene": spec["scene"], "generated": True,
                    "base_hash": hashlib.sha256(source).hexdigest()}
        if suggest == "enable":
            proposal["enabled"] = True
        elif suggest == "layer":
            proposal.update(op="add_player_layer", node="Dock")
        else:
            raise Rejected("unsupported_op")
    changed = candidate(source, proposal, parse_locks(locks, spec["scene"]))
    return proposal, source, changed, locks, spec, raw


def main(argv=None):
    parser = argparse.ArgumentParser(description="Check a proposal without applying it.")
    parser.add_argument("proposal", metavar="FILE", help="proposal in JSON")
    args = parser.parse_args(argv)
    try:
        try:
            data = Path(args.proposal).read_bytes()
        except OSError:
            raise Rejected("unreadable_proposal") from None
        _, source, changed = check(data)
    except Rejected as reason:
        print(f"REJECTED | {reason} | nothing written")
        return 1
    print("".join(difflib.unified_diff(source.decode().splitlines(True),
                                       changed.decode().splitlines(True), "saved", "proposed")))
    print("VALID | not tested | not applied")
    return 0


if __name__ == "__main__":
    # Scene text may contain characters that the console cannot show.
    sys.stdout.reconfigure(errors="backslashreplace")
    sys.exit(main())
