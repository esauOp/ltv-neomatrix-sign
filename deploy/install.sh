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

log "Cloning hzeller rpi-rgb-led-matrix and pinning to pre-RP1 commit"
# The upstream `main` (commit d110602+, 2026-04-25) added a Pi 5 RP1 backend
# whose lib/rp1/rp1_rio_backend.cc uses C++ atomics that GCC lowers to
# `dmb ishst` — an ARMv7-only memory barrier. Pi Zero W's ARM1176 is ARMv6
# and cannot execute that instruction. Upstream provides no toggle to skip
# the RP1 backend, so we pin to the parent commit which has the same modern
# scikit-build-core/CMake layout but no RP1 code.
RGB_LIB_COMMIT=e947417fff9042b3ea173542be09490acab069f7

if [[ ! -d "$RGB_LIB_DIR" ]]; then
  git clone https://github.com/hzeller/rpi-rgb-led-matrix.git "$RGB_LIB_DIR"
fi
(
  cd "$RGB_LIB_DIR"
  if [[ "$(git rev-parse HEAD 2>/dev/null)" != "$RGB_LIB_COMMIT" ]]; then
    # Convert shallow clone to a full one if needed, then check out the pin.
    git fetch --unshallow 2>/dev/null || git fetch origin
    git checkout "$RGB_LIB_COMMIT"
  fi
)

log "Creating venv at $VENV"
install -d -m 0755 /opt/neomatrix
python3 -m venv --system-site-packages "$VENV"
"$VENV/bin/pip" install --upgrade pip wheel

if "$VENV/bin/pip" show rgbmatrix >/dev/null 2>&1; then
  log "Matrix Python binding already installed — skipping (run 'pip uninstall rgbmatrix' to force rebuild)"
else
  log "Installing matrix Python binding into venv (this will take ~15 min on Pi Zero W)"
  (
    # The pinned commit uses scikit-build-core + CMake; pip auto-installs
    # scikit-build-core, cython, and cmake into an isolated build env.
    # We disable LTO/IPO because GCC's LTO output hits the same ARMv7 atomic
    # codegen issue on the remaining files.
    cd "$RGB_LIB_DIR"
    "$VENV/bin/pip" install \
      --config-settings=cmake.define.CMAKE_INTERPROCEDURAL_OPTIMIZATION=OFF \
      --config-settings=cmake.define.CMAKE_C_FLAGS="-O2 -fno-lto" \
      --config-settings=cmake.define.CMAKE_CXX_FLAGS="-O2 -fno-lto" \
      .
  )
fi

log "Installing neomatrix into venv (from $REPO_DIR)"
# Non-editable install: files are copied into the venv's site-packages so the
# unprivileged `neomatrix` system user can read them. An editable install would
# create a .pth pointing at $REPO_DIR, which is typically under /home/<user>/
# and on Bookworm has mode 0700 — unreadable by other system users.
# Side effect: after editing source files, you must re-run this installer (or
# `pip install $REPO_DIR`) for changes to take effect.
"$VENV/bin/pip" install --force-reinstall --no-deps "$REPO_DIR"
"$VENV/bin/pip" install -r "$REPO_DIR/requirements.txt"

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
