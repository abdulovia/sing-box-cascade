#!/usr/bin/env python3
"""leak_scan.py — is anything secret or private about to leave this machine?

Scans a working tree and, with --git, every commit of a repository for:
  * cascade secrets kept by pb (`pb kv dump cascade/`) and every secret field of every server in the pb index;
  * the terms of a deny list — things that must never appear in public ($PB_HOME/leak-denylist.txt).

Values are read into memory and never printed: the report names keys, files, lines and columns only.
IPv4/IPv6 literals outside the service, private and documentation ranges are listed by masked prefix
for review by eye (a dotted version number lands here too); a line with `leak-scan: allow` is not listed.

    leak_scan.py [--git] [--no-pb] [--prefix cascade/] [--denylist FILE] ROOT

Exit status: 0 — clean, 1 — hits, 2 — the check could not run.
"""
from __future__ import annotations

import argparse
import ipaddress
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

SKIP_DIRS = {".git", "__pycache__", ".cache", ".ruff_cache", "node_modules", ".venv"}
MAX_FILE = 5 << 20
SERVED = [ipaddress.ip_network(n) for n in (
    "0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16", "172.16.0.0/12", "192.168.0.0/16",
    "224.0.0.0/4",                                                        # private and special-purpose
    "::/128", "::1/128", "fe80::/10", "fc00::/7", "ff00::/8",
    "1.1.1.1/32", "1.0.0.1/32", "8.8.8.8/32", "8.8.4.4/32", "9.9.9.9/32",  # anycast DNS, as used in the configs
    "2606:4700:4700::1111/128", "2606:4700:4700::1001/128", "2001:4860:4860::8888/128", "2001:4860:4860::8844/128")]
DOCUMENTATION = [ipaddress.ip_network(n) for n in ("192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24", "2001:db8::/32")]
IPV4 = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")
IPV6 = re.compile(r"(?<![0-9A-Fa-f:.])(?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4}(?![0-9A-Fa-f:.])")
ADDRESS_FIELDS = ("ip", "hostname")
MIN_NEEDLE = 4      # ports are five digits: the smallest value that is still a secret
MIN_WORD = 8        # logins and passwords: shorter strings hit too much ordinary prose
PEM_BODY = 32       # in a PEM value only body lines at least this long are secrets
NON_ASCII = re.compile(r"[^\x00-\x7f]")
ALLOW = "leak-scan: allow"   # on a line: its address literals are reviewed and not listed again


@dataclass(frozen=True)
class Hit:
    kind: str        # secret | deny
    where: str       # path in the tree, "<commit>:<path>" in history, "path" for a file name
    line: int        # 0 for a file name
    col: str         # first occurrence, 1-based "start-end"; "" for a file name
    name: str        # key name(s) or deny-list line number(s)

    def place(self) -> str:
        if not self.line:
            return self.where
        return "%s:%d%s" % (self.where, self.line, ":" + self.col if self.col else "")


class DenyList:
    """Terms that must never appear in public: one regex, case-insensitive.

    ASCII terms match as whole words; terms with non-ASCII letters match by prefix, because Slavic nouns
    decline and a tail boundary would miss the inflected forms.
    """

    def __init__(self, terms: list[tuple[int, str]]) -> None:
        self.terms = terms
        self._lines: dict[str, list[int]] = {}
        for n, term in terms:
            self._lines.setdefault(term.casefold(), []).append(n)
        parts = []
        for _, term in sorted(terms, key=lambda t: -len(t[1])):
            body = "(?<!\\w)" + re.escape(term)
            parts.append(body if NON_ASCII.search(term) else body + "(?!\\w)")
        self.regex = re.compile("(?:" + "|".join(parts) + ")", re.IGNORECASE) if terms else None

    @classmethod
    def from_file(cls, path: Path) -> DenyList:
        terms: list[tuple[int, str]] = []
        if path.is_file():
            for n, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                term = raw.split("#", 1)[0].strip()
                if term:
                    terms.append((n, term))
        return cls(terms)

    def find(self, text: str):
        """Yields (match, deny-list line numbers)."""
        if self.regex is not None:
            for m in self.regex.finditer(text):
                yield m, self._lines[m.group(0).casefold()]


# ---------- what to look for ----------

