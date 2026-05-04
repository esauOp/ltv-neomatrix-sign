from __future__ import annotations

from datetime import datetime

from PIL import Image

from neomatrix import font
from neomatrix.models import Item


class ClockRenderer:
    def __init__(self, item: Item, width: int, height: int) -> None:
        self.item = item
        self.width = width
        self.height = height
        cfg = item.config
        self.fmt = cfg["format"]
        self.color = font.hex_to_rgb(cfg["color"])
        self.blink = bool(cfg.get("blink_colon", True))
        self.scale = int(cfg.get("scale", 2))
        self._t_ms = 0

    def reset(self) -> None:
        self._t_ms = 0

    def _format_now(self, hide_colon: bool) -> str:
        now = datetime.now()
        if self.fmt == "HH:MM":
            text = now.strftime("%H:%M")
        elif self.fmt == "HH:MM:SS":
            text = now.strftime("%H:%M:%S")
        elif self.fmt == "hh:MM":
            text = now.strftime("%I:%M").lstrip("0") or "12"
            if len(text) == 4:
                text = " " + text
        else:
            text = now.strftime("%H:%M")
        if hide_colon:
            text = text.replace(":", " ")
        return text

    def tick(self, dt_ms: int) -> Image.Image:
        self._t_ms += dt_ms
        hide_colon = self.blink and (self._t_ms // 500) % 2 == 1
        text = self._format_now(hide_colon)
        text_img = font.render_text(text, self.color)
        if self.scale > 1:
            text_img = text_img.resize(
                (text_img.width * self.scale, text_img.height * self.scale),
                Image.NEAREST,
            )
        out = Image.new("RGB", (self.width, self.height), (0, 0, 0))
        x = max(0, (self.width - text_img.width) // 2)
        y = max(0, (self.height - text_img.height) // 2)
        out.paste(text_img, (x, y), text_img)
        return out
