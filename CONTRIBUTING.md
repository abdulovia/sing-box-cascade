# Contributing

Thank you for considering a contribution. The project is small on purpose — three Python scripts, a handful of
Ansible roles — and it lives off the fact that everything in it can be read in an evening and checked without
servers.

## Before you touch a server: everything runs locally

```bash
make test        # unit tests of pb, the leak scanner and the helper scripts (fakes, no network)
make lint        # ruff, shellcheck, yamllint, ansible-lint, actionlint
make check       # render every sing-box config with one-time secrets, then `sing-box check`
make chain-test  # the whole chain on loopback: failover, Reality → Hysteria2 → back, WireGuard, DNS split
```

Everything comes from one venv, and every `make` target uses it by itself — nothing to activate. A current
`ansible-lint` wants Python 3.10 or newer and a current `ansible-core` 3.13 or newer, so make the venv with
those (`brew install python`); the Python that comes with macOS (3.9) is enough for the dry run, but pip then
resolves old versions of the tools.

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/ansible-galaxy collection install -r ansible/requirements.yml
brew install sing-box shellcheck actionlint gitleaks pre-commit   # shellcheck and actionlint: `make lint`
```

The dry run keeps its one-time secrets in a throwaway fake Keychain (a file under `/tmp/pb-render`), so `make
check` and `make chain-test` never touch the login Keychain. To exercise the real `security` binary instead,
with the separate service `dev.patchbay.pb.dryrun`: `PB_SECURITY_BIN=/usr/bin/security make check`.

`make chain-test` needs about four minutes and Internet access (it fetches a few public pages through the local
chain). It never touches real servers.

## Git hooks

```bash
make hooks       # pre-commit: gitleaks, ruff, whitespace/yaml checks; pre-push: leak scan of the whole history
```

The pre-push hook runs `ansible/scripts/leak_scan.py --git .`: no cascade secret, no server address and no term
of the personal deny list (`~/.config/pb/leak-denylist.txt`) may exist anywhere in the history. The hook skips
itself with a notice where `pb` is not installed.

## The one rule of this repository

Never commit anything that points at a real deployment: an inventory, a topology file, a share link, a QR code,
a log, a screenshot, an address, a port, a hosting account. The templates are `*.example*` files; your own copies
(`cascade.yml`, `ansible/inventory/hosts.ini`, `inventory/servers.json`) are git-ignored. Before you push, run
`make leak-scan` if you have `pb`. Details: `docs/threat-model.md`.

## How to change things

- **Code.** Python 3.9 stdlib only, single-file scripts; keep `bin/pb` free of third-party imports. Ansible tasks
  that write a file with secrets carry `diff: false`; tasks whose arguments carry a secret carry `no_log: true`.
  Every bug fix comes with a test that fails without it.
- **Commits and pull requests.** Conventional Commits (`feat(pb): …`, `fix(verify): …`, `docs: …`), one topic per
  pull request. The pull request template has the checklist.
- **Documentation.** English in `docs/`, Russian in `docs/ru/` — the same file name, the same content. Change one,
  change both. Facts about blocking get a source and a date; mark what is verified, what is community knowledge and
  what is a guess.
- **Decisions.** A change of design goes into `docs/decisions/` as a new ADR (see the README there) — the old one
  is not rewritten, it is superseded.
- **Secrets of the cascade.** A new secret gets a line in the spec lists of `ansible/group_vars/all.yml` and a key
  name in the required list of the `cascade_facts` role. Values are generated on the controller and live in pb kv.

## Reporting security problems

See [SECURITY.md](SECURITY.md): private vulnerability reporting, never a public issue.

## Conduct

Be constructive and specific; criticism of code is welcome, criticism of people is not. The full text is in
[CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).
