# Threat model

This kit operates a small set of live servers behind a censorship-resilient cascade. The adversary is, in
rough order of likelihood: a censoring middlebox on the path between you and the servers, mass scanners that
continuously sweep address ranges, and anyone who later obtains a transcript, a log file, a backup, or a
clone of this repository. A full compromise of your Mac is out of scope for the software; it is listed in
"What remains unprotected" because it decides how much the rest of this model is worth.

## What counts as a secret

A secret is anything that, alone or combined with public knowledge, lets someone find, probe, or take over
the live servers. The kit treats the following as secret:

| Value | Where it lives | Why |
|---|---|---|
| Private keys, SSH passwords | Keychain: `<alias>/ssh_key`, `<alias>/ssh_pass` | Direct access to the servers |
| IP addresses of the servers | Keychain: `<alias>/ip` | They identify live machines on specific networks; a leaked address invites scanning and probing, and pins the server to a provider and a network |
| Ports of every leg | `pb kv`: `cascade/entries/<alias>/port_reality`, `…/hy2_port`, `…/wg_port`, `cascade/exit/ss_port`, `cascade/exit/reality_port` | An address plus a port is the full connection surface of a leg; a port without an address is useless, a port with one is a target |
| UUIDs and short_ids | `pb kv`: `cascade/exit/uuid`, `cascade/exit/reality_short_id`, `cascade/devices/<dev>/uuid` | These are the credentials of the proxy protocols themselves |
| Reality and WireGuard keys | `pb kv`: `cascade/entries/<alias>/reality`, `cascade/devices/<dev>/wg` | Full use of the legs they belong to |
| Operational metadata | Known to you, kept out of public text: which providers the servers were bought from, when, from which network they are managed | Combined with a leaked address or port it tells a third party exactly whom to pressure and where the rest of the fleet probably sits |

The pb index stores `provider`, `region`, `role`, `website`, `tariff` as non-secret metadata: they are
needed for daily work and never leave the machine. None of it belongs in commits, issues, chats, or
screenshots.

## What pb protects, and what it does not

| pb protects against | pb does not protect against |
|---|---|
| Secrets sitting in project files, git, shell history, LLM transcripts | A malicious or merely curious process running as your user — it can call `security`, `pb show --reveal`, `pb kv get` like you can |
| IP addresses in `argv`, in error output, in client configs, in `known_hosts` | The Keychain being unlocked on a compromised Mac, or unprotected Keychain backups |
| Passwords reaching the terminal, `argv`, or logs (`rotate-pass`, askpass, `pb run`) | You pasting `pb show --reveal` output into a chat or a screenshot yourself |
| Agents stalling on password prompts (askpass works without a tty) | The brief presence of a value in the `argv` of `/usr/bin/security` while pb writes it (same user, transient) |
| | Disk copies while they are needed: `~/.config/pb/passwords/` (0600) in password mode, materialized keys in `ssh pb-<alias>` mode |

## Rules for people and for AI agents on this machine

- Never print IP addresses, ports, keys, or passwords — not in chats, commits, issue texts, notes, or
  screenshots. Work with aliases; the addresses are in the Keychain, not in your head or your prompt.
- Never tail raw `sing-box` or firewall output. Error lines of sing-box carry `dial tcp <ip>:<port>` of the
  cascade servers, and `ufw status` carries the open ports and source addresses verbatim. If you must debug
  on a server, mask the output there (`grep`/`sed` the addresses and ports away); locally, use
  `make agent-errors`, which streams the client's errors for a few seconds with addresses and ports replaced
  by `<addr>` and writes nothing to disk.
- The client log is deliberately not written to a file — the profile sends it to `/dev/null`, and the agent
  reads errors from the Clash API. Do not "temporarily" enable a log file; a captured error line carries the
  address and port of a leg.
- Secrets travel through stdin and environment variables, never through `argv`: `rotate-pass` pipes the new
  password into `chpasswd` over ssh stdin, `pb run` exposes secrets as `PB_*` variables, askpass feeds ssh
  through the environment. Commands that accept a value as an argument exist (`pb set`, `pb kv set`) —
  prefer stdin or the hidden prompt; an argument is briefly visible in `ps` to the same user.

## Rules for the repository

- Secrets live only in `pb kv` (prefix `cascade/`, see the specs at the end of
  `ansible/group_vars/all.yml`). Non-secret parameters go into `ansible/group_vars/all.yml`; your topology
  (aliases, roles, devices) goes into a git-ignored file modelled on `examples/cascade.yml`. Nothing secret
  is ever hardcoded into a template or a task.
