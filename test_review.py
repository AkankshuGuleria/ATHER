import contextlib
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

import engine
import project
import proposals
import review
import verify

SOURCE = (verify.GAME / "dock.tscn").read_bytes()
EXAMPLE = verify.ROOT / "examples" / "enable-dock.json"
CROSSED, FELL = ("crossed",) * 3, ("fell",) * 3


def engine_check(stations, lanes, seen):
    """Stand in for the engine. Record the tested scenes and reply in Godot's format."""
    replies = {"check.gd": iter(stations), "walk.gd": iter(lanes)}

    def check(folder, script, spec):
        seen.append((script, (folder / "dock.tscn").read_bytes()))
        reply = next(replies[script])
        if isinstance(reply, Exception):
            raise reply
        if script == "check.gd":
            return f"DOCK {reply}/3\n", 0 if reply == 3 else 1
        return f"WALK {' '.join(reply)}\n", 0 if reply == CROSSED else 1
    return mock.patch("engine.review_check", side_effect=check)


class ReviewTests(unittest.TestCase):
    def setUp(self):
        config = tempfile.TemporaryDirectory()
        self.addCleanup(config.cleanup)
        mock.patch.object(proposals, "CHECKS", Path(config.name) / "checks.json").start()
        self.trust = mock.patch("project.trusted", return_value=True)
        self.trust.start()
        self.addCleanup(mock.patch.stopall)

    def go(self, stations=(0, 3), lanes=(FELL, CROSSED), path=EXAMPLE):
        self.seen = []
        with engine_check(stations, lanes, self.seen):
            return review.review(path)

    def outcomes(self, evidence):
        return [row["outcome"] for row in evidence["checks"]]

    def test_rejected_suggestion_cannot_record_trust(self):
        with mock.patch("project.trust") as remember, contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(review.main(["--suggest", "layer", "--trust"]), 1)
        self.assertEqual(json.loads(out.getvalue())["reason"], "no_change")
        remember.assert_not_called()

    def test_trust_write_failure_returns_evidence(self):
        with mock.patch("project.trust", side_effect=OSError), mock.patch("project.staged") as stage:
            evidence = review.review(suggest="enable", trust=True)
        stage.assert_not_called()
        self.assertEqual((evidence["status"], evidence["reason"]), ("error", "trust_write_failed"))

    def test_generated_preview_needs_trust(self):
        with mock.patch("project.trusted", return_value=False), mock.patch("project.staged") as stage:
            evidence = review.review(suggest="enable")
        stage.assert_not_called()
        self.assertEqual(evidence["reason"], "untrusted_project")
        self.assertIn("+disabled = false", evidence["diff"])
        self.assertEqual(len(evidence["proposal_hash"]), 64)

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
        self.assertEqual(self.seen, [("check.gd", SOURCE), ("walk.gd", SOURCE),
                                     ("check.gd", fixed), ("walk.gd", fixed)])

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
        self.assertEqual(self.seen, [])
        self.assertEqual(self.go(path=Path("none.json"))["reason"], "unreadable_proposal")

    def test_engine_problems_skip_the_rest(self):
        for problem, outcome, reason in (
                (subprocess.TimeoutExpired("godot", 30), "timed_out", "engine_timeout"),
                (FileNotFoundError(), "error", "engine_unavailable"),
                (engine.LoadFailed(), "error", "scene_not_loaded"),
                (RuntimeError(), "error", "engine_error")):
            with self.subTest(reason=reason):
                evidence = self.go(stations=(0, problem))
                self.assertEqual((evidence["status"], evidence["reason"]), ("error", reason))
                self.assertEqual(self.outcomes(evidence), ["failed", "failed", outcome, "skipped"])

    def test_untrusted_project_runs_nothing(self):
        with mock.patch("project.trusted", return_value=False), \
                mock.patch("project.staged") as staged:
            evidence = self.go()
        self.assertEqual((evidence["status"], evidence["reason"]), ("rejected", "untrusted_project"))
        self.assertEqual(self.outcomes(evidence), ["skipped"] * 4)
        self.assertIn("+disabled = false", evidence["diff"])
        self.assertEqual(self.seen, [])
        staged.assert_not_called()

    def test_changed_staged_scene_invalidates_engine_success(self):
        def rewrite(folder, script, spec):
            (folder / "dock.tscn").write_bytes(b"changed by project")
            return "DOCK 3/3", 0

        with mock.patch("engine.review_check", side_effect=rewrite) as run:
            result = review.review(EXAMPLE)
        self.assertEqual((result["status"], result["reason"]), ("error", "staged_scene_changed"))
        self.assertEqual(self.outcomes(result), ["error", "skipped", "skipped", "skipped"])
        self.assertTrue(result["source_unchanged"])
        run.assert_called_once()

    def test_cleanup_error_overrides_completed_checks(self):
        @contextlib.contextmanager
        def broken_cleanup(game, scene, versions):
            with stage(game, scene, versions) as folders:
                yield folders
            raise OSError("cleanup failed")

        stage = project.staged
        with mock.patch("project.staged", broken_cleanup):
            result = self.go()
        self.assertEqual((result["status"], result["reason"]), ("error", "project_copy_failed"))

    def test_copy_problems_are_errors(self):
        for reason in ("project_has_links", "import_timeout"):
            with self.subTest(reason=reason), \
                    mock.patch("project.staged", side_effect=project.ProjectError(reason)):
                evidence = self.go()
                self.assertEqual((evidence["status"], evidence["reason"]), ("error", reason))
                self.assertEqual(self.outcomes(evidence), ["skipped"] * 4)

    def test_trust_option_is_remembered(self):
        self.trust.stop()
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(project, "TRUST", Path(tmp) / "trust.json"), \
                engine_check((0, 3) * 2, (FELL, CROSSED) * 2, []), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(review.main([str(EXAMPLE)]), 1)
            self.assertFalse(project.TRUST.exists())
            self.assertEqual(review.main([str(EXAMPLE), "--trust"]), 0)
            self.assertEqual(review.main([str(EXAMPLE)]), 0)

    def test_source_change_is_not_a_pass(self):
        with mock.patch.object(proposals, "GAME", verify.GAME), tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "dock.tscn").write_bytes(SOURCE + b"\n")
            with mock.patch.object(verify, "GAME", Path(tmp)):
                evidence = self.go()
        self.assertEqual((evidence["status"], evidence["reason"], evidence["source_unchanged"]),
                         ("failed", "source_changed", False))

    def test_changed_inputs_invalidate_passing_checks(self):
        check_all = review.check_all
        for change in ("script", "proposal", "locks", "delete", "checks"):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                game = root / "game"
                game.mkdir()
                scene = game / "dock.tscn"
                scene.write_bytes(SOURCE)
                script = game / "lab.gd"
                script.write_bytes(b"extends Node")
                proposal = root / "proposal.json"
                proposal.write_bytes(EXAMPLE.read_bytes())
                locks = root / "locks.json"

                def run(evidence, folders):
                    check_all(evidence, folders)
                    if change == "delete":
                        scene.unlink()
                    elif change == "checks":
                        proposals.CHECKS.write_text(json.dumps(proposals.DEFAULT_CHECKS))
                    elif change == "locks":
                        locks.write_text('{"schema":1,"locked":{}}')
                    else:
                        path = script if change == "script" else proposal
                        path.write_bytes(path.read_bytes() + b" ")

                with mock.patch.object(verify, "GAME", game), mock.patch.object(proposals, "GAME", game), \
                        mock.patch.object(proposals, "LOCKS", locks), mock.patch("review.check_all", run):
                    evidence = self.go(path=proposal)
                self.assertEqual(self.outcomes(evidence)[2:], ["passed", "passed"])
                self.assertEqual((evidence["status"], evidence["reason"], evidence["source_unchanged"]),
                                 ("failed", "source_changed", False))

    def test_command_output_and_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            results = Path(tmp).resolve() / "local-results"
            with mock.patch.object(verify, "RESULTS", results), \
                    engine_check((0, 3, 0, 1), (FELL, CROSSED) * 2, []), \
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
