# Verification

Three layers: a local chain test that proves the logic without any servers, a matrix of live checks
V1–V10 against the real cascade, and the passive soak that tells you how the cascade behaves in
daily use. The design constraints these checks protect are in
[docs/architecture.md](architecture.md); the deploy order in [docs/deploy.md](deploy.md).

## `make chain-test` — the whole chain without servers

Runs the dry-run configs of `make check` (one-time secrets of a throwaway fake Keychain — no
servers and no real `pb` index needed) as local sing-box processes on loopback: the exit, both
entries, the client, all on this Mac. The leg A agent is the **real** `bin/cascade-agent`, started
against the test client with shortened pauses (cooldown of seconds instead of minutes) — the same
code that later runs under launchd. Logs and configs of the run land in `/tmp/pb-render/chain/`.

Scenarios, and what each asserts:

1. **Base.** The cascade answers through the primary entry (Reality + mux, the uTLS fingerprint
   from `group_vars`); the selectors sit right: `cascade → reality`, `reality →
   entry-a-reality`; six requests in a row open **no new TLS connections** to the entries (mux
   carries them), and in idleness the client opens nothing at all — no Reality TLS, no Hysteria2
   UDP. This is the TLS connection budget of [docs/architecture.md](architecture.md), proven mechanically.
2. **Entry failure** (needs two entries in the topology). The primary entry's process is killed:
   the client's errors reach the agent, `reality` switches to the second entry within seconds,
   traffic keeps flowing; when the entry returns, exactly one probe after the pause brings the
   choice back to the primary.
3. **Reality cut on every entry.** A local TCP relay in front of every entry accepts and resets
   connections the way a middleman's "poisoning" does (established sessions are torn down, new
   ones get RST immediately): the agent switches `cascade → hy2` (obfs salamander, UDP), traffic
   keeps flowing; when the cut is lifted, the agent returns to Reality. Afterwards the test checks
   the agent's own bookkeeping: DOWN/UP/ROUTE in `agent.log`, both legs in `soak.tsv`.
4. **The phone's leg** (needs two devices in the topology). The WireGuard `.conf` of the second
   device connects to an entry and out through the exit; DNS goes through the tunnel and is
   answered by the entry; a censored-country domain is routed direct from the entry, a foreign one
   through the exit — asserted against the entry's own debug log, not against the client's view.

Everything above is exactly what the agent will later do with your real servers; if
`make chain-test` is green, only the network path itself remains untested.

## The verification matrix

`make verify` runs V1–V6 and V10. `make verify-failover = verify + V7 + V8` (needs both entries).
`make verify-hy2 = verify-failover + V9`. The Mac-side checks go through the local mixed proxy;
entry-side checks are driven through `pb ssh`; addresses and ports are never printed, compared
in memory instead. The client must be running, and `pb doctor` must be green.

| # | Check | Runs where | A pass looks like | Cost |
|---|---|---|---|---|
| V1 | Reality self-test (`reality_selftest.py`): a temporary client built on the entry's own config, loopback, both modes (mux and Vision) | on every entry | `RESULT OK` per entry | none of the provider's TLS budget — loopback never leaves the server |
| V2 | `cdn-cgi/trace` through the cascade | Mac, via the local proxy | `loc=KZ` (`cascade_expect_country`) | a few requests |
| V3 | OpenAI `/v1/models` without a key | Mac, via the local proxy | **401**; 403 = the exit IP is not accepted → change the exit IP, or use the optional egress ([docs/architecture.md](architecture.md)) | one request |
| V4 | Country and org by `ipinfo.io` | Mac, via the local proxy | starts with `KZ`; the answer is filtered to country and org — the IP is never printed | one request |
| V5 | RTT: client → each entry (`pb run <entry>/ip`), entry → exit (ping + mtr, hops masked); TCP reachability of the exit's leg B ports | Mac + entries | informational; both leg B ports open from each entry | tens of packets |
| V5b | The `cascade` selector's current choice | Mac (Clash API) | `reality` — after V8/V9 it may legally still be `hy2` for minutes (the agent's cooldown) | none |
| V6 | Established TCP connections of the Mac | Mac (`lsof`) | none to the exit IP (the comparison runs with `no_log`) | none |
| V7 | Leg B failover: a temporary `deny out` of the SS port on the primary entry — with an assert that ufw really inserted the rule (the module reports `changed` even when it inserted nothing) | primary entry + Mac | the deny rule is found in `ufw status`, and the cascade still answers through Reality+mux | one temporary rule, removed afterwards |
| V8 | Primary entry down: `systemctl stop sing-box` | primary entry + Mac | `reality` → the second entry within seconds; 204 through the cascade; sing-box is started again in the `always` block | seconds of one entry down |
| V9 | Reality closed on **every** entry — raw `iptables` DROP (ufw would silently skip an existing rule), sing-box restarted on the entries so the established mux sessions die | entries + Mac | `cascade → hy2` while closed; after reopening, back to `reality` after the cooldown; zero DROP rules left afterwards | the whole check runs up to ~10 minutes because of the agent's pause |
| V10 | 15 parallel requests through the proxy; then the count of established TLS connections on the primary entry's Reality port, read from the entry itself | Mac + primary entry | all 204; the connection count is ≤ `client_mux.max_connections + 2` | 15 requests |

