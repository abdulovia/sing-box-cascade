# Architecture decision records

An ADR here records one engineering decision of the kit: the context that forced it, the choice made, its consequences, and the alternatives that were considered and rejected. Each decision lives in its own numbered file, `ADR-0NN-<short-slug>.md`, with fixed sections — Status, Context, Decision, Consequences, Alternatives considered. To add one, copy the skeleton of any existing ADR, take the next free number, keep it dense and impersonal, and add a row to the table below. Dates of public events stay; none of the records depends on who made the decision or when.

| # | Title | Status | Gist |
|---|-------|--------|------|
| [ADR-001](ADR-001-secrets-in-keychain.md) | Secrets in the Keychain, only a non-secret index in files | Accepted | The macOS Keychain holds all secrets; git versions only a non-secret index. |
| [ADR-002](ADR-002-pb-access-broker.md) | `pb` is an access broker, not a secret printer | Accepted | `pb ssh/run/rotate-pass` grant access without printing; `show --reveal` and `kv get` are the exceptions. |
| [ADR-003](ADR-003-entry-re-encrypts.md) | The entry re-encrypts instead of relaying at layer 4 | Accepted | The entry terminates leg A and originates leg B with its own transport; an L4 relay is plan B. |
| [ADR-004](ADR-004-singbox-core-xray-escalation.md) | sing-box is the core, Xray the escalation, no web panels | Accepted | One sing-box binary on every role; Xray only if xHTTP is needed; no panels. |
| [ADR-005](ADR-005-exit-geography.md) | Exit geography: a nearby supported country first, Singapore as the reserve | Accepted | A nearby AI-supported country keeps RTT low; Singapore is the far-geo reserve. |
| [ADR-006](ADR-006-high-ports-and-mux.md) | High ports plus multiplexing everywhere | Accepted | Nothing on 443; every leg is multiplexed to bound the TLS handshake count. |
| [ADR-007](ADR-007-egress-warp-isp-proxy.md) | Egress phase: WARP first, a paid ISP proxy by trial second | Accepted (optional, off by default) | AI domains may egress via WARP, then a trialed ISP proxy; everything else direct. |
| [ADR-008](ADR-008-local-chain-test.md) | A local chain test without servers is mandatory | Accepted | `make chain-test` runs the whole chain on the Mac with one-off secrets before any deploy. |
| [ADR-009](ADR-009-ssh-keys-default-password-option.md) | SSH keys by default, a password mode as an option with `pb rotate-pass` | Accepted | `ssh_password_auth: false` by default; the password mode rotates via `pb rotate-pass`. |
| [ADR-010](ADR-010-mac-mixed-proxy-no-tun.md) | The Mac client is a mixed proxy without TUN and without auto_detect_interface | Accepted | The Mac profile is a plain mixed proxy on 127.0.0.1:2080; TUN stays with phone apps. |
| [ADR-011](ADR-011-leg-a-reality-mux-no-vision.md) | Leg A: Reality without Vision plus sing-mux, after the TLS connection counter | Accepted | The ISP counts TLS handshakes; mux caps leg A at a few long-lived connections per entry. |
| [ADR-012](ADR-012-passive-agent-selectors.md) | A passive agent with selectors instead of urltest on the client | Accepted | `cascade-agent` reads client errors and never probes; selectors hold Reality priority. |
| [ADR-013](ADR-013-two-entries-different-providers.md) | Two entries at different hosting providers | Accepted | A provider-wide wave must not kill the cascade; `cascade_entries` order is priority. |
| [ADR-014](ADR-014-per-device-accounts-phone.md) | Per-device accounts; the phone through AmneziaVPN with Reality+Vision and WireGuard at home | Accepted | Per-device secrets; the phone uses Reality+Vision plus WireGuard from the home network. |
| [ADR-015](ADR-015-utls-safari.md) | uTLS fingerprint safari for leg A | Accepted | `safari` is native on Apple platforms and, per the AmneziaVPN docs, survives better than `chrome`. |
| [ADR-016](ADR-016-ipv4-preferred.md) | IPv4 preferred for the servers' own connections; IPv4 only for the Reality handshake target | Accepted | Some IPv6 paths lose data after the handshake; the Reality target must not hang. |
| [ADR-017](ADR-017-ports-are-secrets.md) | Ports are secrets like addresses | Accepted | `ip:port` leaks through logs; mask at the source and rotate any leaked port. |
| [ADR-018](ADR-018-own-domain-real-tls.md) | Own domain and real TLS on the entry | Proposed | Consistent SNI/certificate/IP would remove Reality's main tell; not decided. |
