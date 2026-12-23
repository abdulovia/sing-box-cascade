# ADR-003 — The entry re-encrypts instead of relaying at layer 4

## Status

Accepted

## Context

The entry sits inside the censored network; leg B (entry → exit) crosses the state filter. Since late 2025 the DPI counts TLS handshakes to one endpoint and inspects traffic to port 443 ([net4people/bbs #546](https://github.com/net4people/bbs/issues/546); see [docs/censorship-notes.md](../censorship-notes.md)), so leg B needs its own port, transport and handshake budget, independent of the client's leg A TLS session.

## Decision

The entry runs sing-box and re-encrypts: it terminates leg A (VLESS+Reality) and originates leg B — SS-2022 with mux as the primary transport (no TLS handshakes on that leg at all), Reality as the reserve — with urltest between transports and address families and split routing on the entry. The price is that the entry holds leg B credentials: if the entry is seized, leg B is rotated.

## Consequences

Each leg is tuned separately (ADR-006, [ADR-011](ADR-011-leg-a-reality-mux-no-vision.md)); urltest on leg B lives on the entry, where probes do not spend the client's Reality budget ([ADR-012](ADR-012-passive-agent-selectors.md)); the entry stays stateless and re-deployable by Ansible in minutes, which is what makes [ADR-013](ADR-013-two-entries-different-providers.md)'s failover cheap.

## Alternatives considered

An L4 relay (HAProxy, nginx stream, nftables DNAT) — zero secrets on the entry, but it drags the client's TLS session across the border unchanged: leg B cannot get its own port or fingerprint — kept as plan B. WireGuard for leg B — rejected: it is cut at the border even from datacenters inside the censored network ([a public write-up of 24 November 2025](https://habr.com/ru/articles/969618/)). An Xray chain via `sockopt.dialerProxy` — rejected: a second binary for what sing-box already does. A reverse tunnel (exit → entry publishing leg B on loopback) — rejected as a stopgap only: an extra component and a service account, and a blocked exit address stays blocked.
