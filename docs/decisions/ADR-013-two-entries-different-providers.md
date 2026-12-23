# ADR-013 — Two entries at different hosting providers

## Status

Accepted

## Context

Blocking waves hit whole address ranges of one hosting provider at once. A single entry is a single point of failure, and a reserve transport on the same entry does not help when the provider's whole range is affected.

## Decision

Two entries at different hosting providers are part of the topology; `cascade_entries` lists them in priority order and the leg A selector prefers the first. When the path to one entry is poisoned, `bin/cascade-agent` moves the client to the next entry while staying on Reality — falling back to UDP (Hysteria2) is the last step, not the first. `make chain-test` exercises client → 2 entries → exit, and `make verify-failover` checks the "entry down" path against the real deployment.

## Consequences

The price is a second VPS and a second set of entry secrets; both entries are stateless (anything on them is re-deployable by Ansible), so replacing one is a render-and-deploy, and neither carries state that cannot be rebuilt.

## Alternatives considered

Two entries at one provider — rejected: a range-wide wave takes both at once. One entry plus a UDP fallback — rejected: it trades a poisoned TCP path for a detectable transport too eagerly; [ADR-012](ADR-012-passive-agent-selectors.md) orders the fallback. A reverse tunnel to a poisoned entry — rejected: the address stays blocked ([ADR-003](ADR-003-entry-re-encrypts.md)).
