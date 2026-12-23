import contextlib
import io
import subprocess
import unittest
from unittest import mock

import walk
from verify import GAME, proposal

SOURCE = (GAME / "dock.tscn").read_bytes()
CROSSED = "WALK crossed crossed crossed\n"


class FixtureTests(unittest.TestCase):
    def test_only_the_fix_is_expected_to_cross(self):
        table = walk.fixtures(SOURCE)
        good = [name for name, (_, lanes) in table.items() if lanes == ("crossed",) * 3]
        self.assertEqual(good, ["correct fix"])
        self.assertEqual(table["correct fix"][0], proposal(SOURCE))
        self.assertEqual(table["original, collider disabled"][0], SOURCE)

    def test_scenes_are_distinct(self):
        scenes = [scene for scene, _ in walk.fixtures(SOURCE).values()]
        self.assertEqual(len(set(scenes)), len(scenes))

    def test_edited_fixture_rejected(self):
        with self.assertRaises(ValueError):
            walk.fixtures(SOURCE.replace(b"4, 0.4, 10", b"5, 0.4, 10"))


class ParseTests(unittest.TestCase):
    def test_accepts_consistent_evidence(self):
        self.assertEqual(walk.parse("Godot\n" + CROSSED, 0), ("crossed",) * 3)
        self.assertEqual(walk.parse("WALK fell crossed late\n", 1), ("fell", "crossed", "late"))

    def test_rejects_bad_evidence(self):
        for log, code in (("", 0), ("", 1), (CROSSED * 2, 0), ("WALK crossed crossed\n", 0),
                          ("WALK crossed crossed skipped\n", 1), (CROSSED, 1),
                          ("WALK fell fell fell\n", 0), ("SCRIPT ERROR: boom\n" + CROSSED, 0)):
            with self.subTest(log=log, code=code), self.assertRaises(RuntimeError):
                walk.parse(log, code)


class RunnerTests(unittest.TestCase):
    def test_timeout_is_not_a_pass(self):
        with mock.patch("engine.subprocess.run", side_effect=subprocess.TimeoutExpired("godot", 30)):
            with self.assertRaises(subprocess.TimeoutExpired):
                walk.main()

    def test_undetected_fault_fails(self):
        with mock.patch("walk.walk", return_value=("crossed",) * 3):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(walk.main(), 1)
        self.assertIn("FAIL | 7 unexpected", out.getvalue())
