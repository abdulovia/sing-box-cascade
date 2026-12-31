# ADR-017 — Ports are secrets like addresses

## Status

Accepted

## Context

sing-box error lines print `dial tcp <ip>:<port>` of the cascade servers. A log tail, a debugging transcript or a pasted error can therefore carry `ip:port` even when the IPs were masked by hand — and the port is exactly what a filter needs to act on the endpoint. Manual masking of long transcripts is error-prone.

## Decision

Ports are treated as secrets on par with addresses: they are generated per deployment and stored only in `pb kv` (the `cascade` secret specs in `ansible/group_vars/all.yml`), never in the repo. Mask at the source instead of in the reader: the client log is not written to disk (the brew service's stdout goes to /dev/null), the agent reads errors over the Clash API, and the only way to look at them is `make agent-errors` / `cascade-agent errors`, which replace addresses and ports before display. After a leak the named ports are rotated immediately (`ansible/scripts/gen_secret.py --type port --force`) and re-deployed, and `make leak-scan` runs before every push, as a hook (gitleaks scans the staged files at every commit).

## Consequences

A leaked port stops working within one rotation cycle, without touching anything else; quoting cascade output outward is safe only through the masking path — which is now the only path.

## Alternatives considered

Fixed, well-known ports — rejected: nothing to rotate, and the port itself becomes a fingerprint. Trusting manual masking — rejected: that is the failure this ADR exists to prevent.
