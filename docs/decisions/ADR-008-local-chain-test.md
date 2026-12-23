# ADR-008 — A local chain test without servers is mandatory

## Status

Accepted

## Context

`sing-box check` validates the schema only. Runtime constraints — the `urltest` interval being shorter than the idle timeout is the canonical example — fail only when the process starts. Discovering such mistakes on rented VPSes costs pilot days and leaves noise in provider logs.

## Decision

`make chain-test` is a mandatory stage before any deploy that touches rendering: it starts the client, two entries and the exit as sing-box processes on the Mac with one-off secrets and drives real traffic through every leg (the main chain, the Hysteria2 reserve, Reality→Reality, and the direct split). The test's secrets never overlap with the real ones.

## Consequences

Config and template errors surface in minutes, locally and offline; the same harness serves as a regression test when `ansible/group_vars/all.yml` or the templates change; a fresh machine can be validated before the first server is ever touched.

## Alternatives considered

`sing-box check` alone — rejected: schema-clean, runtime-broken configs pass it. Testing directly on rented VPSes — rejected: slow, paid, and every iteration leaks the deploy fingerprint to the providers involved.
