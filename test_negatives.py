import contextlib
import io
import subprocess
import unittest
from unittest import mock

import negatives
import verify

SOURCE = (verify.GAME / "dock.tscn").read_bytes()


def reply(text, code):
    return mock.patch("verify.subprocess.run",
                      return_value=subprocess.CompletedProcess([], code, text, ""))


class NegativeTests(unittest.TestCase):
    def test_only_named_docks_may_pass(self):
        passing = [name for name, (_, hits) in negatives.table(SOURCE).items() if hits == 3]
        self.assertEqual(passing, ["correct fix", "healthy dock above another body",
                                   "wall across the deck (walk.py only)"])

    def test_scenes_are_distinct(self):
        scenes = [scene for scene, _ in negatives.table(SOURCE).values()]
        self.assertEqual(len(set(scenes)), len(scenes))

    def test_station_count_is_reported(self):
        for text, code, hits in (("DOCK 3/3\n", 0, 3), ("DOCK 1/3\n", 1, 1)):
            with self.subTest(text=text), reply(text, code):
                self.assertEqual(negatives.stations(SOURCE), hits)

    def test_engine_error_is_not_a_detection(self):
        for text, code in (("SCRIPT ERROR: boom\nDOCK 0/3\n", 1), ("", 1), ("DOCK 0/3\n", 0)):
            with self.subTest(text=text), reply(text, code), self.assertRaises(RuntimeError):
                negatives.stations(SOURCE)

    def test_timeout_is_not_a_detection(self):
        with mock.patch("verify.subprocess.run", side_effect=subprocess.TimeoutExpired("godot", 30)):
            with self.assertRaises(subprocess.TimeoutExpired):
                negatives.main()

    def test_undetected_fault_fails(self):
        with mock.patch("negatives.stations", return_value=3):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(negatives.main(), 1)
        self.assertIn("FAIL | 12 unexpected", out.getvalue())
