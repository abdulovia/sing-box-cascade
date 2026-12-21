---
name: Bug report
about: Something does not do what the documentation promises
labels: bug
title: ""
---

**Do not paste real addresses, ports, keys, share links, inventories or logs.** Mask them (`<ip>`, `<port>`) or use the documentation ranges (`203.0.113.0/24`).

### What happened

### What you expected

### How to reproduce

```bash
# the smallest sequence of commands, starting from a clean clone
```

### Where it happens

- `make check` / `make chain-test` reproduce it on this machine: yes / no / did not try
- Component: `pb` / Ansible role (`cascade_facts`, `common`, `singbox`, `entry`, `exit`, `client`, `verify`, `verify_remote`) / `bin/cascade-agent` / `leak_scan.py` / other

### Environment

- Controller: macOS / Linux / other, version
- `pb --version`, `ansible --version`, `sing-box version`
- Servers: Ubuntu / Debian, version

### Output

```text
# only output that carries no address, port or secret
```
