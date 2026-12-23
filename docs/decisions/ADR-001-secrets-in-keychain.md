# ADR-001 — Secrets in the Keychain, only a non-secret index in files

## Status

Accepted

## Context

The kit holds SSH credentials, Reality keys, UUIDs, passwords and ports for several servers on the operator's Mac. Nothing secret may reach the git repo or its history, the store must work offline, and the tooling must stay as simple as possible: no subscriptions, no extra daemons, no key files whose loss breaks everything.

## Decision

Secrets live in the macOS Keychain, used through the built-in `security` CLI — encrypted at rest, no decryption key or master password to manage, available from any working directory. Only a non-secret index (server aliases, roles, metadata) is versioned in git. `pb` ([ADR-002](ADR-002-pb-access-broker.md)) is the only interface that reads or writes the store, and configs are rendered from it at deploy time.

## Consequences

macOS-only storage, which matches the kit's client ([ADR-010](ADR-010-mac-mixed-proxy-no-tun.md)); secrets cannot leak through the repo or its history. A lost Keychain is re-provisioned from the servers themselves (`pb init`, `pb add`, `pb push-key`), not from a backup of secrets. Non-macOS operators are out of scope for now.

## Alternatives considered

SOPS+age committed to the repo — rejected: needs the `age`/`sops` binaries, an age key sitting on disk and a YAML parser outside the Python stdlib. 1Password/Bitwarden — rejected: subscription or self-hosted server, though their SSH agents are good. A hosted key-value store — rejected: needs an API token and dies offline.
