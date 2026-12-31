# sing-box-cascade

[![CI](https://github.com/abdulovia/sing-box-cascade/actions/workflows/ci.yml/badge.svg)](https://github.com/abdulovia/sing-box-cascade/actions/workflows/ci.yml)
[![Render and chain test](https://github.com/abdulovia/sing-box-cascade/actions/workflows/render.yml/badge.svg)](https://github.com/abdulovia/sing-box-cascade/actions/workflows/render.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![latest release](https://img.shields.io/github/v/release/abdulovia/sing-box-cascade)](https://github.com/abdulovia/sing-box-cascade/releases)

A **two-hop proxy cascade** for censored networks, deployed with Ansible in a few commands — together with `pb`, a
Keychain-backed **access broker** that lets you and your AI agents work on servers without an IP address or a
password ever reaching the screen, an argument vector or a log.

Built for the situation "a home network in one country, services that only accept another". Home devices talk
**only** to an entry VPS inside the country; the entry terminates the protocol, re-encrypts and forwards to an exit
VPS abroad; the exit is never contacted from home. The documentation uses the example geography of a Russian entry
and a Kazakhstani exit — the kit does not care which countries are yours.

[README на русском](README.ru.md) · Terms such as Reality, mux, leg A and leg B: [docs/architecture.md](docs/architecture.md)

## How it works

```
 Mac    ── sing-box: VLESS + Reality + sing-mux ──┐   leg A: a few long-lived TLS connections;
 iPhone ── AmneziaVPN: Reality + Vision,         │   reserve: Hysteria2 (UDP); WireGuard at home
               WireGuard at home ────────────────┤
                                               ▼
                       ┌──────────────┐   ┌──────────────┐
                       │   ENTRY-A    │   │   ENTRY-B    │    VPS inside the country, different providers
                       └──────┬───────┘   └──────┬───────┘
                              │  leg B: Shadowsocks-2022 + mux
                              │  (reserve: Reality + mux)
                              └──────────────┬──────────┘
                                             ▼
                                       ┌──────────┐
                                       │   EXIT   │         VPS abroad: the address the Internet sees
                                       └────┬─────┘
                                            ▼
                           AI services, work SaaS, everything else
```

Three facts shaped the design (sources and a measurement in [docs/censorship-notes.md](docs/censorship-notes.md)):

- **ISPs count TLS connections.** Past a small budget of handshakes to one endpoint the provider stops new TLS
  connections to it for minutes. So every TCP leg carries a handful of long-lived multiplexed connections — never
  one handshake per browser stream — and nothing probes the entry "just in case": the agent on the Mac decides
  from the client's own errors and makes exactly one probe after a pause.
- **The entry re-encrypts.** It is not a layer-4 relay: each hop speaks its own protocol, and WireGuard is only
  allowed on the domestic leg because the border DPI recognises it.
- **Two entries at different providers.** A wave of blocking that covers the ranges of one provider takes one
  entry, not the cascade. The client's selectors follow the priority and return by themselves.

## What is inside

| Piece | Where | What it does |
|---|---|---|
| Access broker | [`bin/pb`](bin/pb) | Aliases in a non-secret index, secrets in the macOS Keychain. `pb ssh`, `pb scp`, `pb rsync`, jump chains, `pb run` for secrets in a command's environment, `pb kv` as a key-value store, `pb rotate-pass` — nothing is ever printed. |
| Deployment | [`ansible/`](ansible/) | Roles for the entry, the exit and the Mac client: sing-box with a pinned version and checksum, a hardened systemd unit, ufw, a daily rule-set refresh. Secrets are generated on the controller and rendered on the servers — never in the repository. |
| Agent | [`bin/cascade-agent`](bin/cascade-agent) | Keeps the Reality priority on the Mac: client errors → another entry → Hysteria2, one probe after a cooldown, soak log, manual choice with an expiry. |
| Verification | [`ansible/roles/verify*`](ansible/roles), [`ansible/scripts/`](ansible/scripts) | The whole chain on loopback without servers, checks V1–V10 against real servers, the Reality loopback self-test, the WireGuard live test. |
| Leak scan | [`ansible/scripts/leak_scan.py`](ansible/scripts/leak_scan.py) | Refuses to publish a cascade secret, a server address or a deny-listed term — in the working tree and in every commit. |

## Try it without servers

On a Mac — the controller of the kit is a Mac. Nothing of yours is touched: no server is needed, and the dry run
keeps its one-time secrets in a throwaway file under `/tmp`, not in your Keychain.

```bash
git clone https://github.com/abdulovia/sing-box-cascade && cd sing-box-cascade
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt   # ansible-core and the other tools
.venv/bin/ansible-galaxy collection install -r ansible/requirements.yml
brew install sing-box                          # or put a release of sing-box onto your PATH
make test                                      # unit tests: fakes, no network, half a minute
make check                                     # every config, rendered with one-time secrets, passes `sing-box check`
make chain-test                                # the whole chain on loopback: about four minutes, needs Internet
```

Every `make` target uses the venv on its own — nothing to activate. Python 3.9 or newer is enough, the one that
comes with macOS works. On Linux `make test` runs as well; `make check` and `make chain-test` need macOS.

`make chain-test` starts five sing-box processes and the real agent on your machine and proves the parts that are
hard to check in production: the failover to the second entry, the switch to Hysteria2 when Reality is cut and the
return, the WireGuard leg and the DNS split of the entry.

## Deploy your own

You need:

- a Mac as the controller, with [Homebrew](https://brew.sh) and the venv from above (`ansible-core` ≥ 2.15 comes
  with it); OpenSSH ≥ 8.4 is preinstalled;
- `sing-box` on that Mac (`brew install sing-box`), and the Xcode command line tools for the QR codes of the phone
  (`xcode-select --install`);
- two cheap VPS inside the country at **different** providers and one abroad (Ubuntu or Debian, root access);
- a Mac as the client; for a phone, the AmneziaVPN app.

```bash
./install.sh                                        # pb, pb-askpass, cascade-agent → ~/.local/bin, then pb init
export PATH="$HOME/.local/bin:$PATH"                # add this line to ~/.zshrc if the directory is new there
pb add entry-a                                      # asks for the address and the access method; the password is not echoed
pb add entry-b
pb add exit-1                                       # no --jump yet: the exit's address gets a pre-check first
pb ssh exit-1 'curl -s -o /dev/null -w "%{http_code}\n" https://api.openai.com/v1/models'   # 401 is good, 403 — change the IP
pb set exit-1 jump entry-a
cp examples/cascade.yml .                           # your topology, git-ignored
cp ansible/inventory/hosts.example.ini ansible/inventory/hosts.ini
make secrets && make exit && make entry && make client
make client-start                                   # first deployment; after every later change: make client-reload
make verify && make verify-failover && make verify-hy2
```

The order matters, `make exit` lets the exit accept SSH only from the addresses of the entries (check them once
before it), and the exit address gets its pre-check before anything is configured: the step-by-step guide with all
the reasons is [docs/deploy.md](docs/deploy.md).

## Safety model in five lines

- Keys, passwords and UUIDs live in the macOS Keychain (`pb kv`); so do the addresses of the servers. The
  repository holds templates and examples only — your inventory and topology are git-ignored.
- Addresses **and the ports of every leg** are secrets: together with providers and dates they let someone find
  and probe the live servers.
- `pb` never prints them: ssh runs with a temporary config and its stderr is scrubbed; the kit's own commands
  hand secrets over through stdin and the environment, not argv.
- `make leak-scan` compares the working tree and the whole git history with the real secrets and a personal deny
  list kept outside the repository.
- What this protects, what it does not, and the rules for AI agents: [docs/threat-model.md](docs/threat-model.md).

## Documentation

| | English | Русский |
|---|---|---|
| Access broker `pb` | [docs/pb.md](docs/pb.md) | [docs/ru/pb.md](docs/ru/pb.md) |
| Architecture of the cascade | [docs/architecture.md](docs/architecture.md) | [docs/ru/architecture.md](docs/ru/architecture.md) |
| Deployment, the phone, replacing servers | [docs/deploy.md](docs/deploy.md) | [docs/ru/deploy.md](docs/ru/deploy.md) |
| Verification and the soak | [docs/verification.md](docs/verification.md) | [docs/ru/verification.md](docs/ru/verification.md) |
| Threat model and the rules | [docs/threat-model.md](docs/threat-model.md) | [docs/ru/threat-model.md](docs/ru/threat-model.md) |
| What is known about the blocking | [docs/censorship-notes.md](docs/censorship-notes.md) | [docs/ru/censorship-notes.md](docs/ru/censorship-notes.md) |
| Architecture decision records | [docs/decisions/](docs/decisions/) | [docs/ru/decisions/](docs/ru/decisions/) |
| Security policy | [SECURITY.md](SECURITY.md) | |
| Changelog | [CHANGELOG.md](CHANGELOG.md) | |
| Contributing | [CONTRIBUTING.md](CONTRIBUTING.md) | |

## Questions, bugs, ideas

Open an [issue](https://github.com/abdulovia/sing-box-cascade/issues) — there are templates for a bug report and
for a proposal. A security problem goes through [SECURITY.md](SECURITY.md), never through a public issue.

## Repository layout

```
bin/pb, bin/pb-askpass, bin/cascade-agent   the three scripts (Python 3.9 stdlib only, no dependencies)
ansible/site.yml, ansible/roles/            entry, exit, client, verification, facts, base
ansible/group_vars/all.yml                  every non-secret parameter, with the reason next to it
ansible/scripts/                            chain test, Reality self-test, WireGuard test, secret generator, leak scan
examples/cascade.yml                        your topology: entries, exit, devices
ansible/inventory/hosts.example.ini         your inventory: which alias is an entry and which is the exit
tests/                                      unit tests with a fake Keychain and fake ssh
Makefile                                    `make help` lists the targets
```

## Status and limits

- `0.x`: one maintainer, small surface. The kit has been deployed end to end and used in real life, but it is
  not running anywhere at the moment — reports from fresh deployments are especially welcome. Interfaces may
  change before `1.0`.
- The controller is a Mac: `pb` is built on the macOS Keychain. Servers are Ubuntu/Debian. A Secret Service
  backend for Linux is not there yet.
- Facts about blocking age quickly: every such fact in the docs carries a source and a date — re-check before you
  rely on it.
- Not legal advice. Find out what the law where you live says about tools like this; the authors take no
  responsibility and give no warranty (MIT). The project is not affiliated with any hosting provider, with
  SagerNet, with AmneziaVPN or with any AI vendor.

## License

[MIT](LICENSE)