def cannot(message: str) -> None:
    """The check itself failed. Its own exit status, so that a caller never mistakes it for "clean"."""
    print("leak_scan: " + message, file=sys.stderr)
    sys.exit(2)


def run(*argv: str) -> str:
    try:
        r = subprocess.run(argv, capture_output=True, text=True)
    except OSError as e:
        cannot("%s: %s — check not performed" % (argv[0], e.strerror))
    if r.returncode != 0:
        cannot("%s exited with %d — check not performed" % (argv[0], r.returncode))
    return r.stdout


def needles_from_values(values: dict[str, str]) -> dict[str, set[str]]:
    """Secret value → names of the keys it belongs to. A PEM value contributes its body lines, not its header."""
    needles: dict[str, set[str]] = {}
    for name, value in values.items():
        parts = value.splitlines() if "PRIVATE KEY" in value or name.endswith(("hy2_cert", "hy2_key")) else [value]
        for part in parts:
            if len(parts) > 1:
                minimum = PEM_BODY
            elif part.isdigit() or name.rsplit("/", 1)[-1] in ADDRESS_FIELDS:
                minimum = MIN_NEEDLE
            else:
                minimum = MIN_WORD
            if len(part) >= minimum and not part.startswith("-----"):
                needles.setdefault(part, set()).add(name)
    return needles


def pb_needles(prefix: str = "cascade/") -> dict[str, set[str]]:
    """Secrets from pb: the kv prefix of the cascade and every secret field of every server. Memory only."""
    values = {k: v for k, v in json.loads(run("pb", "kv", "dump", prefix)).items() if isinstance(v, str) and v}
    for srv in json.loads(run("pb", "ls", "--json"))["servers"]:
        for field in srv.get("fields", []):
            value = run("pb", "show", srv["alias"], "--field", field, "--reveal").strip()
            if value:
                values["%s/%s" % (srv["alias"], field)] = value
    return needles_from_values(values)


# ---------- where to look ----------

def iter_files(root: Path):
    """(path, text) for every text file of the tree; binaries, symlinks and tool caches are skipped."""
    for p in sorted(root.rglob("*")):
        try:
            if (any(part in SKIP_DIRS for part in p.relative_to(root).parts) or p.is_symlink() or not p.is_file()
                    or p.stat().st_size > MAX_FILE):
                continue
            data = p.read_bytes()
        except OSError:
            continue
        if b"\x00" not in data[:8192]:
            yield p.relative_to(root).as_posix(), data.decode("utf-8", errors="replace")


def git(repo: Path, *args: str) -> bytes:
    return subprocess.run(["git", "-C", str(repo), "-c", "core.quotePath=false", *args],
                          capture_output=True, check=True).stdout


