"""Check packet contents without collecting developer data."""
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import prepare_study as study


class StudyTests(unittest.TestCase):
    def test_fresh_projects(self):
        files = study.participant()
        refs = json.loads(files["references.json"])
        self.assertEqual(set(refs), set(study.CASES))
        self.assertEqual(files["Harbor/game/dock.tscn"], (study.verify.GAME / "dock.tscn").read_bytes())
        self.assertNotEqual(refs["Harbor"], refs["Inlet"])
        for case in study.CASES:
            scene = files[f"{case}/game/dock.tscn"]
            self.assertEqual(hashlib.sha256(scene).hexdigest(), refs[case])
            proposal = json.loads(files[f"{case}/examples/enable-dock.json"])
            self.assertEqual(proposal["base_hash"], refs[case])
            self.assertIn(b"disabled = true", scene)
            self.assertIn(f"{case}/game/addons/aether_review/panel.gd", files)
        for name in files:
            self.assertFalse(any(s in name for s in ("trust", ".godot/", "facilitator", ".csv", ".pyc", "PROTOCOL")))

    def test_blank_forms_and_balanced_order(self):
        files = study.facilitator()
        tables = {k: list(csv.reader(v.decode().splitlines())) for k, v in files.items() if k.endswith(".csv")}
        for header, *rows in tables.values():
            self.assertTrue(all(len(r) == len(header) for r in rows))
        rows = tables["results.csv"][1:]
        self.assertEqual(len(rows), 10)
        self.assertEqual(sum(r[2] == "Harbor" for r in rows[::2]), 3)
        for i, code in enumerate(study.IDS):
            self.assertIn(f"sheets/{code}.md", files)
            pair = rows[i*2:i*2+2]
            self.assertEqual([r[:3] for r in pair], [[code, str(j), c] for j, c in enumerate(study.order(i), 1)])
            self.assertFalse(any(any(r[3:]) for r in pair))
        self.assertFalse(any(any(r[1:]) for r in tables["feedback.csv"][1:]))
        self.assertEqual(len(tables["events.csv"]), 1)
        self.assertEqual(len(tables["summary.csv"]), 1)

    def test_integrity_requires_both_matching_scenes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, data in study.participant().items():
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)

            def verify_scenes():
                return subprocess.run([sys.executable, "integrity.py"], cwd=root, capture_output=True).returncode

            self.assertEqual(verify_scenes(), 0)
            (root / "Harbor/game/dock.tscn").write_bytes(b"changed")
            self.assertNotEqual(verify_scenes(), 0)
            (root / "references.json").write_text("{}")
            self.assertNotEqual(verify_scenes(), 0)

    def test_repeatable_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp) / "a.zip", Path(tmp) / "b.zip"
            study.archive(a, study.participant())
            study.archive(b, study.participant())
            self.assertEqual(a.read_bytes(), b.read_bytes())
            with self.assertRaises(FileExistsError):
                study.archive(a, study.participant())
