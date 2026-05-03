#!/usr/bin/env bash
# Idempotent installer for neomatrix on a Raspberry Pi Zero W (or 2 W).
# Run as: sudo bash deploy/install.sh
#
# What it does:
#   1. Installs system packages (build deps + git + python3 + i2c-tools).
#   2. Disables on-board audio (which conflicts with the matrix lib's timing).
#   3. Enables the DS1307 RTC overlay (the HAT's RTC chip).
#   4. Builds hzeller's rpi-rgb-led-matrix Python bindings into a venv at
#      /opt/neomatrix/venv.
#   5. Installs this project into the same venv (editable, from the repo dir).
#   6. Creates the `neomatrix` system user and /var/lib/neomatrix/.
#   7. Drops the systemd units in place and enables both services.
#
# Reboot is needed once after first run for boot-config edits to take effect.

set -euo pipefail

if [[ $EUID -ne 0 ]]; then
  echo "must be root" >&2
  exit 1
fi

REPO_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
VENV=/opt/neomatrix/venv
STATE=/var/lib/neomatrix
SVC_USER=neomatrix
RGB_LIB_DIR=/opt/rpi-rgb-led-matrix
BOOT_CONFIG=/boot/firmware/config.txt
[[ -f "$BOOT_CONFIG" ]] || BOOT_CONFIG=/boot/config.txt
NEEDS_REBOOT=0

log() { printf '\033[1;36m== %s ==\033[0m\n' "$*"; }

log "Installing apt dependencies"
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends \
  python3 python3-pip python3-venv python3-dev cython3 \
  git build-essential libgraphicsmagick++-dev libwebp-dev \
  i2c-tools

log "Disabling on-board audio (matrix lib uses the same hardware timer)"
if ! grep -qE '^\s*dtparam=audio=off' "$BOOT_CONFIG"; then
  echo "dtparam=audio=off" >> "$BOOT_CONFIG"
  NEEDS_REBOOT=1
fi
install -m 0644 /dev/stdin /etc/modprobe.d/blacklist-rgb-matrix.conf <<'EOF'
blacklist snd_bcm2835
EOF

log "Enabling I2C and DS1307 RTC overlay"
if command -v raspi-config >/dev/null 2>&1; then
  raspi-config nonint do_i2c 0 || true
fi
if ! grep -qE '^\s*dtoverlay=i2c-rtc,ds1307' "$BOOT_CONFIG"; then
  echo "dtoverlay=i2c-rtc,ds1307" >> "$BOOT_CONFIG"
  NEEDS_REBOOT=1
fi
# Disable the fake-hwclock — we have a real one.
if dpkg -l | awk '{print $2}' | grep -qx fake-hwclock; then
  systemctl disable --now fake-hwclock 2>/dev/null || true
  apt-get -y remove fake-hwclock || true
fi

log "Creating service user and state directory"
if ! id -u "$SVC_USER" >/dev/null 2>&1; then
  useradd --system --home-dir "$STATE" --shell /usr/sbin/nologin "$SVC_USER"
fi
install -d -o "$SVC_USER" -g "$SVC_USER" -m 0755 "$STATE"
install -d -o "$SVC_USER" -g "$SVC_USER" -m 0755 "$STATE/gifs"

log "Building hzeller rpi-rgb-led-matrix Python bindings"
if [[ ! -d "$RGB_LIB_DIR" ]]; then
  git clone --depth=1 https://github.com/hzeller/rpi-rgb-led-matrix.git "$RGB_LIB_DIR"
fi
(
  cd "$RGB_LIB_DIR"
  git pull --ff-only || true
  # The library now includes an RP1 PIO backend (for Raspberry Pi 5) that requires
  # hardware/pio.h — a header that only exists on Pi 5. Strip those object references
  # from the Makefile before building so they are never compiled on Pi Zero W.
  sed -i 's|rp1/[^ ]*\.o||g' lib/Makefile
  # Pi Zero W is ARMv6 (ARM1176). GCC's default LTO on Bookworm emits `dmb ishst`
  # which is ARMv7-only and causes an assembler error. Disable LTO explicitly.
  make -C lib CXXFLAGS="-O2 -Wall -Wextra -fno-lto"
)

log "Creating venv at $VENV"
install -d -m 0755 /opt/neomatrix
python3 -m venv --system-site-packages "$VENV"
"$VENV/bin/pip" install --upgrade pip wheel

log "Installing matrix Python binding into venv"
(
  # Modern hzeller layout: the entire repo is one pip-installable package at
  # the ROOT (see bindings/python/README.md). It uses scikit-build-core as its
  # build backend; pip auto-installs scikit-build-core, cython, cmake, etc.
  cd "$RGB_LIB_DIR"

  # Pi Zero W is ARM1176JZF-S (ARMv6). Without an explicit -mcpu flag, GCC on
  # Bookworm armhf may emit ARMv7 instructions like `dmb ishst` for std::atomic
  # operations (used in rp1/rp1_rio_backend.cc), which the ARMv6 assembler rejects.
  # We also disable LTO/IPO to keep the link step ARMv6-compatible.
  ARMV6_FLAGS="-O2 -fno-lto -mcpu=arm1176jzf-s -mfpu=vfp -mfloat-abi=hard"

  "$VENV/bin/pip" install \
    --config-settings=cmake.define.CMAKE_INTERPROCEDURAL_OPTIMIZATION=OFF \
    --config-settings=cmake.define.CMAKE_C_FLAGS="$ARMV6_FLAGS" \
    --config-settings=cmake.define.CMAKE_CXX_FLAGS="$ARMV6_FLAGS" \
    .
)

log "Installing neomatrix into venv (from $REPO_DIR)"
"$VENV/bin/pip" install -r "$REPO_DIR/requirements.txt"
"$VENV/bin/pip" install -e "$REPO_DIR"

log "Installing systemd units"
install -m 0644 "$REPO_DIR/deploy/neomatrix-displayd.service" /etc/systemd/system/
install -m 0644 "$REPO_DIR/deploy/neomatrix-web.service" /etc/systemd/system/
if [[ ! -f /etc/default/neomatrix ]]; then
  install -m 0644 "$REPO_DIR/deploy/neomatrix.env" /etc/default/neomatrix
fi
systemctl daemon-reload
systemctl enable neomatrix-displayd.service neomatrix-web.service
systemctl restart neomatrix-displayd.service neomatrix-web.service

log "Done."
if [[ "$NEEDS_REBOOT" -eq 1 ]]; then
  echo
  echo "A reboot is required for boot config changes to take effect."
  echo "Run:  sudo reboot"
else
  echo
  echo "Open the dashboard at: http://<pi-address>:8080/"
  echo "If no password was preset, check 'journalctl -u neomatrix-web' for the generated one."
fi
