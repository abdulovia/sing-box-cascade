# ADR-015 — uTLS fingerprint safari for leg A

## Status

Accepted

## Context

The ClientHello of leg A is part of the camouflage: a fingerprint that is known-blocked, or one that does not match the platform the client runs on, is a cheap tell for the DPI.

## Decision

`entry_utls_fingerprint: safari` (`ansible/group_vars/all.yml`). The AmneziaVPN documentation (December 2026) reports that `chrome` ClientHellos are often blocked and recommends `firefox` or `safari`; `safari` is additionally the native ClientHello of Apple platforms, so on the kit's macOS/iOS clients leg A blends with the ClientHellos the devices send anyway.

## Consequences

On Apple clients the fingerprint matches the platform's own traffic; the setting is a single knob, so a change in blocking behavior is a one-variable redeploy. Non-Apple clients would carry a small platform mismatch — none are currently supported (ADR-010, [ADR-014](ADR-014-per-device-accounts-phone.md)).

## Alternatives considered

`chrome` — rejected: documented as often blocked. `firefox` — viable per the same documentation, but foreign to Apple traffic, where this kit's clients live. No uTLS (the Go default fingerprint) — rejected: a distinctive, non-native ClientHello.
