"""Tests for ansible/scripts/gen_secret.py against a fake `pb`: the status words are what the secrets tag of the
playbook reads (created / rotated / exists), and a value never reaches the output.

Run: python3 -m unittest discover -s tests
"""
import contextlib
import io
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "ansible" / "scripts"))
import gen_secret as gs  # noqa: E402


class FakePb:
    """Stands in for `pb`: `kv get` answers from the dict, `kv set` writes into it."""

    def __init__(self):
        self.kv = {}

    def __call__(self, *args, value=None):
        if args[:2] == ("kv", "get"):
            return SimpleNamespace(returncode=0 if args[2] in self.kv else 1, stderr="")
        if args[:2] == ("kv", "set"):
            self.kv[args[2]] = value
            return SimpleNamespace(returncode=0, stderr="")
        raise AssertionError(f"unexpected call: pb {' '.join(args)}")


class GenSecretTest(unittest.TestCase):
    def setUp(self):
        self.pb = FakePb()
        self.orig_pb, self.orig_keypair = gs.pb, gs.gen_keypair
        gs.pb = self.pb
        gs.gen_keypair = lambda kind: ("priv-" + kind, "pub-" + kind)

    def tearDown(self):
        gs.pb, gs.gen_keypair = self.orig_pb, self.orig_keypair

    def run_gen(self, *args):
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["gen_secret.py", *args]), contextlib.redirect_stdout(out):
            rc = gs.main()
        return rc, out.getvalue()

    def test_status_words_created_exists_rotated(self):
        rc, out = self.run_gen("--type", "port", "--prefix", "cascade/exit/ss_port")
        self.assertEqual((rc, out), (0, "created cascade/exit/ss_port\n"))
        first = self.pb.kv["cascade/exit/ss_port"]
        self.assertTrue(20000 <= int(first) <= 60000)

        rc, out = self.run_gen("--type", "port", "--prefix", "cascade/exit/ss_port")
        self.assertEqual((rc, out), (0, "exists cascade/exit/ss_port\n"))
        self.assertEqual(self.pb.kv["cascade/exit/ss_port"], first, "without --force an existing secret is kept")

        rc, out = self.run_gen("--type", "port", "--prefix", "cascade/exit/ss_port", "--force")
        self.assertEqual((rc, out), (0, "rotated cascade/exit/ss_port\n"))
        self.assertNotEqual(self.pb.kv["cascade/exit/ss_port"], first, "--force replaces the value")
        for value in (first, self.pb.kv["cascade/exit/ss_port"]):
            self.assertNotIn(value, out, "the value never reaches the output")

    def test_force_on_a_missing_secret_creates_it(self):
        rc, out = self.run_gen("--type", "uuid", "--prefix", "cascade/devices/laptop/uuid", "--force")
        self.assertEqual((rc, out), (0, "created cascade/devices/laptop/uuid\n"))

    def test_key_pair_rotates_both_halves(self):
        rc, out = self.run_gen("--type", "wg", "--prefix", "cascade/devices/laptop/wg")
        self.assertEqual((rc, out), (0, "created cascade/devices/laptop/wg_private_key\n"
                                     "created cascade/devices/laptop/wg_public_key\n"))
        gs.gen_keypair = lambda kind: ("new-priv-" + kind, "new-pub-" + kind)
        rc, out = self.run_gen("--type", "wg", "--prefix", "cascade/devices/laptop/wg", "--force")
        self.assertEqual((rc, out), (0, "rotated cascade/devices/laptop/wg_private_key\n"
                                     "rotated cascade/devices/laptop/wg_public_key\n"))
        self.assertEqual(self.pb.kv["cascade/devices/laptop/wg_public_key"], "new-pub-wg")

    def test_selfsigned_needs_cn(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as stop:
            self.run_gen("--type", "selfsigned", "--prefix", "cascade/entries/entry-a/hy2")
        self.assertEqual(stop.exception.code, 2)
        self.assertEqual(self.pb.kv, {})


if __name__ == "__main__":
    unittest.main()
