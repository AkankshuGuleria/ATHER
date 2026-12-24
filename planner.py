"""Offline planner adapters. Only the host reads project files and validates replies."""
from dataclasses import dataclass
import hashlib
import json
import sqlite3

import project
import proposals
import scene_index


@dataclass(frozen=True)
class Request:
    task: str
    scene: str
    node: str
    base_hash: str
    node_type: str
    disabled: bool
    locked: bool


def request():
    try:
        index = scene_index.refresh()
    except proposals.Rejected:
        raise
    except project.ProjectError as error:
        raise proposals.Rejected(str(error)) from None
    except (OSError, ValueError, sqlite3.Error):
        raise proposals.Rejected("index_unavailable") from None
    target = proposals.ALLOWED["node"]
    node = next((n for n in index["nodes"] if n["path"] == target), None)
    if node is None:
        raise proposals.Rejected("node_not_found")
    if node["type"] != "CollisionShape3D":
        raise proposals.Rejected("wrong_node_type")
    source = proposals.read_scene(index["file"])
    if hashlib.sha256(source).hexdigest() != index["sha256"]:
        raise proposals.Rejected("stale_base")
    lines = source.splitlines(keepends=True)
    for kind, attrs, start, end in proposals.sections(lines):
        if kind == b"node" and proposals.node_path(attrs) == target:
            _, value = proposals.disabled_property(proposals.property_values(lines, start, end))
            return Request("enable_collision", index["file"], target, index["sha256"],
                           node["type"], value == b"true", bool(node["locked"]))
    raise proposals.Rejected("node_not_found")


def rule(req):
    if not req.disabled:
        return b'{"proposal":null,"rationale":"No disabled collision shape was found."}'
    proposal = {**proposals.ALLOWED, "scene": req.scene, "base_hash": req.base_hash, "enabled": True}
    return json.dumps({"proposal": proposal,
                       "rationale": "Enable the disabled collision shape on the saved dock."}).encode()


def mock(req):
    """Simulate a provider returning serialized data, without a model or network."""
    proposal = None
    if req.disabled:
        proposal = {"schema": 1, "op": "set_collision_enabled", "scene": req.scene,
                    "node": req.node, "base_hash": req.base_hash, "enabled": True}
    return json.dumps({"proposal": proposal, "rationale": "Mock response for the saved shape."}).encode()


def plan(name):
    """Return untrusted proposal bytes for the same validator used for manual files."""
    provider = {"rule": rule, "mock": mock}.get(name)
    if provider is None:
        raise proposals.Rejected("unsupported_planner")
    req = request()
    try:
        reply = provider(req)
    except Exception:
        # A provider error must never trigger a fallback repair or leak provider details.
        raise proposals.Rejected("planner_error") from None
    if not isinstance(reply, bytes):
        raise proposals.Rejected("invalid_planner_reply")
    result = proposals.strict_json(reply)
    reason = result.get("rationale")
    if (set(result) != {"proposal", "rationale"} or not isinstance(reason, str)
            or not reason.strip() or len(reason) > 256 or not reason.isprintable()):
        raise proposals.Rejected("invalid_planner_reply")
    proposal = result["proposal"]
    if proposal is None:
        return None, reason
    if not isinstance(proposal, dict):
        raise proposals.Rejected("invalid_planner_reply")
    if proposal.get("enabled") is False:
        raise proposals.Rejected("outside_task")
    if proposal.get("scene") != req.scene:
        raise proposals.Rejected("unsupported_scene")
    if proposal.get("base_hash") != req.base_hash:
        raise proposals.Rejected("stale_base")
    return json.dumps(proposal, sort_keys=True).encode(), reason
