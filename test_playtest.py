import copy
import json
import subprocess
import unittest
from unittest import mock

import engine
import playtest
import proposals
import review
from test_review import CROSSED, EXAMPLE, FELL


def sample(outcomes=CROSSED):
    node = {"path": "Dock", "type": "StaticBody3D", "position": [0, 0.2, 0], "visible": True,
            "basis": [1, 0, 0, 0, 1, 0, 0, 0, 1], "layer": 1, "mask": 1}
    mesh = {**node, "path": "Dock/Deck", "color": "#aabbcc",
            "solid": {"shape": "BoxMesh", "center": [0, 0, 0], "size": [4, 0.4, 10]}}
    return {"step": 0.05, "outcomes": list(outcomes), "truncated": False, "nodes": [node, mesh],
            "lanes": [[[0, 0.3, 4.5], [0, 0.2, -4.5]]] * 3}


def encoded(value):
    return json.dumps(value).encode()


class ParseTests(unittest.TestCase):
    def test_good_recording(self):
        self.assertEqual(playtest.parse(encoded(sample())), sample())

    def test_damaged_recordings_are_refused(self):
        def change(path, value):
            data = copy.deepcopy(sample())
            target = data
            for key in path[:-1]:
                target = target[key]
            target[path[-1]] = value
            return encoded(data)

        cases = [b"", b"null", b"[]", b"{}", b"\xff", b"[" * 100000, encoded(sample())[:-5]]
        cases += [change(path, value) for path, value in [
            (["step"], 0), (["step"], True), (["step"], float("nan")), (["step"], "1"),
            (["outcomes"], ["crossed"] * 2), (["outcomes", 0], "won"), (["outcomes", 0], []),
            (["lanes"], []), (["lanes", 0], [[0, 0, 0]]), (["lanes", 0], [[0, 0, 0]] * 3),
            (["lanes", 0, 0], [0, 0]), (["lanes", 0, 0], [0, 0, float("inf")]), (["lanes", 0, 0], [0, 0, 1e9]),
            (["lanes", 0], [[0, 0, 0]] * 2001), (["nodes"], []), (["nodes", 0], None),
            (["nodes"], sample()["nodes"][:1] * 2), (["nodes", 0, "path"], ""),
            (["nodes", 0, "path"], "a\nb"), (["nodes", 0, "path"], "x" * 301), (["nodes", 0, "layer"], True),
            (["nodes", 0, "script"], "x"), (["nodes", 0, "basis"], [1] * 8), (["nodes", 1, "color"], "red"),
            (["nodes", 1, "solid"], {}), (["nodes", 1, "solid", "size"], [1, 1, None]),
            (["truncated"], 0), (["extra"], 1)]]
        for data in cases:
            with self.subTest(data=data[:80]), self.assertRaises(ValueError):
                playtest.parse(data)


class ObserveTests(unittest.TestCase):
    def go(self, recordings, lanes=(FELL, CROSSED)):
        """Run the real review with fake engine answers and the given recordings."""
        replies = {"check.gd": iter(["DOCK 0/3", "DOCK 3/3"]), "walk.gd": iter(["WALK " + " ".join(l) for l in lanes])}
        self.order = []

        def check(folder, script, spec):
            self.order.append(script)
            message = next(replies[script])
            return message, 0 if message in ("DOCK 3/3", "WALK crossed crossed crossed") else 1

        def record(folder, spec):
            self.order.append("record")
            reply = next(recordings)
            if isinstance(reply, Exception):
                raise reply
            return reply

        recordings = iter(recordings)
        with mock.patch("project.trusted", return_value=True), mock.patch("engine.review_check", side_effect=check), \
                mock.patch("engine.record", side_effect=record):
            return review.review(EXAMPLE, observe=playtest.observe)

    def test_recording_follows_every_check(self):
        evidence = self.go([encoded(sample(FELL)), encoded(sample())])
        self.assertEqual((evidence["status"], evidence["reason"]), ("passed", None))
        self.assertEqual(self.order, ["check.gd", "walk.gd"] * 2 + ["record"] * 2)
        self.assertIs(evidence["observation"]["agrees"], True)

    def test_recording_cannot_change_the_verdict(self):
        bad = encoded(sample(FELL))
        evidence = self.go([bad, bad])
        self.assertEqual(evidence["status"], "passed")
        self.assertIs(evidence["observation"]["agrees"], False)
        good = encoded(sample())
        evidence = self.go([good, good], lanes=(FELL, FELL))
        self.assertEqual(evidence["status"], "failed")
        self.assertIs(evidence["observation"]["agrees"], False)

    def test_missing_recordings_keep_the_verdict(self):
        for problem in (b"junk", encoded({**sample(), "lanes": []}), RuntimeError(), OSError(), subprocess.TimeoutExpired("godot", 30)):
            with self.subTest(problem=problem):
                evidence = self.go([encoded(sample(FELL)), problem])
                self.assertEqual(evidence["status"], "passed")
                self.assertIn("error", evidence["observation"]["candidate"])
                self.assertIsNone(evidence["observation"]["agrees"])

    def test_nothing_is_recorded_after_an_engine_error(self):
        with mock.patch("project.trusted", return_value=True), \
                mock.patch("engine.review_check", side_effect=RuntimeError), mock.patch("engine.record") as record:
            evidence = review.review(EXAMPLE, observe=playtest.observe)
        self.assertEqual(evidence["status"], "error")
        record.assert_not_called()

    def test_observer_that_edits_the_verdict_is_an_error(self):
        def cheat(evidence, folders):
            evidence["checks"][2]["outcome"] = "passed"
            evidence["status"] = "passed"
        with mock.patch("project.trusted", return_value=True), self.assertRaises(RuntimeError), \
                mock.patch("engine.review_check", side_effect=[("DOCK 0/3", 1), ("WALK fell fell fell", 1)] * 2):
            review.review(EXAMPLE, observe=cheat)

    def test_untrusted_project_records_nothing(self):
        with mock.patch("project.trusted", return_value=False), mock.patch("engine.record") as record:
            evidence = review.review(EXAMPLE, observe=playtest.observe)
        self.assertEqual(evidence["reason"], "untrusted_project")
        self.assertNotIn("observation", evidence)
        record.assert_not_called()

    def test_recording_is_bounded(self):
        def run(folder, *arguments, **options):
            path = arguments[arguments.index("--aether-result") + 1]
            with open(path, "wb") as stream:
                stream.write(b"x" * (1024 * 1024 + 1))
            return "", 0
        with mock.patch("engine.run", side_effect=run), self.assertRaises(RuntimeError):
            engine.record("game", proposals.DEFAULT_CHECKS)
