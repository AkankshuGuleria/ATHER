"""Test one proposal on temporary copies and print the evidence. Never writes the scene.

Run only on the bundled fixture. Temporary copies are not a sandbox.
"""
import argparse
from datetime import datetime, timezone
import difflib
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import negatives
import proposals
import verify
import walk

STEPS = [(check, stage) for stage in ("baseline", "candidate") for check in ("dock", "walk")]


def new_evidence():
    """Start as an error so that only a completed run can become passed."""
    return {"schema": 1, "task": "review",
            "started_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "scene": None, "node": None, "enabled": None,
            "proposal_hash": None, "base_hash": None, "candidate_hash": None, "diff": None,
            "source_unchanged": None,
            "checks": [{"check": check, "stage": stage, "outcome": "skipped", "detail": None}
                       for check, stage in STEPS],
            "status": "error", "reason": "runner_error"}


def dock(scene):
    hits = negatives.stations(scene)
    return hits == 3, f"{hits} of 3 stations"


def traverse(scene):
    lanes = walk.walk(scene)
    return lanes == ("crossed",) * 3, " ".join(lanes)


def check_all(evidence, scenes):
    """Run every check in order. An engine problem leaves the rest skipped."""
    for row in evidence["checks"]:
        run = dock if row["check"] == "dock" else traverse
        try:
            passed, row["detail"] = run(scenes[row["stage"]])
        except subprocess.TimeoutExpired:
            row["outcome"], evidence["reason"] = "timed_out", "engine_timeout"
            return
        except OSError:
            row["outcome"], evidence["reason"] = "error", "engine_unavailable"
            return
        except RuntimeError:
            row["outcome"], evidence["reason"] = "error", "engine_error"
            return
        row["outcome"] = "passed" if passed else "failed"
    good = all(row["outcome"] == "passed" for row in evidence["checks"] if row["stage"] == "candidate")
    evidence.update(status="passed" if good else "failed",
                    reason=None if good else "candidate_failed")


def review(path):
    evidence = new_evidence()
    try:
        try:
            data = Path(path).read_bytes()
        except OSError:
            raise proposals.Rejected("unreadable_proposal") from None
        evidence["proposal_hash"] = hashlib.sha256(data).hexdigest()
        proposal, source, candidate = proposals.check(data)
    except proposals.Rejected as reason:
        evidence.update(status="rejected", reason=str(reason))
        return evidence
    evidence.update({name: proposal[name] for name in ("scene", "node", "enabled", "base_hash")})
    evidence["candidate_hash"] = hashlib.sha256(candidate).hexdigest()
    evidence["diff"] = "".join(difflib.unified_diff(
        source.decode().splitlines(True), candidate.decode().splitlines(True), "saved", "proposed"))
    check_all(evidence, {"baseline": source, "candidate": candidate})
    evidence["source_unchanged"] = source == (verify.GAME / "dock.tscn").read_bytes()
    if not evidence["source_unchanged"]:
        evidence.update(status="failed", reason="source_changed")
    return evidence


def main(argv=None):
    parser = argparse.ArgumentParser(description="Test a proposal without applying it.")
    parser.add_argument("proposal", metavar="FILE", help="proposal in JSON")
    parser.add_argument("--report", metavar="PATH",
                        help="also write a new JSON record, without the diff, below local-results")
    args = parser.parse_args(argv)
    if args.report is not None:
        try:
            verify.report_path(args.report)
        except (OSError, ValueError) as error:
            parser.error(str(error))
    evidence = review(args.proposal)
    if args.report is not None:
        # Reports leave out project content.
        verify.save({key: value for key, value in evidence.items() if key != "diff"}, args.report)
    # One ASCII line, so the editor panel can read it on any system.
    print(json.dumps(evidence))
    return 0 if evidence["status"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
