import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

import verify

BANNER = "Godot Engine v4.8.stable.official.abc - https://godotengine.org\n\n"
KEYS = {"schema", "task", "started_utc", "engine", "fixture", "source_hash", "candidate_hash",
        "source_unchanged", "checks", "status", "reason"}


def link(target, path):
    """Link a folder. Windows junctions need no special privilege."""
    if os.name == "nt":
        import _winapi
        _winapi.CreateJunction(str(target), str(path))
    else:
        os.symlink(target, path)


class ReportCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        shutil.copytree(verify.GAME, self.root / "game")
        self.results = self.root / "local-results"
        for name, value in (("GAME", self.root / "game"), ("RESULTS", self.results)):
            patch = mock.patch.object(verify, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.path = self.results / "run.json"

    def go(self, *replies, path=None):
        """Run main with one (output, exit code) or exception for each engine call."""
        effects = [reply if isinstance(reply, Exception)
                   else subprocess.CompletedProcess([], reply[1], BANNER + reply[0], "")
                   for reply in replies]
        with mock.patch("verify.subprocess.run", side_effect=effects) as self.engine:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                verify.main(["--report", str(path or self.path)])

    def fails(self, error, status, reason, *replies):
        with self.assertRaises(error):
            self.go(*replies)
        record = json.loads(self.path.read_text())
        self.assertEqual(set(record), KEYS)
        self.assertEqual((record["status"], record["reason"]), (status, reason))
        return record


class RecordTests(ReportCase):
    def test_passed(self):
        self.go(("DOCK 0/3\n", 1), ("DOCK 3/3\n", 0))
        record = json.loads(self.path.read_text())
        source = (verify.GAME / "dock.tscn").read_bytes()
        self.assertRegex(record.pop("started_utc"), r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertEqual(record, {
            "schema": 1, "task": "dock", "engine": "4.8.stable.official.abc",
            "fixture": "game/dock.tscn",
            "source_hash": hashlib.sha256(source).hexdigest(),
            "candidate_hash": hashlib.sha256(verify.proposal(source)).hexdigest(),
            "source_unchanged": True,
            "checks": [{"stage": "baseline", "hits": 0, "exit": 1},
                       {"stage": "candidate", "hits": 3, "exit": 0}],
            "status": "passed", "reason": None})

    def test_mismatch_is_failed(self):
        record = self.fails(RuntimeError, "failed", "candidate_mismatch",
                            ("DOCK 0/3\n", 1), ("DOCK 2/3\n", 1))
        self.assertEqual(record["checks"][1], {"stage": "candidate", "hits": 2, "exit": 1})

    def test_healthy_baseline_is_failed(self):
        self.fails(RuntimeError, "failed", "baseline_mismatch", ("DOCK 3/3\n", 0))

    def test_timeout(self):
        record = self.fails(subprocess.TimeoutExpired, "error", "engine_timeout",
                            ("DOCK 0/3\n", 1), subprocess.TimeoutExpired("godot", 30))
        self.assertEqual(record["checks"][1], {"stage": "candidate", "hits": None, "exit": None})
        self.assertTrue(record["source_unchanged"])

    def test_missing_engine(self):
        record = self.fails(FileNotFoundError, "error", "engine_unavailable", FileNotFoundError())
        self.assertIsNone(record["engine"])

    def test_engine_text_is_not_recorded(self):
        self.fails(RuntimeError, "error", "engine_error",
                   ("SCRIPT ERROR: C:/Users/someone/secret\nDOCK 0/3\n", 1))
        text = self.path.read_text()
        self.assertNotIn("someone", text)
        self.assertNotIn(self.root.name, text)

    def test_contradictory_evidence_is_error(self):
        for number, reply in enumerate((("DOCK 0/3\n", 0), ("DOCK 0/3\nDOCK 0/3\n", 1), ("", 1))):
            with self.subTest(reply=reply):
                self.path = self.results / f"run{number}.json"
                self.fails(RuntimeError, "error", "engine_error", reply)

    def test_edited_fixture(self):
        scene = verify.GAME / "dock.tscn"
        scene.write_bytes(verify.proposal(scene.read_bytes()))
        record = self.fails(ValueError, "error", "unexpected_fixture")
        self.assertIsNone(record["candidate_hash"])

    def test_source_changed(self):
        def edit(*args, **kwargs):
            with open(verify.GAME / "dock.tscn", "ab") as file:
                file.write(b"\n")
            return subprocess.CompletedProcess([], 0, "DOCK 3/3\n", "")
        replies = iter((lambda *a, **k: subprocess.CompletedProcess([], 1, "DOCK 0/3\n", ""), edit))
        with mock.patch("verify.subprocess.run", side_effect=lambda *a, **k: next(replies)(*a, **k)):
            with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(RuntimeError):
                verify.main(["--report", str(self.path)])
        record = json.loads(self.path.read_text())
        self.assertEqual((record["status"], record["reason"], record["source_unchanged"]),
                         ("failed", "source_changed", False))


class PathTests(ReportCase):
    def rejected(self, path):
        with self.assertRaises(SystemExit) as caught:
            self.go(path=path)
        self.assertEqual(caught.exception.code, 2)
        self.engine.assert_not_called()

    def test_existing_report_kept(self):
        self.results.mkdir()
        self.path.write_text("keep")
        self.rejected(self.path)
        self.assertEqual(self.path.read_text(), "keep")

    def test_outside_and_odd_names_rejected(self):
        self.results.mkdir()
        for path in (self.root / "run.json", self.results / ".." / "run.json",
                     self.results / "missing" / "run.json", self.results, self.results / "run.txt",
                     self.results / "a.json:b.json", self.root / "local-results2" / "run.json"):
            with self.subTest(path=path):
                self.rejected(path)
        self.assertEqual(list(self.results.iterdir()), [])

    def test_linked_folder_rejected(self):
        outside = self.root / "outside"
        outside.mkdir()
        self.results.mkdir()
        link(outside, self.results / "inner")
        self.rejected(self.results / "inner" / "run.json")
        self.assertEqual(list(outside.iterdir()), [])

    def test_linked_results_rejected(self):
        outside = self.root / "outside"
        outside.mkdir()
        link(outside, self.results)
        self.rejected(self.path)
        self.assertEqual(list(outside.iterdir()), [])

    def test_report_created_during_run_is_kept(self):
        def race(*args, **kwargs):
            self.results.mkdir()
            self.path.write_text("keep")
            return subprocess.CompletedProcess([], 1, "DOCK 0/3\n", "")
        replies = iter((race, lambda *a, **k: subprocess.CompletedProcess([], 0, "DOCK 3/3\n", "")))
        with mock.patch("verify.subprocess.run", side_effect=lambda *a, **k: next(replies)(*a, **k)):
            with contextlib.redirect_stdout(io.StringIO()) as out, self.assertRaises(ValueError):
                verify.main(["--report", str(self.path)])
        self.assertEqual(self.path.read_text(), "keep")
        self.assertNotIn("PASS", out.getvalue())

    def test_no_report_by_default(self):
        replies = [subprocess.CompletedProcess([], 1, "DOCK 0/3\n", ""),
                   subprocess.CompletedProcess([], 0, "DOCK 3/3\n", "")]
        with mock.patch("verify.subprocess.run", side_effect=replies):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                verify.main([])
        self.assertIn("PASS", out.getvalue())
        self.assertFalse(self.results.exists())
