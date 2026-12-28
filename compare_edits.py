"""V03 multi-agent comparison on fixed, offline dock tasks. No project writes."""
import argparse
from copy import deepcopy
from functools import partial
from pathlib import Path
import json
import re
import subprocess
import time

import agent_context
import edit_agents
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
    return json.dumps({"id": obj["id"], **patch}), {"model": "literal", "cost_usd": 0, "prompt_tokens": 0, "completion_tokens": 0}


def compare(infer, retries=0, revision=None):
    path = verify.GAME / "dock.tscn"
    source = scene_preview.inspect_scene(path)
    context = agent_context.snapshot(path, source)
    if revision is not None and context["revision"] != revision:
        raise ValueError("Comparison inputs changed between agents.")
    edits = [dict(id=m["node"], position=m["position"], scale=1, yaw=0,
                  color="#" + "".join(f"{round(x*255):02x}" for x in m["color"][:3]))
             for m in source["meshes"]]
    rows = []
    for node, task, change in TASKS:
        index = next(i for i, obj in enumerate(edits) if obj["id"] == node)
        expected = deepcopy(edits)
        expected[index].update(change)
        attempts = []
        for retry in range(retries + 1):
            attempt = {"usage": None}
            request = dict(path=path, fingerprint=source["fingerprint"], edits=deepcopy(edits),
                           index=index, action="import_ask", task=task)

            def measure(prompt):
                if retry:
                    prompt += ("\nPrevious result was " + attempts[-1]["outcome"] +
                               ". Check the exact node and requested fields and try again.")
                raw, attempt["usage"] = infer(prompt)
                return raw, attempt["usage"]

            start = time.monotonic()
            try:
                result = studio_agent.edit_import(request, measure)["edits"]
                result[index]["color"] = result[index]["color"].lower()
                attempt["outcome"] = "correct" if result == expected else "incorrect"
            except (ValueError, OSError, TypeError, subprocess.SubprocessError):
                attempt["outcome"] = "rejected" if attempt["usage"] is not None else "error"
            attempt["ms"] = round((time.monotonic() - start)*1000)
            attempts.append(attempt)
            if scene_preview.inspect_scene(path) != source or agent_context.snapshot(path, source) != context:
                raise ValueError("Project changed during comparison.")
            if attempt["outcome"] in ("correct", "error"):
                break
        rows.append(dict(node=node, task=task, corrections=len(attempts)-1, attempts=attempts,
                         usage=attempt["usage"], outcome=attempt["outcome"], ms=sum(a["ms"] for a in attempts)))
    return rows


def run(agents, retries=0):
    path = verify.GAME / "dock.tscn"
    context = agent_context.snapshot(path, scene_preview.inspect_scene(path))
    report = {"project_revision": context["revision"], "agents": {}}
    for name, infer in agents.items():
        rows = compare(infer, retries, context["revision"])
        attempts = [a for r in rows for a in r["attempts"]]
        totals = edit_agents.usage_sum([a["usage"] or {} for a in attempts])
        totals.update(correct=sum(r["outcome"] == "correct" for r in rows),
                      first_pass=sum(r["attempts"][0]["outcome"] == "correct" for r in rows),
                      rejected=sum(a["outcome"] == "rejected" for a in attempts),
                      corrections=len(attempts)-len(rows), ms=sum(r["ms"] for r in rows))
        report["agents"][name] = {"totals": totals, "tasks": rows}
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", action="store_true", help="use configured Agent_Orch model")
    parser.add_argument("--review", action="store_true", help="also test two passes of the same model")
    parser.add_argument("--model", action="append", default=[], metavar="NAME=MODEL.gguf")
    parser.add_argument("--agent", action="append", default=[], metavar="NAME=TRUSTED_LOCAL_ADAPTER.py")
    parser.add_argument("--retries", type=int, choices=range(3), default=0)
    args = parser.parse_args()
    agents = {"baseline": literal}
    if args.local:
        agents["local"] = code_lab.infer
    if args.review:
        agents["review"] = edit_agents.reviewed
    for spec in args.model:
        name, _, path = spec.partition("=")
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,32}", name) or name in agents or not path:
            parser.error("Use a unique name and model path.")
        model = Path(path).resolve()
        if not model.is_file() or model.suffix.lower() != ".gguf":
            parser.error("Choose an installed GGUF model.")
        agents[name] = partial(code_lab.infer, model_path=model)
    for spec in args.agent:
        name, _, path = spec.partition("=")
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,32}", name) or name in agents or not path:
            parser.error("Use a unique name and adapter path.")
        agents[name] = edit_agents.adapter(path)
    report = run(agents, args.retries)
    print(json.dumps(report, indent=2))
    if any(r["outcome"] == "error" for a in report["agents"].values() for r in a["tasks"]):
        raise SystemExit(1)
