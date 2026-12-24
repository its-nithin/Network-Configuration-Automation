#!/usr/bin/env bash
# Once a day: back up every device, look for drift and rule violations, and show a Windows
# notification if anything is wrong. scripts/install-schedule.sh runs this every 15 minutes, so the
# check still happens when the PC or the lab was off earlier in the day.
#
# With NETCFG_LAB set to the name of a containerlab lab, days when that lab is off are skipped.
# Without it, the devices are always checked, and one that cannot be reached raises an alert.
#
# Force another check today:  rm ~/.local/state/netcfg/last-check
set -u
cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 1
. scripts/wsl-env.sh

env_file="${NETCFG_ENV_FILE:-.env}"
lab="${NETCFG_LAB:-}"
recheck_seconds="${NETCFG_RECHECK_SECONDS:-60}"
uv="$HOME/.local/bin/uv" # systemd's PATH does not include it
stamp="$HOME/.local/state/netcfg/last-check"
powershell=/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe
problems=""

# Sets "problems" to one line per problem. Full output goes to the log. The notification gets only
# device names and fixed wording, because it can appear on a locked screen.
check() {
  local command output status found all=""
  if [ -n "$lab" ] && ! docker info >/dev/null 2>&1; then
    problems="Docker is not running in Ubuntu"
    return
  fi
  for command in backup drift compliance; do
    output="$(timeout 180 "$uv" run --no-sync --env-file "$env_file" netcfg "$command" 2>&1)"
    status=$?
    printf '== %s (exit %s)\n%s\n' "$command" "$status" "$output"
    [ "$status" -eq 0 ] && continue
    found="$(printf '%s\n' "$output" | sed -nE \
      -e 's/^([A-Za-z0-9._-]+): FAILED.*/\1: could not be checked/p' \
      -e 's/^([A-Za-z0-9._-]+): DRIFT$/\1: unapproved change/p' \
      -e 's/^([A-Za-z0-9._-]+): [0-9]+ of [0-9]+ rules failed$/\1: breaks a security rule/p')"
    all+="${found:-The $command check did not run}"$'\n'
  done
  problems="$(printf '%s' "$all" | sort -u)"
}

notify() {
  timeout 60 "$powershell" -NoProfile -NonInteractive -ExecutionPolicy Bypass \
    -File "$(wslpath -w scripts/notify.ps1)" -Title "$1" -Message "$2" </dev/null
}

[ "$(cat "$stamp" 2>/dev/null)" = "$(date +%F)" ] && exit 0

if [ -n "$lab" ] && running="$(docker ps -q --filter "label=containerlab=$lab" 2>/dev/null)" && [ -z "$running" ]; then
  echo "Skipped: the lab is not running"
  exit 0
fi

check
if [ -n "$problems" ]; then
  # A switch that is still starting, or a deployment about to finish, usually sorts itself out.
  echo "Problem found, checking again in $recheck_seconds seconds"
  sleep "$recheck_seconds"
  check
fi

if [ -n "$problems" ]; then
  printf 'ALERT:\n%s\n' "$problems"
  # Without a stamp, the next run tries again.
  notify "Network check found a problem" "$problems" || { echo "Notification failed"; exit 1; }
fi
mkdir -p "$(dirname "$stamp")" && date +%F >"$stamp"
[ -n "$problems" ] && exit 1 # shows up as failed in "systemctl --user status netcfg-check"
echo "All devices are backed up, unchanged and compliant"
