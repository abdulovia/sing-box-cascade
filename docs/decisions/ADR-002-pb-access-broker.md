# ADR-002 — `pb` is an access broker, not a secret printer

## Status

Accepted

## Context

The same credentials are used by a human, by Ansible and by shell one-liners. A tool that prints secrets puts every value into the terminal, the scrollback and the session transcript the moment it is used. The kit needs the opposite contract: grant access without ever displaying the values.

## Decision

`pb`'s primary contract is access: `pb ssh` and `pb run` (and `pb scp`/`pb rsync`) reach a server through a temporary ssh config, so the IP never appears in argv; `pb push-key` upgrades a password server to keys; `pb rotate-pass` changes a password and never prints it; an askpass helper feeds ssh. Values are printed only by the explicit exceptions — `pb show --reveal` and `pb kv get` — which exist for a human or for Ansible, and `pb agent-md` publishes a rule for agents that forbids printing them into logs or chat.

## Consequences

Copy-pasted tool output is structurally unlikely to contain a credential, and agents can operate servers without ever seeing one. This is not sufficient on its own: sing-box's own error lines can still carry addresses and ports, which [ADR-017](ADR-017-ports-are-secrets.md) handles at the source.

## Alternatives considered

A plain secret printer (`get the value | ssh …`) — rejected: every use leaks into shell history and transcripts. Credentials in a committed env file — rejected: plaintext secrets on disk and in history. Wrapping ssh with values in environment variables — rejected: values surface via `ps` and child processes.
