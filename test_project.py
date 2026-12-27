import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

import project
from test_report import link

VERSIONS = {"baseline": b"old\r\n", "candidate": b"new"}


class ProjectCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.game = self.root / "game"
        for name, data in {"project.godot": b"", "dock.tscn": b"saved", "a/b/lab.gd": b"extends Node",
                           ".godot/cache.png": b"x", ".git/config": b"x"}.items():
            self.write(name, data)
        patch = mock.patch("engine.run", return_value=("", 0))
        self.engine = patch.start()
        self.addCleanup(patch.stop)

    def write(self, name, data=b""):
        path = self.game / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def contents(self, folder):
        return {path.relative_to(folder).as_posix(): path.read_bytes()
                for path in folder.rglob("*") if path.is_file()}

    def fails(self, reason):
        with self.assertRaises(project.ProjectError) as caught:
            with project.staged(self.game, "dock.tscn", VERSIONS):
                self.fail("a broken copy was offered for testing")
        self.assertEqual(str(caught.exception), reason)


class CopyTests(ProjectCase):
    def test_whole_project_is_copied_for_each_version(self):
        before = self.contents(self.game)
        with project.staged(self.game, "dock.tscn", VERSIONS) as folders:
            for name, scene in VERSIONS.items():
                self.assertEqual(self.contents(folders[name]), {
                    "project.godot": b"", "dock.tscn": scene, "a/b/lab.gd": b"extends Node"})
            (folders["baseline"] / "a/b/lab.gd").write_bytes(b"changed by a test")
            self.assertEqual((folders["candidate"] / "a/b/lab.gd").read_bytes(), b"extends Node")
        self.assertFalse(folders["baseline"].exists())
        self.assertEqual(self.contents(self.game), before)
        self.engine.assert_not_called()

    def test_large_asset_digest_reads_all_blocks(self):
        data = b"x" * (2 * 1024 * 1024) + b"end"
        self.write("large.asset", data)
        with mock.patch.object(Path, "read_bytes", side_effect=AssertionError("unbounded read")):
            self.assertEqual(project.digest(self.game / "large.asset"), hashlib.sha256(data).digest())

    def test_import_runs_once_before_the_scene_is_written(self):
        def convert(folder, *arguments, timeout):
            self.assertEqual(arguments, ("--import",))
            (folder / "dock.tscn").write_bytes(b"altered by import")
            (folder / ".godot").mkdir()
            (folder / ".godot/wood.ctex").write_bytes(b"ready")
            return "", 0

        self.write("wood.png")
        self.engine.side_effect = convert
        with project.staged(self.game, "dock.tscn", VERSIONS) as folders:
            for name, scene in VERSIONS.items():
                self.assertEqual((folders[name] / "dock.tscn").read_bytes(), scene)
                self.assertEqual((folders[name] / ".godot/wood.ctex").read_bytes(), b"ready")
        self.engine.assert_called_once()

    def test_import_is_used_when_needed(self):
        for name, data, wanted in (
                ("b.gd", b"extends Node", False), ("b.tscn", b'[gd_scene uid="uid://a"]', False),
                ("b.png", b"", True), ("b.gdshader", b"", True), ("b.TSCN", b"", True), ("b", b"", True),
                ("b.gd", b"class_name Boat", True), ("b.gd", b'preload("uid://a")', True),
                ("project.godot", b'Globals="*uid://a"', True)):
            with self.subTest(name=name, data=data):
                self.write(name, data)
                self.assertEqual(project.needs_import([self.game / name]), wanted)

    def test_import_nonzero_stops_staging(self):
        self.write("wood.png")
        self.engine.return_value = ("", 1)
        self.fails("import_failed")

    def test_linked_project_root_rejected(self):
        alias = self.root / "alias"
        link(self.game, alias)
        self.game = alias
        self.fails("project_has_links")

    def test_import_problems(self):
        self.write("wood.png")
        for error, reason in ((subprocess.TimeoutExpired("godot", 120), "import_timeout"),
                              (FileNotFoundError(), "engine_unavailable")):
            with self.subTest(reason=reason):
                self.engine.side_effect = error
                self.fails(reason)

    def test_links_are_refused(self):
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "private.txt").write_text("private")
        link(outside, self.game / "a" / "linked")
        self.fails("project_has_links")

    def test_unreadable_project(self):
        self.game = self.root / "missing"
        self.fails("project_copy_failed")

    def test_errors_in_a_check_are_not_renamed(self):
        with self.assertRaises(FileNotFoundError):
            with project.staged(self.game, "dock.tscn", VERSIONS):
                raise FileNotFoundError


class TrustTests(ProjectCase):
    def setUp(self):
        super().setUp()
        patch = mock.patch.object(project, "TRUST", self.root / "trust.json")
        patch.start()
        self.addCleanup(patch.stop)

    def test_trust_covers_one_folder(self):
        self.assertFalse(project.trusted(self.game))
        project.trust(self.game)
        self.assertTrue(project.trusted(self.game))
        self.assertFalse(project.trusted(self.root / "game2"))
        self.assertFalse(project.trusted(self.root))

    def test_linked_trust_cannot_read_or_overwrite_another_file(self):
        project.trust(self.game)
        original = self.root / "original.json"
        original.hardlink_to(project.TRUST)
        saved = original.read_bytes()
        self.assertFalse(project.trusted(self.game))
        with self.assertRaises(OSError):
            project.trust(self.root)
        self.assertEqual(original.read_bytes(), saved)

    def test_invalid_schema_and_duplicate_trust(self):
        for schema in ("true", "1.0", '1,"schema":1'):
            project.TRUST.write_text('{"schema":' + schema + ',"trusted":' + json.dumps(str(self.game)) + '}')
            self.assertFalse(project.trusted(self.game))

    def test_damaged_trust_is_no_trust(self):
        good = {"schema": 1, "trusted": str(self.game)}
        for text in ("", "[]", "null", "true", json.dumps({**good, "schema": 2}),
                     json.dumps({**good, "trusted": True}), json.dumps(good)[:-3], "\udcff"):
            with self.subTest(text=text):
                project.TRUST.write_bytes(text.encode("utf-8", "surrogateescape"))
                self.assertFalse(project.trusted(self.game))
