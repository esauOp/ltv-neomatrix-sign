#!/usr/bin/env bash
# Uninstall neomatrix from the Raspberry Pi.
# This script removes systemd units, the venv, state directory, and the system user.
# Run as: sudo bash deploy/uninstall.sh
#
# What it does:
#   1. Stops and disables both systemd services.
#   2. Removes the systemd unit files.
#   3. Deletes the /opt/neomatrix/ directory (venv + install).
#   4. Optionally deletes /var/lib/neomatrix/ (state + GIFs).
#   5. Optionally deletes the `neomatrix` system user.
#   6. Optionally removes the /etc/default/neomatrix config file.

set -euo pipefail

if [[ $EUID -ne 0 ]]; then
  echo "must be root" >&2
  exit 1
fi

log() { printf '\033[1;36m== %s ==\033[0m\n' "$*"; }
warn() { printf '\033[1;33m!! %s\033[0m\n' "$*"; }
ask() {
  local prompt="$1" default="${2:-n}"
  local response
  read -r -p "$prompt (y/n) [default: $default] " response
  response="${response:-$default}"
  [[ "$response" =~ ^[yY]$ ]]
}

SVC_USER=neomatrix
VENV=/opt/neomatrix
STATE=/var/lib/neomatrix
RGB_LIB_DIR=/opt/rpi-rgb-led-matrix

log "Stopping and disabling neomatrix services"
systemctl stop neomatrix-displayd.service neomatrix-web.service 2>/dev/null || true
systemctl disable neomatrix-displayd.service neomatrix-web.service 2>/dev/null || true

log "Removing systemd unit files"
rm -f /etc/systemd/system/neomatrix-displayd.service
rm -f /etc/systemd/system/neomatrix-web.service
systemctl daemon-reload

log "Removing venv and installation at $VENV"
rm -rf "$VENV"

log "Removing rpi-rgb-led-matrix library source at $RGB_LIB_DIR"
rm -rf "$RGB_LIB_DIR"

log "Removing audio blacklist for matrix lib"
rm -f /etc/modprobe.d/blacklist-rgb-matrix.conf

echo
warn "State directory and config still exist:"
echo "  - $STATE (GIFs, database, secret key)"
echo "  - /etc/default/neomatrix (environment config)"
echo

if ask "Delete the state directory ($STATE)?"; then
  log "Removing $STATE"
  rm -rf "$STATE"
fi

if ask "Delete /etc/default/neomatrix config?"; then
  log "Removing /etc/default/neomatrix"
  rm -f /etc/default/neomatrix
fi

if ask "Delete the system user '$SVC_USER'?"; then
  log "Deleting user $SVC_USER"
  userdel "$SVC_USER" 2>/dev/null || warn "could not delete user (may be in use)"
fi

echo
log "Uninstall complete"
echo
echo "To revert audio and RTC changes to /boot/firmware/config.txt, edit it manually:"
echo "  - Remove the line: dtparam=audio=off"
echo "  - Remove the line: dtoverlay=i2c-rtc,ds1307"
echo "  - Reboot if changed: sudo reboot"