def iter_git(repo: Path):
    """(where, text) for every blob reachable from any ref, then author, committer and message of every commit."""
    blobs = []
    for line in git(repo, "rev-list", "--objects", "--all").decode("utf-8", "replace").splitlines():
        sha, _, path = line.partition(" ")
        if path:
            blobs.append((sha, path.strip('"')))
    if blobs:
        proc = subprocess.Popen(["git", "-C", str(repo), "cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        try:
            for sha, _ in blobs:
                proc.stdin.write((sha + "\n").encode())
            proc.stdin.close()
            for sha, path in blobs:
                # rev-list names trees of subdirectories too: every object is read in full, only blobs are scanned
                header = proc.stdout.readline().decode().split()
                size = int(header[2]) if len(header) == 3 else 0
                data = proc.stdout.read(size)
                proc.stdout.read(1)                               # the LF that terminates each object
                if len(header) == 3 and header[1] == "blob" and b"\x00" not in data[:8192]:
                    yield "%s:%s" % (sha[:12], path), data.decode("utf-8", "replace")
        finally:
            proc.stdout.close()
            proc.wait()
    log = git(repo, "log", "--all", "--format=%H%x1f%an%x1f%ae%x1f%cn%x1f%ce%x1f%B%x1e")
    for record in log.decode("utf-8", "replace").split("\x1e"):
        if record.strip():
            sha, author, email, committer, committer_email, message = record.split("\x1f", 5)
            yield "commit %s (author, committer, message)" % sha[:12], "\n".join(
                (author, email, committer, committer_email, message))


# ---------- matching ----------

def scan_text(where: str, text: str, needles: dict[str, set[str]], deny: DenyList) -> list[Hit]:
    hits: list[Hit] = []
    for needle, names in needles.items():
        if needle not in text:
            continue
        for i, line in enumerate(text.splitlines(), 1):
            start = line.find(needle)
            if start >= 0:
                hits.append(Hit("secret", where, i, "%d-%d" % (start + 1, start + len(needle)), ", ".join(sorted(names))))
    for m, numbers in deny.find(text):
        line = text.count("\n", 0, m.start()) + 1
        col = m.start() - (text.rfind("\n", 0, m.start()) + 1) + 1
        hits.append(Hit("deny", where, line, "%d-%d" % (col, col + len(m.group(0)) - 1),
                        "deny-list " + ", ".join("#%d" % n for n in numbers)))
    return hits


def scan_path(path: str, needles: dict[str, set[str]], deny: DenyList) -> list[Hit]:
    hits = [Hit("secret", path, 0, "", ", ".join(sorted(names))) for needle, names in needles.items() if needle in path]
    hits += [Hit("deny", path, 0, "", "deny-list " + ", ".join("#%d" % n for n in numbers))
             for _, numbers in deny.find(path)]
    return hits


def odd_addresses(text: str) -> list[tuple[str, int]]:
    """(masked address, line) for literals outside the service, private and documentation ranges.

    A line carrying ALLOW marks its literals as reviewed; a match with fewer than two non-zero groups is
    prose such as `APT::Periodic`, not an address.
    """
    found = []
    for i, line in enumerate(text.splitlines(), 1):
        if ALLOW in line:
            continue
        for rx, mask in ((IPV4, lambda ip: ip.split(".")[0] + ".x.x.x"),
                         (IPV6, lambda ip: ip.split("::")[0].split(":")[0] + ":x:x:x:x:x:x:x")):
            for m in rx.finditer(line):
                try:
                    ip = ipaddress.ip_address(m.group(0))
                except ValueError:
                    continue
                if ip.version == 6 and sum(1 for g in ip.exploded.split(":") if int(g, 16)) < 2:
                    continue
                if not any(ip in net for net in SERVED + DOCUMENTATION):
                    found.append((mask(m.group(0)), i))
    return found


# ---------- entry point ----------

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("root", nargs="?", default=".", help="directory to scan (default: the current one)")
    ap.add_argument("--git", action="store_true", help="also scan every commit of the repository at ROOT")
    ap.add_argument("--no-pb", action="store_true", help="do not load secrets from pb (deny list and address review only)")
    ap.add_argument("--prefix", default="cascade/", help="pb kv prefix that holds the cascade secrets")
    ap.add_argument("--denylist", default=os.environ.get("PB_LEAK_DENYLIST")
                    or os.path.join(os.environ.get("PB_HOME") or os.path.expanduser("~/.config/pb"), "leak-denylist.txt"),
                    help="file with terms that must never be published, one per line, # starts a comment")
    a = ap.parse_args(argv)
    root = Path(a.root).expanduser().resolve()
    if not root.is_dir():
        cannot("%s is not a directory — check not performed" % root)
    if a.git and not (root / ".git").exists():
        cannot("%s is not a git repository (--git) — check not performed" % root)

    needles = {} if a.no_pb else pb_needles(a.prefix)
    deny = DenyList.from_file(Path(a.denylist).expanduser())
    files = list(iter_files(root))
    sources: list[tuple[str, str, str]] = [("name", path, path) for path, _ in files] + [("file", p, t) for p, t in files]
    if a.git:
        sources += [("history", where, text) for where, text in iter_git(root)]

    hits: list[Hit] = []
    odd: list[tuple[str, str]] = []
    for kind, where, text in sources:
        hits += scan_path(where, needles, deny) if kind == "name" else scan_text(where, text, needles, deny)
        if kind != "name":
            odd += [(masked, "%s:%d" % (where, line)) for masked, line in odd_addresses(text)]

    print("secrets: %d, deny-list terms: %d, sources: %d — hits: %d" % (len(needles), len(deny.terms), len(sources), len(hits)))
    for h in hits:
        print("  LEAK %-6s %s  [%s]" % (h.kind, h.place(), h.name))
    print("addresses outside service, private and documentation ranges (review by eye): %d" % len(odd))
    for masked, where in odd:
        print("  %s  %s" % (masked, where))
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
