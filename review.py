"""Test one proposal on copies of the whole project and print the evidence.

Never writes the scene. The project's own scripts run during a test, so the project has to
be trusted once with --trust. Temporary copies are not a sandbox.
"""
import argparse
from datetime import datetime, timezone
import difflib
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import engine
import project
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


def dock(folder, spec):
    hits = verify.parse(*engine.review_check(folder, "check.gd", spec))
    return hits == 3, f"{hits} of 3 stations"


def traverse(folder, spec):
    lanes = walk.parse(*engine.review_check(folder, "walk.gd", spec))
    return lanes == ("crossed",) * 3, " ".join(lanes)


def scene_matches(scene, expected):
    try:
        return project.digest(scene).hex() == expected
    except OSError:
        return False


def check_all(evidence, folders):
    """Run every check in order. An engine problem leaves the rest skipped."""
    for row in evidence["checks"]:
        run = dock if row["check"] == "dock" else traverse
        stage = row["stage"]
        folder = folders[stage]
        scene = folder / evidence["scene"].removeprefix("game/")
        expected = evidence["base_hash" if stage == "baseline" else "candidate_hash"]

        if not scene_matches(scene, expected):
            row["outcome"], evidence["reason"] = "error", "staged_scene_changed"
            return
        try:
            passed, detail = run(folder, evidence["geometry"])
        except subprocess.TimeoutExpired:
            row["outcome"], evidence["reason"] = "timed_out", "engine_timeout"
            return
        except OSError:
            row["outcome"], evidence["reason"] = "error", "engine_unavailable"
            return
        except engine.LoadFailed:
            row["outcome"], evidence["reason"] = "error", "scene_not_loaded"
            return
        except RuntimeError:
            row["outcome"], evidence["reason"] = "error", "engine_error"
            return
        if not scene_matches(scene, expected):
            row["outcome"], evidence["reason"] = "error", "staged_scene_changed"
            return
        row.update(outcome="passed" if passed else "failed", detail=detail)
    good = all(row["outcome"] == "passed" for row in evidence["checks"] if row["stage"] == "candidate")
    evidence.update(status="passed" if good else "failed",
                    reason=None if good else "candidate_failed")


def inputs():
    """Compare project bytes by relative name, including additions and deletions."""
    game = verify.GAME
    return {path.relative_to(game): project.digest(path)
            for path in project.files(game)}


def review(path=None, suggest=None, *, trust=False, planner=None, observe=None):
    """Return the evidence. An observer may add to it, but only after every check has finished."""
    evidence = new_evidence()
    try:
        data = None
        if planner is not None:
            if path is not None or suggest is not None:
                raise proposals.Rejected("conflicting_inputs")
            from planner import plan
            evidence["planner"] = planner
            data, evidence["rationale"] = plan(planner)
            if data is None:
                raise proposals.Rejected("planner_abstained")
        elif suggest is None:
            try:
                data = Path(path).read_bytes()
            except OSError:
                raise proposals.Rejected("unreadable_proposal") from None
        if data is not None:
            evidence["proposal_hash"] = hashlib.sha256(data).hexdigest()
        proposal, source, candidate, locks, spec, raw = proposals.check_inputs(data, suggest)
        if suggest is not None:
            data = json.dumps(proposal, sort_keys=True).encode()
            evidence["proposal_hash"] = hashlib.sha256(data).hexdigest()
    except proposals.Rejected as reason:
        evidence.update(status="rejected", reason=str(reason))
        return evidence
    evidence.update({name: proposal.get(name) for name in ("scene", "node", "enabled", "base_hash", "op")})
    evidence["geometry"] = spec
    scene = spec["scene"].removeprefix("game/")
    evidence["candidate_hash"] = hashlib.sha256(candidate).hexdigest()
    evidence["diff"] = "".join(difflib.unified_diff(
        source.decode().splitlines(True), candidate.decode().splitlines(True), "saved", "proposed"))
    # Checked after the proposal, so the developer sees the change before trusting anything.
    if trust:
        try:
            project.trust(verify.GAME)
        except OSError:
            evidence["reason"] = "trust_write_failed"
            return evidence
    if not project.trusted(verify.GAME):
        evidence.update(status="rejected", reason="untrusted_project")
        return evidence
    try:
        before = inputs()
        with project.staged(verify.GAME, scene,
                            {"baseline": source, "candidate": candidate}) as folders:
            check_all(evidence, folders)
            if observe is not None and evidence["status"] in ("passed", "failed"):
                verdict = evidence["status"], evidence["reason"], json.dumps(evidence["checks"])
                observe(evidence, folders)
                if verdict != (evidence["status"], evidence["reason"], json.dumps(evidence["checks"])):
                    raise RuntimeError("An observer changed the verdict")
    except project.ProjectError as reason:
        evidence.update(status="error", reason=str(reason))
        return evidence
    except OSError:
        evidence.update(status="error", reason="project_copy_failed")
        return evidence
    try:
        evidence["source_unchanged"] = (
            before.get(Path(scene)) == hashlib.sha256(source).digest()
            and before == inputs() and (path is None or Path(path).read_bytes() == data)
            and proposals.read_locks() == locks and proposals.read_checks() == raw)
    except (OSError, project.ProjectError, proposals.Rejected):
        evidence["source_unchanged"] = False
    if not evidence["source_unchanged"]:
        evidence.update(status="failed", reason="source_changed")
    return evidence


def main(argv=None):
    parser = argparse.ArgumentParser(description="Test a proposal without applying it.")
    inputs_group = parser.add_mutually_exclusive_group(required=True)
    inputs_group.add_argument("proposal", nargs="?", metavar="FILE", help="proposal in JSON")
    inputs_group.add_argument("--suggest", choices=("enable", "layer"),
                              help="derive a single change from the saved scene")
    inputs_group.add_argument("--planner", choices=("rule", "mock"),
                              help="try an offline planner for a disabled dock shape")
    parser.add_argument("--report", metavar="PATH",
                        help="also write a new JSON record, without the diff, below local-results")
    parser.add_argument("--trust", action="store_true",
                        help="remember that you trust this project. Its scripts run during a "
                             "test and can do anything your user account can")
    args = parser.parse_args(argv)
    if args.report is not None:
        try:
            verify.report_path(args.report)
        except (OSError, ValueError) as error:
            parser.error(str(error))
    evidence = review(args.proposal, args.suggest, trust=args.trust, planner=args.planner)
    if args.report is not None:
        # Reports leave out project content.
        verify.save({key: value for key, value in evidence.items() if key not in ("diff", "rationale")}, args.report)
    # One ASCII line, so the editor panel can read it on any system.
    print(json.dumps(evidence))
    return 0 if evidence["status"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
