from __future__ import annotations

import logging
import sqlite3
import time
from pathlib import Path

from PIL import Image

from neomatrix.config import Config
from neomatrix.db import (
    connect,
    current_playlist_version,
    get_setting,
    init_schema,
)
from neomatrix.displayd.matrix import Surface
from neomatrix.displayd.renderers.clock import ClockRenderer
from neomatrix.displayd.renderers.gif import GifRenderer
from neomatrix.displayd.renderers.marquee import MarqueeRenderer
from neomatrix.displayd.renderers.static import StaticRenderer
from neomatrix.models import Item

log = logging.getLogger(__name__)

FRAME_INTERVAL_MS = 50  # 20 fps target — Pi Zero W can sustain this for our renderers


def _load_playlist(conn: sqlite3.Connection) -> list[Item]:
    rows = conn.execute(
        "SELECT id, position, kind, duration_ms, config_json, enabled "
        "FROM playlist WHERE enabled=1 ORDER BY position ASC, id ASC"
    ).fetchall()
    return [Item.from_row(r) for r in rows]


def _make_renderer(item: Item, width: int, height: int, gifs_dir: Path):
    if item.kind == "marquee":
        return MarqueeRenderer(item, width, height)
    if item.kind == "gif":
        return GifRenderer(item, width, height, gifs_dir)
    if item.kind == "clock":
        return ClockRenderer(item, width, height)
    if item.kind == "static":
        return StaticRenderer(item, width, height)
    raise ValueError(f"unknown kind {item.kind}")


def _placeholder(width: int, height: int) -> Image.Image:
    """Shown when the playlist is empty — a dim crosshair so the user knows the
    daemon is alive but has no content to display."""
    img = Image.new("RGB", (width, height), (0, 0, 0))
    px = img.load()
    cy, cx = height // 2, width // 2
    for x in range(width):
        px[x, cy] = (20, 20, 20)
    for y in range(height):
        px[cx, y] = (20, 20, 20)
    return img


class Runner:
    def __init__(self, cfg: Config, surface: Surface) -> None:
        self.cfg = cfg
        self.surface = surface
        self.width = surface.width
        self.height = surface.height
        self.conn = connect(cfg.db_path)
        init_schema(self.conn)

        self.playlist: list[Item] = []
        self.version: int = -1
        self.cur_idx: int = 0
        self.cur_renderer = None
        self.cur_elapsed_ms: int = 0

    def _maybe_reload(self) -> None:
        v = current_playlist_version(self.conn)
        if v == self.version:
            return
        log.info("playlist changed (v=%s) -> reloading", v)
        self.playlist = _load_playlist(self.conn)
        self.version = v
        self.cur_idx = 0
        self.cur_renderer = None
        self.cur_elapsed_ms = 0

    def _ensure_renderer(self) -> None:
        if self.cur_renderer is not None:
            return
        if not self.playlist:
            return
        item = self.playlist[self.cur_idx % len(self.playlist)]
        try:
            self.cur_renderer = _make_renderer(
                item, self.width, self.height, self.cfg.gifs_dir
            )
        except Exception:
            log.exception("renderer init failed for item id=%s kind=%s; skipping",
                          item.id, item.kind)
            self.cur_idx = (self.cur_idx + 1) % max(len(self.playlist), 1)
            self.cur_elapsed_ms = 0

    def _advance_if_needed(self, dt_ms: int) -> None:
        if not self.playlist:
            return
        self.cur_elapsed_ms += dt_ms
        item = self.playlist[self.cur_idx % len(self.playlist)]
        if self.cur_elapsed_ms >= item.duration_ms:
            self.cur_idx = (self.cur_idx + 1) % len(self.playlist)
            self.cur_renderer = None
            self.cur_elapsed_ms = 0

    def step(self, dt_ms: int) -> None:
        self._maybe_reload()
        self._ensure_renderer()

        if self.cur_renderer is None:
            self.surface.present(_placeholder(self.width, self.height))
            return

        try:
            frame = self.cur_renderer.tick(dt_ms)
        except Exception:
            log.exception("renderer tick failed; advancing")
            self.cur_renderer = None
            self.cur_idx = (self.cur_idx + 1) % max(len(self.playlist), 1)
            self.cur_elapsed_ms = 0
            return

        # Optional brightness scaling (0..100). Cheap on Pi Zero — only do it
        # when set and != 100, since each call walks all pixels.
        try:
            b_str = get_setting(self.conn, "brightness", "100")
            b = max(0, min(100, int(b_str))) if b_str else 100
        except (TypeError, ValueError):
            b = 100
        if b != 100:
            frame = _scale_brightness(frame, b)

        self.surface.present(frame)
        self._advance_if_needed(dt_ms)

    def run(self) -> None:
        log.info("displayd runner starting (%sx%s)", self.width, self.height)
        next_tick = time.monotonic()
        last = next_tick
        try:
            while True:
                now = time.monotonic()
                dt_ms = max(1, int((now - last) * 1000))
                last = now
                self.step(dt_ms)

                next_tick += FRAME_INTERVAL_MS / 1000.0
                sleep_for = next_tick - time.monotonic()
                if sleep_for > 0:
                    time.sleep(sleep_for)
                else:
                    # We fell behind; resync so we don't burn CPU catching up.
                    next_tick = time.monotonic()
        except KeyboardInterrupt:
            log.info("interrupted")


def _scale_brightness(frame: Image.Image, pct: int) -> Image.Image:
    if pct >= 100:
        return frame
    if pct <= 0:
        return Image.new("RGB", frame.size, (0, 0, 0))
    factor = pct / 100.0
    return frame.point(lambda v: int(v * factor))
