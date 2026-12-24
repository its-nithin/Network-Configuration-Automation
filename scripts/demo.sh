#!/usr/bin/env bash
# The demo for the recording: docs/DEMO.md says what to say. Needs the running lab.
#   bash scripts/demo.sh           waits for Enter before each step
#   bash scripts/demo.sh --auto    does not wait, to rehearse
#
# Changes edge1 and undoes it again, also when stopped with Ctrl+C.
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 1
. scripts/wsl-env.sh
export PYTHONWARNINGS=ignore ANSIBLE_NOCOLOR=1 ANSIBLE_DISPLAY_SKIPPED_HOSTS=false

auto="${1:-}"
switches="edge1 edge2 edge3 core1"
bold=$'\e[1m' cyan=$'\e[36m' green=$'\e[32m' red=$'\e[31m' off=$'\e[0m'

on_switch() { docker exec "clab-netcfg-$1" Cli -p 15 -c "$2" </dev/null 2>&1; }
netcfg() { uv run --no-sync --env-file .env netcfg "$@"; }
say() { printf '\n%s%s%s\n' "$bold" "$1" "$off"; }
show() { printf '%s$ %s%s\n' "$cyan" "$1" "$off"; }
pause() { [ "$auto" = --auto ] || read -rsp "" _ </dev/tty; }
scene() { pause; clear 2>/dev/null; say "$1"; pause; }

# Sets the variable named $1 to one line per switch: its name and a fingerprint of its configuration.
fingerprints() {
  local name lines=""
  for name in $switches; do
    lines+="$name $(on_switch "$name" "show running-config" | sha256sum | cut -c1-12)"$'\n'
  done
  printf -v "$1" '%s' "$lines"
}

# Ansible prints several screens. Keep the step names, the difference, errors and the result.
shorten() {
  awk '
    /^TASK \[/   { sub(/^TASK \[/, ""); sub(/\] \**$/, ""); print "  - " $0; fflush(); next }
    /^FAILED - RETRYING/ { print "      not yet, checking again"; fflush(); next }
    /^\[ERROR\]/ { sub(/^\[ERROR\]: (Task failed: )?(Action failed: )?/, ""); sub(/\. Authentication that can.*/, ""); print "    ! " substr($0, 1, 110); fflush(); next }
    # Ansible lists only the switches it reached.
    /: ok=/ && !/^localhost/ { reached = reached " " $1 }
    /^ +"[-+][^-+]/ { gsub(/^ +"|",?$/, ""); print "      " $0; fflush(); next }
    END { print "\n  Switches reached:" reached }
  '
}

cleanup() {
  trap - EXIT INT TERM
  on_switch edge1 $'configure\nno snmp-server community public\nend' >/dev/null
  netcfg render >/dev/null # the lockout left a wrong password hash in rendered/
}

# ---- Before the recording: everything must be clean ----
for name in $switches; do
  [ -n "$(docker ps -q --filter "name=^clab-netcfg-$name$")" ] || { echo "$name is not running. See docs/LAB.md"; exit 1; }
done
netcfg drift || { echo "Every switch must be in sync before the demo"; exit 1; }
netcfg render >/dev/null || exit 1
trap cleanup EXIT
trap 'echo; echo "Stopped. If the lockout was running, edge1 recovers by itself within a minute."; exit 130' INT TERM
[ "$auto" = --auto ] || printf '\nReady. Start recording, then press Enter for each step.\n'

scene "1. Someone changes a switch by hand"
show "edge1(config)# snmp-server community public rw"
on_switch edge1 $'configure\nsnmp-server community public rw\nend' >/dev/null
pause
say "Drift detection finds it, and hides the secret"
show "netcfg drift"
netcfg drift
pause
say "The security check explains why it matters"
show "netcfg compliance --device edge1"
netcfg compliance --device edge1
pause
on_switch edge1 $'configure\nno snmp-server community public\nend' >/dev/null
say "Change removed"
show "netcfg drift"
netcfg drift || exit 1

scene "2. A bad rollout: the wrong password for all four switches"
fingerprints before
show "NETCFG_ADMIN_SECRET_HASH=<hash of the wrong password> \\"
show "  ansible-playbook deploy.yml -e target=eos -e apply=true -e commit_seconds=60"
start=$SECONDS
NETCFG_ADMIN_SECRET_HASH="$(openssl passwd -6 not-the-password)" \
  uv run --no-sync --env-file .env ansible-playbook ansible/playbooks/deploy.yml \
  -e target=eos -e apply=true -e commit_seconds=60 2>&1 | shorten
printf '  Finished after %s seconds\n' "$((SECONDS - start))"
pause

say "Every switch has exactly the configuration it had before"
fingerprints after
status=0
while read -r name old && read -r _ new <&3; do
  result="${green}identical${off}"
  [ "$old" = "$new" ] || { result="${red}DIFFERENT${off}"; status=1; }
  printf '  %-6s  before %s   after %s   %s\n' "$name" "$old" "$new" "$result"
done <<<"${before%$'\n'}" 3<<<"${after%$'\n'}"
show "netcfg drift"
netcfg drift || status=1
pause
exit "$status"
