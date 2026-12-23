# Censorship notes — the network-level facts behind the design

This file collects the public blocking timeline and the measurement results that the
sing-box-cascade design is based on. It is background reading: the decisions themselves
live in [docs/architecture.md](architecture.md) and [docs/decisions/](decisions/).

A censorship system is actively tuned; every date, threshold and behaviour below degrades.
Re-check before relying on anything here. Details of the specific network used for the
measurement are deliberately generalised to one regional ISP and two VPS at different
hosting providers.

Legend — how much each fact is worth:

- **[P]** — verified against a primary source: a first-party blog post, the issue
  tracker, project documentation, or source code.
- **[C]** — community reports: forum threads, news coverage, aggregators. Directionally
  reliable; details not independently confirmed.
- **[U]** — unverified: a statement of one side, no independent confirmation.

## 1. Timeline of blocking events

Public events only. All names of specific consumer ISPs, hosting providers and cities
are generalised; follow the links for the original detail.

| Date | Event | Sources | Mark |
| --- | --- | --- | --- |
| early 2024 | One user's report in the thread: Shadowsocks had stopped working for them on a large consumer ISP, whatever the server | [net4people/bbs#546](https://github.com/net4people/bbs/issues/546), comment of 2025-11-22 | [U] |
| 2025-06 | ISPs of the censored network throttle traffic toward Cloudflare-hosted proxies to ~16 KB/s; confirmed by Cloudflare itself. Foreign hosting providers were caught by the same slowdown | [blog.cloudflare.com, 2025-06-26](https://blog.cloudflare.com/russian-internet-users-are-unable-to-access-the-open-internet), [zona.media 2025-06-27](https://en.zona.media/article/2025/06/27/cloud_confirmed) | [P] |
| 2025-07 | AmneziaWG 1.0 blocked; releases 2.0 ("mimicry") and 3.1 followed | [Habr/Amnezia](https://habr.com/ru/companies/amnezia/articles/1014636), [amnezia.org](https://amnezia.org/ru/blog/amneziawg-3-1-is-here) | [P] |
| 2025-10 | Stated goal of the censorship authority: block 90% of VPNs, budget of 40 billion RUB; plan to route all foreign traffic through the central DPI infrastructure | [TAdviser](https://www.tadviser.ru/index.php/%D0%A1%D1%82%D0%B0%D1%82%D1%8C%D1%8F:%D0%9F%D0%BE%D0%BB%D0%B8%D1%82%D0%B8%D0%BA%D0%B0_%D0%A0%D0%BE%D1%81%D0%BA%D0%BE%D0%BC%D0%BD%D0%B0%D0%B4%D0%B7%D0%BE%D1%80%D0%B0_%D0%BF%D0%BE_%D0%BA%D0%BE%D0%BD%D1%82%D1%80%D0%BE%D0%BB%D1%8E_%D0%B8%D0%BD%D1%82%D0%B5%D1%80%D0%BD%D0%B5%D1%82%D0%B0) (via Meduza/Forbes) | [U] |
| 2025-10-01 | A mass-market VDS provider publicly reports: from consumer ISPs of the censored network, its servers in some foreign jurisdictions "answer ICMP, but TCP/UDP does not pass"; the filter targets specific IPs and small ranges "suspected of VPN"; a free one-time IP replacement is offered | [provider blog](https://firstvds.ru/blog/setevye-ogranicheniya-v-niderlandakh-i-kazakhstane-pochemu-nekotorye-vds-ne-vsegda) | [P] |
| 2025-11-14 → | net4people/bbs issue #546 opened (still open): TLS-connection-based policing on several consumer ISPs; **only port 443**; the tunnel dies under real traffic; cooldown ~60 s; independent of SNI and endpoint ASN (50+ ASNs tested). Workaround: any port other than 443; mux/XHTTP partially; by 2025-11-22 "mux/XHTTP also not really helping" | [net4people/bbs#546](https://github.com/net4people/bbs/issues/546) | [P] |
| 2025-11-22–24 | Mass Connection Resets against VLESS+Reality (new DPI signatures, "in regions first"). Tied to port 443; a high port passed up to 80% of packets; changing SNI does not help, an empty SNI removed the block in 100% of observed cases, the default Go TLS fingerprint also helped. Collateral damage to ordinary HTTPS toward some hosting ranges of the censored network. Working schemes: SS-2022 (chacha20-ietf-poly1305), a chain user → in-country VPS → foreign VPS, xHTTP direct (no CDN). WireGuard works inside the country and dies at border gateways | [Habr 24.11.2025](https://habr.com/ru/articles/969618/), [Meduza](https://meduza.io/news/2025/11/24/v-rossii-nachali-testirovat-blokirovku-odnogo-iz-samyh-populyarnyh-vpn-protokolov) | [P] |
| 2025-12 → | UDP/QUIC-based protocols (Hysteria2, TUIC) degrade on many ISPs; UDP 443 is cut; QUIC signatures are detected | [Habr](https://habr.com/ru/articles/1008554), [ancapchan 25.05.2026](https://ancapchan.info/2026/05/25/17553) | [C] |
| 2026-02-17 | A wave of mass blocking of VLESS | [Habr 06.2026](https://habr.com/ru/articles/1047442) | [C] |
| 2026-05-25 / 06-05 | Waves hit mass-market hosting providers of the censored network. A behavioural module: JA3/JA4 TLS fingerprint + more than 3 parallel TLS handshakes to one SNI → silent drop for ~120 s | [Habr 06.2026](https://habr.com/ru/articles/1047442), [Amnezia blog](https://amnezia.org/ru/blog/cascading-hosting-issues-may-june-2026), [ntc.party](https://ntc.party/t/%D0%BF%D0%BE%D0%BB%D0%BD%D0%B0%D1%8F-%D0%B1%D0%BB%D0%BE%D0%BA%D0%B8%D1%80%D0%BE%D0%B2%D0%BA%D0%B0-vps-%D0%BD%D0%B0-%D1%82%D1%81%D0%BF%D1%83/26706), [searchengines.guru](https://searchengines.guru/ru/forum/1131098) | [C] |

## 2. The public thread: TLS-connection-based policing (net4people/bbs #546)

[net4people/bbs#546](https://github.com/net4people/bbs/issues/546) — "TLS connection-based
policing applied on some home ISPs", opened 2025-11-14, still open as of late 2026 [P].
The core observations, with ISP and hoster names generalised:

- Since mid-November 2025, several consumer ISPs apply policing based on TLS connections
  open and active toward the tunnel endpoint. Symptom, quoted from the thread:
  "connection stops working entirely as soon as actual data starts flowing through the
  tunnel". Plain `curl` requests or opening the endpoint in a browser still work; after
  approximately 60 seconds it becomes possible to reconnect.
- Does not help: toggling `xtls-rprx-vision`, changing SNI, changing endpoint ASN (50+
  tested), own certificates, connecting by IP.
- Helps: reducing the number of TLS connections ("remove flow and add mux"), XHTTP with
  mux, and any port other than 443 (as of November 2025).
- Late November 2025: one ISP triggered the block at roughly 12 concurrent TLS streams,
  even for ordinary browser traffic to `.ru` sites; that measure was rolled back. The
  working conclusion of the thread: reduce the number of TLS connections to the host.
- 2026-02-07: a new wave with a different signature — "Server Hello doesn't come back"
  for VLESS+Reality+Vision and VLESS TLS-in-TLS without flow, reported on several VPS
  hosters. Advice in the thread: mimic a website in the same subnet as you.

## 3. Handshake counter at one regional ISP: a controlled measurement

**Measured in late 2026 — re-check before relying on any number here.** Setup: one
regional ISP, two in-country VPS at different hosting providers (entry A and entry B),
each running a Reality leg on a high port, VLESS+Vision, no multiplexing, a borrowed
well-known public SNI and a browser-like uTLS fingerprint. Probing tools: forced delay
probes through the client's local API (each probe opens a fresh TLS handshake), a plain
non-Reality Python TLS client, `ss -tin` on the entries, and the sing-box logs on the
entries. Times below are relative to the start of the first incident window.

| When | Observation |
| --- | --- |
| +0 s … +40 s | ~20 TLS connections to the Reality port of entry B in 40 s (diagnostic probes) |
| +1 min … +4.5 min | every new handshake to entry B times out (6 of 6); at ~+5.5 min latency is back to normal (about 400 ms) |
| ~1 h later, controlled repeat | 6 handshakes in 5 s (4 Reality + 2 plain TLS) — the 7th and all later ones time out |
| +5 s … +5.5 min after the repeat | the block holds for exactly ~5 min; probes every 15 s do not extend it |
| during the block | TCP connect to the port still succeeds (well under 100 ms); plain TLS with any SNI (well-known site, absent, another well-known site) times out; SSH on port 22 connects in ~1.1 s; a UDP-based proxy (Hysteria2) to the same entry answers in about 0.4 s |
| during the block, server side | `ss -tin`: from the client `bytes_received:1448`, `segs_in:3`; toward the client `unacked:1`, `retrans:1/9`, `backoff:8` (RTO 54 s), `bytes_acked:0` — acknowledgements never arrive. The TCP stream is desynchronised (garbage inserted into the flow); no RST is ever sent. sing-box logs `REALITY: processed invalid connection` ~20 s in |
| same hour, control entry A at 1 handshake per 15 s (~4/min) | poisoned minutes later — a sustained low-rate probe schedule is enough |
| entry B right after release | 9 handshakes in 92 s → poisoned again |
| earlier probe, entry B | 4 handshakes in 5 s → no block |
| mid-block, on entry B itself | loopback selftest: Reality handshakes with safari and chrome fingerprints → HTTP 204 in 0.46–0.72 s — the server itself is healthy, only the path is broken |
| later in the session | the client is moved to Reality+mux; entry A, poisoned by earlier attempts, is left untouched by the health-check agent for ~6 min; a single check at ~+6 min returns in ~400 ms |

Findings [P] (reproduced controlled measurement, single ISP, single day):

1. The trigger is the **number of TLS connections to the endpoint**; not the port and
   not the SNI. Two different hosting providers behaved identically.
2. The budget is small: on the order of 4–6 handshakes per 5 s window, or a sustained
   ~4 per minute. The exact threshold and window are unknown.
3. The block lasts ~5 min; attempts at ≤4/min do not extend it. Only **new** TLS
   connections to that IP:port are affected; TCP connect, SSH on port 22, UDP, and the
   server itself (verified by loopback) keep working.
4. Reality+Vision without mux (one handshake per browser stream) does not survive real
   load; scheduled "just in case" Reality probes burn the budget by themselves.

Limitations: one ISP, one day, a coarse threshold; it was not tested whether a
connection with TLS session resumption counts (Reality disables session tickets) or how
port 443 behaves (per issue #546 it is stricter).

## 4. sing-box 1.14.x behaviour (read from the source code)

Facts below were read from the source of sing-box 1.14.7 and the pinned `sing-*`
libraries in December 2026 [P]; they fix the behaviour the design can count on.

| Behaviour | Where |
| --- | --- |
| `urltest` is sticky: a live selected outbound changes only to a faster one (beyond `tolerance`); the selection history is dropped only on `!E.IsClosedOrCanceled(err)`, and a timeout counts as "canceled" — on timeouts the group does not release its choice | `protocol/group/urltest.go`, `sing/common/exceptions` |
| `selector` never switches by itself | — |
| A Reality server first dials the target (`DialContext`) for every incoming connection, then waits for the target's response without a timeout; `REALITY: processed invalid connection` is logged when the connection closes; the target must answer ServerHello with an X25519 or X25519MLKEM768 key share | `metacubex/utls@v1.9.0-alpha.1/reality.go` (`RealityServer`), `common/tls/reality_server.go` |
| For a domain dial, the address family of the **first** resolver answer wins (`addresses[0].Is6()`); the other family is tried after 300 ms; within one family addresses are tried sequentially | `sagernet/sing`, `common/network/multi.go`, `common/dialer/resolve.go` |
| There is no top-level `dns.strategy` anymore; the strategy is set in `route.default_domain_resolver: {server, strategy}` and in the dialer's `domain_resolver` (object or string) | `option/dns.go`, `option/outbound.go`, `option/rule*.go` |
| WireGuard exists only as top-level `endpoints` (on both server and client); there is no `wireguard` inbound/outbound type | `option/` |
| In VLESS, the request `flow` must match the account `flow`, otherwise "flow mismatch" | `sagernet/sing-vmess`, `vless/service.go` |
| sing-mux: `h2mux` has a 30 s idle timeout (after a pause — a new handshake); `yamux` has no idle timeout and no keep-alive pings; `padding` applies only to the first 16 blocks in each direction; with `max_connections > 0` a new session opens when every session has at least `min_streams` streams and there are fewer sessions than `max_connections` | `sagernet/sing-mux@v0.3.10-…`: `client.go`, `h2mux.go`, `session.go`, `padding.go` |

## 5. AmneziaVPN client facts (official documentation)

Checked against the official documentation in December 2026 [P].

- Self-hosted server onboarding via own key: [by QR code](https://docs.amnezia.org/documentation/instructions/connect-via-qr-code), [by text key](https://docs.amnezia.org/documentation/instructions/connect-via-text-key), [by config file](https://docs.amnezia.org/documentation/instructions/connect-via-config) (a WireGuard `.conf`). The share format is plain `vless://` links (flow `xtls-rprx-vision`).
- XRay: [XRay section](https://docs.amnezia.org/documentation/xray), [settings](https://docs.amnezia.org/documentation/instructions/xray-settings): the `chrome` uTLS fingerprint is often blocked in the censored network; `firefox` / `safari` are recommended.
- iOS: [Amnezia VPN on iOS in the censored network](https://docs.amnezia.org/documentation/instructions/amnezia-on-ios-in-russia), [installation](https://docs.amnezia.org/documentation/instructions/installing-amneziavpn-on-ios): requires iOS app version 5.0.1.5 or newer <!-- leak-scan: allow --> and a non-Russian Apple ID; the "DefaultVPN" app from the Russian App Store lacks the self-hosted-server options.
- No Hysteria2 app support. Of the cascade legs it can consume VLESS+Reality+Vision and WireGuard ([AmneziaWG self-hosted](https://docs.amnezia.org/documentation/instructions/new-amneziawg-selfhosted)) — the latter only on legs that do not cross the border (see below).

## 6. What this means for the design

The conclusions the kit follows; the concrete decisions are in
[docs/architecture.md](architecture.md) and [docs/decisions/](decisions/).

1. **A protocol-terminating first hop that re-encrypts.** Foreign IP ranges — including
   ranges of neighbouring jurisdictions — are filtered by IP like any foreign address
   (2025-10-01 row), and the handshake counter is per destination. The ISP must never
   see the exit address at all: the in-country entry terminates the client protocol and
   re-encrypts toward the exit.
2. **Few long-lived connections per TCP leg — never one TLS handshake per stream.** The
   counter fires at a handful of handshakes per 5 s or a sustained ~4/min (section 3).
   Therefore: multiplex on every TCP leg (SS-2022 + sing-mux; Reality + sing-mux).
   VLESS+Vision without mux only where the client cannot multiplex (phone clients such
   as AmneziaVPN), with the risk understood.
3. **No raw WireGuard across the border.** It works inside the country and dies at
   border gateways (2025-11-22 row); UDP/QUIC protocols degrade broadly (2025-12 row).
   UDP-based protocols are at most a reserve on the in-country leg, never the basis.
4. **Passive health checks only.** Every active probe is a fresh handshake and burns the
   budget; in the measurement a sustained probe schedule of ~4/min poisoned an entry by
   itself. Health state is derived from passing traffic, not from scheduled dialing.
5. **High ports alone are not enough.** Port 443 carries the strictest signatures, and
   high ports still help against them — but the counter fires on high ports too
   (section 3). High ports are combined with connection-budget discipline, never relied
   on alone.
6. Operational corollaries: keep a fast IP-replacement path for the entry and address
   entries by a DNS name, with several inbounds per entry — blocking waves hit
   mass-market hosting ranges wholesale (2026-05/06 rows). No CDN transit: Cloudflare
   RU-bound traffic is throttled to ~16 KB/s since 2025-06 and account bans are a ToS
   risk. Do not rely on IPv6: it is filtered less today, and that is not expected to
   last; cascade servers prefer IPv4 for egress.
