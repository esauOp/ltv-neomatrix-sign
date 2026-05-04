from __future__ import annotations

from PIL import Image

from neomatrix import font
from neomatrix.models import Item


class StaticRenderer:
    def __init__(self, item: Item, width: int, height: int) -> None:
        self.item = item
        self.width = width
        self.height = height
        cfg = item.config
        self.color = font.hex_to_rgb(cfg["color"])
        self.bg = font.hex_to_rgb(cfg["bg"])
        self.blink = bool(cfg.get("blink", False))
        self.align = cfg.get("align", "center")
        scale = int(cfg.get("scale", 2))

        text_img = font.render_text(cfg["text"], self.color)
        if scale > 1:
            text_img = text_img.resize(
                (text_img.width * scale, text_img.height * scale), Image.NEAREST
            )
        self._text_img = text_img
        self._t_ms = 0

    def reset(self) -> None:
        self._t_ms = 0

    def tick(self, dt_ms: int) -> Image.Image:
        self._t_ms += dt_ms
        out = Image.new("RGB", (self.width, self.height), self.bg)
        if self.blink and (self._t_ms // 500) % 2 == 1:
            return out

        tw = self._text_img.width
        if self.align == "left":
            x = 0
        elif self.align == "right":
            x = max(0, self.width - tw)
        else:
            x = max(0, (self.width - tw) // 2)
        y = max(0, (self.height - self._text_img.height) // 2)
        # If text is wider than the panel, just clip from the left.
        out.paste(self._text_img, (x, y), self._text_img)
        return out
