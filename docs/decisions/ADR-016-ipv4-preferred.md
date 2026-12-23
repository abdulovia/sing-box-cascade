# ADR-016 — IPv4 preferred for the servers' own connections; IPv4 only for the Reality handshake target

## Status

Accepted

## Context

sing-box takes the address family of the first answer of its resolver. On some upstream paths IPv6 loses data after the handshake: the same target answers promptly over IPv4 and hangs over IPv6. A Reality server waits for its handshake target's answer without a timeout, so a hung target means a hung client. This was the first hypothesis for the "stalling Reality" symptom: it fixed one real class of hangs, while the five-minute poisonings turned out to be the connection budget ([ADR-011](ADR-011-leg-a-reality-mux-no-vision.md)).

## Decision

`cascade_dns_strategy: prefer_ipv4` governs the servers' own connections (the entry's direct RU traffic, everything on the exit); `reality_handshake_strategy: ipv4_only` governs the Reality camouflage target on entries and exit. Before any config is rendered, each role checks the target from the server itself: TLS 1.3, HTTP/2, over IPv4.

## Consequences

No server-side connection depends on a possibly lossy IPv6 path; the handshake target is deterministic; IPv6 remains usable where explicitly configured, but nothing defaults to it.

## Alternatives considered

`prefer_ipv6` — rejected: it selects exactly the lossy paths. Plain `ipv4_only` everywhere — rejected: it breaks hosts and targets without an A record. Leaving the default (the family of the first resolver answer) — rejected: nondeterministic per resolver.
