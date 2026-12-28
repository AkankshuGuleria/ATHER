"""Translate one visual editing request into bounded scene data, never executable code."""
import hashlib
import json
import math
import re
import subprocess
import sys
import time
import uuid

import code_lab
import proposals
import verify

KINDS = ("box", "sphere", "cylinder", "cone", "tree", "lighthouse", "boat", "rock", "island", "pier")
FIELDS = {"id", "kind", "position", "color", "scale", "yaw"}


def number(x, low, high):
    if type(x) not in (int, float) or not low <= x <= high or not math.isfinite(x):
        raise ValueError(f"Expected a number from {low} to {high}.")
    return x


def asset(value):
    if not isinstance(value, dict) or set(value) - FIELDS:
        raise ValueError("Unknown object field. Only scene properties are allowed.")
    if not re.fullmatch("[A-Za-z][A-Za-z0-9_-]{0,31}", value.get("id", "")):
        raise ValueError("Each object needs a short unique ID without spaces.")
    if value.get("kind") not in KINDS:
        raise ValueError("Choose a supported shape.")
    if not re.fullmatch("#[0-9a-fA-F]{6}", value.get("color", "")):
        raise ValueError("Use a six-digit hex color such as #e56843.")
    pos = value.get("position")
    if not isinstance(pos, list) or len(pos) != 3:
        raise ValueError("Position needs three coordinates.")
    for coordinate in pos:
        number(coordinate, -20, 20)
    return {**value, "scale": number(value.get("scale", 1), 0.1, 5),
            "yaw": number(value.get("yaw", 0), -360, 360)}


def scene(items):
    if not isinstance(items, list) or not 1 <= len(items) <= 48:
        raise ValueError("A scene needs 1 to 48 objects.")
    result = [asset(item) for item in items]
    if len({item["id"] for item in result}) != len(result):
        raise ValueError("Duplicate object ID.")
    return result


def decode(raw):
    value = code_lab.text(raw).strip()
    fence = chr(96) * 3
    if value.startswith(fence):
        parts = value.splitlines()
        if parts[0].lower() not in (fence, fence + "json") or parts[-1] != fence:
            raise ValueError("Paste a single JSON reply.")
        value = "\n".join(parts[1:-1])
    return proposals.strict_json(value.encode())


def apply(items, selected, mode, reply):
    if mode == "edit":
        if reply.get("id") != selected or not any(o["id"] == selected for o in items):
            raise ValueError("The reply targets a different selection.")
        if set(reply) - (FIELDS - {"kind"}) or len(reply) < 2:
            raise ValueError("Edit only color, position, scale or yaw on the selected object.")
        return scene([{**o, **reply} if o["id"] == selected else o for o in items])
    if mode not in ("new", "add") or set(reply) != {"objects"} or not isinstance(reply["objects"], list):
        raise ValueError("Expected a JSON object containing an objects array.")
    return scene((items if mode == "add" else []) + scene(reply["objects"]))


def instruction(items, selected, mode, task):
    if not isinstance(task, str) or len(task) > 800:
        raise ValueError("Use a brief description of up to 800 characters.")
    if mode == "edit":
        obj = next((o for o in items if o["id"] == selected), None)
        if not obj:
            raise ValueError("Select an object first.")
        obj = {k: obj[k] for k in ("id", "kind", "position", "color", "scale", "yaw")}
        body = ("Edit this one 3D object: " + json.dumps(obj, separators=(",", ":")) +
                '. Return its exact "id" and only changed fields. Allowed fields: color (#RRGGBB), '
                'position ([x,y,z]), scale (0.1 to 5), yaw (degrees). Do not include kind.')
    elif mode in ("new", "add"):
        body = ('Design a small 3D scene. Return {"objects":[{"id":"pine","kind":"tree",'
                '"position":[0,0,0],"color":"#338855","scale":1,"yaw":0}]} using the requested objects. '
                'Use only these kinds: ' + ", ".join(KINDS) +
                '. Each object needs its own short alphanumeric id, kind, position and color. '
                'Keep x,z within -4 to 4. Y is up. Ground level y=0. Scale 0.1 to 5. Yaw in degrees. '
                'Use up to six objects.')
        if mode == "add":
            body += " Return only new objects. Avoid IDs: " + ", ".join(o["id"] for o in items)
    else:
        raise ValueError("Unknown editing mode.")
    return body + "\nTask: " + task + "\nReturn one JSON object only. No code or explanation."


def handle(data):
    op = data["action"]
    if op == "inspect":
        from scene_preview import inspect_scene
        return {"preview": inspect_scene(data["reply"]), "path": data["reply"]}
    if op == "open":
        return {"objects": apply([], "", "new", decode(data["reply"]))}
    items = scene(data["objects"])
    if op == "export":
        name = "scene-" + uuid.uuid4().hex[:12] + ".json"
        verify.save({"objects": items}, verify.RESULTS / name)
        return {"saved": name}
    selected, mode = data["selected"], data["mode"]
    task = data.get("task", "")
    prompt = instruction(items, selected, mode, task)
    key = hashlib.sha256(json.dumps([items, selected, mode, task], sort_keys=True).encode()).hexdigest()[:16]
    if op == "copy":
        return {"prompt": prompt + '\nInclude the extra top-level field "revision":"' + key + '".'}
    usage = None
    if op == "ask":
        if not task.strip():
            raise ValueError("Describe the change first.")
        raw, usage = code_lab.infer(prompt)
        reply = decode(raw)
    elif op == "paste":
        reply = decode(data["reply"])
        if reply.pop("revision", None) != key:
            raise ValueError("Stale reply or missing revision. Copy a fresh request.")
    else:
        raise ValueError("Unknown action.")
    updated = apply(items, selected, mode, reply)
    if updated == items:
        raise ValueError("The reply did not change any properties.")
    return {"objects": updated, "usage": usage}


def main():
    start = time.monotonic()
    try:
        result = handle(json.loads(sys.stdin.buffer.readline(512 * 1024)))
    except ValueError as exc:
        result = {"error": str(exc)[:180]}
    except (KeyError, TypeError, OSError, RecursionError, subprocess.SubprocessError):
        result = {"error": "Invalid response or unavailable local model. Draft unchanged."}
    result["ms"] = round((time.monotonic() - start) * 1000)
    print(json.dumps(result, ensure_ascii=True))


if __name__ == "__main__":
    main()
