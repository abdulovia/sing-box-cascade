# pb — a local access broker for servers

`bin/pb` is a single-file Python 3 CLI (standard library only) that brokers access to servers. You and your
tools work with **aliases** (`web`, `exit`, `entry-a`); the corresponding IP addresses, private keys and
passwords live in the macOS Keychain and never reach stdout, `argv`, git or project files — `pb add` asks for the password without echo; the address is typed with echo.

`pb` is a broker, not a secret printer. The normal path is `pb ssh`, `pb scp`, `pb rsync`, `pb run` — commands
that *use* a secret without showing it; printing a value (`pb show --reveal`, `pb kv get`) is the exception
and exists for a human at the terminal. IP addresses are treated as secrets too: an address plus an open port
identifies a live server, and anything that copies it — a config file, a shell transcript, an LLM chat log,
`known_hosts` — becomes a target list. So `pb` keeps addresses out of `argv` (a temporary `ssh -F` config
carries them), out of error messages (stderr is scrubbed), and out of the index and generated ssh config.
The operational rules are in [threat-model.md](threat-model.md); the cascade kit is described in
[architecture.md](architecture.md).

## Install

Requirements: macOS with `/usr/bin/security` (the Keychain), `python3` (standard library only), OpenSSH 8.4
or newer (`doctor` checks the version; `SSH_ASKPASS_REQUIRE` needs 8.4).

```sh
git clone https://github.com/abdulovia/sing-box-cascade
cd sing-box-cascade
./install.sh                      # or: ln -s "$PWD/bin/pb" /usr/local/bin/pb
pb init                           # checks the environment, wires ssh, creates the index
pb doctor                         # repeat any time; exit status 1 means problems
```

