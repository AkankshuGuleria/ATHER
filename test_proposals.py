import contextlib
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import proposals
import verify

SOURCE = (verify.GAME / "dock.tscn").read_bytes()
EXAMPLE = verify.ROOT / "examples" / "enable-dock.json"
GOOD = json.loads(EXAMPLE.read_text())
NODE = b'[node name="Collision" type="CollisionShape3D" parent="Dock"]\n'


def rebased(scene, **changes):
    return {**GOOD, "base_hash": hashlib.sha256(scene).hexdigest(), **changes}


class Case(unittest.TestCase):
    def rejected(self, reason, call, *args):
        with self.assertRaises(proposals.Rejected) as caught:
            call(*args)
        self.assertEqual(str(caught.exception), reason)


class ParseTests(Case):
    def test_example_is_accepted(self):
        self.assertEqual(proposals.parse(EXAMPLE.read_bytes()), GOOD)

    def test_unknown_field(self):
        for extra in ("verifier", "expected_hits", "Enabled", "script"):
            with self.subTest(extra=extra):
                self.rejected("unknown_field", proposals.parse, json.dumps({**GOOD, extra: 1}).encode())

    def test_missing_field(self):
        for name in GOOD:
            with self.subTest(name=name):
                rest = {key: value for key, value in GOOD.items() if key != name}
                self.rejected("missing_field", proposals.parse, json.dumps(rest).encode())

    def test_duplicate_key(self):
        text = json.dumps(GOOD)
        self.rejected("duplicate_key", proposals.parse, (text[:-1] + ', "enabled": false}').encode())

    def test_wrong_type(self):
        for changes in ({"enabled": 1}, {"enabled": "true"}, {"enabled": None}, {"schema": True},
                        {"schema": 1.0}, {"schema": "1"}, {"node": ["Dock/Collision"]}, {"base_hash": 0}):
            with self.subTest(changes=changes):
                self.rejected("wrong_type", proposals.parse, json.dumps({**GOOD, **changes}).encode())

    def test_outside_the_allowed_target(self):
        for name, value in (("schema", 2), ("op", "delete_node"), ("scene", "game/other.tscn"),
                            ("scene", "game/../game/dock.tscn"), ("node", "Dock"),
                            ("node", "Dock/Surface"), ("node", "./Dock/Collision")):
            with self.subTest(name=name, value=value):
                self.rejected(f"unsupported_{name}", proposals.parse,
                              json.dumps({**GOOD, name: value}).encode())

    def test_invalid_json(self):
        for data in (b"", b"[]", b"null", b"{", b"\xff\xfe\x00", b"[" * 60000, b" " * 70000 + b"{}"):
            with self.subTest(data=data[:10]):
                self.rejected("invalid_json", proposals.parse, data)


