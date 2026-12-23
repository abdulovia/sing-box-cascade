# ADR-018 — Own domain and real TLS on the entry

## Status

Proposed

## Context

Reality's main residual tell is a famous camouflage site (`entry_reality_host`, e.g. `www.microsoft.com`) answering from a VPS that does not belong to its owner; public discussion ([net4people/bbs #546](https://github.com/net4people/bbs/issues/546)) notes that reality proxies have been detectable for years. Consistency between SNI, certificate and IP is the next level of camouflage.

## Decision

Proposed, not decided: give the entry its own domain and a real certificate so that SNI, certificate and IP agree. Two variants: a real site on port 443 with a VLESS fallback, or Reality with the entry itself as the handshake target. Adopting this needs a domain (a few dollars a year at public market rates) and binding port 443 — sing-box runs without root, so it needs `CAP_NET_BIND_SERVICE` — plus a DNS name that must then be protected like an address ([ADR-017](ADR-017-ports-are-secrets.md)).

## Consequences

If accepted: port 443 becomes the entry's front while [ADR-006](ADR-006-high-ports-and-mux.md)'s high ports stay for the rest; the domain registrar becomes part of the trust chain; the "famous site on someone else's VPS" tell disappears; the entry gains one more artifact (DNS) to rotate on compromise.

## Alternatives considered

Keeping Reality with a public camouflage host — the current accepted state, and the reason this ADR is Proposed rather than Accepted. A CDN-fronted domain in front of the entry — a larger change not yet analyzed; out of scope until the basic variant is decided.
