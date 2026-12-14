"""Tests for ansible/scripts/ufw-prune.sh against a fake `ufw`: no root, no firewall.

Run: python3 -m unittest discover -s tests
"""
import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "ansible" / "scripts" / "ufw-prune.sh"
FAKE_UFW = """#!/bin/sh
case "$1" in
    status) if [ -f "$FAKE_UFW_STATUS" ]; then cat "$FAKE_UFW_STATUS"; else echo "Status: inactive" >&2; exit 1; fi ;;
    --force) shift; [ "$1" = delete ] && echo "$2" >> "$FAKE_UFW_LOG" ;;
esac
"""
# The layout of `ufw status numbered`: the rule number in brackets, the port (with "(v6)" for IPv6), the action,
# the source, the comment after "#".
STATUS = """Status: active

To                         Action      From
--                         ------      ----
[ 1] 22/tcp                     ALLOW IN    203.0.113.11            # pb ssh via entry
[ 2] 22/tcp                     ALLOW IN    203.0.113.12            # pb ssh via entry
[ 3] 22/tcp (v6)                ALLOW IN    2001:db8:aaaa::12       # pb ssh via entry
[ 4] 40001/tcp                   ALLOW IN    203.0.113.11            # pb cascade leg B
[ 5] 40001/tcp                   ALLOW IN    203.0.113.12            # pb cascade leg B
[ 6] 22/tcp                     ALLOW IN    203.0.113.99            # pb ssh via entry
[ 7] 51000/tcp                   ALLOW IN    Anywhere                 # pb cascade leg A port_reality
[ 8] 52000/udp                   ALLOW IN    Anywhere                 # pb cascade leg A hy2_port
[ 9] 53000/udp                   ALLOW IN    Anywhere                 # pb cascade leg A wg_port
[10] 51999/udp                   ALLOW IN    Anywhere                 # pb cascade leg A hy2_port
[11] 22/tcp                     DENY IN     Anywhere                 # fail2ban-ssh
[12] 22/tcp                     ALLOW IN    Anywhere                 # OpenSSH
"""


class UfwPruneTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        (d / "ufw").write_text(FAKE_UFW)
        (d / "ufw").chmod(0o755)
        self.status, self.log = d / "status", d / "deleted"
        self.status.write_text(STATUS)
        self.env = {**os.environ, "PATH": f"{d}:{os.environ['PATH']}",
                    "FAKE_UFW_STATUS": str(self.status), "FAKE_UFW_LOG": str(self.log)}

    def tearDown(self):
        self.tmp.cleanup()

    def run_prune(self, *args):
        r = subprocess.run(["/bin/sh", str(SCRIPT), *args], capture_output=True, text=True, env=self.env)
        deleted = [int(x) for x in self.log.read_text().split()] if self.log.exists() else []
        return r, deleted

    def test_sources_that_are_no_longer_entries_are_dropped_highest_number_first(self):
        r, deleted = self.run_prune("--field", "source", "--comment", "pb (cascade leg B|ssh via entry)",
                                    "--keep", "203.0.113.11", "2001:db8:aaaa::12")
        self.assertEqual((r.returncode, r.stdout), (0, "removed 3\n"))
        self.assertEqual(deleted, [6, 5, 2])           # the stale SSH rule, the stale leg B rule, the stale IPv4 SSH rule
        self.assertNotIn("203.0.113", r.stdout + r.stderr, "rule text never reaches the output")

    def test_ports_that_are_no_longer_current_are_dropped(self):
        r, deleted = self.run_prune("--field", "port", "--comment", "pb cascade leg A",
                                    "--keep", "51000", "52000", "53000")
        self.assertEqual((r.returncode, r.stdout), (0, "removed 1\n"))
        self.assertEqual(deleted, [10])

    def test_empty_keep_list_drops_every_rule_of_ours(self):
        r, deleted = self.run_prune("--field", "port", "--comment", "pb cascade leg A", "--keep")
        self.assertEqual((r.returncode, r.stdout), (0, "removed 4\n"))
        self.assertEqual(deleted, [10, 9, 8, 7])       # from the highest down: the other numbers do not shift

    def test_nothing_to_do(self):
        r, deleted = self.run_prune("--field", "source", "--comment", "pb (cascade leg B|ssh via entry)",
                                    "--keep", "203.0.113.11", "203.0.113.12", "2001:db8:aaaa::12", "203.0.113.99")
        self.assertEqual((r.returncode, r.stdout), (0, "removed 0\n"))
        self.assertEqual(deleted, [])

    def test_ufw_status_failure(self):
        self.status.unlink()
        r, deleted = self.run_prune("--field", "port", "--comment", "x", "--keep", "1")
        self.assertEqual((r.returncode, deleted), (1, []))
        self.assertIn("ufw status failed", r.stderr)

    def test_bad_arguments(self):
        for args in ((), ("--field", "bogus", "--comment", "x", "--keep", "1"),
                     ("--field", "port", "--keep", "1"), ("--field", "port", "--comment", "x")):
            r, deleted = self.run_prune(*args)
            self.assertEqual((r.returncode, deleted), (2, []), args)

    def test_script_is_executable(self):
        self.assertTrue(os.stat(SCRIPT).st_mode & stat.S_IXUSR)


if __name__ == "__main__":
    unittest.main()
