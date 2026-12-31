# Architecture

This kit deploys a two-hop proxy cascade: your devices at home connect to a cheap VPS inside the
censored network (the **entry**, example country: RU), which forwards the traffic through an
encrypted leg to a cheap VPS abroad (the **exit**, example country: KZ), and the exit talks to the
internet. Deployment and day-to-day access are driven by `pb`, a Keychain-backed SSH access broker
([docs/pb.md](pb.md)). How to deploy: [docs/deploy.md](deploy.md). How to verify:
[docs/verification.md](verification.md). Threat model: [docs/threat-model.md](threat-model.md).
Censorship background: [docs/censorship-notes.md](censorship-notes.md); the reasons behind each
choice: [docs/decisions/](decisions/).

## Topology

```
┌──────────────── home network inside the censored zone ────────────────┐
│ laptop (Mac)                                                          │
│   sing-box client + cascade-agent (launchd)                           │
│     selector reality → VLESS+Reality+sing-mux (TCP)  primary          │
│     selector hy2     → Hysteria2, obfs salamander (UDP)  reserve      │
│     selector cascade = [reality, hy2]                                 │
│ phone — AmneziaVPN: VLESS+Reality+Vision, or WireGuard at home        │
│ local/censored-country domains → direct, everything else → cascade    │
└──────────┬───────────────────────────────────────────┬────────────────┘
  leg A    │ entry-a: Reality TCP · Hysteria2 UDP      │ entry-b: same set,
           │ · WireGuard UDP (inside the country only) │ another provider
┌──────────▼───────────────────────────────────────────▼────────────────┐
│ ENTRIES ×2 — cheap VPS in the censored country (examples: entry-a,    │
│ entry-b). sing-box; DNS: local domains → local resolver, the rest →   │
│ through the exit; leg B = urltest { SS-2022+mux, VLESS+Reality+mux }  │
└──────────────────────────────────────┬────────────────────────────────┘
  leg B    SS-2022 + mux (TCP)  primary · VLESS+Reality + mux (TCP)  reserve
┌──────────────────────────────────────▼────────────────────────────────┐
│ EXIT — cheap VPS abroad (example: exit-1). sing-box;                  │
│ AI domains → selector ai-egress {direct | warp | isp-proxy} (phase 3, │
│ optional); everything else → direct                                   │
└──────────────────────────────────────┬────────────────────────────────┘
                                       ▼   internet / AI APIs / SaaS
```

