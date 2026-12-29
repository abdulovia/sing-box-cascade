"""Tests for ansible/scripts/leak_scan.py on synthetic data: no pb, no real secrets, throw-away git repos.

Run: python3 -m unittest discover -s tests
"""
import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "ansible" / "scripts"))
import leak_scan as ls  # noqa: E402

SECRET = "9f2c7a1e-0000-4000-8000-000000deadbe"
# A fake key body: the scanner must recognise a PEM even when the header is missing.
PEM = "-----BEGIN PRIVATE KEY-----\nMC4CAQAwBQYDK2VuBCIEIKZfY4n" + "x" * 20 + "\n-----END PRIVATE KEY-----\n"  # gitleaks:allow
PEM_BODY = "MC4CAQAwBQYDK2VuBCIEIKZfY4n" + "x" * 20
GIT_ENV = {"GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.com",
           "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.com"}


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, env={**os.environ, **GIT_ENV})


def run_main(*argv: str) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = ls.main(list(argv))
    return rc, out.getvalue()


class NeedleTest(unittest.TestCase):
    def test_secret_hit_gives_place_not_value(self):
        text = "intro\nuuid is %s here\n" % SECRET
        hits = ls.scan_text("doc.md", text, {SECRET: {"exit/uuid"}}, ls.DenyList([]))
        self.assertEqual([(h.kind, h.where, h.line, h.name) for h in hits], [("secret", "doc.md", 2, "exit/uuid")])
        start, end = map(int, hits[0].col.split("-"))
        self.assertEqual(text.splitlines()[1][start - 1:end], SECRET)
        self.assertNotIn(SECRET, hits[0].place() + hits[0].name)

    def test_short_common_values_are_not_needles_but_ports_are(self):
        values = {"web/panel_user": "root", "web/ip": "203.0.113.7", "exit/ss_port": "23456",
                  "web/ssh_pass": "tooshrt", "exit/uuid": SECRET}
        self.assertEqual(set(ls.needles_from_values(values)), {"203.0.113.7", "23456", SECRET})

    def test_pem_contributes_body_lines_only(self):
        self.assertEqual(set(ls.needles_from_values({"e/hy2_key": PEM})), {PEM_BODY})
        self.assertEqual(set(ls.needles_from_values({"web/ssh_key": PEM})), {PEM_BODY})


