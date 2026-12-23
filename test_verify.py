import unittest
from verify import GAME, proposal


class ChangeTests(unittest.TestCase):
    def test_exact_diff(self):
        original = (GAME / "dock.tscn").read_bytes()
        self.assertEqual(proposal(original), original.replace(b"disabled = true", b"disabled = false", 1))

    def test_ambiguous(self):
        with self.assertRaises(ValueError):
            proposal((GAME / "dock.tscn").read_bytes() * 2)

    def test_manual_override(self):
        with self.assertRaises(ValueError):
            proposal(proposal((GAME / "dock.tscn").read_bytes()))