| Leg | Primary transport | Reserve | Why |
|---|---|---|---|
| A: your device → entry | VLESS+Reality **without Vision** + sing-mux, random high TCP port | Hysteria2 (UDP, obfs salamander); every entry carries the same set | The ISP counts TLS connections to the endpoint and, past a small budget, drops new TCP to it for minutes ([net4people/bbs #546](https://github.com/net4people/bbs/issues/546), opened 2025-11-14). mux holds a handful of long-lived TLS connections instead of one handshake per stream. Hysteria2 is a single QUIC session — no TLS handshakes to count — but it is UDP, and not every provider in the censored network passes UDP, so it is the reserve, not the base |
| B: entry → exit | Shadowsocks-2022 (`2022-blake3-aes-128-gcm`) + mux | VLESS+Reality + mux | The border leg. SS-2022 has no TLS handshake — nothing to match against JA3/JA4 fingerprints and nothing to count. Reality is the fallback if SS-2022 gets throttled on some transit; it also runs with mux, because handshake counting has been reported on the border path as well |
| C: exit → internet | direct (the exit's IP) | the `ai-egress` selector: WARP or an ISP proxy for AI domains (optional phase 3) | The exit must sit in a country the services you need accept. If a datacenter IP gets flagged, only the AI domains are moved to another egress |

Rules that hold everywhere: port 443 is never used; service ports are random values from 20000–60000
generated into `pb kv` (they never appear in the repository or in command output); only what is
needed is open in the firewall; and — the central design constraint — **only a few TLS connections
to each entry, ever**.

## The TLS connection budget on leg A

An ISP inside the censored network counts TLS connections from a subscriber to a given endpoint.
Past a small budget it treats the endpoint as a proxy and drops new TCP to it for minutes; the
public reports describe port 443 as most affected, with mux and dropping Vision listed as what keeps
a Reality leg usable ([net4people/bbs #546](https://github.com/net4people/bbs/issues/546),
2025-11-14, with follow-ups through late 2025; see [docs/censorship-notes.md](censorship-notes.md)). The design answers
this on every leg:

- **The Mac client** speaks VLESS+Reality **without the Vision flow**, with sing-mux:
  `client_mux = {enabled: true, protocol: yamux, max_connections: 3, min_streams: 8, padding: true}`
  in `ansible/group_vars/all.yml` — up to three long-lived TLS connections per entry instead of one
  per browser stream. yamux, not h2mux: h2mux has a 30-second idle timeout, so every pause would
  cost a new handshake; padding hides the nested handshake inside the first packets (TLS-in-TLS).
  The price: no "direct" Vision mode on this leg — the double encryption of TLS-in-TLS is the point.
- **The phone keeps Vision** (`xtls-rprx-vision`): AmneziaVPN has no mux, and the flow in a
  connection request must match the flow of the device's account on the entry (`sing-vmess`
  enforces this). Each device has its own account (`cascade/devices/<device>`), so the mux client
  and the Vision phones coexist on the same inbound.
- **Selectors, not urltest, on the client.** Every urltest probe is a handshake of its own, and a
  sticky choice is not released on timeouts. The client therefore has three pure `selector` groups —
  `reality`, `hy2`, `cascade` — and the agent below owns their contents.
- **Leg B (entry → exit) runs both transports with mux**: `entry_mux` accepts mux on the Reality
  inbounds of the entries and the exit, `leg_b_mux` shapes the Reality outbound
  (`max_connections: 2, min_streams: 8`); the SS-2022 outbound keeps its own small mux
  (`max_connections: 4, min_streams: 4`). The leg crosses the border, where handshake counting has
  been reported as well — the same discipline is kept there.
- **No scheduled handshakes.** There is no urltest on the client and no probe loop against Reality:
  health is judged passively (see the agent).

## Components and who may reach what

| Node | Runs | Listens | Reachable from |
|---|---|---|---|
| entry-a, entry-b | sing-box (pinned version), ufw, hardened sshd | leg A: Reality (TCP), Hysteria2 (UDP), WireGuard (UDP) — ports from `pb kv`; SSH 22 | you over SSH (through `pb`); your devices for leg A |
| exit-1 | the same stack | leg B: SS-2022 (TCP), Reality (TCP); SSH 22; Clash API on 127.0.0.1:9090 | only the IPs of the entries: ufw allows the leg B ports and SSH per entry IP; SSH goes through an entry (`pb set exit-1 jump entry-a`) |
| laptop (Mac) | sing-box client (brew), `bin/cascade-agent` (launchd), the Ansible controller | mixed proxy on 127.0.0.1:2080, Clash API on 127.0.0.1:9091 | local processes only |
| phone | AmneziaVPN | nothing | the entries only, over leg A |

Extra invariants worth knowing:

- Both Clash APIs are loopback-only. The exit's API is reached with
  `pb ssh exit-1 -L 9090:127.0.0.1:9090 -N`. No panels (3x-ui, Marzban, and the like) are installed.
- **The exit IP must not lie on the Mac.** sing-box error lines contain server addresses and ports
  (`remote error: … dial tcp <exit IP>:<port>`), so the client log is deliberately not written to
  disk (brew sends stdout to `/dev/null`). The agent reads errors from the Clash API stream instead,
  and `make agent-errors` shows them only with addresses and ports replaced. Ports count as secrets
  too.
- Home devices never connect to the exit directly; the only path to it leads through an entry.

## The leg A agent (`bin/cascade-agent`)

A launchd daemon (`client_agent_label: dev.patchbay.cascade-agent`, KeepAlive) on the Mac. It
watches the client's error stream through the Clash API and keeps the selectors in line with what
it sees. Config: `agent.json`, rendered by `make client` into `~/.config/pb/clients/`
(`PB_AGENT_CONFIG` overrides the path). Python 3 stdlib only.

The passive rule — the whole state machine:

| Situation | Action |
|---|---|
| `error_strikes` (2) client errors about one Reality outbound within `error_window` (20 s) | that outbound is "down" for `cooldown` (360 s — sized to outlast the provider's minutes-long block); the selectors move along the priority: Reality of the next entry → Hysteria2. Errors of the form `connection upload/download closed` are ignored: that connection had already established, so it says nothing about new handshakes |
| The pause of a "down" outbound expires | exactly **one** probe of that outbound (a delay test through the Clash API — over the live mux session, so no new handshake while one is alive). Answered → back by priority; no answer → pause again |
| The client restarted and the selectors reset | the 5-second cycle (`client_agent_tick`) reapplies the desired state every tick |
| `make agent-select SELECT=reality\|hy2` | manual choice, held until the next DOWN event or `manual_ttl` (600 s); `reality` is only accepted while at least one Reality outbound is alive |

What the agent **never** does, and why:

- It makes **no scheduled Reality probes** — every gratuitous handshake spends the very budget the
  architecture is protecting. Hysteria2 (UDP) is not covered by the TLS counter, which is why the
  reserve may be probed implicitly by traffic alone.
- It never reads or prints a secret: it sees only outbound tags (entry aliases), counters and delays.
- It never writes the client's log to disk, and it survives the client being down, the API being
  away, and the error stream dying silently (`http.client.HTTPException` does not inherit from
  `OSError` — a dead stream must not leave a daemon that sees no failures).

The soak log: once per `client_agent_soak_period` (300 s) the agent appends one passive line to
`~/.config/pb/clients/soak.tsv` — the selector choices, per-outbound client errors and active
connection counts — and writes DOWN/UP/ROUTE events to `agent.log`. State lives in
`agent-state.json` (0600). Inspect it with `make agent-status`, `make soak-report`,
`make agent-errors SECONDS=20` (addresses masked), `make agent-select`.

## Secrets in `pb kv`

All cascade secrets are generated **on the controller** (the Mac) by
`ansible/scripts/gen_secret.py`, reached through `make secrets`, and stored in the macOS Keychain
via `pb kv` under the `cascade/` tree. Nothing secret exists in the repository. Ansible loads
everything with a single `pb kv dump cascade/` into the `cascade_kv` fact (`no_log`).

| `pb kv` path | Holds |
|---|---|
| `cascade/exit/ss_password`, `ss_port`, `uuid`, `reality_private_key`, `reality_public_key`, `reality_short_id`, `reality_port` | leg B (on the exit) |
| `cascade/devices/<device>/uuid`, `wg_private_key`, `wg_public_key` | one leg A client account per device (`laptop`, `phone`); losing a device = removing one account |
| `cascade/entries/<entry>/reality_private_key`, `reality_public_key`, `reality_short_id`, `port_reality`, `hy2_password`, `hy2_obfs_password`, `hy2_port`, `hy2_cert`, `hy2_key`, `wg_private_key`, `wg_public_key`, `wg_port` | the server side of leg A on each entry |
| `cascade/exit/warp_*`, `cascade/exit/isp_*` | optional phase 3 (the `ai-egress` selector), absent until you create them |

Generators (the three spec lists in `ansible/group_vars/all.yml`): `cascade_secret_specs` for the
exit, `cascade_device_secret_specs` expanded over `cascade_devices`, `cascade_entry_secret_specs`
expanded over `cascade_entries`. Types: `uuid`, `reality` and `wg` (X25519 key pairs via
`sing-box generate`), `short_id`, `ss_password`, `password`, `port` (random 20000–60000),
`selfsigned` (ECC P-256, 10 years, for Hysteria2). Generation is idempotent — `created`/`exists` —
and `--force` rotates one secret, after which the affected `make entry`/`make exit`/`make client`
re-renders the configs. Before every push — as a hook, once `make hooks` is installed — `make leak-scan` compares the
working tree (and the whole git history) against the secret values and the server addresses, in
memory, without printing them.

The order of `cascade_entries` in your topology file is the priority of leg A.

## Repository layout

```
Makefile                        # the only entry point (targets below)
ansible/
  site.yml                      # plays: entry | exit | client (Mac) | verify_remote (entries) | verify (Mac)
  group_vars/all.yml            # non-secret parameters, pinned sing-box version + sha256, secret specs
  group_vars/cascade.yml        # ansible_password: the lookup that feeds the SSH password from pb
  inventory/hosts.example.ini   # template of your inventory (hosts.ini is git-ignored)
  requirements.yml              # collections: community.general (ufw), ansible.posix (sysctl)
  scripts/gen_secret.py         # idempotent secret generation into pb kv (--force rotates)
  scripts/render_check.sh       # dry-run render into /tmp/pb-render + sing-box check (make check)
  scripts/local_chain_test.py   # whole-chain integration test on the Mac (make chain-test)
  scripts/reality_selftest.py   # Reality loopback self-test, runs on an entry (V1)
  scripts/wg_live_test.py       # WireGuard leg test from the current network (make verify-wg)
  scripts/leak_scan.py          # secrets, addresses, deny-listed terms in tree and history
  scripts/ufw-prune.sh          # installed as pb-ufw-prune: deletes our stale ufw rules
  scripts/qrcode.swift          # PNG of a share link (CoreImage; optional)
  roles/common/                 # packages, BBR+fq, sshd hardening, ufw base, unattended upgrades
  roles/singbox/                # pinned binary, service user, hardened systemd unit
  roles/cascade_facts/          # topology assertions, secrets from pb kv and IPs (no_log)
  roles/entry/                  # leg A inbounds, leg B outbounds, DNS split, the country rule-set + timer, ufw
  roles/exit/                   # leg B inbounds, ai-egress selector, ufw "only from the entries"
  roles/client/                 # Mac profile, agent, share links, WireGuard configs, QR codes
  roles/verify/                 # checks on the Mac; drives the entry-side checks through pb ssh
  roles/verify_remote/          # checks on the entries (path to the exit, leg B failover)
bin/pb                          # the access broker: alias index + Keychain (docs/pb.md)
bin/pb-askpass                  # SSH_ASKPASS helper for Ansible and pb
bin/cascade-agent               # the leg A agent
examples/cascade.yml            # template of your topology (cascade.yml is git-ignored)
inventory/servers.example.json  # shape of the pb index (non-secret fields only)
```

| Makefile target | One line |
|---|---|
| `make test` | unit tests of pb, the leak scanner and the helper scripts (fakes, no network) |
| `make lint` | ruff, shellcheck, yamllint, ansible-lint, actionlint |
| `make leak-scan` | no secrets, server addresses or deny-listed terms in the tree and the whole git history |
| `make check` | render all sing-box templates locally (one-time dry-run secrets) and run `sing-box check` |
| `make chain-test` | the whole chain as local processes: client → 2 entries → exit, with the real agent |
| `make secrets` | create the missing cascade secrets in pb kv |
| `make secrets-rotate` | replace every cascade secret at once (the old servers lost or given back) |
| `make entry` / `make exit` | configure the entries / the exit (the playbook with `-l entry` / `-l exit`) |
| `make client` | render the Mac profile, share links, WireGuard configs, QR codes, the agent |
| `make client-start` / `make client-stop` / `make client-reload` | start / stop / restart the Mac client (brew services) |
| `make agent-status` / `make agent-select` / `make agent-stop` | the agent's state; choose `reality`/`hy2` by hand; unload it until the next `make client` |
| `make agent-errors` | the client's error stream with addresses and ports replaced |
| `make soak-report` | summary of the soak log: time per leg, errors, DOWN/UP events |
| `make verify` | checks V1–V6 and V10 ([docs/verification.md](verification.md)) |
| `make verify-failover` | adds V7 (leg B) and V8 (primary entry down) |
| `make verify-hy2` | adds V9 (Reality closed → Hysteria2 → return; up to ~10 minutes) |
| `make verify-wg` | the WireGuard leg from the current network (for the phone at home), about 4 minutes |
| `make hooks` | install git hooks: pre-commit checks, pre-push leak scan |

## Routing and DNS

**Client (Mac).** A plain mixed proxy on 127.0.0.1:2080 — no TUN. Route rules: private addresses →
`direct`, censored-country domains (the `geosite-category-ru` rule-set of SagerNet, fetched as a
binary `.srs`) → `direct`, everything else → `cascade`; QUIC is rejected so browsers fall back to
TCP, which is both faster inside a TCP tunnel and costs no UDP flows in the tunnel; Clash mode
rules (`Direct`/`Global`) let you override per session. Direct-destined domains resolve through
`prefer_ipv4`. **`auto_detect_interface` stays off**: on a Mac that runs another VPN at the same
time (routes 0/1 and 128/1 pointed at utun while "default" still shows en0), sing-box would bind to
en0 and black-hole all traffic; the profile is a proxy without TUN, so it needs no interface
binding at all.

**Entry.** DNS from the tunnel is intercepted and split: censored-country domains are answered by
the local resolver; everything else goes to 1.1.1.1 with `detour: to-exit` — resolved abroad,
beyond the tampering. Routing is by SNI (sniff): the country's domains (the local
`geosite-category-ru.srs` file in `/etc/sing-box/rules/`, refreshed once a day by the
`pb-ruleset-refresh.timer`) go `direct`, the rest goes `to-exit`. Because the split lives on the
entry, the phone needs no split of its own.

**Exit.** The `geosite-category-ai-!cn` rule-set sends AI domains to the `ai-egress` selector —
`direct` by default, optionally `warp` (a WireGuard endpoint, keys under `cascade/exit/warp_*`)
or `isp-proxy` (SOCKS5, `cascade/exit/isp_*`); `final: direct` for everything else. The egress is
switched without a restart through the loopback Clash API:

```sh
pb ssh exit-1 -L 9090:127.0.0.1:9090 -N &
curl -s -X PUT http://127.0.0.1:9090/proxies/ai-egress -d '{"name":"warp"}'
```

**The servers themselves.** Their own outbound traffic prefers IPv4
(`cascade_dns_strategy: prefer_ipv4`): sing-box takes the address family of the first resolver
answer, and on some IPv6 paths the handshake succeeds while data silently stops — a Reality server
waits for its camouflage target without a timeout, so a hung target hangs clients. The Reality
camouflage target is pinned to IPv4 (`reality_handshake_strategy: ipv4_only`). Before touching a
config, every role probes the target from the server itself (TLS 1.3, HTTP/2, over IPv4).

**Camouflage.** Reality targets: the entries use `www.microsoft.com`, the exit uses
`www.apple.com` — different legs get different sites, all satisfying the requirements of the
[XTLS REALITY README](https://github.com/XTLS/REALITY) (foreign site, TLS 1.3 + HTTP/2, no
redirect). The uTLS fingerprint of leg A is `safari` — native for Apple clients; `chrome` is often
cut in the censored network (AmneziaVPN documentation, December 2026). Hysteria2 uses a self-signed
certificate and the `salamander` obfs, with `www.bing.com` as the SNI mask (`entry_hy2_sni`).

## The WireGuard leg

Every entry also carries a WireGuard endpoint (`cascade/entries/<entry>/wg_*`), with one peer per
device (`entry_wg_net`, a /24; addresses assigned from `entry_wg_host_base` in the order of
`cascade_devices`). It exists for apps without Reality support — the phone's AmneziaVPN.
WireGuard is leg A **inside the country only**: plain WireGuard is recognized by its handshake, and
providers in censored networks drop it either at once or a minute or two after a session is
established. At home, over the domestic Wi-Fi of the censored country, it works and is the cheap
default for the phone; never plan it across the border. Use it only after `make verify-wg` proved
it from your home network ([docs/verification.md](verification.md)).
