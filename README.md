# neomatrix — animated LED sign for the Adafruit RGB Matrix HAT

A web-controlled LED sign for a Raspberry Pi Zero W with an
Adafruit RGB Matrix HAT (with RTC) driving a 32×64 RGB LED panel.
You manage a playlist of items from a browser; the panel cycles through
them. Supported item kinds:

- **Marquee** — scrolling text, configurable color, speed, background.
- **GIF** — upload a `.gif`, auto-resized to 32×64, looped for N seconds.
- **Clock** — `HH:MM` from system time (seeded from the HAT's RTC at boot).
- **Static** — non-scrolling text or icon, optional blinking.

## How it's structured

Two systemd services share a SQLite database under `/var/lib/neomatrix/`:

```
browser ─► neomatrix-web (Flask, user 'neomatrix') ─► sqlite + gifs/
                                                          │
                                              poll 250 ms │
                                                          ▼
                                            neomatrix-displayd (root)
                                            ─► HAT ─► 32×64 panel
```

The renderer doesn't read HTTP. The web service writes to SQLite and bumps a
`playlist_updated_at` timestamp; the daemon notices, reloads, and starts
displaying within ~250 ms. Splitting also keeps the timing-sensitive matrix
driver isolated from request spikes — important on the single-core Pi Zero W.

## Hardware checklist

- Raspberry Pi Zero W (or 2 W) with Raspberry Pi OS Lite (Bookworm or newer).
- Adafruit RGB Matrix HAT + RTC (with the DS1307 chip seated and a coin cell installed).
- 32×64 HUB75 RGB LED panel connected to the HAT.
- 5 V power supply rated for the panel (a 32×64 HUB75 panel typically wants ~3–4 A at full white).
- (Optional) GPIO4 ↔ GPIO18 jumper soldered for "Quality" PWM mode. If you have
  it, set `NEOMATRIX_HARDWARE_MAPPING=adafruit-hat-pwm`.

## First-time install on the Pi

```bash
sudo apt install -y git
git clone <this-repo-url> /home/pi/ltv-neomatrix-sign
cd /home/pi/ltv-neomatrix-sign
sudo bash deploy/install.sh
```

The installer is idempotent. It will:

1. Install build deps and the project.
2. Disable on-board audio (the matrix lib and Pi audio fight over the same
   hardware timer; you must blacklist `snd_bcm2835`).
3. Enable the `i2c-rtc,ds1307` overlay so the RTC seeds the system clock at
   boot. `fake-hwclock` is removed if present.
4. Build hzeller's `rpi-rgb-led-matrix` Python bindings into `/opt/neomatrix/venv`.
5. Create a `neomatrix` system user and `/var/lib/neomatrix/`.
6. Install the two systemd units and start them.

If config.txt was edited, reboot once: `sudo reboot`.

After reboot, the dashboard is at `http://<pi-ip>:8080/`. The initial password
is generated and printed to the journal — fetch it with:

```bash
journalctl -u neomatrix-web | grep -i "initial password"
```

To preset a password instead, before running the installer:

```bash
sudo sh -c 'echo NEOMATRIX_INITIAL_PASSWORD=changeme >> /etc/default/neomatrix'
```

…or just change it from the dashboard once you're in (the JS doesn't have a
password-change form yet, but you can `POST /api/settings {"password": "..."}`).

## Local development on macOS / Linux without a Pi

You can iterate on renderers without any hardware. The display daemon has a
`--no-hardware` mode that uses an in-memory PIL surface, and there's a
preview script that renders frames to PNG/GIF:

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt -e .

python scripts/preview_local.py marquee --text "HELLO PI" --out /tmp/m.png
python scripts/preview_local.py marquee --text "HELLO" --frames 60 --out /tmp/m.gif
python scripts/preview_local.py clock --out /tmp/c.png
python scripts/preview_local.py static --text "OPEN" --out /tmp/s.png
python scripts/preview_local.py gif --gif-path ./demo.gif --frames 30 --out /tmp/g.gif

# Run the full stack with a stub display:
NEOMATRIX_STATE_DIR=/tmp/neomatrix neomatrix-displayd --no-hardware &
NEOMATRIX_STATE_DIR=/tmp/neomatrix NEOMATRIX_INITIAL_PASSWORD=devpw neomatrix-web
# open http://localhost:8080 — log in with 'devpw'
```

## Troubleshooting

- **Panel flickers under HTTP load.** The `Nice=10` already on `neomatrix-web`
  yields CPU to the renderer. If still flickering, raise `NEOMATRIX_GPIO_SLOWDOWN`
  to 2 in `/etc/default/neomatrix`.
- **Panel is dim or shows ghosting.** Increase `NEOMATRIX_GPIO_SLOWDOWN` to 2 or 3.
- **Clock is way off after a reboot with no Wi-Fi.** The DS1307 isn't reading.
  Check `i2cdetect -y 1` shows a device at `0x68`, the coin cell is good, and
  `dtoverlay=i2c-rtc,ds1307` is in `/boot/firmware/config.txt`. After fixing,
  set the time once with Wi-Fi on, then `sudo hwclock -w` to write to the RTC.
- **Audio does not work after install.** That's expected — the matrix HAT
  conflicts with on-board audio and we disable it. Use a USB DAC if you need
  sound on the same Pi.
- **`/dev/mem`-related errors at startup.** The displayd unit must run as root.
  The `drop_privileges` flag in the matrix lib hands ownership over to the
  `neomatrix` user after init, so you still get the security benefit.

## File map

```
src/neomatrix/
  config.py            env-driven configuration
  db.py                sqlite helpers + schema
  models.py            Item dataclass + payload validation
  storage.py           GIF upload/save/gc
  font.py              embedded 5x7 pixel font (no external assets needed)
  displayd/
    __main__.py        entrypoint
    runner.py          main render loop, polls DB for changes
    matrix.py          hardware vs stub Surface
    renderers/         marquee, gif, clock, static
  web/
    __main__.py        runs Werkzeug make_server
    app.py             Flask factory
    auth.py            shared-password (PBKDF2)
    routes_api.py      /api/*
    routes_ui.py       /, /login, /logout
    templates/         base.html, dashboard.html, login.html
    static/            app.js, style.css
deploy/
  neomatrix-displayd.service
  neomatrix-web.service
  neomatrix.env        copied to /etc/default/neomatrix
  install.sh           idempotent installer
scripts/
  preview_local.py     render frames to PNG/GIF without hardware
```

## Updating later

```bash
cd /home/pi/ltv-neomatrix-sign
git pull
sudo systemctl restart neomatrix-displayd neomatrix-web
```

If `requirements.txt` changed, also run `sudo /opt/neomatrix/venv/bin/pip install -r requirements.txt`.

## Scope (intentional)

There is no HTTPS, no multi-panel chaining, and no per-user accounts.
Single password + LAN access is the intended threat model. Don't expose this
to the public internet without a reverse proxy in front of it.