class DenyListTest(unittest.TestCase):
    def test_ascii_terms_are_whole_words_case_insensitive(self):
        deny = ls.DenyList([(7, "ExampleHoster")])
        hits = ls.scan_text("a.md", "Examplehoster and examplehosting", {}, deny)
        self.assertEqual([h.line for h in hits], [1])
        self.assertEqual(hits[0].col, "1-13")
        self.assertEqual(hits[0].name, "deny-list #7")

    def test_non_ascii_terms_match_inflected_forms(self):
        deny = ls.DenyList([(1, "Пригород")])
        text = "жил в Пригороде, потом уехал\nПригород — город\n"
        self.assertEqual([h.line for h in ls.scan_text("ru.md", text, {}, deny)], [1, 2])

    def test_from_file_skips_comments_and_keeps_line_numbers(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "deny.txt"
            f.write_text("# hosting\nExampleHoster\n\n  spaced term  # trailing comment\n", encoding="utf-8")
            deny = ls.DenyList.from_file(f)
        self.assertEqual([t for _, t in deny.terms], ["ExampleHoster", "spaced term"])
        hits = ls.scan_text("a.md", "a spaced term appears", {}, deny)
        self.assertEqual(hits[0].name, "deny-list #4")

    def test_empty_list_matches_nothing(self):
        self.assertEqual(list(ls.DenyList([]).find("anything")), [])


class AddressTest(unittest.TestCase):
    def test_only_global_addresses_are_flagged_and_masked(self):
        text = ("fine: 203.0.113.5 10.0.0.1 2001:db8::1 fe80::1 8.8.8.8 1.1.1.1 at 12:30:45\n"
                "APT::Periodic::Update-Package-Lists \"1\"; listen \"::\"\n"
                "odd: 198.18.0.3 and [2a07:1234::5]:443\n"
                "fixture 203.0.113.9, reviewed 198.18.0.4   # leak-scan: allow\n")
        self.assertEqual(ls.odd_addresses(text), [("198.x.x.x", 3), ("2a07:x:x:x:x:x:x:x", 3)])

    def test_allow_marker_never_hides_secrets_or_deny_terms(self):
        text = "uuid %s at ExampleHoster  # leak-scan: allow\n" % SECRET
        hits = ls.scan_text("a.md", text, {SECRET: {"exit/uuid"}}, ls.DenyList([(1, "ExampleHoster")]))
        self.assertEqual(sorted(h.kind for h in hits), ["deny", "secret"])


class TreeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_files_are_scanned_binaries_and_caches_are_skipped(self):
        (self.root / ".git").mkdir()
        (self.root / "sub").mkdir()
        (self.root / "sub" / "notes.md").write_text("secret %s\n" % SECRET)
        (self.root / ".git" / "config").write_text("secret %s\n" % SECRET)
        (self.root / "image.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + SECRET.encode())
        found = {path: text for path, text in ls.iter_files(self.root)}
        self.assertEqual(list(found), ["sub/notes.md"])

    def test_names_and_content_are_scanned_and_the_term_is_not_printed(self):
        (self.root / "notes.md").write_text("bought at ExampleHoster today\n")
        (self.root / "entry-examplehoster.md").write_text("nothing here\n")
        with tempfile.TemporaryDirectory() as d:
            deny_file = Path(d) / "deny.txt"
            deny_file.write_text("ExampleHoster\n")
            rc, out = run_main("--no-pb", "--denylist", str(deny_file), str(self.root))
        self.assertEqual(rc, 1)
        self.assertIn("LEAK deny   notes.md:1:11-23  [deny-list #1]", out)      # content: place only
        self.assertIn("LEAK deny   entry-examplehoster.md  [deny-list #1]", out)  # file name
        content = next(line for line in out.splitlines() if "notes.md" in line)
        self.assertNotIn("examplehoster", content.lower())                   # the content hit never shows the term

    def test_clean_tree_exits_zero(self):
        (self.root / "notes.md").write_text("203.0.113.5 is documentation space\n")
        rc, out = run_main("--no-pb", "--denylist", os.devnull, str(self.root))
        self.assertEqual((rc, "hits: 0" in out, "LEAK" in out), (0, True, False))

    def test_a_check_that_cannot_run_exits_2_neither_0_nor_1(self):
        for argv in ([str(self.root / "nowhere")],                # not a directory
                     [str(self.root), "--git"]):                  # not a git repository
            err = io.StringIO()
            with contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as stop:
                ls.main(["--no-pb", "--denylist", os.devnull, *argv])
            self.assertEqual(stop.exception.code, 2, argv)
            self.assertIn("check not performed", err.getvalue())


class HistoryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        git(self.repo, "init", "-q", "-b", "main")
        (self.repo / "notes.md").write_text("clean v1\n")
        (self.repo / "sub" / "deep").mkdir(parents=True)                  # trees come with a path from rev-list too
        (self.repo / "sub" / "deep" / "nested.md").write_text("nested, clean\n")
        (self.repo / "sub" / "blob.bin").write_bytes(b"\x89PNG\x00" + SECRET.encode())   # binary in history
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "first")

    def tearDown(self):
        self.tmp.cleanup()

    def test_trees_and_binaries_in_history_are_skipped(self):
        where = [w for w, t in ls.iter_git(self.repo)]
        self.assertTrue(any(w.endswith(":sub/deep/nested.md") for w in where), where)
        self.assertFalse(any("blob.bin" in w for w in where), where)
        self.assertTrue(any(w.startswith("commit ") for w in where))

    def test_secret_removed_from_the_tree_is_still_found_in_history(self):
        (self.repo / "secret.txt").write_text("value %s\n" % SECRET)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "add temp file")
        (self.repo / "secret.txt").unlink()
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "remove temp file")
        tree_hits = [h for p, t in ls.iter_files(self.repo) for h in ls.scan_text(p, t, {SECRET: {"k"}}, ls.DenyList([]))]
        self.assertEqual(tree_hits, [])
        history_hits = [(h.where, h.line) for w, t in ls.iter_git(self.repo) for h in ls.scan_text(w, t, {SECRET: {"k"}}, ls.DenyList([]))]
        self.assertEqual(len(history_hits), 1)
        where, line = history_hits[0]
        self.assertTrue(where.endswith(":secret.txt") and len(where.split(":")[0]) == 12, where)
        self.assertEqual(line, 1)

    def test_commit_message_and_author_are_scanned(self):
        deny = ls.DenyList([(1, "ExampleHoster")])
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "bought a VPS at ExampleHoster")
        where = [w for w, t in ls.iter_git(self.repo) for _ in deny.find(t)]
        self.assertEqual(len(where), 1)
        self.assertTrue(where[0].startswith("commit ") and "message" in where[0])

    def test_git_mode_reports_history_hits(self):
        (self.repo / "secret.txt").write_text("value %s\n" % SECRET)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "add temp file")
        (self.repo / "secret.txt").unlink()
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "remove temp file")
        with tempfile.TemporaryDirectory() as d:
            deny_file = Path(d) / "deny.txt"
            deny_file.write_text("%s\n" % SECRET + "\n")
            rc, out = run_main("--no-pb", "--git", "--denylist", str(deny_file), str(self.repo))
        self.assertEqual(rc, 1)
        self.assertIn("LEAK deny   ", out)
        self.assertNotIn(SECRET, out)


if __name__ == "__main__":
    unittest.main()
