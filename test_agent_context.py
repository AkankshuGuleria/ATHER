import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import agent_context
import compare_edits
import edit_agents
import scene_preview
import studio_agent
import verify


class AgentContextTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / "project.godot").write_text('run/main_scene="res://main.tscn"')
        self.path = self.root / "dock.tscn"
        self.path.write_bytes((verify.GAME / "dock.tscn").read_bytes())
        (self.root / "main.tscn").write_text(
            '[gd_scene format=3]\n[ext_resource type="PackedScene" path="res://dock.tscn" id="a"]\n'
            '[node name="Root" type="Node3D"]\n[node name="Pier" parent="." instance=ExtResource("a")]\n')
        self.script = self.root / "play.gd"
        self.script.write_text("# PRIVATE_SCRIPT")
        self.source = scene_preview.inspect_scene(self.path)
        self.request = dict(action="import_copy", path=self.path, fingerprint=self.source["fingerprint"],
                            edits=[dict(id=m["node"], position=m["position"], scale=1, yaw=0, color="#112233")
                                   for m in self.source["meshes"]], index=0, task="Turn 45 degrees")

    def test_context_and_stale_clipboard(self):
        info, tag = agent_context.handoff(self.request, self.source)
        self.assertEqual(info["project"]["used_by"], ["main.tscn"])
        self.assertEqual(info["project"]["scripts"], ["play.gd"])
        self.assertEqual(info["neighbors"][0]["id"], "Water")
        prompt = studio_agent.handle(self.request)["prompt"]
        self.assertIn(tag, prompt)
        self.assertNotIn("PRIVATE_SCRIPT", prompt)
        self.assertNotIn(str(self.root), prompt)
        answer = dict(self.request, action="import_paste",
                      reply=json.dumps(dict(id="Dock/Surface", yaw=45, revision=tag)))
        self.assertEqual(studio_agent.handle(dict(answer, edits=answer["edits"].copy()))["edits"][0]["yaw"], 45)
        with self.assertRaisesRegex(ValueError, "Stale"):
            studio_agent.handle(dict(answer, task="Other"))
        self.script.write_text("# changed")
        with self.assertRaisesRegex(ValueError, "Stale"):
            studio_agent.handle(answer)

    def test_change_during_inference(self):
        def delayed(prompt):
            self.script.unlink()
            return '{"id":"Dock/Surface","yaw":45}', {}
        with self.assertRaisesRegex(ValueError, "Source changed"):
            studio_agent.edit_import(dict(self.request, action="import_ask"), delayed)

    def test_retry_and_known_cost(self):
        def retry(prompt):
            raw = compare_edits.literal(prompt)[0] if "Previous result" in prompt else '{"id":"wrong"}'
            return raw, {"prompt_tokens": 10, "completion_tokens": 3, "cost_usd": 0.5}

        scores = compare_edits.run({"rules": compare_edits.literal, "retry": retry}, 1)["agents"]
        self.assertEqual(scores["rules"]["totals"]["first_pass"], 3)
        t = scores["retry"]["totals"]
        self.assertEqual((t["first_pass"], t["correct"], t["rejected"], t["corrections"]), (0, 3, 3, 3))
        self.assertEqual((t["prompt_tokens"], t["completion_tokens"], t["cost_usd"]), (60, 18, 3))

    def test_trusted_adapter_protocol(self):
        script = self.root / "agent.py"
        script.write_text('import sys,json\nr=json.load(sys.stdin)\n'
                          'print(json.dumps(dict(request_id=r["request_id"],edit=dict(id="Water",yaw=12))))')
        agent = edit_agents.adapter(script)
        raw, usage = agent("turn")
        self.assertEqual(json.loads(raw)["yaw"], 12)
        self.assertIsNone(edit_agents.usage_sum([usage])["cost_usd"])
        script.write_text('print(\'{"request_id":"replay","edit":{}}\')')
        with self.assertRaisesRegex(ValueError, "stale"):
            agent("turn")

    def test_reviewed_usage(self):
        with patch("code_lab.infer", return_value=("{}", {"model":"local", "prompt_tokens": 5,
                                                          "completion_tokens": 3})):
            _, usage = edit_agents.reviewed("turn")
        self.assertEqual(usage["prompt_tokens"], 10)
        self.assertIsNone(usage["cost_usd"])
