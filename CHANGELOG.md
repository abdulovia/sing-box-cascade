# Changelog

All notable changes to this project are documented in this file. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), the versions follow [SemVer](https://semver.org/).

## [Unreleased]

## [0.1.0] — 2026-12-15

First public release.

### Added
- `pb` — a local access broker for servers: aliases in a non-secret index, secrets in the macOS Keychain; `ssh`,
  `scp`, `rsync` and `connect` through a temporary config so that addresses and passwords never reach argv or the
  screen; jump chains; `pb run` for secrets in a command's environment; `pb kv` as a generic key-value store;
  `pb rotate-pass` for a root password rotation without printing; `pb agent-md` with the rules for AI agents;
  `pb config` and non-secret settings in `~/.config/pb/config.json`; `--version`; English messages with Russian
  behind `PB_LANG=ru`.
- Ansible kit for a two-hop sing-box cascade: an entry VPS inside the censored network (VLESS+Reality with mux,
  Hysteria2 with obfs, a WireGuard endpoint), an exit VPS abroad (SS-2022 and Reality with mux, an optional egress
  selector for AI domains), a Mac client as a mixed proxy, a launchd job for the agent. The topology lives in the
  user's own file (`examples/cascade.yml`).
- `bin/cascade-agent` — the passive leg A agent: client errors decide, one probe after a pause, soak log, manual
  choice with an expiry.
- Verification: a local chain test without servers, checks V1–V10, the Reality loopback self-test, the WireGuard
  live test.
- `ansible/scripts/leak_scan.py` — compares a working tree and the whole git history with the secrets of pb, every
  secret field of every server and a personal deny list.
- `pb-ufw-prune` — housekeeping of the kit's own ufw rules after a port rotation or an entry replacement.
- `make secrets-rotate` — every cascade secret replaced at once, for the case when the old servers are lost or
  given back; a runbook for starting over; `make agent-stop`.
- Documentation in English and Russian: `docs/`, `docs/ru/`, ADRs in `docs/decisions/`.
- CI (lint, tests on Linux and macOS, render check and chain test, gitleaks over the history), pre-commit hooks,
  `install.sh`.

### Fixed
- `make check` works on a fresh clone with an empty Keychain: the one-time secrets of the dry run are created by
  the check itself.
- A dry run of the rule-set refresh no longer leaves a stale tail when the new file is shorter.
- Rules of former entries are removed from the exit's firewall; the rule housekeeping is one tested script.
- `pb rm` removes the password file of the server.
- Tasks that write files with secrets do not show them under `--diff`.
- The checks no longer assume exactly two entries or exactly two devices.
- The optional WARP egress of the exit is rendered as a WireGuard endpoint: the legacy `wireguard` outbound no
  longer exists in sing-box, and the branch is rendered by `make check` so it cannot rot unseen.
- The configuration of sshd is validated before sshd is restarted with it.
- `make client` stays on the Mac: a client-only run no longer opens ssh to the servers, so the profile can
  be rendered while an entry is down.
- The dry run (`make check`, `make chain-test`) keeps its one-time secrets in a throwaway file instead of the
  login Keychain.
- The kit runs with ansible-core 2.15 as well: a conditional of the `cascade_facts` role used a form that older
  cores reject.
- `pb set <alias> ssh_key` accepts only a passphrase-less key, like `pb add`, and stores it the way ssh expects.
- `pb --help` no longer shows the two internal commands that ssh calls.
- `pb add --password-stdin` asks for the password without echo when it is run at a terminal.
- `leak_scan.py` exits with 2 when the check itself could not run — as its documentation says.
- Every `make` target finds the venv of the clone and the `pb` installed by `install.sh` without any PATH
  setup; `install.sh` prints the line that puts `~/.local/bin` onto the PATH.
- The quick start follows the guide: a venv instead of a system-wide `pip install`, the exit address gets its
  pre-check before the exit is reachable only through the entry, the first deployment starts the client with
  `make client-start`, and the address of every entry is checked once before `make exit` closes the exit's
  firewall.

[Unreleased]: https://github.com/abdulovia/sing-box-cascade/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/abdulovia/sing-box-cascade/releases/tag/v0.1.0
