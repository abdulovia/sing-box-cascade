# ADR-010 — The Mac client is a mixed proxy without TUN and without auto_detect_interface

## Status

Accepted

## Context

On macOS another VPN client (a TUN app such as AmneziaVPN) rewrites the routing table: the formal default route stays on the physical interface while traffic actually leaves through `utun` (a split default 0/1 + 128/1). With `auto_detect_interface: true` sing-box then binds its outbound to the physical interface: the first requests pass, and afterwards every outbound stalls because packets never reach the entry.

## Decision

The Mac profile (rendered by `make client`) works as an ordinary mixed proxy on `127.0.0.1:2080` (`client_mixed_addr`, `client_mixed_port`) with no TUN and no `auto_detect_interface`: no interface binding is needed when sing-box does not own the routing table. TUN mode remains for clients that do own it — the phone apps of [ADR-014](ADR-014-per-device-accounts-phone.md).

## Consequences

Applications point at the proxy explicitly (system proxy settings or per-app); the cascade coexists with another VPN on the same Mac — whether leg A leaves through that tunnel or directly is decided by the VPN's routes, not by sing-box; the client needs no root.

## Alternatives considered

TUN on the Mac — rejected: it fights every other TUN app for the routing table and breaks the coexistence this kit assumes. `auto_detect_interface` — rejected: it resolves to the wrong interface exactly when another VPN is up, which is the failure that motivated this decision.
