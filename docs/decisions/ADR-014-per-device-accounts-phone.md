# ADR-014 — Per-device accounts; the phone through AmneziaVPN with Reality+Vision and WireGuard at home

## Status

Accepted

## Context

A phone is the most losable device in the deployment, and its apps differ from the Mac's: the chosen app (AmneziaVPN) has no mux and no split routing of its own, so it can neither reproduce the Mac client's connection economy ([ADR-011](ADR-011-leg-a-reality-mux-no-vision.md)) nor do the RU-direct split itself.

## Decision

Accounts are per device: secrets live under `cascade/devices/<dev>` (a UUID and a WireGuard key per device), so losing a phone means deleting one record. The phone connects with AmneziaVPN, which accepts a `vless://` link (QR or key) and a WireGuard `.conf`; on the entry the split is done for it — RU domains go direct and DNS is resolved through the exit. Primary transport: Reality+Vision (Vision because the app has no mux). Second record: WireGuard from the home network, where UDP is safe; on mobile networks UDP is cut and the reserve there is Reality+Vision. The app has no Hysteria2 support.

## Consequences

Vision without mux is budget-hostile ([ADR-011](ADR-011-leg-a-reality-mux-no-vision.md)): heavy browsing on the phone can poison the path for five minutes — accepted for a phone's lighter profile, with WireGuard covering home use; WireGuard does not cross the border ([docs/censorship-notes.md](../censorship-notes.md)), so it is an inside-the-country leg only.

## Alternatives considered

One shared account for all devices — rejected: a lost device would force rotating every credential. Hysteria2 for the phone — rejected: the app does not support it.
