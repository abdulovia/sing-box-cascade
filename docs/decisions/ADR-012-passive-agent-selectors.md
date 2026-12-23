# ADR-012 — A passive agent with selectors instead of urltest on the client

## Status

Accepted

## Context

Every planned Reality check is a handshake — a spend from the budget of [ADR-011](ADR-011-leg-a-reality-mux-no-vision.md). `urltest` keeps a sticky choice and does not release it on timeouts, and poisoning looks exactly like a timeout: a urltest-driven client both wastes handshakes and misdetects the failure.

## Decision

The leg A groups on the client (`reality`, `hy2`, `cascade`) are selectors. `bin/cascade-agent` (a launchd daemon) judges health passively: `client_agent_error_strikes` (2) client errors about one outbound within `client_agent_error_window` (20 s) mark it down for `client_agent_cooldown` (360 s — longer than the five-minute poisoning), after which exactly one probe runs; a `client_agent_tick` (5 s) loop keeps the selectors in priority order and restores the choice after restarts; the soak log is one passive line per `client_agent_soak_period`. The agent makes no scheduled handshakes at all; manual choice is `make agent-select`, held until the next event or `client_agent_manual_ttl`.

## Consequences

Detection latency is seconds-to-minutes instead of milliseconds, paid for with a zero handshake budget in steady state; recovery after a block costs exactly one probe, not a probe loop.

## Alternatives considered

Probing on every client error (the agent's first draft) — rejected: it spends the budget exactly when the budget is already under attack. urltest with a large interval — rejected: still sticky on timeouts and still emits handshakes.
