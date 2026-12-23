# ADR-011 — Leg A: Reality without Vision plus sing-mux, after the TLS connection counter

## Status

Accepted

## Context

The filter counts TLS connections to an endpoint: past a small budget of handshakes it stops new TLS connections to that endpoint for minutes ([net4people/bbs #546](https://github.com/net4people/bbs/issues/546), since November 2025; a controlled measurement on one consumer ISP showed about five minutes — [docs/censorship-notes.md](../censorship-notes.md)). Reality+Vision without mux means one handshake per browser stream — under load the entry's budget is gone in seconds.

## Decision

Leg A on the Mac client is VLESS+Reality without `flow` (no Vision) plus sing-mux: `yamux` (h2mux has a 30 s idle timeout — a pause would cost a new handshake), `padding: true` (masks the nested TLS-in-TLS handshake of the first packets), `client_mux.max_connections: 3`, `min_streams: 8` — at most three long-lived TLS connections per entry instead of one per stream. `entry_mux` accepts mux on the server side; on leg B Reality is likewise used only with mux (`leg_b_mux`). Vision stays where mux does not exist — the phone ([ADR-014](ADR-014-per-device-accounts-phone.md)).

## Consequences

No "plain" Vision mode on leg A: a second layer of encryption inside the mux stream, negligible at typical proxy speeds. The connection budget becomes the resource the whole client design serves — the agent of [ADR-012](ADR-012-passive-agent-selectors.md) exists to protect it.

## Alternatives considered

Keep Vision and economize connections in the client — impossible: a browser opens streams on its own. Hysteria2 as the primary leg A — rejected: UDP-based transports are detected and cut. XHTTP with xmux — not available in sing-box. Port 443 — rejected: the counter is stricter there ([#546](https://github.com/net4people/bbs/issues/546), [ADR-006](ADR-006-high-ports-and-mux.md)).
