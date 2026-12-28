import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import studio_agent
import compare_edits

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

    def test_external_material_revision_and_node_scope(self):
        (self.path.parent / "project.godot").touch()
        material = self.path.parent / "solid.tres"
        text = '[gd_resource type="StandardMaterial3D" format=3]\n[resource]\nmetallic = 0.5\n'
        material.write_text(text)
        ext = '[ext_resource type="Material" path="res://solid.tres" id="solid"]'
        scene = self.dock.replace('[gd_scene format=3]', '[gd_scene format=3]\n'+ext)
        scene = scene.replace('SubResource("Wood")', 'ExtResource("solid")')
        first = self.inspect(scene)
        self.assertEqual(first["meshes"][0]["metallic"], 0.5)
        self.assertEqual(first["meshes"][0]["material"], "res://solid.tres")
        material.write_text(text.replace("0.5", "0.8"))
        self.assertNotEqual(first["fingerprint"], self.inspect(scene)["fingerprint"])
        with self.assertRaisesRegex(ValueError, "Source changed"):
            studio_agent.handle(dict(action="import_save", path=self.path, fingerprint=first["fingerprint"]))
        with self.assertRaises(ValueError):
            self.inspect(scene.replace("res://solid", "res://../solid"))

    def test_mesh_variants_and_parent_basis(self):
        for shape in ("SphereMesh", "CapsuleMesh", "CylinderMesh", "PrismMesh", "QuadMesh"):
            scene = self.dock.replace("BoxMesh", shape).replace("size = Vector3(4, 0.4, 10)", "", 1)
            scene = scene.replace('name="Lab" type="Node3D"]',
                'name="Lab" type="Node3D"]\ntransform = Transform3D(0,-1,0,1,0,0,0,0,1,4,2,3)')
            deck, water = self.inspect(scene)["meshes"]
            self.assertEqual(deck["shape"], shape)
            self.assertEqual(water["position"], [4.7,2,3])
            self.assertEqual(deck["basis"][:3], [0,-1,0])
        with self.assertRaises(ValueError):
            self.inspect(scene.replace("0,-1,0", "0,0,0"))

    def test_agent_changes_one_instance_only(self):
        source = self.inspect(self.dock.replace('SubResource("Sea")', 'SubResource("Wood")'))
        edits = [dict(id=m["node"], position=m["position"], color="#112233", scale=1, yaw=0)
                 for m in source["meshes"]]
        request = dict(action="import_ask", path=self.path, fingerprint=source["fingerprint"],
                       edits=edits, index=0, task="Make it red")
        for reply in ['{"id":"Water","scale":1.2}', '{"id":"Dock/Surface","script":"bad"}',
                      '{"id":"Dock/Surface","position":[0,101,0]}']:
            with patch("code_lab.infer", return_value=(reply, {})), self.assertRaises(ValueError):
                studio_agent.handle(dict(request, edits=edits.copy()))
        with patch("code_lab.infer", return_value=('{"id":"Dock/Surface","color":"#ff0000"}', {})):
            result = studio_agent.handle(dict(request, edits=edits.copy()))
        self.assertEqual(result["edits"][0]["color"], "#ff0000")
        self.assertEqual(result["edits"][1], edits[1])
        self.assertEqual(scene_preview.inspect_scene(self.path), source)

    def test_edit_comparison(self):
        self.assertTrue(all(r["outcome"] == "correct" for r in compare_edits.compare(compare_edits.literal)))
        rows = compare_edits.compare(lambda _: ('{"id":"Dock/Surface","scale":2}', {"prompt_tokens": 12}))
        self.assertEqual([r["outcome"] for r in rows], ["incorrect", "rejected", "incorrect"])
        self.assertEqual(rows[1]["usage"]["prompt_tokens"], 12)

    def test_model_reply_after_source_change(self):
        source = self.inspect(self.dock)
        edits = [dict(id=m["node"], position=m["position"], color="#112233", scale=1, yaw=0)
                 for m in source["meshes"]]

        def delayed(prompt):
            self.path.write_text(self.dock.replace("Surface", "Renamed"))
            return '{"id":"Dock/Surface","yaw":45}', {}

        with self.assertRaisesRegex(ValueError, "Source changed"):
            studio_agent.edit_import(dict(path=self.path, fingerprint=source["fingerprint"],
                edits=edits, index=0, action="import_ask", task="Rotate"), delayed)

    def test_refuse_ambiguous_or_unsupported_data(self):
        for data in [self.dock.replace('id="Sea"', 'id="Wood"'),
                     self.dock.replace('SubResource("Deck")', 'ExtResource("Deck")'),
                     self.dock.replace('0.4, 10', 'nan, 10'),
                     self.dock.replace('mesh = ', 'scale = Vector3(1,2,3)\nmesh = '),
                     self.dock + '\n[ext_resource type="Script" path="res://other.gd" id="X"]',
                     self.dock + " " * 65536]:
            with self.subTest(prefix=data[:65]), self.assertRaises(ValueError):
                self.inspect(data)
