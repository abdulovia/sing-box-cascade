#!/usr/bin/env sh
# Local validation of the sing-box templates: a dry run on this Mac with one-time secrets; no servers in the pb
# index are needed, and nothing of yours is touched — the one-time secrets live in a throwaway fake Keychain (a
# JSON file under /tmp/pb-render), not in the login Keychain.
# Renders the entry, exit and client configs into /tmp/pb-render and runs `sing-box check`.
# The `secrets` tag creates the one-time secrets that are still missing, so the check works on a fresh clone.
# To exercise the real `security` binary instead, with the separate service dev.patchbay.pb.dryrun:
#   PB_SECURITY_BIN=/usr/bin/security make check
# Run: make check
set -eu
cd "$(dirname "$0")/../.."
export ANSIBLE_CONFIG="$PWD/ansible/ansible.cfg"
export PB_SERVICE="dev.patchbay.pb.dryrun"
export PB_SECURITY_BIN="${PB_SECURITY_BIN:-$PWD/tests/fakes/security}"
export FAKE_KC_FILE="${FAKE_KC_FILE:-/tmp/pb-render/fake-keychain.json}"
PB="$PWD/bin/pb"
rm -rf /tmp/pb-render
mkdir -p /tmp/pb-render && chmod 700 /tmp/pb-render
(umask 077 && touch "$FAKE_KC_FILE")      # the fake Keychain: readable by its owner only
ansible-playbook ansible/site.yml -i ansible/inventory/dryrun.ini \
  -e @ansible/inventory/dryrun.vars.yml -e singbox_dryrun=true -e client_dir=/tmp/pb-render/client \
  --tags config,client,secrets "$@"

# The optional egress of the exit — a WARP endpoint and an ISP proxy, switched on by the keys exit/warp_* and
# exit/isp_* — is absent on a fresh clone. The exit is rendered once more with one-time values, so that this
# branch is validated too.
EGRESS_KEYS="warp_private_key warp_endpoint warp_address_v4 warp_address_v6 warp_peer_public_key warp_reserved
             isp_server isp_port"
egress_unset() {
  for key in $EGRESS_KEYS; do "$PB" kv rm "cascade/exit/$key" >/dev/null 2>&1 || :; done
}
egress_unset
for pair in \
  'warp_private_key YFdmY2xvdWRmbGFyZXByaXZhdGVrZXkwMDAxMjM0NTY=' \
  'warp_endpoint 192.0.2.10' \
  'warp_address_v4 172.16.0.2/32' \
  'warp_address_v6 2001:db8::2/128' \
  'warp_peer_public_key bmXOC+F1FxEMF9dyiK2H5/1SUtzH0JuVo51h2wPfgyo=' \
  'warp_reserved 0,0,0' \
  'isp_server 192.0.2.20' \
  'isp_port 1080'
do
  "$PB" kv set "cascade/exit/${pair%% *}" "${pair#* }" >/dev/null
done
ansible-playbook ansible/site.yml -i ansible/inventory/dryrun.ini \
  -e @ansible/inventory/dryrun.vars.yml -e singbox_dryrun=true -e singbox_dir=/tmp/pb-render/exit-egress \
  --tags config --limit pb-exit-1
egress_unset
echo "→ configs: /tmp/pb-render/{entry,exit,client}; the exit with the optional egress: /tmp/pb-render/exit-egress"
