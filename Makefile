ANSIBLE_CONFIG := $(abspath ansible/ansible.cfg)
export ANSIBLE_CONFIG

# A venv in the clone (`python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt`) is used by every
# target — nothing to activate. The bin directory of install.sh joins the end of the PATH, so the playbook finds
# `pb` right after the install, before ~/.local/bin is in the shell's own PATH.
ifneq (,$(wildcard .venv/bin))
export PATH := $(abspath .venv/bin):$(PATH)
endif
ifneq (,$(wildcard $(HOME)/.local/bin/pb))
export PATH := $(PATH):$(HOME)/.local/bin
endif

# SSH by password: for every host Ansible takes the password from pb through a lookup (ansible/group_vars/cascade.yml
# → ansible_password) and hands it to ssh through its own SSH_ASKPASS; the jump through an entry is made by
# `pb connect` with its own askpass (bin/pb-askpass). The password is never printed and never reaches argv.
export SSH_ASKPASS := $(abspath bin/pb-askpass)
export SSH_ASKPASS_REQUIRE := force
export DISPLAY := pb:0

# Your inventory and topology, both kept out of git.
# Templates: ansible/inventory/hosts.example.ini and examples/cascade.yml.
#   make entry ANSIBLE_INVENTORY=~/infra/hosts.ini CASCADE_VARS=~/infra/cascade.yml
ANSIBLE_INVENTORY ?= ansible/inventory/hosts.ini
CASCADE_VARS ?= cascade.yml
CLIENT_DIR ?= $(HOME)/.config/pb/clients
# Extra arguments for ansible-playbook: make entry ANSIBLE_EXTRA="--limit pb-entry-b"
ANSIBLE_EXTRA ?=

CASCADE_OPT = $(shell test -f '$(CASCADE_VARS)' && printf -- '-e @%s' '$(CASCADE_VARS)')
PLAYBOOK = ansible-playbook ansible/site.yml -i '$(ANSIBLE_INVENTORY)' $(CASCADE_OPT) $(ANSIBLE_EXTRA)

.PHONY: help test lint leak-scan check chain-test secrets secrets-rotate entry exit client client-start client-stop \
	client-reload agent-status agent-select agent-stop agent-errors soak-report verify verify-failover verify-hy2 \
	verify-wg hooks

## help — the list of targets
help: Makefile
	@sed -n 's/^## //p' $<

## test        — unit tests of pb, the leak scanner and the helper scripts (fakes, no network)
test:
	python3 -m unittest discover -s tests

## lint        — ruff, shellcheck, yamllint, ansible-lint, actionlint
# ansible-lint may bring its own ansible-core, which does not see collections bundled with another install: the two
# collections of the kit are kept for it under .cache/ (git-ignored) and used by the lint only. --force: without it
# ansible-galaxy answers "Nothing to do" as soon as the collections exist in their default location.
LINT_COLLECTIONS := $(abspath .cache/collections)
lint:
	ruff check .
	shellcheck ansible/scripts/render_check.sh ansible/scripts/ufw-prune.sh install.sh bin/pb-askpass
	yamllint -c .yamllint ansible examples
	test -d $(LINT_COLLECTIONS)/ansible_collections/community/general || \
	  ansible-galaxy collection install -r ansible/requirements.yml -p $(LINT_COLLECTIONS) --force
	ANSIBLE_COLLECTIONS_PATH=$(LINT_COLLECTIONS) ansible-lint ansible
	actionlint

## leak-scan   — no cascade secret, server address or deny-listed term in the tree and in the whole git history
leak-scan:
	python3 ansible/scripts/leak_scan.py --git .

## check       — render the sing-box templates on this Mac (dry run, one-time secrets) and run `sing-box check`
check:
	./ansible/scripts/render_check.sh

