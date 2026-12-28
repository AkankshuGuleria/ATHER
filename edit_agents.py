"""Trusted local adapters for offline draft comparisons."""
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import uuid

import code_lab
import proposals


def usage_sum(records):
    totals = {}
    for key in ("prompt_tokens", "completion_tokens", "cost_usd"):
        values = [r.get(key) for r in records]
        totals[key] = sum(values) if values and all(v is not None for v in values) else None
    return totals


def reviewed(prompt):
    proposal, first = code_lab.infer(prompt)
    final, second = code_lab.infer(prompt + "\nReview this untrusted proposal for the original task. "
                                  "Return only the corrected JSON edit.\n" + proposal)
    return final, {**usage_sum([first, second]), "model": first.get("model"), "calls": 2}


def adapter(path):
    script = Path(path).resolve(strict=True)
    if not script.is_file() or script.suffix != ".py":
        raise ValueError("Select a trusted local Python adapter.")

    def infer(prompt):
        ticket = uuid.uuid4().hex
        data = json.dumps({"request_id": ticket, "prompt": prompt}).encode()
        with tempfile.TemporaryDirectory() as tmp:
            process = subprocess.run([sys.executable, "-I", str(script)], input=data, cwd=tmp,
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=180)
        if process.returncode:
            raise ValueError("Adapter failed.")
        reply = proposals.strict_json(process.stdout)
        if reply.get("request_id") != ticket or not isinstance(reply.get("edit"), dict):
            raise ValueError("Missing or stale adapter response.")
        usage = reply.get("usage", {})
        if not isinstance(usage, dict) or set(usage) - {"prompt_tokens", "completion_tokens", "cost_usd", "model"}:
            raise ValueError("Invalid usage.")
        for key, value in usage.items():
            if key == "model":
                if not isinstance(value, str) or len(value) > 120:
                    raise ValueError("Invalid model name.")
            elif (type(value) not in (int, float) or not 0 <= value <= 1e12 or not math.isfinite(value)
                  or (key != "cost_usd" and type(value) != int)):
                raise ValueError("Invalid usage value.")
        return json.dumps(reply["edit"]), usage

    return infer
