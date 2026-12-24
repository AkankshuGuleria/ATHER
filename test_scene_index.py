from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest import mock

import project
import proposals
import scene_index
import verify
from test_report import link

DOCK = "game/dock.tscn"
BOAT = "game/boat.tscn"
SOURCE = (verify.GAME / "dock.tscn").read_bytes()


def scene(child):
    return (f'[gd_scene format=3]\n[ext_resource type="PackedScene" path="res://{child}" id="1"]\n'
            '[node name="Root" type="Node3D"]\n'
            '[node name="Child" parent="." instance=ExtResource("1")]\n').encode()


class IndexTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.game = self.root / "game"
        self.game.mkdir()
        self.dock = self.game / "dock.tscn"
        self.dock.write_bytes(SOURCE)
        self.db = self.root / "local-results/scene-index.sqlite3"
        for module, name, value in ((verify, "GAME", self.game), (verify, "RESULTS", self.db.parent),
                                    (proposals, "CHECKS", self.root / "checks.json"),
                                    (proposals, "LOCKS", self.root / "locks.json")):
            patch = mock.patch.object(module, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def test_saved_nodes_bindings_and_digest(self):
        result = scene_index.refresh()
        self.assertEqual(result["sha256"], hashlib.sha256(SOURCE).hexdigest())
        self.assertIn({"path": "Dock/Collision", "parent": "Dock", "type": "CollisionShape3D",
                       "name": "Collision", "locked": 0}, result["nodes"])
        self.assertIn({"node": "Dock/Collision", "property": "shape", "target": "#Collider"},
                      result["bindings"])
        self.assertEqual(self.dock.read_bytes(), SOURCE)
        self.assertNotIn(str(self.root), json.dumps(result))

    def test_same_size_rename_with_preserved_timestamp(self):
        old = scene_index.refresh()
        stat = self.dock.stat()
        self.dock.write_bytes(SOURCE.replace(b"Dock", b"Pier"))
        os.utime(self.dock, ns=(stat.st_atime_ns, stat.st_mtime_ns))
        new = scene_index.refresh()
        self.assertNotEqual(new["sha256"], old["sha256"])
        self.assertNotIn("Dock", json.dumps(new))
        self.assertIn("Pier/Collision", json.dumps(new))
        with closing(sqlite3.connect(self.db)) as db:
            self.assertEqual(db.execute("SELECT node FROM bindings WHERE property='shape'").fetchall(),
                             [("Pier/Collision",)])

    def test_reverse_chain_and_cycle_after_manual_edit(self):
        self.dock.write_bytes(scene("boat.tscn"))
        boat = self.game / "boat.tscn"
        boat.write_bytes(scene("leaf.tscn"))
        (self.game / "leaf.tscn").write_bytes(scene("dock.tscn"))
        leaf = "game/leaf.tscn"
        self.assertEqual(scene_index.refresh(leaf)["dependents"], [BOAT, DOCK])
        self.assertEqual(scene_index.refresh()["dependencies"], [BOAT, leaf])
        boat.write_bytes(SOURCE)
        self.assertEqual(scene_index.refresh(leaf)["dependents"], [])
        self.assertEqual(scene_index.refresh()["dependencies"], [BOAT])
        boat.unlink()
        self.assertEqual(scene_index.refresh()["missing"], [BOAT])
        with self.assertRaisesRegex(ValueError, "file_not_found"):
            scene_index.refresh(BOAT)

    def test_configured_scene_and_inherited_locks(self):
        (self.game / "boat.tscn").write_bytes(SOURCE)
        proposals.CHECKS.write_text(json.dumps({**proposals.DEFAULT_CHECKS, "scene": BOAT}))
        proposals.LOCKS.write_text(json.dumps({"schema": 1, "locked": {BOAT: ["Dock"]}}))
        result = scene_index.refresh()
        self.assertEqual(result["file"], BOAT)
        self.assertEqual([n["path"] for n in result["nodes"] if n["locked"]],
                         ["Dock", "Dock/Collision", "Dock/Surface"])
        self.assertFalse(any(n["locked"] for n in scene_index.refresh(DOCK)["nodes"]))
        (self.game / "boat.tscn").write_bytes(SOURCE.replace(b"Dock", b"Pier"))
        with self.assertRaisesRegex(ValueError, "invalid_locks"):
            scene_index.refresh()
        proposals.LOCKS.unlink()
        self.assertFalse(any(n["locked"] for n in scene_index.refresh()["nodes"]))

    def test_scripts_are_unknown_and_never_executed(self):
        self.dock.write_bytes(b'[gd_scene format=3]\n'
                              b'[ext_resource type="Script" path="res://logic.gd" id="1"]\n'
                              b'[node name="Root" type="Node3D"]\nscript = ExtResource("1")\n')
        (self.game / "logic.gd").write_text("extends Node3D\nfunc read(path): return load(path)\n")
        result = scene_index.refresh()
        self.assertEqual(result["unknown"], ["game/logic.gd"])
        self.assertEqual(result["bindings"], [{"node": ".", "property": "script",
                                               "target": "game/logic.gd"}])

    def test_external_resource_and_unresolved_uid(self):
        self.dock.write_bytes(b'[gd_scene format=3]\n'
                              b'[ext_resource type="Material" path="res://wood.tres" id="1"]\n'
                              b'[node name="Root" type="MeshInstance3D"]\nmaterial_override = ExtResource("1")\n')
        (self.game / "wood.tres").write_bytes(
            b'[gd_resource type="StandardMaterial3D" format=3]\n'
            b'[ext_resource type="Texture2D" path="res://wood.png" id="1"]\n'
            b'[ext_resource type="Texture2D" path="uid://unknown" id="2"]\n[resource]\n')
        result = scene_index.refresh()
        self.assertEqual(result["missing"], ["game/wood.png"])
        self.assertEqual(result["unknown"], ["game/wood.tres"])

    def test_rebuild_after_schema_change(self):
        scene_index.refresh()
        with closing(sqlite3.connect(self.db)) as db:
            db.executescript("DROP TABLE nodes; PRAGMA user_version = 42;")
        scene_index.refresh()
        with closing(sqlite3.connect(self.db)) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT count(*) FROM nodes").fetchone()[0], 7)

    def test_edit_during_scan_never_publishes_partial_data(self):
        scene_index.refresh()
        previous = self.db.read_bytes()
        original = scene_index.build

        def edit(*args):
            result = original(*args)
            self.dock.write_bytes(SOURCE.replace(b"Dock", b"Pier"))
            return result

        with mock.patch.object(scene_index, "build", side_effect=edit):
            with self.assertRaisesRegex(ValueError, "source_changed"):
                scene_index.refresh()
        self.assertEqual(self.db.read_bytes(), previous)
        self.assertNotIn("Dock", json.dumps(scene_index.refresh()))

    def test_partial_rename_cannot_leave_stale_parent_links(self):
        scene_index.refresh()
        self.dock.write_bytes(SOURCE.replace(b'name="Dock"', b'name="Pier"'))
        with self.assertRaisesRegex(ValueError, "missing parent"):
            scene_index.refresh()

    def test_ambiguous_scene_fails_without_publishing(self):
        self.dock.write_bytes(SOURCE + b'[node name="Dock" type="Node3D" parent="."]\n')
        with self.assertRaisesRegex(ValueError, "ambiguous node"):
            scene_index.refresh()
        self.assertFalse(self.db.exists())

    def test_refuse_links_and_ignored_cache(self):
        (self.game / ".godot").mkdir()
        (self.game / ".godot/broken.tscn").write_bytes(b"invalid")
        scene_index.refresh()
        link(self.db.parent, self.game / "outside")
        with self.assertRaisesRegex(project.ProjectError, "project_has_links"):
            scene_index.refresh()

    def test_linked_results_directory_is_not_written(self):
        link(self.game, self.db.parent)
        with self.assertRaisesRegex(ValueError, "linked_index"):
            scene_index.refresh()
        self.assertFalse(self.db.exists())
