# ADR-004 — sing-box is the core, Xray the escalation, no web panels

## Status

Accepted

## Context

The cascade needs VLESS+Reality/Vision, SS-2022, Hysteria2, a WireGuard endpoint (WARP egress, [ADR-007](ADR-007-egress-warp-isp-proxy.md)), a SOCKS outbound (an ISP proxy), rule-sets and selector groups with an API for the local agent. The kit is single-user: no tenants, no user management, no web interface wanted.

## Decision

sing-box is the only core binary on every role (client, entries, exit): one pinned release (version and sha256 in `ansible/group_vars/all.yml`) covers all of the above, including the selector with clash_api that the client agent reads. Xray is a deliberate escalation, added only if Reality, SS-2022 or Hysteria2 start being cut on legs A/B and xHTTP becomes necessary. Web panels (3x-ui, Marzban, Remnawave) are not installed at all.

## Consequences

One version to track and one config format to know; the escalation path is documented in advance instead of improvised under pressure; the only real panel benefit for one user — convenience — is covered by `pb` and the rendered configs.

## Alternatives considered

Xray as the core — rejected: everything the kit uses today is covered by sing-box, and a second binary would be dead weight until xHTTP is actually needed. A panel (3x-ui, Marzban, Remnawave) — rejected: it adds a web login and an attack surface on the entry and gives a single user nothing.
