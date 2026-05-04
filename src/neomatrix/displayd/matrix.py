from __future__ import annotations

from typing import Protocol

from PIL import Image

from neomatrix.config import Config


class Surface(Protocol):
    """Anything we can blit a PIL.Image onto and then 'present'."""

    width: int
    height: int

    def present(self, image: Image.Image) -> None: ...


class HardwareSurface:
    """Wraps an hzeller RGBMatrix + double-buffered canvas."""

    def __init__(self, cfg: Config) -> None:
        # Imported lazily so dev machines without the binding can run other code.
        from rgbmatrix import RGBMatrix, RGBMatrixOptions  # type: ignore

        opts = RGBMatrixOptions()
        opts.rows = cfg.matrix_rows
        opts.cols = cfg.matrix_cols
        opts.chain_length = cfg.matrix_chain
        opts.parallel = cfg.matrix_parallel
        opts.hardware_mapping = cfg.hardware_mapping
        opts.gpio_slowdown = cfg.gpio_slowdown
        opts.multiplexing = cfg.multiplexing
        opts.row_address_type = cfg.row_addr_type
        if cfg.panel_type:
            opts.panel_type = cfg.panel_type
        if cfg.pixel_mapper:
            opts.pixel_mapper_config = cfg.pixel_mapper
        opts.drop_privileges = True
        opts.daemon = False  # we run under systemd
        opts.disable_hardware_pulsing = False

        self._matrix = RGBMatrix(options=opts)
        self._canvas = self._matrix.CreateFrameCanvas()
        self.width = self._canvas.width
        self.height = self._canvas.height

    def present(self, image: Image.Image) -> None:
        if image.size != (self.width, self.height):
            image = image.resize((self.width, self.height), Image.NEAREST)
        if image.mode != "RGB":
            image = image.convert("RGB")
        self._canvas.SetImage(image)
        self._canvas = self._matrix.SwapOnVSync(self._canvas)


class StubSurface:
    """In-memory surface used by preview_local.py and tests."""

    def __init__(self, width: int = 64, height: int = 32) -> None:
        self.width = width
        self.height = height
        self.last: Image.Image = Image.new("RGB", (width, height), (0, 0, 0))

    def present(self, image: Image.Image) -> None:
        if image.size != (self.width, self.height):
            image = image.resize((self.width, self.height), Image.NEAREST)
        self.last = image.convert("RGB").copy()


def make_surface(cfg: Config, hardware: bool) -> Surface:
    if hardware:
        return HardwareSurface(cfg)
    return StubSurface(cfg.matrix_cols, cfg.matrix_rows)
