# ADR-005 — Exit geography: a nearby supported country first, Singapore as the reserve

## Status

Accepted

## Context

The exit's country must (a) be served by the AI providers the kit exists for — OpenAI, Anthropic and Google publish supported-country lists, (b) be reachable from the entry with acceptable RTT, and (c) have hosting that tolerates proxy traffic. Latency is dominated by the exit → service path, so geography decides how usable the cascade feels.

## Decision

Pick a nearby country that is on the AI providers' supported lists first: the public latency-measurement services show ≈60 ms RTT from an entry inside the censored network to such an exit, while Singapore costs ≈190–195 ms. Singapore is the reserve — a deliberately "far" geo exit for the case when the nearby country becomes unusable or its hosting turns hostile; the AI providers serve it too.

## Consequences

Interactive use stays comfortable (the round trip to the service, not the cascade, sets the latency); the reserve VPS in Singapore is planned, not deployed by default; changing the exit country is a re-render and re-deploy, not a redesign — the entry side does not care which country the exit is in, and [ADR-003](ADR-003-entry-re-encrypts.md) is what keeps the home network from ever seeing that address.

## Alternatives considered

Singapore first — rejected: two to three times the RTT on every request for no added capability.