Keys are the default authentication method (`pb add` stores a passphrase-less key); a password mode also exists —
see [Password mode](#password-mode).

## Where things live

| What | Where | Secret |
|---|---|---|
| Index: alias + non-secret metadata per server | `~/.config/pb/servers.json` (default) | no |
| Secret fields of a server: `ip`, `ssh_key`, `ssh_pass`, `panel_user`, `panel_pass`, `api_token` | Keychain, service `dev.patchbay.pb`, account `<alias>/<field>`, value base64 | yes |
| Shared key-value secrets (`pb kv`) | Keychain, account `kv/<path>` | yes |
| Non-secret settings (`inventory`, `lang`) | `~/.config/pb/config.json` (0600) | no |
| Generated ssh config, `Host pb-<alias>` entries, no IPs | `~/.ssh/config.d/pb.conf` (0644), included by `~/.ssh/config` | no |
| Materialized private keys for `ssh pb-<alias>` mode | `~/.config/pb/keys/<alias>` (0600) | yes |
| Copies of rotated passwords for a human | `~/.config/pb/passwords/<alias>.txt` (0600) | yes |
| Known hosts of pb-managed connections, hashed | `~/.config/pb/known_hosts` (0600) | addresses, hashed |

The index path can be redirected with `PB_INVENTORY` or permanently with `pb config set inventory <file>`.

The index never contains a secret — only alias, `provider`, `region`, `role`, `tags`, `ssh_user`, `ssh_port`,
`auth` (`key`/`password`), `jump`, `panel_url`, `website`, `tariff`, and the list of secret field names:

```json
{"alias": "exit", "role": "cascade-exit", "ssh_user": "root", "ssh_port": 22, "auth": "key", "jump": "entry-a", "fields": ["ip", "ssh_key"]}
```

`jump` names another server from the index: connections to this server go only through it; a chain is followed
recursively (`entry-a` may itself have a `jump`) and cycles are rejected. Keychain values are stored
base64-encoded — not obfuscation: `security -w` prints values containing line breaks (private keys) as a hex
string, while base64 always stays printable.

The generated `~/.ssh/config.d/pb.conf` gives plain `ssh pb-<alias>` to IDEs, Ansible and git without
exposing addresses (`pb init` puts the `Include` line first in `~/.ssh/config`); each `Host` block also sets
`IdentitiesOnly`, `StrictHostKeyChecking accept-new`, timeouts, and keepalives:

```sshconfig
Host pb-exit
    HostName pb-exit
    UserKnownHostsFile /Users/you/.config/pb/known_hosts
    ProxyCommand /path/to/bin/pb connect exit --via entry-a
    IdentityFile /Users/you/.config/pb/keys/exit
```

## Commands

| Command | What it does |
|---|---|
| `pb init` | Check the environment, add the ssh `Include` line, generate `pb.conf`, create the index |
| `pb config [set inventory <file> \| set lang en\|ru]` | Show or change non-secret settings |
| `pb add <alias> [--ip ... --key <file> \| --password-stdin] [--provider --region --role --tags --user --port --jump --panel-url --website --tariff --panel-user --panel-pass]` | Add a server; the IP and key/password go to the Keychain, metadata to the index; interactive when on a tty |
| `pb import -f <file> [--dry-run]` | Bulk import from JSON (or YAML via the system `ruby`); the file is not deleted for you |
| `pb set <alias> <field> [value]` | Set a field: metadata to the index, secret fields to the Keychain; value as argument, on stdin, or hidden prompt |
| `pb unset <alias> <field>` | Remove a secret field (never `ip`; never the only access method) |
| `pb ls [--json]` | List servers without IPs or secrets |
| `pb rm <alias> [-y]` | Remove a server: index entry, Keychain fields, key and password files |
| `pb mv <old> <new>` | Rename an alias; Keychain fields move silently, `jump` references, the password file, and the materialized key follow |
| `pb ssh <alias> [ssh args]` | ssh via a temporary config — the IP never reaches `argv`; extra args pass through |
| `pb scp <args>` | scp with the remote side written as `<alias>:path` |
| `pb rsync <args>` | rsync with `-e "ssh -F <temp config>"`; without aliases, a plain passthrough |
| `pb push-key <alias>` | Convert a password server to key auth: generate ed25519, install, store in the Keychain |
| `pb rotate-pass <alias> [--length N]` | New random root password: 0600 file + server + Keychain; never printed |
| `pb connect [--via <jump>] <alias>` | ProxyCommand backend for `ssh pb-<alias>`; pumps bytes to `<ip>:<port>` |
| `pb ssh-config` | Regenerate `~/.ssh/config.d/pb.conf` and materialize keys |
| `pb keys prune` | Remove the materialized keys (`pb ssh-config` brings them back) |
| `pb show <alias> [--field F] [--reveal]` | Field names and presence; `--reveal` prints values (human only) |
| `pb doctor` | Check the environment, the index ↔ Keychain consistency, the ssh `Include` |
| `pb agent-md` | Print the agent contract snippet for AGENTS.md/CLAUDE.md |
| `pb run [-s] <ref>... -- <cmd>` | Run a command with secrets injected as environment variables |
| `pb kv get\|set\|rm <path>` / `pb kv ls [prefix]` | Generic key-value secrets in the Keychain |
| `pb kv dump [prefix]` | All values under a prefix as one JSON object, in one process |

`connect` and `askpass` are internal subcommands (hidden from `--help`), used by the generated config and `SSH_ASKPASS`.

## Key mechanics

**Temporary `ssh -F` config.** `pb ssh`, `pb scp`, `pb rsync`, `pb push-key` and `pb rotate-pass` write a
config with the real addresses into a private temp directory (0600, keys materialized there as 0600 files)
and run ssh with `-F <path>`. Only the path is visible in `argv`; the directory is removed when the command
ends. Because `-F` replaces the user's ssh configuration entirely, it cannot conflict with `~/.ssh/config`.

```sshconfig
Host exit
    HostName 192.0.2.55
    ProxyJump entry-a
    IdentityFile /var/folders/…/pb-xxxx/exit.key
```

**stderr scrubbing.** ssh prints failing addresses itself (`ssh: connect to host <IP> port 22: …`). pb
forwards the child's stderr through a filter that replaces every known IP with its `<alias>` — you still see
`Operation timed out`, just as `connect to host <exit>`.

**Password servers via `SSH_ASKPASS`.** For `auth=password` servers pb sets
`SSH_ASKPASS=<repo>/bin/pb-askpass`, `SSH_ASKPASS_REQUIRE=force` and `PB_ASKPASS_ALIAS=<alias>`. OpenSSH
runs the askpass program without a subcommand, which is why `bin/pb-askpass` is a tiny shell wrapper that
execs `pb askpass "<prompt>"`; `pb askpass` parses `user@host` out of the prompt (the host may be the IP or
the name `pb-<alias>`), matches it against the index and prints the stored password — no tty needed, so
agents do not stall on a password prompt.

**`pb run` injects secrets as environment variables** (`-s` runs the command as a single shell string, e.g.
`pb run -s kv/cascade/exit/ss_password -- 'curl -s "$PB_SECRET"'`). References:

- `<alias>` — every Keychain field of the server, as `PB_<ALIAS>_<FIELD>`;
- `<alias>/<field>` — one field, plus `PB_SECRET`;
- `<kv/path>` — a `pb kv` value, plus `PB_SECRET` and `PB_KV_<PATH>` (`/` and `-` become `_`).

**`pb connect` as ProxyCommand.** `ssh pb-<alias>` runs `pb connect <alias>`. Without `--via` pb opens a TCP
connection to the server and pumps bytes between the socket and its stdio. With `--via <jump>` pb brings up
`ssh -N` to the jump host with a `LocalForward 127.0.0.1:<port> <ip>:<port>` in the temporary config and
pumps stdio into the local port once it accepts; the target's address lives only in the temp config.

## The agent contract

`pb agent-md` prints a snippet to paste into `AGENTS.md` / `CLAUDE.md` of any project on this machine:

```markdown
## Server access — only through `pb`
- List: `pb ls`. Connect: `pb ssh <alias> [cmd]`, `pb scp`, `pb rsync`.
- A secret in a command's environment: `pb run <alias>/<field> -- sh -c '…$PB_SECRET…'`.
- Forbidden: `pb show --reveal`, `pb kv get` into logs or chat; printing IPs, passwords or keys.
- No such alias in `pb ls` → ask the human to run `pb add`; never invent one.
```

Rule by rule: an agent discovers servers through `pb ls` (no addresses there); connects only through the
broker commands; consumes secrets only as `pb run` environment variables, never printed, never piped into
logs or chat; a missing alias is a request to a human, not a guess.

## Password mode

Keys are the default; servers can stay on password authentication with passwords that no human ever types or
sees. `pb rotate-pass <alias>` requires the current `ssh_pass` in the Keychain and `ssh_user` `root` (other
users: change manually), then:

1. Generates a random `[A-Za-z0-9]` password (`--length`, default 32, minimum 20, maximum 128) and writes it
   to `~/.config/pb/passwords/<alias>.txt` (0600, directory 0700).
2. Sends it to the server **over stdin** of `ssh` (`printf '%s:%s\n' root "$p" | chpasswd`); the server must
   confirm, otherwise pb aborts and the old password stays valid.
3. Updates `ssh_pass` in the Keychain, then verifies the login with the new password; if that fails, the
   Keychain is rolled back and the new password is only in the file.

The password is never printed, never in `argv`, never in a shell history. Ansible integration lives in
`ansible/group_vars/cascade.yml`: `ansible_password` is filled by a controller-side lookup of
`pb show <alias> --field ssh_pass --reveal` (the value never reaches the output), and Ansible hands it to
ssh through its own askpass. Run Ansible only through the Makefile targets — an ad-hoc `ansible` from another
directory will not pick up `group_vars`. `pb push-key` converts a password server to keys when you are ready.

## pb kv — the secret store of the cascade kit

`pb kv` is a generic namespaced store in the same Keychain: paths like `cascade/exit/ss_password` map to
values. `set` takes the value as an argument, on stdin, or from a hidden prompt; `get` prints it (human
only); `ls` lists paths under a prefix.

The Ansible kit loads all cascade secrets with a single call (one Keychain pass — individual `kv get` calls
are slow), run with `no_log` by the `cascade_facts` role:

```sh
pb kv dump cascade/     # {"cascade/exit/ss_password": "…", …} — one process, consumed by the playbook, never shown
```

The leak scanner ([threat-model.md](threat-model.md)) reads the same values, in memory only.

## Language

English is the default and the source of all messages; `PB_LANG=ru` or `pb config set lang ru` switches the
UI to Russian. The tests keep the translation catalogue in sync with the code.

## Environment variables

| Variable | Meaning |
|---|---|
| `PB_HOME` | pb's base directory (default `~/.config/pb`): `config.json`, `keys/`, `passwords/`, `known_hosts`, default index |
| `PB_INVENTORY` | Path of the index file; overrides `config.json` |
| `PB_SERVICE` | Keychain service name (default `dev.patchbay.pb`) |
| `PB_SECURITY_BIN` | Path to the `security` binary (tests substitute a fake; a compatible binary enables non-macOS runs) |
| `PB_LANG` | UI language, `en` (default) or `ru` |
| `PB_SSH`, `PB_SCP`, `PB_RSYNC` | Override the ssh/scp/rsync binaries (tests substitute fakes); `ssh-keygen` honours `PB_SSH_KEYGEN` the same way |

## What the tests guarantee

`make test` (`python3 -m unittest discover -s tests`) runs the whole suite against a fake `security`
(`tests/fakes/security`, `PB_SECURITY_BIN`) and fake ssh/scp/rsync (`tests/fakes/fake-tool`, `PB_SSH` etc.)
with isolated `HOME`, `PB_HOME` and `PB_INVENTORY` — no network, no real Keychain. Guaranteed, among others:

- no IP anywhere it must not be: the output of `add`/`ls`, the ssh/scp/rsync `argv`, stderr after a
  connection failure, the generated config, and the index (which holds no secret material at all);
- the temporary config and the keys materialized inside it are 0600 and removed after the command; the key
  reaches ssh intact;
- jump chains render as `ProxyJump` (temp config) and `LocalForward` + `--via` (`pb connect`);
- `rotate-pass`: exactly the generated password reaches the server over stdin (hash-compared), it never
  appears in the output, the Keychain update happens only after the server confirms, login is verified;
- `pb kv` round-trip including the `dump` JSON shape; `pb run` env injection; `askpass` accepts both the IP
  and `pb-<alias>` in the prompt; `doctor` reports a missing Keychain field or index file; `rm`/`mv`/`unset`
  keep the Keychain, the index, the password file, and the generated config consistent; `--version` matches
  the repository `VERSION`; every message has an identical-placeholder Russian translation.

## Limitations

- macOS Keychain only. On another platform pb warns and `doctor` fails unless `PB_SECURITY_BIN` points at a
  compatible binary; a Linux Secret Service backend does not exist yet.
- Stored keys must be passphrase-less (validated with `ssh-keygen -y -P ""` at `add`/`set` time);
  `rotate-pass` changes the root password only.
- Writing a value puts it briefly on the `argv` of `/usr/bin/security` — same user only, transient
  (see [threat-model.md](threat-model.md)).
- In `ssh pb-<alias>` mode the private keys and (after `rotate-pass`) password copies sit on disk under
  `~/.config/pb/` with 0600; use `pb keys prune` and `pb rm` to clean them up.
