# ADR-009 — SSH keys by default, a password mode as an option with `pb rotate-pass`

## Status

Accepted

## Context

Ansible and `pb` need SSH to the servers. Keys are the hardening default; passwords are easier to re-provision by hand from any machine without copying key material. Any credential that ends up in a chat or a transcript is burned the moment it is sent.

## Decision

The kit's published default is keys (`ssh_password_auth: false`). A password mode exists as an explicit option: with `ssh_password_auth: true`, `pb rotate-pass` generates a fresh random root password per server, stores it in the Keychain and in a 0600 file, and never prints it — an askpass helper feeds it to ssh, `pb push-key` migrates a password server to keys, and `fail2ban_enabled` adds brute-force protection on the entries. Rotation is what makes the password mode tolerable: a password exposed in correspondence stops working after the next `pb rotate-pass`.

## Consequences

The default posture never transmits a reusable secret; the option keeps low-friction onboarding for a fresh server; a leaked password self-destructs on rotation instead of demanding key surgery on every client.

## Alternatives considered

Keys only, password auth disabled everywhere — the strictest posture; it is exactly what the kit ships as the default. Password auth with fail2ban as the only protection — rejected as a default: a password handed over once stays valid until manually changed, which is the failure mode this ADR designs against.
