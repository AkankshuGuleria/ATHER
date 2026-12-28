import hashlib
from pathlib import Path
import tempfile
import unittest

import scene_preview
import verify


class ScenePreviewTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "scene.tscn"
        self.dock = (verify.GAME / "dock.tscn").read_text(encoding="utf8")

    def inspect(self, text):
        data = text.encode()
        self.path.write_bytes(data)
        try:
            result = scene_preview.inspect_scene(self.path)
            self.assertEqual(result["revision"], hashlib.sha256(data).hexdigest())
            return result
        finally:
            self.assertEqual(self.path.read_bytes(), data)

    def test_dock_bindings_and_changed_identity(self):
        result = self.inspect(self.dock)
        deck, water = result["meshes"]
        self.assertEqual((deck["node"], deck["mesh"], deck["material"]), ("Dock/Surface", "Deck", "Wood"))
        self.assertEqual(water["position"], [0, -0.7, 0])
        renamed = self.inspect(self.dock.replace('name="Surface"', 'name="Top"'))
        self.assertNotEqual(result["revision"], renamed["revision"])
        self.assertEqual(renamed["meshes"][0]["node"], "Dock/Top")
        self.assertEqual(water, renamed["meshes"][1])

    def test_parent_translation_and_shared_material(self):
        data = self.dock.replace('name="Lab" type="Node3D"]',
            'name="Lab" type="Node3D"]\ntransform = Transform3D(1,0,0,0,1,0,0,0,1,4,2,3)')
        deck, water = self.inspect(data.replace('SubResource("Sea")', 'SubResource("Wood")'))["meshes"]
        self.assertEqual(deck["position"], [4, 2, 3])
        self.assertEqual(water["position"], [4, 1.3, 3])
        self.assertEqual(deck["material"], water["material"])

    def test_refuse_ambiguous_or_unsupported_data(self):
        for data in [self.dock.replace('id="Sea"', 'id="Wood"'),
                     self.dock.replace('SubResource("Deck")', 'ExtResource("Deck")'),
                     self.dock.replace('0.4, 10', 'nan, 10'),
                     self.dock.replace('mesh = ', 'scale = Vector3(1,2,3)\nmesh = '),
                     self.dock + '\n[ext_resource type="Script" path="res://other.gd" id="X"]',
                     self.dock + " " * 65536]:
            with self.subTest(prefix=data[:65]), self.assertRaises(ValueError):
                self.inspect(data)
