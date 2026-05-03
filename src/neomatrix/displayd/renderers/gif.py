from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageSequence

from neomatrix.models import Item
from neomatrix.storage import resolve_gif


class GifRenderer:
    def __init__(self, item: Item, width: int, height: int, gifs_dir: Path) -> None:
        self.item = item
        self.width = width
        self.height = height
        self._frames: list[Image.Image] = []
        self._delays_ms: list[int] = []
        self._idx = 0
        self._acc_ms = 0
        self._load(gifs_dir)

    def _load(self, gifs_dir: Path) -> None:
        cfg = self.item.config
        path = resolve_gif(gifs_dir, cfg["gif_path"])
        fps_cap = int(cfg.get("fps_cap", 15))
        min_delay_ms = max(1000 // max(fps_cap, 1), 33)

        with Image.open(path) as src:
            for frame in ImageSequence.Iterator(src):
                resized = frame.convert("RGBA").resize(
                    (self.width, self.height), Image.NEAREST
                )
                rgb = Image.new("RGB", (self.width, self.height), (0, 0, 0))
                rgb.paste(resized, (0, 0), resized)
                self._frames.append(rgb)
                d = int(frame.info.get("duration", 100))
                self._delays_ms.append(max(d, min_delay_ms))

        if not self._frames:
            blank = Image.new("RGB", (self.width, self.height), (0, 0, 0))
            self._frames = [blank]
            self._delays_ms = [1000]

    def reset(self) -> None:
        self._idx = 0
        self._acc_ms = 0

    def tick(self, dt_ms: int) -> Image.Image:
        self._acc_ms += dt_ms
        # Advance through as many frames as elapsed time covers (in case we
        # were starved by the OS), but never spin forever on a 1-frame GIF.
        guard = 0
        while self._acc_ms >= self._delays_ms[self._idx] and guard < len(self._frames) * 2:
            self._acc_ms -= self._delays_ms[self._idx]
            self._idx = (self._idx + 1) % len(self._frames)
            guard += 1
        return self._frames[self._idx]