## chain-test  — integration test of the whole chain without servers: client → 2 entries → exit on this Mac
chain-test:
	./ansible/scripts/render_check.sh > /tmp/pb-render-chain-prereq.log 2>&1 \
	  || { echo "FAIL: the dry-run render failed, see /tmp/pb-render-chain-prereq.log"; exit 1; }
	python3 ansible/scripts/local_chain_test.py

## secrets     — create the missing cascade secrets in pb kv (needs `pb add` for the exit and every entry)
secrets:
	$(PLAYBOOK) --tags secrets

## secrets-rotate — replace every cascade secret in pb kv with a new value: after the old servers were lost or given
##                  back (their disks held all of it) or could have been read by someone else; then the deploy targets
##                  again and a re-import on the phone — docs/deploy.md, "The servers are gone"
secrets-rotate:
	$(PLAYBOOK) --tags secrets -e cascade_rotate=true

## entry       — buy the VPS, `pb add <alias> …`, then this target
entry:
	$(PLAYBOOK) -l entry

## exit        — `pb add <exit-alias> … --jump <entry-alias>`, then this target (SSH to the exit goes through the entry)
exit:
	$(PLAYBOOK) -l exit

## client      — the sing-box profile of this Mac + share links and WireGuard configs into ~/.config/pb/clients;
##               stays on this Mac (no connection to the servers), so it works while an entry is down
client:
	$(PLAYBOOK) --tags client

client-start:
	brew services start sing-box

client-stop:
	brew services stop sing-box

## client-reload — apply the new profile of the Mac (restarts sing-box, connections break for about a second)
client-reload:
	brew services restart sing-box

## agent-status / agent-select — the leg A agent: selector choices, state of the entries; choose reality|hy2 by hand
agent-status:
	PB_AGENT_CONFIG="$(CLIENT_DIR)/agent.json" python3 bin/cascade-agent status

## agent-stop  — unload the leg A agent until the next `make client` (while there are no servers, it would keep
##               probing the old addresses). The label repeats client_agent_label in ansible/group_vars/all.yml
agent-stop:
	launchctl bootout gui/$$(id -u)/dev.patchbay.cascade-agent 2>/dev/null || true

agent-select:
	PB_AGENT_CONFIG="$(CLIENT_DIR)/agent.json" python3 bin/cascade-agent select $(SELECT)

## agent-errors — the client's error stream for SECONDS seconds with addresses and ports replaced (nothing is written to disk)
agent-errors:
	PB_AGENT_CONFIG="$(CLIENT_DIR)/agent.json" python3 bin/cascade-agent errors $(or $(SECONDS),20)

## soak-report — summary of the soak log: time per leg, client errors, DOWN/UP events
soak-report:
	PB_AGENT_CONFIG="$(CLIENT_DIR)/agent.json" python3 bin/cascade-agent report

## verify      — V1–V6, V10 (the client must be running); verify-failover adds V7 (leg B) and V8 (entry down);
##               verify-hy2 adds V9 (Reality closed → Hysteria2 → return, up to ~10 min: the agent's pause)
verify:
	$(PLAYBOOK) --tags verify

verify-failover:
	$(PLAYBOOK) --tags verify -e verify_failover=true

verify-hy2:
	$(PLAYBOOK) --tags verify -e verify_failover=true -e verify_hy2=true

## verify-wg   — the WireGuard leg from the current network to an entry (for the phone at home), about 4 minutes;
##               not part of verify: every run emits WireGuard handshakes from this Mac, and the DPI learns them.
##               CONF=/path/to/<device>-wg-<entry>.conf ENTRY=<alias> ROUNDS=12
verify-wg:
	python3 ansible/scripts/wg_live_test.py $(if $(CONF),--conf $(CONF),) $(if $(ENTRY),--entry $(ENTRY),) \
	  --rounds $(or $(ROUNDS),12)

## hooks       — install the git hooks: pre-commit (secrets, lint) and pre-push (leak scan of the whole history)
hooks:
	pre-commit install --hook-type pre-commit --hook-type pre-push