class CandidateTests(Case):
    def test_matches_the_verified_repair(self):
        self.assertEqual(proposals.candidate(SOURCE, GOOD), verify.proposal(SOURCE))

    def test_enabled_is_the_inverse_of_disabled(self):
        fixed = verify.proposal(SOURCE)
        self.assertEqual(proposals.candidate(fixed, rebased(fixed, enabled=False)), SOURCE)

    def test_stale_hash(self):
        self.rejected("stale_base", proposals.candidate, SOURCE + b"\n", GOOD)
        for value in ("", "7efd149b", GOOD["base_hash"].upper()):
            with self.subTest(value=value):
                self.rejected("stale_base", proposals.candidate, SOURCE, {**GOOD, "base_hash": value})

    def test_no_change(self):
        fixed = verify.proposal(SOURCE)
        self.rejected("no_change", proposals.candidate, fixed, rebased(fixed))

    def test_unsafe_scenes(self):
        shape = b'shape = SubResource("Collider")\n'
        for reason, scene in (
                ("ambiguous_node", SOURCE + b"\n" + NODE + shape + b"disabled = true\n"),
                ("node_not_found", SOURCE.replace(b'name="Collision"', b'name="Hitbox"')),
                ("wrong_node_type", SOURCE.replace(b'type="CollisionShape3D"', b'type="Node3D"')),
                ("shape_missing", SOURCE.replace(shape, b"")),
                ("shape_missing", SOURCE.replace(shape, b'shape = SubResource("Gone")\n')),
                ("shape_missing", SOURCE.replace(shape, b'shape = SubResource("Deck")\n')),
                ("unsupported_property", SOURCE.replace(b"disabled = true\n", b"")),
                ("unsupported_property", SOURCE.replace(b"disabled = true\n", b"disabled = true\n" * 2)),
                ("unsupported_property", SOURCE.replace(b"disabled = true", b"disabled = 1")),
                ("unsupported_scene_text", SOURCE + b'\n[node name="N" type="Node" parent="."]\n'
                                                    b'note = "one\n' + NODE + b'"\n'),
                ("unsupported_scene_text", SOURCE.replace(shape, shape + b"list =\n[1, 2]\n"))):
            with self.subTest(reason=reason):
                self.assertNotEqual(scene, SOURCE)
                self.rejected(reason, proposals.candidate, scene, rebased(scene))


    def test_hidden_duplicate_settings(self):
        line = b"disabled = true\n"
        for extra in (b"  disabled = true\n", b"\tdisabled = true\n", b'"disabled" = true\n',
                      b"visible = true disabled = true\n", b"disabled=true\n"):
            with self.subTest(extra=extra):
                scene = SOURCE.replace(line, line + extra)
                self.rejected("unsupported_property", proposals.candidate, scene, rebased(scene))

    def test_unusual_headings(self):
        for heading in (b'[node name = "Collision" type="CollisionShape3D" parent="Dock"]\n',
                        b'[node name="Other" name="Collision" type="CollisionShape3D" parent="Dock"]\n'):
            with self.subTest(heading=heading):
                scene = SOURCE.replace(NODE, heading)
                self.assertNotEqual(scene, SOURCE)
                self.rejected("unsupported_scene_text", proposals.candidate, scene, rebased(scene))

    def test_other_languages_and_line_endings(self):
        line = b"disabled = true\n"
        named = SOURCE.replace(line, line + 'metadata/note = "\u685f\u6a4b a = b"\n'.encode())
        for scene in (named, SOURCE.replace(b"\n", b"\r\n")):
            changed = proposals.candidate(scene, rebased(scene))
            self.assertEqual(changed, scene.replace(b"disabled = true", b"disabled = false"))
        broken = SOURCE.replace(line, line + b'metadata/note = "\xff"\n')
        self.rejected("unsupported_scene_text", proposals.candidate, broken, rebased(broken))


class LockTests(Case):
    def locks(self, *nodes):
        data = json.dumps({"schema": 1, "locked": {proposals.SCENE: nodes}}).encode()
        return proposals.parse_locks(data)

    def test_locked_node_parent_and_root(self):
        for node in ("Dock/Collision", "Dock", "."):
            with self.subTest(node=node):
                self.rejected("locked", proposals.candidate, SOURCE, GOOD, self.locks(node))

    def test_other_locks_do_not_block(self):
        self.assertEqual(proposals.candidate(SOURCE, GOOD, self.locks("Water", "Dock/Surface")),
                         verify.proposal(SOURCE))

    def test_lock_on_unknown_node_stops(self):
        self.rejected("invalid_locks", proposals.candidate, SOURCE, GOOD, self.locks("Dock/Colision"))

    def test_broken_lock_file_stops(self):
        for data in (b"", b"{}", b'{"schema": 1}', b'{"schema": true, "locked": {}}',
                     b'{"schema": 1, "locked": ["Dock"]}', b'{"schema": 1, "locked": {"dock.tscn": []}}',
                     b'{"schema": 1, "locked": {"game/dock.tscn": "Dock"}}',
                     b'{"schema": 1, "locked": {}, "locked": {}}'):
            with self.subTest(data=data):
                self.rejected("invalid_locks", proposals.parse_locks, data)


class CommandTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        (self.folder / "dock.tscn").write_bytes(SOURCE)
        self.locks = self.folder / "locks.json"
        for name, value in (("GAME", self.folder), ("LOCKS", self.locks)):
            patch = mock.patch.object(proposals, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def run_main(self, path=EXAMPLE):
        before = {item: item.read_bytes() for item in self.folder.iterdir()}
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = proposals.main([str(path)])
        self.assertEqual({item: item.read_bytes() for item in self.folder.iterdir()}, before)
        return code, out.getvalue()

    def test_valid_shows_diff_and_writes_nothing(self):
        code, text = self.run_main()
        self.assertEqual(code, 0)
        self.assertIn("-disabled = true\n+disabled = false\n", text)
        self.assertIn("VALID | not tested | not applied", text)

    def test_lock_file_is_read(self):
        self.locks.write_text('{"schema": 1, "locked": {"game/dock.tscn": ["Dock"]}}')
        self.assertEqual(self.run_main(), (1, "REJECTED | locked | nothing written\n"))

    def test_missing_proposal(self):
        self.assertEqual(self.run_main(self.folder / "none.json"),
                         (1, "REJECTED | unreadable_proposal | nothing written\n"))
