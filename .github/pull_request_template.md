## What this pull request changes

<!-- One topic per pull request. Reference the issue or the ADR. -->

## Checklist

- [ ] Nothing in this pull request points at a real deployment: no address, port, key, share link, QR code, log,
      screenshot, inventory or hosting account. I ran `make leak-scan` if I have `pb`.
- [ ] `make test`, `make lint`, `make check` are green; `make chain-test` too if I touched templates, the agent
      or the test scripts.
- [ ] A bug fix comes with a test that fails without it.
- [ ] New or changed tasks that write files with secrets carry `diff: false`; tasks whose arguments carry a secret
      carry `no_log: true`.
- [ ] Documentation changed in both `docs/` (English) and `docs/ru/` (Russian).
- [ ] A change of design comes with a new ADR in `docs/decisions/`.
- [ ] The changelog has an entry under `Unreleased`.

## How it was checked

<!-- What you ran, on what system. No real addresses or ports in the output. -->
