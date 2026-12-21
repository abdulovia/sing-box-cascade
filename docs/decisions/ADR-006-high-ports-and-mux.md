# ADR-006 — High ports plus multiplexing everywhere

## Status

Accepted

## Context

Public reporting ties the current filtering to destination port 443 and to the number of parallel TLS handshakes aimed at one endpoint ([net4people/bbs #546](https://github.com/net4people/bbs/issues/546), since November 2025; [a public write-up of 24 November 2025](https://habr.com/ru/articles/969618/) reaches the same conclusions; see [docs/censorship-notes.md](../censorship-notes.md)). Traffic to 443 gets the strictest treatment, and every new TLS connection spends the endpoint's budget.

## Decision

Every transport of the kit lives on a high port, and every leg is multiplexed. Leg B: SS-2022 with mux as the primary (no TLS handshakes at all on that leg), Reality as the reserve — both with mux (`entry_mux`, `leg_b_mux`). Leg A: Reality on a high port with sing-mux (refined in [ADR-011](ADR-011-leg-a-reality-mux-no-vision.md)), Hysteria2 as the reserve, plus a WireGuard port for the phone ([ADR-014](ADR-014-per-device-accounts-phone.md)). All ports are generated per deployment and treated as secrets ([ADR-017](ADR-017-ports-are-secrets.md)).

## Consequences

Nothing the kit sends looks like "TLS to 443"; the number of handshakes to an entry is bounded by the mux settings instead of by the client's stream count; rotating a port is a cheap, local operation.

## Alternatives considered

Port 443 for maximal camouflage — rejected: the counter and the DPI are stricter exactly there ([#546](https://github.com/net4people/bbs/issues/546)). Well-known low ports — rejected for the same reason. Per-stream TLS without mux — rejected: one handshake per browser stream burns the budget ([ADR-011](ADR-011-leg-a-reality-mux-no-vision.md)).
