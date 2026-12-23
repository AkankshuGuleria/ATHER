import contextlib
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

import proposals
import review
import verify

SOURCE = (verify.GAME / "dock.tscn").read_bytes()
EXAMPLE = verify.ROOT / "examples" / "enable-dock.json"
CROSSED, FELL = ("crossed",) * 3, ("fell",) * 3


class ReviewTests(unittest.TestCase):
    def go(self, stations=(0, 3), lanes=(FELL, CROSSED), path=EXAMPLE):
        with mock.patch("negatives.stations", side_effect=stations) as self.stations:
            with mock.patch("walk.walk", side_effect=lanes) as self.walk:
                return review.review(path)

    def outcomes(self, evidence):
        return [row["outcome"] for row in evidence["checks"]]

    def test_passed(self):
        evidence = self.go()
        fixed = verify.proposal(SOURCE)
        self.assertEqual((evidence["status"], evidence["reason"]), ("passed", None))
        self.assertEqual(evidence["checks"], [
            {"check": "dock", "stage": "baseline", "outcome": "failed", "detail": "0 of 3 stations"},
            {"check": "walk", "stage": "baseline", "outcome": "failed", "detail": "fell fell fell"},
            {"check": "dock", "stage": "candidate", "outcome": "passed", "detail": "3 of 3 stations"},
            {"check": "walk", "stage": "candidate", "outcome": "passed",
             "detail": "crossed crossed crossed"}])
        self.assertEqual(evidence["base_hash"], hashlib.sha256(SOURCE).hexdigest())
        self.assertEqual(evidence["candidate_hash"], hashlib.sha256(fixed).hexdigest())
        self.assertEqual(evidence["proposal_hash"], hashlib.sha256(EXAMPLE.read_bytes()).hexdigest())
        self.assertIn("-disabled = true\n+disabled = false\n", evidence["diff"])
        self.assertTrue(evidence["source_unchanged"])
        self.assertEqual([call.args[0] for call in self.stations.call_args_list], [SOURCE, fixed])
        self.assertEqual([call.args[0] for call in self.walk.call_args_list], [SOURCE, fixed])

    def test_either_failing_check_fails(self):
        for stations, lanes in (((0, 2), (FELL, CROSSED)), ((0, 3), (FELL, ("late",) * 3))):
            with self.subTest(stations=stations, lanes=lanes):
                evidence = self.go(stations, lanes)
                self.assertEqual((evidence["status"], evidence["reason"]), ("failed", "candidate_failed"))

    def test_rejected_runs_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.json"
            path.write_text(EXAMPLE.read_text().replace("7efd", "0000"))
            evidence = self.go(path=path)
        self.assertEqual((evidence["status"], evidence["reason"]), ("rejected", "stale_base"))
        self.assertEqual(self.outcomes(evidence), ["skipped"] * 4)
        self.stations.assert_not_called()
        self.walk.assert_not_called()
        self.assertEqual(self.go(path=Path("none.json"))["reason"], "unreadable_proposal")

    def test_engine_problems_skip_the_rest(self):
        for problem, outcome, reason in (
                (subprocess.TimeoutExpired("godot", 30), "timed_out", "engine_timeout"),
                (FileNotFoundError(), "error", "engine_unavailable"),
                (RuntimeError(), "error", "engine_error")):
            with self.subTest(reason=reason):
                evidence = self.go(stations=(0, problem))
                self.assertEqual((evidence["status"], evidence["reason"]), ("error", reason))
                self.assertEqual(self.outcomes(evidence), ["failed", "failed", outcome, "skipped"])

    def test_source_change_is_not_a_pass(self):
        with mock.patch.object(proposals, "GAME", verify.GAME), tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "dock.tscn").write_bytes(SOURCE + b"\n")
            with mock.patch.object(verify, "GAME", Path(tmp)):
                evidence = self.go()
        self.assertEqual((evidence["status"], evidence["reason"], evidence["source_unchanged"]),
                         ("failed", "source_changed", False))

    def test_command_output_and_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            results = Path(tmp).resolve() / "local-results"
            with mock.patch.object(verify, "RESULTS", results), \
                    mock.patch("negatives.stations", side_effect=(0, 3, 0, 1)), \
                    mock.patch("walk.walk", side_effect=(FELL, CROSSED) * 2), \
                    contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(review.main([str(EXAMPLE), "--report", str(results / "a.json")]), 0)
                self.assertEqual(review.main([str(EXAMPLE)]), 1)
            saved = json.loads((results / "a.json").read_text())
            self.assertEqual([item.name for item in results.iterdir()], ["a.json"])
        lines = out.getvalue().splitlines()
        self.assertEqual(len(lines), 2)
        printed = json.loads(lines[0])
        self.assertIn("disabled", printed.pop("diff"))
        self.assertEqual(saved, printed)
