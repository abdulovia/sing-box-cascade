# Security policy

## What counts as a vulnerability here

This kit is built around one promise: no secret, no server address and no leg port ever reaches the screen, a log,
an argument vector or a file that is not meant for it. Please report anything that breaks the promise:

- a way for `pb` to print or leave behind a secret, an IP address or a password — in argv, error output, logs,
  temporary files or generated ssh configs;
- a way for the Ansible kit to put a secret into Ansible's output, a diff or a log, or into a file with wrong
  permissions on a server;
- a way for `ansible/scripts/leak_scan.py` to miss a secret it claims to find;
- anything in the rendered sing-box configs that exposes a server more than the design intends: an open port, a
  weak default, a missing firewall rule.

## How to report

Do not open a public issue and do not post details in a pull request. Use GitHub's private vulnerability reporting
(the **Security** tab of the repository → **Report a vulnerability**). You will get an answer within a week; a fix
is released as soon as it is ready, and the reporter is credited in `CHANGELOG.md` unless they prefer otherwise.

Please do not test against servers you do not own, and do not include real addresses, keys or ports in a report —
a minimal synthetic example is enough.

## Supported versions

Only the latest release receives fixes (`0.x` while the project is young).

## Out of scope

- Issues in sing-box, Xray, AmneziaVPN or Ansible themselves — report them to their projects.
- The security of password authentication over SSH as such: the password mode exists on purpose and is documented
  with its trade-offs in `docs/threat-model.md`.
- Hosting providers blocking or suspending a server.
