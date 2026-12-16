#!/usr/bin/env sh
# Local validation of the sing-box templates: a dry run on this Mac with one-time secrets
# (Keychain service dev.patchbay.pb.dryrun — no servers in the pb index are needed).
# Renders the entry, exit and client configs into /tmp/pb-render and runs `sing-box check`.
# The `secrets` tag creates the one-time secrets of the dry-run service that are still missing, so the check works
# on a fresh clone.
# Run: make check
set -eu
cd "$(dirname "$0")/../.."
export ANSIBLE_CONFIG="$PWD/ansible/ansible.cfg"
export PB_SERVICE="dev.patchbay.pb.dryrun"
rm -rf /tmp/pb-render
ansible-playbook ansible/site.yml -i ansible/inventory/dryrun.ini \
  -e @ansible/inventory/dryrun.vars.yml -e singbox_dryrun=true -e client_dir=/tmp/pb-render/client \
  --tags config,client,secrets "$@"
echo "→ configs: /tmp/pb-render/{entry,exit,client}"
