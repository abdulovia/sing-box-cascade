#!/bin/sh
# pb-ufw-prune — delete the cascade's own ufw rules whose port or source is no longer current.
#
#   pb-ufw-prune --field port   --comment "pb cascade leg A"                      --keep PORT...
#   pb-ufw-prune --field source --comment "pb (cascade leg B|ssh via entry)"       --keep ADDRESS...
#
# --comment is an extended regex matched against the comment of a rule (group the alternatives yourself);
# --keep lists the values that stay.
# Rules are deleted by number from the highest down, so the numbers of the others do not shift. Prints "removed N"
# and nothing else: the ports and addresses of the cascade are secrets. Exit: 0 — done, 1 — `ufw status` failed,
# 2 — wrong arguments.
set -eu

usage() {
    echo "usage: pb-ufw-prune --field port|source --comment REGEX --keep VALUE..." >&2
    exit 2
}

field="" comment="" keep="" have_keep=0
while [ $# -gt 0 ]; do
    case "$1" in
        --field) [ $# -gt 1 ] || usage; field="$2"; shift 2 ;;
        --comment) [ $# -gt 1 ] || usage; comment="$2"; shift 2 ;;
        --keep) shift; keep="$*"; have_keep=1; break ;;
        *) usage ;;
    esac
done
{ [ "$field" = port ] || [ "$field" = source ]; } && [ -n "$comment" ] && [ "$have_keep" = 1 ] || usage

status="$(ufw status numbered)" || { echo "pb-ufw-prune: ufw status failed" >&2; exit 1; }
removed=0
for n in $(printf '%s\n' "$status" | KEEP=" $keep " FIELD="$field" COMMENT="$comment" awk '
    /^\[ *[0-9]+\]/ && $0 ~ ("# " ENVIRON["COMMENT"]) {
        if (ENVIRON["FIELD"] == "port") {
            if (!match($0, /[0-9]+\/(tcp|udp)/)) next
            v = substr($0, RSTART, RLENGTH); sub(/\/.*/, "", v)
        } else {
            if (!match($0, / IN [^#]*#/)) next
            v = substr($0, RSTART + 4, RLENGTH - 5)      # between " IN " and "#"
            sub(/^[ \t]+/, "", v); sub(/[ \t]+$/, "", v); sub(/ \(v6\)$/, "", v)
        }
        if (!index(ENVIRON["KEEP"], " " v " ")) {
            match($0, /^\[ *[0-9]+\]/); num = substr($0, RSTART, RLENGTH); gsub(/[^0-9]/, "", num); print num
        }
    }' | sort -rn); do
    ufw --force delete "$n" >/dev/null
    removed=$((removed + 1))
done
echo "removed $removed"
