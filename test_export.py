import contextlib
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock
import zipfile
import zlib

import check_export
import engine
import export_template
import verify

GOOD = "WALK crossed crossed crossed"
BAD = "WALK fell fell fell"


class ExportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name).resolve()
        self.binary = self.folder / "dock.exe"

    def test_only_verified_template_extracted(self):
        archive = self.folder / "templates.tpz"
        name = export_template.NAMES[check_export.sys.platform]
        with zipfile.ZipFile(archive, "w") as package:
            package.writestr("templates/" + name, b"native")
            package.writestr("templates/other", b"unrelated")
        with mock.patch.dict("os.environ", {"GODOT_TEMPLATES": str(archive)}):
            with self.assertRaisesRegex(ValueError, "checksum mismatch"):
                export_template.verified(self.folder)
            self.assertFalse((self.folder / name).exists())
            with mock.patch.object(export_template, "SHA256", hashlib.sha256(archive.read_bytes()).hexdigest()), \
                    mock.patch.dict(export_template.BINARIES, {check_export.sys.platform: hashlib.sha256(b"native").hexdigest()}):
                self.assertEqual(export_template.verified(self.folder).read_bytes(), b"native")
        self.assertFalse((self.folder / "other").exists())

    def test_native_download_checks_both_hashes_and_reuses_verified_cache(self):
        name = export_template.native_name()
        platform = check_export.sys.platform
        packed = zlib.compress(b"native")[2:-4]
        hashes = {platform: ("0-7", hashlib.sha256(packed).hexdigest())}
        with mock.patch.object(verify, "RESULTS", self.folder), \
                mock.patch.dict(export_template.STREAMS, hashes), \
                mock.patch("subprocess.run") as fetch:
            fetch.return_value.stdout = b"corrupt"
            with self.assertRaisesRegex(ValueError, "Compressed template"):
                export_template.prepare()
            fetch.return_value.stdout = packed
            with self.assertRaisesRegex(ValueError, "Native release"):
                export_template.prepare()
            self.assertFalse((self.folder / name).exists())
            with mock.patch.dict(export_template.BINARIES, {platform: hashlib.sha256(b"native").hexdigest()}):
                self.assertEqual(export_template.prepare().read_bytes(), b"native")
                self.assertEqual(export_template.prepare(), self.folder / name)
                (self.folder / name).write_bytes(b"changed")
                with self.assertRaisesRegex(ValueError, "checksum mismatch"):
                    export_template.prepare()
                self.assertEqual((self.folder / name).read_bytes(), b"changed")
            self.assertEqual(fetch.call_count, 3)

    def test_missing_cache_cannot_initiate_download(self):
        with mock.patch.object(verify, "RESULTS", self.folder), mock.patch.dict("os.environ", GODOT_TEMPLATES=""), \
                mock.patch("subprocess.run") as fetch:
            with self.assertRaisesRegex(ValueError, "offline test"):
                export_template.verified(self.folder)
            fetch.assert_not_called()

    def test_stage_excludes_editor_and_planner(self):
        files = check_export.inputs()
        fixed = verify.proposal(files["dock.tscn"])
        check_export.stage(self.folder, files, fixed, self.binary)
        self.assertEqual({p.name for p in self.folder.iterdir()},
                         {"dock.tscn", "dock_route.gd", "export_probe.gd", "project.godot", "export_presets.cfg"})
        project = (self.folder / "project.godot").read_text()
        self.assertNotIn("editor_plugins", project)
        self.assertIn('run/main_scene="res://dock.tscn"', project)
        self.assertEqual((self.folder / "dock.tscn").read_bytes(), fixed)
        self.assertEqual((self.folder / "dock_route.gd").read_bytes(), files["dock_route.gd"])

    def test_export_needs_both_files_and_clean_log(self):
        files = check_export.inputs()
        for result in [("ERROR: export", 0), ("", 1), ("", 0)]:
            with mock.patch("engine.run", return_value=result), self.assertRaises(RuntimeError):
                check_export.build(self.folder, files, files["dock.tscn"], self.binary)

    def test_package_launch_and_fresh_evidence(self):
        paths = []

        def run(command, **kwargs):
            self.assertEqual(command[0], self.binary)
            self.assertEqual(kwargs["cwd"], self.folder)
            for option in ("--path", "--script", "--editor"):
                self.assertNotIn(option, command)
            for key in ("GODOT", "GODOT_TEMPLATES", "AETHER_PYTHON", "PATH"):
                self.assertNotIn(key, kwargs["env"])
            path = Path(command[-1])
            self.assertFalse(path.exists())
            paths.append(path)
            path.write_bytes(b"RELEASE WALK crossed crossed crossed")
            return subprocess.CompletedProcess(command, 0, b"", b"")

        with mock.patch("engine.subprocess.run", side_effect=run):
            for _ in range(2):
                self.assertEqual(engine.run_release(self.binary), (GOOD, 0))
        self.assertNotEqual(*paths)
        self.assertFalse(any(path.exists() for path in paths))

    def test_console_or_invalid_evidence_cannot_pass(self):
        for data, code, errors in [(None, 0, b""), (b"RELEASE " + GOOD.encode(), 1, b""),
                                   (GOOD.encode(), 0, b""), (b"RELEASE WALK crossed crossed", 0, b""),
                                   (b"RELEASE " + GOOD.encode(), 0, b"SCRIPT ERROR: bad")]:
            def run(command, **kwargs):
                if data:
                    Path(command[-1]).write_bytes(data)
                return subprocess.CompletedProcess(command, code, GOOD.encode(), errors)

            with mock.patch("engine.subprocess.run", side_effect=run), self.assertRaises(RuntimeError):
                check_export.trials({"trials": []}, "release", check_export.CROSSED, 1,
                                    lambda: engine.run_release(self.binary))

    def test_both_release_variants_and_ten_repetitions(self):
        record = {"trials": []}
        with mock.patch("engine.review_check", return_value=(GOOD, 0)) as editor, \
                mock.patch("check_export.build", return_value=self.binary) as build, \
                mock.patch("engine.run_release", side_effect=[(BAD, 1)] + [(GOOD, 0)] * 10) as launch, \
                contextlib.redirect_stdout(io.StringIO()):
            check_export.check(record, self.binary)
        self.assertEqual(record["status"], "passed")
        self.assertTrue(record["source_unchanged"])
        self.assertEqual(editor.call_count, 10)
        self.assertEqual(launch.call_count, 11)
        self.assertEqual(len(record["trials"]), 21)
        source = (verify.GAME / "dock.tscn").read_bytes()
        self.assertEqual([call.args[2] for call in build.call_args_list], [source, verify.proposal(source)])

    def test_changed_source_invalidates_success(self):
        files = check_export.inputs()
        changed = {**files, "dock.tscn": files["dock.tscn"] + b"\n"}
        record = {"status": "error", "trials": []}
        with mock.patch("check_export.inputs", side_effect=[files, changed]), \
                mock.patch("engine.review_check", return_value=(GOOD, 0)), \
                mock.patch("check_export.build", return_value=self.binary), \
                mock.patch("engine.run_release", side_effect=[(BAD, 1)] + [(GOOD, 0)] * 10), \
                contextlib.redirect_stdout(io.StringIO()), self.assertRaisesRegex(RuntimeError, "inputs changed"):
            check_export.check(record, self.binary)
        self.assertFalse(record["source_unchanged"])
        self.assertNotEqual(record["status"], "passed")

    def test_export_cleanup_failure_overrides_success(self):
        def fail_after_trials(record):
            record["status"] = "passed"
            raise OSError("cleanup failed")

        with mock.patch("check_export.run", side_effect=fail_after_trials), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(check_export.main([]), 1)

    def test_false_positive_negative_control_fails(self):
        record = {"trials": []}
        with self.assertRaises(RuntimeError), contextlib.redirect_stdout(io.StringIO()):
            check_export.trials(record, "disabled_release", check_export.FELL, 1, lambda: (GOOD, 0))
        self.assertEqual(record["trials"][0]["outcome"], "failed")

    def test_timeout_recorded_and_existing_report_protected(self):
        with mock.patch.object(verify, "RESULTS", self.folder), \
                mock.patch("export_template.verified", return_value=self.binary), \
                mock.patch("engine.review_check", side_effect=subprocess.TimeoutExpired("godot", 30)), \
                contextlib.redirect_stderr(io.StringIO()):
            report = self.folder / "failed.json"
            args = ["--report", str(report)]
            self.assertEqual(check_export.main(args), 1)
            record = json.loads(report.read_bytes())
            self.assertEqual(record["reason"], "TimeoutExpired")
            self.assertEqual(record["trials"], [{"kind": "editor", "trial": 1, "outcome": "error"}])
            with self.assertRaises(SystemExit):
                check_export.main(args)
            self.assertEqual(json.loads(report.read_bytes()), record)