- Run `make leak-scan` before every push — the working tree and, with `--git`, the whole history are
  compared against:
  - the cascade secrets: `pb kv dump cascade/` (uuids, short_ids, passwords, ports, Reality and WireGuard
    keys);
  - every secret field of every server in the pb index (`pb ls --json`, then each field revealed);
  - a personal deny list outside the repository (`$PB_HOME/leak-denylist.txt`, overridable with
    `PB_LEAK_DENYLIST`) — provider names, networks, and other terms that must never appear in public;
  - every blob reachable from any ref, plus the author, committer, and message of every commit.

  The first line of the report, with `<n>` standing for the counts of the machine it runs on:

  ```text
  secrets: <n>, deny-list terms: <n>, sources: <n> — hits: 0
  ```

  Values are read into memory and never printed: the report names keys, files, lines, columns, and
  deny-list line numbers only. Address literals outside the service, private, and documentation ranges are
  listed with a masked prefix for review by eye; a line marked `leak-scan: allow` is skipped. Exit status:
  0 clean, 1 hits, 2 the check could not run.
- `make hooks` installs the git hooks: at commit, a secret scan of the staged files and the linters;
  before a push, this leak scan of the whole history.
- Ports are secrets exactly like keys. After any leak — a transcript, a log line, a screenshot — rotate the
  affected secret with `ansible/scripts/gen_secret.py --force` for its prefix and redeploy
  (`make entry`, `make exit`, `make client`). The lesson behind this rule is generic: once a secret has
  appeared in output, the fix is rotation, not erasure; transcripts and logs cannot be un-shared, so assume
  anything printed is burned and replace it.

## Risks of the cascade and the answers

| Risk | What you see | Answer |
|---|---|---|
| A censoring ISP counts TLS connections to an entry and "poisons" it past the budget | Handshakes to one entry hang while its selftest stays green; client errors accumulate | The agent takes the outbound "down" for a cooldown, fails over to the second entry or to Hysteria2, and returns with a single probe; keep mux on and never probe Reality on a schedule — [censorship-notes.md](censorship-notes.md), [decisions/](decisions/) |
| The same counter on leg B | The entry logs errors toward the exit's Reality | Leg B runs SS-2022 with mux; if SS is blocked, escalate to XHTTP on the entry — [decisions/](decisions/) |
| Reality recognised (the camouflage target does not match the hosting behind the IP) | Blocking waves that hit whole provider ranges | Move to an own domain with a real site and certificate on the entry — [decisions/](decisions/) |
| UDP is cut or throttled | Hysteria2 errors; WireGuard works only inside the country | Reality with mux stays the primary on the desktop client; the phone falls back to Reality+Vision — [censorship-notes.md](censorship-notes.md) |
| The exit IP is flagged by AI services | Verifications and CAPTCHAs on the exit region | Phase 3 egress: WARP first, then an ISP proxy; or a provider with native addresses — [architecture.md](architecture.md) |
| A cascade key, password, or port is compromised | It appeared in output, a transcript, or a repository | `gen_secret.py --force` for the prefix, then redeploy; ports rotate the same way — [deploy.md](deploy.md) |
| The servers are lost or given back with the secrets on their disks | The addresses answer with a foreign SSH host key, or not at all | `make secrets-rotate` replaces every secret at once; the client stops dialling the old addresses — [deploy.md](deploy.md) |

## What remains unprotected

- Anything running as your user. pb is a broker, not a sandbox: malware or a prompt-injected agent with your
  privileges can read the Keychain directly.
- A compromised Mac, a Keychain left unlocked, and Keychain backups that are not themselves protected.
- The disk copies pb maintains on purpose: password files under `~/.config/pb/passwords/` (0600) while the
  password mode is in use, and materialized keys under `~/.config/pb/keys/` (0600) while plain
  `ssh pb-<alias>` is used.
- The transient `argv` of `/usr/bin/security` at the moment pb writes a value.
- A human pasting `--reveal` output somewhere, or photographing a terminal.
- Traffic analysis by the destinations you visit: the exit IP is fully visible to every service, and timing
  and volume correlation remains possible.
- SSH by password over the public internet is a brute-force surface. Mitigations are long random passwords
  (`rotate-pass`), `exit_ssh_only_from_entry: true` (the exit accepts SSH only from the entries), and the
  optional `fail2ban_enabled`.
- The index metadata (`provider`, `region`, `role`, `website`, `tariff`) is intentionally readable by
  anything on your machine and intentionally absent from public text. Keep it that way.
