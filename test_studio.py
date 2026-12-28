import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

import code_lab
import studio_agent as studio
import verify


class StudioTests(unittest.TestCase):
    def setUp(self):
        self.objects = studio.scene([
            dict(id="Oak", kind="tree", position=[0, 0, 1], color="#118855"),
            dict(id="Rock", kind="rock", position=[3, 0, 2], color="#445566")])
        self.data = dict(action="copy", objects=self.objects, task="Make it red", selected="Oak", mode="edit")

    def test_wrong_object_and_executable_fields_are_rejected(self):
        for reply in (dict(id="Rock", scale=2), dict(id="Oak", script="bad"),
                      dict(id="Oak", kind="boat"), dict(id="Oak", position=[0, 0, 21]),
                      dict(id="Oak", scale=True), dict(id="Oak", color="banana"),
                      dict(id="Oak", scale=float("nan"))):
            with self.subTest(reply=reply), self.assertRaises(ValueError):
                studio.apply(self.objects, "Oak", "edit", reply)
        with self.assertRaises(ValueError):
            studio.decode('{"id":"Oak","id":"Rock","scale":1}')

    def test_clipboard_revision_and_scope(self):
        request = studio.handle(self.data)["prompt"]
        self.assertNotIn("Rock", request)
        key = request.split('"revision":"')[1].split('"')[0]
        self.data.update(action="paste", reply=json.dumps(dict(revision=key, id="Oak", color="#ff0000")))
        changed = studio.handle(self.data)["objects"]
        self.assertEqual(changed[0]["color"], "#ff0000")
        self.assertEqual(self.objects[0]["color"], "#118855")
        self.assertEqual(self.objects[1], changed[1])
        for change in (dict(objects=changed), dict(selected="Rock"), dict(task="Other"), dict(mode="new")):
            with self.assertRaisesRegex(ValueError, "Stale"):
                studio.handle({**self.data, **change})

    def test_scene_limits(self):
        for items in ([], self.objects * 2, self.objects * 25, [dict(self.objects[0], id="../x")]):
            with self.assertRaises(ValueError):
                studio.scene(items)
        self.assertEqual(studio.apply([], "", "new", {"objects": self.objects}), self.objects)
        self.assertEqual(studio.apply(self.objects[:1], "", "add", {"objects": self.objects[1:]}), self.objects)

    def test_local_reply_is_data_only(self):
        with mock.patch("code_lab.infer", return_value=('{"id":"Oak","scale":2}', {"prompt_tokens": 15})) as ask:
            res = studio.handle({**self.data, "action": "ask"})
            self.assertEqual(res["objects"][0]["scale"], 2)
            self.assertNotIn("Rock", ask.call_args.args[0])
            self.assertEqual(res["usage"]["prompt_tokens"], 15)
        with mock.patch("code_lab.infer", return_value=('{"id":"Rock","scale":2}', {})):
            with self.assertRaises(ValueError):
                studio.handle({**self.data, "action": "ask"})

    def test_distinct_export_and_reload(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(verify, "RESULTS", Path(tmp).resolve()):
            a, b = [studio.handle({**self.data, "action": "export"})["saved"] for _ in range(2)]
            self.assertNotEqual(a, b)
            raw = (verify.RESULTS / a).read_text()
            self.assertEqual(studio.handle(dict(action="open", reply=raw))["objects"], self.objects)


class CodeTests(unittest.TestCase):
    def test_stale_revision_or_mode_cannot_run(self):
        d = dict(target="dock_route.gd", mode="walk", draft=code_lab.START)
        with mock.patch("code_lab.run_copy") as runner:
            d.update(code_lab.handle("preview", d))
            for change in (dict(mode="scene"), dict(draft="extends Node"), dict(revision="")):
                with self.assertRaises(ValueError):
                    code_lab.handle("run-reviewed", {**d, **change})
            runner.assert_not_called()

    def test_fenced_response_and_no_automatic_execution(self):
        fence = chr(96) * 3
        raw = fence + "gdscript\n" + code_lab.START + fence
        with mock.patch("code_lab.launch") as launch:
            self.assertEqual(code_lab.handle("paste", dict(draft=raw))["draft"], code_lab.START)
            with self.assertRaises(ValueError):
                code_lab.unpack(raw + "\n" + raw)
            launch.assert_not_called()

    def test_no_provider_or_path_escape(self):
        with mock.patch.dict(os.environ, {}, clear=True), mock.patch("subprocess.run") as run:
            with self.assertRaises(ValueError):
                code_lab.infer("hello")
            run.assert_not_called()
        for bad in ("../script.gd", "addons/aether_review/plugin.gd", "res://walk.gd", "dock.tscn"):
            with self.assertRaises(ValueError):
                code_lab.inputs(bad, "script")

    def test_timeout_and_nonzero_exit_are_visible(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch("subprocess.run", side_effect=subprocess.TimeoutExpired("godot", 25)):
                self.assertEqual(code_lab.launch(Path(tmp), [])["status"], "timeout")
            with mock.patch("subprocess.run", return_value=subprocess.CompletedProcess([], 1)):
                self.assertEqual(code_lab.launch(Path(tmp), [])["status"], "error")
