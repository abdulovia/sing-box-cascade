# ADR-007 — Egress phase: WARP first, a paid ISP proxy by trial second

## Status

Accepted — optional and off by default. The branch is validated by `make check` (render and `sing-box check`); it has not yet been run in a production deployment.

## Context

A datacenter exit IP can be flagged by the AI services regardless of country ([ADR-005](ADR-005-exit-geography.md)). A cleaner egress is wanted for those domains only — the rest of the traffic has no reason to leave the exit through a third-party tunnel.

## Decision

Phase the egress. First WARP: free, and a plain sing-box feature — a WireGuard **endpoint** on the exit (sing-box 1.11+ has no `wireguard` outbound any more; the endpoint takes part in a selector by its tag). Its egress region is not selectable, so where it actually lands is verified after setup. Second, only if needed, a paid ISP proxy: deterministic geography, but the market is full of resold mobile/CGNAT ranges, so it is bought only after a trial proves the IP. Both enter the **exit's** routing as options of the `ai-egress` selector, applied only to AI domains; everything else goes direct from the exit.

## Consequences

AI-domain traffic gets a less-flagged egress while the exit's normal traffic stays on its own IP; the selector keeps the choice reversible, in the spirit of [ADR-012](ADR-012-passive-agent-selectors.md). Nothing of this exists until the operator creates the keys: `cascade/exit/warp_*` (endpoint, addresses, keys, optional `reserved`) and `cascade/exit/isp_*` in `pb kv`; the exit template renders the endpoint and the SOCKS outbound only when they are present.

## Alternatives considered

Routing all traffic through WARP — rejected: the exit region is not selectable and the whole cascade would inherit that uncertainty. An ISP proxy as the default egress — rejected: paid from day one with the CGNAT risk unverified. Moving the exit itself — a different lever (ADR-005, [ADR-013](ADR-013-two-entries-different-providers.md)), not an egress overlay.