The agent is passive — it decides from the client's errors — so V8 and V9 drive traffic through the
proxy while they wait; every attempt is itself a request that can produce the errors the agent
needs. V1 is the check to re-run first when one entry misbehaves: a green loopback self-test on a
"DOWN" entry means the entry is healthy and the path to it is poisoned — nothing to fix on the
server. You can also run it by hand at any time:

```sh
pb ssh entry-a "python3 -" < ansible/scripts/reality_selftest.py
```

`make verify-wg` is deliberately **not** part of `verify`: it tests the WireGuard leg from the
network the Mac currently sits in (`wg_live_test.py --conf <device>-wg-<entry>.conf --entry
<alias> --rounds 12`; about 4 minutes; prints only codes, sizes and speeds — addresses, ports and
keys stay masked). Every run emits WireGuard handshakes from this Mac, and the DPI learns them —
run it from the home network where the phone will actually use this leg, and only there.

## When to run what

| Moment | Run |
|---|---|
| Fresh clone, before any server | `make test`, `make check`, `make chain-test` |
| Before every push | `make leak-scan` — with `make hooks` installed it runs by itself (see the leak-scan gate) |
| After the first deploy ([docs/deploy.md](deploy.md), step 5) | `make verify`, then `make verify-failover`, then `make verify-hy2` |
| The phone will use WireGuard at home | `make verify-wg` from that home network, before importing the `.conf` |
| After a config change or a secret rotation | the target that touches it: `make entry`, `make exit` or `make client && make client-reload`, then `make verify` |
| After replacing the exit or an entry (the runbook in [docs/deploy.md](deploy.md#runbook-replacing-the-exit-or-an-entry-with-a-new-vps)) | the same verify sequence as after a fresh deploy |
| Occasionally, in real use | `make agent-status`, `make soak-report`; `make verify-failover` every few weeks |

`make chain-test` is safe to re-run any time; it touches nothing but `/tmp` and the
rule-set cache `.cache/` inside the clone. With a single entry or a single device in the topology it skips scenarios 2 and 4
with a `SKIP` line instead of failing.

## The soak

Failures that only show up in real use — a path that gets poisoned every evening, a reserve that
never quite works — are visible in the agent's passive log, without a single gratuitous handshake.
Files live in `~/.config/pb/clients/`: `agent.log` (DOWN / UP / STILL DOWN / ROUTE events),
`soak.tsv` (one line per 5 minutes: selector choices, per-outbound errors, active connections),
`agent-state.json` (0600).

- `make agent-status` — the selectors' current choice, per-outbound state (`ok` or `DOWN for N
  more min`), errors inside the window, active connections.
- `make soak-report` — the summary: share of time on Reality vs Hysteria2, client errors per
  outbound, DOWN samples, the latest DOWN/UP events. A healthy soak is ~100% Reality, no recurring
  errors, no DOWN events.
- `make agent-errors SECONDS=20` — the live error stream with addresses and ports replaced by
  `<addr>`; nothing is ever written to disk (the raw lines contain the exit IP).

On the entries, the sing-box journal tells a poisoned path from a scanner — but its lines carry
addresses and ports, so read it through a mask or as a count, never raw:

```sh
# bursts only: how many "invalid connection" lines in the last hour
pb ssh entry-a "journalctl -u sing-box --since '-1h' --no-pager | grep -c 'REALITY: processed invalid connection'"
# the last ten minutes, every address and port replaced by <addr>
pb ssh entry-a "journalctl -u sing-box --since '-10min' --no-pager | sed -E 's/[0-9]{1,3}(\\.[0-9]{1,3}){3}(:[0-9]+)?/<addr>/g; s/\\[[0-9a-fA-F:]+\\](:[0-9]+)?/<addr>/g'"
```

Bursts of `REALITY: processed invalid connection` mean the path client → entry is being poisoned (the censor keeps replaying handshakes); lone lines are scanners that found the port. The agent's error
window (`client_agent_error_window`, 20 s) is what turns a burst into a DOWN event; one entry
failing regularly is a reason to check who else talks to its Reality port — every extra client
spends the same budget.

## The leak-scan gate

Before any push:

```sh
make leak-scan    # the working tree and the whole git history
```

`ansible/scripts/leak_scan.py` compares the tree against the secret values and the server
addresses it reads from pb — in memory, never printed — and checks a deny list of terms. Anything
it finds is reported with file, line and columns, never with the term itself. `make hooks`
installs the git hooks: at commit, a secret scan of the staged files and the linters; before a
push, the leak scan of the whole history — a secret that slipped into a commit cannot reach a
public remote.
