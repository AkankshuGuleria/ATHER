import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import planner
import project
import proposals
import review
import verify
from test_review import CROSSED, EXAMPLE, FELL, SOURCE, engine_check

GOOD = json.loads(EXAMPLE.read_bytes())


def reply(**changes):
    return json.dumps({"proposal": {**GOOD, **changes}, "rationale": "Test suggestion."}).encode()


class PlannerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        game = root / "game"
        game.mkdir()
        self.scene = game / "dock.tscn"
        self.scene.write_bytes(SOURCE)
        for module, name, value in ((verify, "GAME", game), (proposals, "GAME", game),
                                    (verify, "RESULTS", root / "local-results"),
                                    (project, "TRUST", root / "local-trust.json"),
                                    (proposals, "LOCKS", root / "locks.json"),
                                    (proposals, "CHECKS", root / "checks.json")):
            patch = mock.patch.object(module, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def refused(self, reason, **kwargs):
        with mock.patch("project.staged") as stage:
            evidence = review.review(trust=True, **kwargs)
        self.assertEqual((evidence["status"], evidence["reason"]), ("rejected", reason))
        self.assertTrue(all(row["outcome"] == "skipped" for row in evidence["checks"]))
        self.assertFalse(project.TRUST.exists())
        stage.assert_not_called()

    def test_fixture_rule_and_mock_use_one_validator(self):
        with mock.patch("proposals.check_inputs", wraps=proposals.check_inputs) as validate:
            for args in ({"path": EXAMPLE}, {"planner": "rule"}, {"planner": "mock"}):
                with self.subTest(args=args), engine_check((0, 3), (FELL, CROSSED), []) as run:
                    evidence = review.review(**args, trust=True)
                    self.assertEqual(evidence["status"], "passed")
                    self.assertEqual(run.call_count, 4)
                    self.assertEqual(self.scene.read_bytes(), SOURCE)
                    self.assertIn("-disabled = true\n+disabled = false", evidence["diff"])
            self.assertEqual(validate.call_count, 3)
            for call in validate.call_args_list:
                self.assertEqual(json.loads(call.args[0]), GOOD)
                self.assertIsNone(call.args[1])

    def test_only_selected_metadata_reaches_mock(self):
        with mock.patch("planner.mock", wraps=planner.mock) as adapter:
            result = review.review(planner="mock")
        self.assertEqual(result["reason"], "untrusted_project")
        self.assertEqual(vars(adapter.call_args.args[0]), {
            "task": "enable_collision", "scene": GOOD["scene"], "node": GOOD["node"],
            "base_hash": GOOD["base_hash"], "node_type": "CollisionShape3D",
            "disabled": True, "locked": False})

    def test_healthy_scene_abstains_even_with_implicit_default(self):
        for setting in (b"disabled = false", b""):
            self.scene.write_bytes(SOURCE.replace(b"disabled = true", setting))
            for name in ("rule", "mock"):
                self.refused("planner_abstained", planner=name)

    def test_malformed_disabled_is_not_a_healthy_abstention(self):
        for setting in (b"disabled = 1", b"disabled=true", b"disabled = false\ndisabled = false"):
            self.scene.write_bytes(SOURCE.replace(b"disabled = true", setting))
            for name in ("rule", "mock"):
                self.refused("unsupported_property", planner=name)

    def test_manual_and_planners_cannot_bypass_locks(self):
        proposals.LOCKS.write_text(json.dumps({"schema": 1, "locked": {GOOD["scene"]: ["Dock"]}}))
        self.refused("locked", path=EXAMPLE)
        for name in ("rule", "mock"):
            self.refused("locked", planner=name)

    def test_rejected_operations_match_manual_rejections(self):
        path = self.scene.parent.parent / "bad.json"
        for reason, changes in (("unsupported_op", {"op": "apply"}),
                                ("unsupported_node", {"node": "Water"}),
                                ("unsupported_scene", {"scene": "game/other.tscn"}),
                                ("wrong_type", {"enabled": 1}),
                                ("unknown_field", {"trust": True}),
                                ("unknown_field", {"checks": []}),
                                ("stale_base", {"base_hash": "old"})):
            with self.subTest(reason=reason), mock.patch("planner.mock", return_value=reply(**changes)):
                path.write_text(json.dumps({**GOOD, **changes}))
                self.refused(reason, path=path)
                self.refused(reason, planner="mock")

    def test_provider_cannot_disable_a_healthy_shape(self):
        self.scene.write_bytes(verify.proposal(SOURCE))
        with mock.patch("planner.mock", side_effect=lambda req: reply(enabled=False, base_hash=req.base_hash)):
            self.refused("outside_task", planner="mock")

    def test_bad_replies_never_stage(self):
        for response, reason in (
                (None, "invalid_planner_reply"), (b"[]", "invalid_json"),
                (b" " * (proposals.MAX_BYTES + 1), "invalid_json"),
                (b'{"proposal":null,"rationale":"x","status":"passed"}', "invalid_planner_reply"),
                (b'{"proposal":null,"rationale":" "}', "invalid_planner_reply"),
                (b'{"proposal":null,"rationale":"bad\\ntext"}', "invalid_planner_reply"),
                (b'{"proposal":{"op":1,"op":2},"rationale":"x"}', "duplicate_key")):
            with self.subTest(reason=reason), mock.patch("planner.mock", return_value=response):
                self.refused(reason, planner="mock")

    def test_provider_failure_never_falls_back(self):
        with mock.patch("planner.mock", side_effect=TimeoutError("private detail")):
            self.refused("planner_error", planner="mock")
        self.refused("unsupported_planner", planner="unknown")

    def test_resave_during_planning_rejected_before_trust(self):
        def resave(req):
            self.scene.write_bytes(SOURCE + b"\n")
            return reply()
        with mock.patch("planner.mock", side_effect=resave):
            self.refused("stale_base", planner="mock")

    def test_stale_or_ambiguous_index_cannot_supply_context(self):
        with mock.patch("planner.mock") as adapter:
            self.scene.write_bytes(SOURCE.replace(b"Collision\"", b"Renamed\""))
            self.refused("node_not_found", planner="mock")
            self.scene.write_bytes(SOURCE + b'[node name="Dock" type="StaticBody3D" parent="."]\n')
            self.refused("index_unavailable", planner="mock")
            adapter.assert_not_called()

    def test_configured_scene_and_independent_failed_check(self):
        alternate = "game/pier.tscn"
        self.scene.rename(self.scene.with_name("pier.tscn"))
        proposals.CHECKS.write_text(json.dumps({**proposals.DEFAULT_CHECKS, "scene": alternate}))
        with mock.patch("engine.review_check", side_effect=[
                ("DOCK 0/3", 1), ("WALK fell fell fell", 1),
                ("DOCK 3/3", 0), ("WALK crossed fell crossed", 1)]):
            evidence = review.review(planner="mock", trust=True)
        self.assertEqual(evidence["scene"], alternate)
        self.assertEqual(evidence["reason"], "candidate_failed")

    def test_cli_report_omits_free_text_and_diff(self):
        report = verify.RESULTS / "plan.json"
        with contextlib.redirect_stdout(io.StringIO()) as stream:
            self.assertEqual(review.main(["--planner", "rule", "--report", str(report)]), 1)
        preview = json.loads(stream.getvalue())
        self.assertTrue(preview.pop("rationale"))
        self.assertTrue(preview.pop("diff"))
        self.assertEqual(json.loads(report.read_text()), preview)

    def test_manual_makes_no_planner_calls(self):
        with mock.patch.dict("sys.modules", {"planner": None, "scene_index": None}):
            self.assertEqual(review.review(EXAMPLE)["reason"], "untrusted_project")
            self.assertEqual(review.review(suggest="enable")["reason"], "untrusted_project")
