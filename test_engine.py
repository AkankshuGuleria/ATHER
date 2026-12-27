import os
from pathlib import Path
import subprocess
import unittest
from unittest import mock

import engine
import proposals


def reply(text, code=0):
    return mock.patch("engine.subprocess.run",
                      return_value=subprocess.CompletedProcess([], code, text, ""))


class EngineTests(unittest.TestCase):
    def test_user_folders_are_temporary(self):
        folders = []

        def look(command, env, **options):
            found = {env[name] for name in engine.USER_FOLDERS}
            self.assertEqual(len(found), 1)
            folders.append(Path(found.pop()))
            self.assertEqual(list(folders[-1].iterdir()), [])
            (folders[-1] / "save.dat").write_text("x")
            self.assertEqual(env["PATH"], os.environ["PATH"])
            return subprocess.CompletedProcess([], 0, "", "")

        with mock.patch("engine.subprocess.run", side_effect=look):
            engine.run("game")
            engine.run("game")
        self.assertNotEqual(*folders)
        self.assertFalse(any(folder.exists() for folder in folders))

    def test_rendered_preview_uses_normal_window_placement(self):
        with reply("") as launch:
            engine.run("game", rendered=True)
        arguments = launch.call_args.args[0]
        self.assertNotIn("--headless", arguments)
        self.assertNotIn("--position", arguments)
        self.assertEqual(arguments[arguments.index("--resolution") + 1], "800x450")

    def test_output_and_code(self):
        with reply("DOCK 0/3\n", 1):
            self.assertEqual(engine.check("game", "check.gd"), ("DOCK 0/3\n", 1))

    def test_unopened_scene_has_its_own_error(self):
        with reply("ERROR: x\nLOAD FAILED\n", 2), self.assertRaises(engine.LoadFailed):
            engine.check("game", "check.gd")
        with reply("a game may say LOAD FAILED too\n"):
            engine.check("game", "check.gd")

    def test_review_rejects_invalid_files_and_engine_errors(self):
        for content, errors in [
                (None, ""), (b"", ""), (b"DOCK 3/3\nDOCK 3/3", ""),
                (b"DOCK 3/3", "SCRIPT ERROR: broken"),
                (b"DOCK 3/3", "ERROR: Failed loading resource")]:
            def run(command, **kwargs):
                if content is not None:
                    Path(command[command.index("--aether-result") + 1]).write_bytes(content)
                return subprocess.CompletedProcess(command, 0, "DOCK 3/3", errors)

            with self.subTest(content=content, errors=errors), mock.patch(
                    "engine.subprocess.run", side_effect=run), self.assertRaises(RuntimeError):
                engine.review_check("game", "check.gd", proposals.DEFAULT_CHECKS)
