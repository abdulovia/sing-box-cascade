# Deployment

You need three cheap VPS: two entries inside the censored network (example aliases `entry-a`,
`entry-b`) and one exit abroad (example alias `exit-1`). The controller — the machine that drives
the deployment — is your Mac. Everything below runs from the repository root through the Makefile;
the architecture is described in [docs/architecture.md](architecture.md), the checks in
[docs/verification.md](verification.md), `pb` itself in [docs/pb.md](pb.md).

## Prerequisites on the controller

| What | Why |
|---|---|
| macOS | `pb` keeps secrets in the Keychain (`/usr/bin/security`) |
| `pb` installed, `pb init` done | the access broker. `./install.sh` installs `pb`, `pb-askpass` and `cascade-agent` into `~/.local/bin` and runs `pb init`; add that directory to the PATH if it is not there ([docs/pb.md](pb.md)) |
| `brew install sing-box` | the local client, and `sing-box generate`/`sing-box check` used on the controller |
| ansible-core ≥ 2.15, with `community.general` and `ansible.posix` | the playbooks. All of it comes with the venv of the README: `python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt`, then `.venv/bin/ansible-galaxy collection install -r ansible/requirements.yml`; every `make` target uses that venv by itself. The dry run is checked with 2.15 and 2.22, deployments ran on 2.22 |
| OpenSSH client ≥ 8.4 | the Makefile drives password SSH through `SSH_ASKPASS_REQUIRE=force`, supported since 8.4 ([OpenSSH 8.4 release notes](https://www.openssh.com/releasenotes/8.4), 2020) |
| Xcode command line tools | only for the QR codes (`ansible/scripts/qrcode.swift`); without them the links and configs are still rendered |
| `brew install shellcheck actionlint` | only for `make lint` — for contributors |

On a fresh clone, `make test`, `make check` and `make chain-test` must all pass before any real
server is touched — they exercise everything without servers.

## 1. Buy the servers

- **The exit** must be in a country that the services you need accept (this is
  `cascade_expect_country` in the topology, `KZ` in the examples). Cheap is fine; IPv4 is required.
- **The entries** sit inside the censored network. Take the two entries from **different hosting
  providers**: a blocking wave that covers one provider's ranges must not take the whole cascade
  down.
- Pick the cheapest tariffs first; soak the cascade on them (step 5) before paying for a long
  period. Create the servers with a root password so `pb add --password-stdin` works; key access is
  the default mode and can be used instead.

## 2. Register the servers in pb

`pb add` stores the IP and the access secret in the Keychain and puts a `Host pb-<alias>` block
into the generated ssh config:

```sh
pb add entry-a --ip <entry-a-ip> --password-stdin --role cascade-entry --tags cascade
pb add entry-b --ip <entry-b-ip> --password-stdin --role cascade-entry --tags cascade
pb add exit-1  --ip <exit-ip>   --password-stdin --role cascade-exit --tags cascade   # no --jump yet
```

- `--password-stdin` reads the password from piped input; at a terminal it is asked for without echo.
  Without the flags the same is asked for one by one (`pb add entry-a`); the address is typed with
  echo — do all of this in your own terminal, never in a chat. `--role`, `--tags`, `--provider` and
  `--region` are free-form metadata for your own `pb ls`; the kit does not read them.
- Keys instead of passwords: pass `--key <file>` (a passphrase-less key); that is the default mode
  (`ssh_password_auth: false`). No such key yet: `ssh-keygen -t ed25519 -N '' -C pb -f
  ~/.ssh/id_ed25519_pb` creates one that is meant for pb only. In password mode, run
  `pb rotate-pass <alias>` right after `pb add`: it generates a random root password, sets it on
  the server and keeps it in the Keychain — the password you received from the provider stops
  working immediately.
- The exit gets its `--jump` **later** (step 3), so that you can reach it directly for the IP
  pre-check. After `pb set exit-1 jump entry-a`, SSH to the exit goes through the entry, and home
  devices never touch the exit at all.

## 3. Pre-check the exit IP — before any configuration

Some providers hand out IPs that are already burned — flagged by the services you need, or sharing
a range with someone who was. Check **before** deploying anything: changing the exit IP in the
provider panel costs nothing now and a re-deployment later.

```sh
pb ssh exit-1 'curl -s https://ipinfo.io/json | python3 -c "import json,sys; d=json.load(sys.stdin); print(d[\"country\"], \"|\", d[\"org\"])"'
pb ssh exit-1 'curl -s -o /dev/null -w "%{http_code}\n" https://api.openai.com/v1/models'
```

- `ipinfo.io` prints the IP too — filter it like above; you only need the country and the org.
- OpenAI must answer **401** (auth required — the country is accepted). **403 means the exit IP is
  not accepted**: change the exit IP, do not try to fix it with config.
- From an entry, TCP to the exit's SSH (the only port guaranteed to exist at this stage) must
  **connect** — the whole cascade rides the entry → exit path. If it does not, the transit is
  broken for this pair of addresses: change the exit IP, do not start swapping the entry:

```sh
pb run exit-1/ip -- sh -c 'printf "export ip=%s; timeout 5 bash -c \"exec 3<>/dev/tcp/\$ip/22\" 2>/dev/null && echo open || echo closed\n" "$PB_SECRET" | pb ssh entry-a bash -s'
```

It must print `open`. The check runs on the entry; the exit IP travels through stdin, not argv.

Only when all three checks are clean: `pb set exit-1 jump entry-a`.

## 4. Write your inventory and topology

Both files stay out of git. Copy the templates and fill in your aliases:

```sh
cp ansible/inventory/hosts.example.ini ansible/inventory/hosts.ini
cp examples/cascade.yml cascade.yml
```

Host names in the inventory are the `pb-<alias>` blocks of the generated ssh config; the `[entry]`,
`[exit]`, `[local]` groups drive the plays in `ansible/site.yml`. The topology file defines:

| Variable | Meaning |
|---|---|
| `cascade_entries: [entry-a, entry-b]` | leg A, in priority order (the first is primary) |
| `cascade_exit: exit-1` | the exit alias |
| `cascade_devices: [laptop, phone]` | one leg A account per device (a Reality UUID and a WireGuard key each) |
| `client_device: laptop` | the device whose profile `make client` renders on this Mac (mux, no Vision) |
| `cascade_expect_country: KZ` | what the exit must show to the outside world (V2, V4) |

Every other parameter — mux settings, agent timings, camouflage hosts, rule-set URLs — is
non-secret and lives in `ansible/group_vars/all.yml`. Non-default paths:
`make entry ANSIBLE_INVENTORY=~/infra/hosts.ini CASCADE_VARS=~/infra/cascade.yml`.

## 5. Deploy — the order matters

```sh
make secrets
make exit
make entry
make client
make client-start                # first deployment; afterwards: make client-reload
```

- `make secrets` generates everything missing in pb kv (`created`/`exists` per key). Idempotent —
  re-run any time. To replace every key at once — after the old servers were lost or given back —
  there is `make secrets-rotate` (second runbook below).
- `make exit` before `make entry`: the entries dial the exit with mux, which the exit's inbounds
  must accept — the exit enables mux, so it has to exist first. The exit role also closes its
  firewall down to "only from the IPs of the entries", after which the entries can reach it and
  nothing else can. **Check the address of every entry once before it** —
  `pb show entry-a --field ip --reveal`: afterwards the exit accepts SSH only from these addresses,
  and a mistyped one can be reached again only through the provider's console.
- `make entry` renders each entry: leg A inbounds, the leg B urltest to the exit, the DNS split,
  the ufw rules.
- `make client` renders the Mac profile, the share links, the WireGuard configs and the agent. Then
  `make client-start` (first time) or `make client-reload` (every later change; the restart breaks
  connections for about a second).

Then verify: `make verify` (V1–V6, V10), `make verify-failover` (adds V7, V8 — needs both entries),
`make verify-hy2` (adds V9), and `make verify-wg` from your home network if the phone will use
WireGuard. Full matrix in [docs/verification.md](verification.md). Only after a soak in real use (`make soak-report`,
`make agent-status`) pay for a long period.

## The phone (AmneziaVPN)

`make client` writes per-device files into `~/.config/pb/clients/` (mode 0600):

| File | Import in AmneziaVPN |
|---|---|
| `links-phone.txt` | `vless://` links per entry (Reality+Vision) and `hysteria2://` links — import from the clipboard |
| `qr-phone-<entry>.png` | QR of the Reality link — "Connect via QR code" |
| `phone-wg-<entry>.conf` | WireGuard config — "Connect using a settings file" |

Which leg when: **WireGuard at home** (domestic Wi-Fi, only after `make verify-wg` proved the leg
from that network) and **Reality+Vision everywhere else** — on mobile networks UDP is often cut,
and Vision without mux falls under the TLS connection budget of [docs/architecture.md](architecture.md), so keep
heavy browsing off it. The DNS and the local-domain split already live on the entry; the phone
needs no rules of its own. The links of devices other than `client_device` carry
`flow=xtls-rprx-vision`; the Mac's own links carry no flow (its accounts are mux accounts) — never
swap them, sing-box answers "flow mismatch".

## Runbook: replacing the exit or an entry with a new VPS

The aliases stay canonical (`entry-a`, `exit-1`); the old servers are renamed to `-old` and kept
alive until the new ones verify green — your traffic does not depend on pb, and the rollback is
just moving the aliases back.

1. Buy the new VPS (same placement rules as step 1). In your own terminal, so IPs and passwords
   never enter a chat (`pb add` asks for everything one by one, the password without echo):

   ```sh
   pb mv entry-a entry-a-old && pb mv exit-1 exit-1-old
   pb add entry-a --password-stdin --role cascade-entry --tags cascade && pb rotate-pass entry-a
   pb add exit-1  --password-stdin --role cascade-exit --tags cascade ai --jump entry-a && pb rotate-pass exit-1
   ```

   `pb mv` moves the Keychain fields, the password file and the jump references. `pb add` under the
   freed canonical alias fails while the alias still exists — hence the `mv` first. Rotation of the
   cascade secrets is needed only if the old VPS could have been compromised: `make secrets-rotate`
   instead of `make secrets` in step 4 — every link, QR code and WireGuard config changes.

2. Forget the old servers' SSH keys and close idle Ansible sessions — both are bound to the
   `pb-<alias>` names: `accept-new` would refuse the changed host key of the new VPS, and a live
   ControlMaster socket would keep steering Ansible to the old server for up to 15 minutes:

   ```sh
   ssh-keygen -R pb-entry-a -f ~/.config/pb/known_hosts
   ssh-keygen -R pb-exit-1  -f ~/.config/pb/known_hosts
   find ~/.ansible/cp -type s -delete
   ```

   (If you replaced only one server, only its own key entry needs removing.)

3. Re-run the exit IP pre-check (step 3): country, the 401 check, TCP entry → exit:22 open.
   Change the exit IP in the provider panel while it is not too late.

4. Redeploy in the usual order. Everything is `exists`:

   ```sh
   make secrets && make exit && make entry && make client && make client-reload
   ```

5. Verify green (`make verify`, `verify-failover`, `verify-hy2`), re-import on the phone — the QR
   and the WireGuard config carry the new entry IP — and soak. Then destroy the old VPS in the
   provider panels and clean up the index:

   ```sh
   pb rm -y exit-1-old && pb rm -y entry-a-old
   ```

   Remove the exit first (its jump references the old entry). `pb rm` deletes the alias with its
   Keychain fields and its password file.

**Rollback** while the old servers are still alive: `pb rm -y exit-1 && pb rm -y entry-a`, move the
aliases back (`pb mv entry-a-old entry-a && pb mv exit-1-old exit-1`), redo step 2 for the restored
names, then `make entry && make client && make client-reload` — the old servers' configs never
changed.

**Replacing only an entry** (the exit stays): the exit's firewall allows SSH and leg B only from
the current entry IPs, so point its jump at the surviving entry first — `pb set exit-1 jump
entry-b` — then `make exit` (it adds the new entry's IP to the allow rules and prunes the rules of
sources that are no longer entries), then `pb set exit-1 jump entry-a` back.

## Runbook: the servers are gone — start over

Given back, destroyed or lost without a replacement: nothing of the old servers can be rolled back.
Every cascade secret — keys, UUIDs, passwords, ports — was on disks you no longer control, so all of
it is replaced; and what is left on the Mac still points at addresses that are no longer yours.

1. Stop what still dials the former servers: the client profile, and the leg A agent, which keeps
   probing the old entries every few minutes.

   ```sh
   make client-stop && make agent-stop
   ```

2. Remove the old servers from pb and forget their SSH keys. Both are bound to the `pb-<alias>`
   names: the next server under the same name would be refused as "host key changed".

   ```sh
   pb rm -y exit-1 && pb rm -y entry-a && pb rm -y entry-b     # the exit first
   ssh-keygen -R pb-entry-a -f ~/.config/pb/known_hosts        # for every former alias
   ```

3. Buy and register the new servers as for a first deployment (steps 1–2) and pre-check the exit
   (step 3), then — instead of `make secrets` — replace every cascade secret:

   ```sh
   make secrets-rotate
   ```

   It rewrites in pb kv every secret of the current topology and nothing else; the old values are
   gone from the Mac as well. The keys of the optional egress (`exit/warp_*`, `exit/isp_*`) belong
   to your accounts, not to the servers, and stay.

4. Deploy as for a first deployment (steps 4–5) and verify. Every share link, QR code and WireGuard
   config has changed — new addresses, ports and keys: import them again on the phone.

## Lessons from real deployments

All of these are already handled by the roles and the Makefile — listed here so you recognize the
mechanics when something goes wrong:

- Without `ansible_password`, Ansible adds `-o PasswordAuthentication=no` and never asks for one.
  The lookup in `ansible/group_vars/cascade.yml` takes the password from pb on the controller; it
  is handed to ssh through the Makefile's `SSH_ASKPASS`, never printed, never in argv.
- `delegate_to` from a `hosts: local` play breaks the per-host password lookup (it would look up
  `inventory_hostname=localhost`). Where a check must run on an entry, it goes through
  `pb ssh <entry> …` inside a shell task — see the verify role.
- Secrets are generated **on the controller**, never on the servers: the `secrets` tag is delegated
  to localhost with `become: false`; the servers only receive the rendered values over SSH.
- The systemd unit sets `RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX AF_NETLINK`: without
  `AF_NETLINK` sing-box dies at start-up under the hardened unit.
- Ownership of the state: `/etc/sing-box` is `root:sing-box 0750` (config readable by the group,
  writable by root only), `/var/lib/sing-box` belongs to the `sing-box` user (cache.db is written
  by sing-box itself).
- A Mac client must not set `auto_detect_interface` while another VPN is running — see
  [docs/architecture.md](architecture.md); the profile is a pure mixed proxy on purpose.
- A dry run (`make check`) must never run the install tags on the Mac: it renders with
  `singbox_dryrun=true` and `--tags config,client,secrets` only, against a throwaway fake Keychain (a
  file under `/tmp/pb-render`), never against the login Keychain.
- The ufw module reports `changed` even when ufw answered "Skipping inserting existing rule" and
  inserted nothing (ufw 0.36.2). Anything that blocks by a ufw rule must assert the rule is really
  present — V7 does.
- `make client` stays on this Mac: with `--tags client` the server plays are skipped altogether, so the
  profile can be rendered while an entry is down or being replaced.
- After a port rotation the former ALLOW rules stay behind (a new value is simply a new rule). The
  `pb-ufw-prune` helper (installed by the common role) deletes our rules whose port or source is no
  longer current; the entry and exit roles run it on every apply.
