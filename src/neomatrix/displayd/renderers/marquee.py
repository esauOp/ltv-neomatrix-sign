from __future__ import annotations

from PIL import Image

from neomatrix import font
from neomatrix.models import Item


class MarqueeRenderer:
    def __init__(self, item: Item, width: int, height: int) -> None:
        self.item = item
        self.width = width
        self.height = height
        self._build()

    def _build(self) -> None:
        cfg = self.item.config
        self.color = font.hex_to_rgb(cfg["color"])
        self.bg = font.hex_to_rgb(cfg["bg"])
        self.speed = float(cfg["speed_px_per_s"])
        scale = int(cfg.get("scale", 2))

        text_img = font.render_text(cfg["text"], self.color)
        if scale > 1:
            text_img = text_img.resize(
                (text_img.width * scale, text_img.height * scale), Image.NEAREST
            )
        y_off = (self.height - text_img.height) // 2
        # The scrolling buffer must be at least the matrix width wide so we
        # always have something to draw, even for very short text.
        buf_w = max(text_img.width + self.width, self.width * 2)
        buf = Image.new("RGBA", (buf_w, self.height), self.bg + (255,))
        buf.paste(text_img, (self.width, max(0, y_off)), text_img)
        self._buffer = buf
        self._loop_w = text_img.width + self.width  # gap == screen width
        self._x_acc = 0.0  # subpixel x position
        self._x = 0  # integer scroll offset

    def reset(self) -> None:
        self._x_acc = 0.0
        self._x = 0

    def tick(self, dt_ms: int) -> Image.Image:
        self._x_acc += self.speed * (dt_ms / 1000.0)
        step = int(self._x_acc)
        if step:
            self._x = (self._x + step) % self._loop_w
            self._x_acc -= step

        out = Image.new("RGB", (self.width, self.height), self.bg)
        # Take a window of width=self.width starting at self._x. The buffer
        # already pads with one screen-width of background on the left, so
        # for x in [0, _loop_w) we always have valid pixels.
        slice_box = (self._x, 0, self._x + self.width, self.height)
        if slice_box[2] <= self._buffer.width:
            window = self._buffer.crop(slice_box)
        else:
            # Wrap: stitch [self._x:end] + [0:remaining]
            left = self._buffer.crop((self._x, 0, self._buffer.width, self.height))
            right_w = self.width - left.width
            right = self._buffer.crop((0, 0, right_w, self.height))
            window = Image.new("RGBA", (self.width, self.height))
            window.paste(left, (0, 0))
            window.paste(right, (left.width, 0))
        out.paste(window.convert("RGB"))
        return out
