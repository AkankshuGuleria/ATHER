"""V03 first-pass comparison on fixed, offline dock tasks. No project writes."""
import argparse
from copy import deepcopy
import json
import re
import subprocess
import time

import code_lab
import scene_preview
import studio_agent
import verify

TASKS = (
    ("Dock/Surface", "Change the color to blue #2060ff.", {"color": "#2060ff"}),
    ("Water", "Set position to [0,-1,0].", {"position": [0, -1, 0]}),
    ("Dock/Surface", "Set yaw to 45 degrees.", {"yaw": 45}),
)


def literal(prompt):
    """Parse three literal instruction forms as a deterministic reference."""
    obj = json.JSONDecoder().raw_decode(prompt.split(" object ", 1)[1])[0]
    task = prompt.rsplit("Task: ", 1)[1]
    if match := re.search(r"#[a-f0-9]{6}", task):
        patch = {"color": match[0]}
    elif match := re.search(r"position to (\[.*\])", task):
        patch = {"position": json.loads(match[1])}
    elif match := re.search(r"yaw to (\d+)", task):
        patch = {"yaw": int(match[1])}
    else:
        raise ValueError("No literal rule.")
    return json.dumps({"id": obj["id"], **patch}), {"model": "literal", "prompt_tokens": 0, "completion_tokens": 0}


def compare(infer):
    path = verify.GAME / "dock.tscn"
    source = scene_preview.inspect_scene(path)
    edits = [dict(id=m["node"], position=m["position"], scale=1, yaw=0,
                  color="#" + "".join(f"{round(x*255):02x}" for x in m["color"][:3]))
             for m in source["meshes"]]
    rows = []
    for node, task, change in TASKS:
        index = next(i for i, obj in enumerate(edits) if obj["id"] == node)
        expected = deepcopy(edits)
        expected[index].update(change)
        row = dict(node=node, task=task, corrections=0, usage=None)
        request = dict(path=path, fingerprint=source["fingerprint"], edits=deepcopy(edits),
                       index=index, action="import_ask", task=task)

        def measure(prompt):
            raw, row["usage"] = infer(prompt)
            return raw, row["usage"]

        start = time.monotonic()
        try:
            result = studio_agent.edit_import(request, measure)["edits"]
            result[index]["color"] = result[index]["color"].lower()
            row["outcome"] = "correct" if result == expected else "incorrect"
        except (ValueError, OSError, TypeError, subprocess.SubprocessError):
            row["outcome"] = "rejected" if row["usage"] is not None else "error"
        row["ms"] = round((time.monotonic() - start)*1000)
        rows.append(row)
        if scene_preview.inspect_scene(path) != source:
            raise ValueError("Scene changed during comparison.")
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", action="store_true", help="also call the configured Agent_Orch local model")
    args = parser.parse_args()
    report = {"baseline": compare(literal)}
    if args.local:
        report["local"] = compare(code_lab.infer)
    print(json.dumps(report, indent=2))
    if any(row["outcome"] == "error" for rows in report.values() for row in rows):
        raise SystemExit(1)
