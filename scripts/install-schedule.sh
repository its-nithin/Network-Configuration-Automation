#!/usr/bin/env bash
# Runs scripts/scheduled-check.sh every 15 minutes while Ubuntu is running. No sudo needed.
#   bash scripts/install-schedule.sh            install or update, for real devices
#   bash scripts/install-schedule.sh lab        the same for the lab: skip the check while it is off
#   bash scripts/install-schedule.sh remove     remove
set -euo pipefail

units="$HOME/.config/systemd/user"
if [ "${1:-}" = remove ]; then
  systemctl --user disable --now netcfg-check.timer
  rm -f "$units/netcfg-check.service" "$units/netcfg-check.timer"
  systemctl --user daemon-reload
  echo "Removed. Backups were kept."
  exit 0
fi

case "${1:-}" in
  "") lab="" ;;
  lab) lab=netcfg ;;
  *) echo "Unknown option: $1. Use nothing, lab or remove." >&2; exit 2 ;;
esac

script="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/scheduled-check.sh"
mkdir -p "$units"
# systemd reads % as the start of a placeholder.
cat >"$units/netcfg-check.service" <<EOF
[Unit]
Description=Daily network backup, drift and compliance check

[Service]
Type=oneshot
Environment=NETCFG_LAB=$lab
ExecStart=/bin/bash "${script//%/%%}"
TimeoutStartSec=30min
EOF
cat >"$units/netcfg-check.timer" <<EOF
[Unit]
Description=Look every 15 minutes whether today's network check is still due

[Timer]
OnCalendar=*:0/15

[Install]
WantedBy=timers.target
EOF
systemd-analyze --user verify "$units/netcfg-check.service" "$units/netcfg-check.timer"
systemctl --user daemon-reload
systemctl --user enable --now netcfg-check.timer
systemctl --user list-timers netcfg-check.timer --no-pager
