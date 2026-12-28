"""Review one proposal, then record the same route on both versions for viewing.

The review decides. The recording is only an observation: it runs after the checks, on the
same temporary copies, and cannot change their outcome.
"""
import argparse
import json
import math
import re
import subprocess
import sys

import engine
import review

OUTCOMES = {"crossed", "fell", "missed", "late"}
KEYS = {"step", "outcomes", "lanes", "nodes", "truncated"}
REQUIRED = {"path": str, "type": str, "position": list, "basis": list, "visible": bool}
OPTIONAL = {"layer": int, "mask": int, "disabled": bool, "solid": dict, "color": str}


def numbers(values, count):
    if (not isinstance(values, list) or len(values) != count
            or not all(type(v) in (int, float) and math.isfinite(v) and abs(v) <= 1e5 for v in values)):
        raise ValueError("Unexpected numbers in the recording.")


def text(value, limit=300):
    if not isinstance(value, str) or not 0 < len(value) <= limit or not value.isprintable():
        raise ValueError("Unexpected text in the recording.")


def parse(data):
    """The project's own scripts share the recording process, so treat every field as untrusted."""
    try:
        value = json.loads(data)
    except (ValueError, RecursionError):
        raise ValueError("The recording is damaged.") from None
    if not isinstance(value, dict) or value.keys() != KEYS or type(value["truncated"]) is not bool:
        raise ValueError("The recording is incomplete.")
    numbers([value["step"]], 1)
    if not 0.001 <= value["step"] <= 1:
        raise ValueError("Unexpected time step.")
    outcomes, lanes, nodes = value["outcomes"], value["lanes"], value["nodes"]
    if (not isinstance(outcomes, list) or len(outcomes) != 3
            or not all(isinstance(o, str) and o in OUTCOMES for o in outcomes)
            or not isinstance(lanes, list) or len(lanes) != 3
            or not all(isinstance(lane, list) and 2 <= len(lane) <= 2000 for lane in lanes)
            or len({len(lane) for lane in lanes}) != 1):
        raise ValueError("The recorded route is incomplete.")
    for lane in lanes:
        for point in lane:
            numbers(point, 3)
    if not isinstance(nodes, list) or not 1 <= len(nodes) <= 200:
        raise ValueError("Unexpected node list.")
    for node in nodes:
        if (not isinstance(node, dict) or REQUIRED.keys() - node.keys()
                or node.keys() - REQUIRED.keys() - OPTIONAL.keys()
                or not all(type(node[k]) is kind for k, kind in {**REQUIRED, **OPTIONAL}.items() if k in node)):
            raise ValueError("Unexpected node in the recording.")
        text(node["path"])
        text(node["type"], 80)
        numbers(node["position"], 3)
        numbers(node["basis"], 9)
        if "color" in node and not re.fullmatch("#[0-9a-f]{6}", node["color"]):
            raise ValueError("Unexpected color in the recording.")
        if "solid" in node:
            if node["solid"].keys() != {"shape", "center", "size"}:
                raise ValueError("Unexpected shape in the recording.")
            text(node["solid"]["shape"], 80)
            numbers(node["solid"]["center"], 3)
            numbers(node["solid"]["size"], 3)
    if len({node["path"] for node in nodes}) != len(nodes):
        raise ValueError("Duplicate node in the recording.")
    return value


def record(folder, spec):
    """Return a recording, or a short reason why there is none. Never raise."""
    try:
        return parse(engine.record(folder, spec))
    except subprocess.TimeoutExpired:
        return {"error": "Godot did not finish the recording."}
    except ValueError as error:
        return {"error": str(error)}
    except (OSError, RuntimeError):
        return {"error": "Godot did not produce a recording."}


def observe(evidence, folders):
    observation = {stage: record(folder, evidence["geometry"]) for stage, folder in folders.items()}
    walks = {row["stage"]: row["detail"] for row in evidence["checks"] if row["check"] == "walk"}
    # None means that a recording is missing, so there is nothing to compare.
    observation["agrees"] = None if any("error" in observation[stage] for stage in folders) else all(
        " ".join(observation[stage]["outcomes"]) == walks[stage] for stage in folders)
    evidence["observation"] = observation


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("proposal", nargs="?", metavar="FILE", help="proposal in JSON")
    choice.add_argument("--suggest", choices=("enable", "layer"),
                        help="derive a single change from the saved scene")
    parser.add_argument("--trust", action="store_true",
                        help="remember that you trust this project. Its scripts run with your permissions")
    args = parser.parse_args(argv)
    evidence = review.review(args.proposal, args.suggest, trust=args.trust, observe=observe)
    print(json.dumps(evidence))
    return 0 if evidence["status"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
