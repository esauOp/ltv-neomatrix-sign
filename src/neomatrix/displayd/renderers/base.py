from __future__ import annotations

from typing import Protocol

from PIL import Image

from neomatrix.models import Item


class Renderer(Protocol):
    item: Item
    width: int
    height: int

    def tick(self, dt_ms: int) -> Image.Image: ...
    def reset(self) -> None: ...
