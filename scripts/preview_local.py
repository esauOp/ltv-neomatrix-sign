#!/usr/bin/env python3
"""Render a single frame (or a short animation) to PNG/GIF without hardware.

Useful on macOS while iterating on renderers — no Pi needed.

Examples:
    python scripts/preview_local.py marquee --text "HELLO PI" --out /tmp/m.png
    python scripts/preview_local.py clock --out /tmp/c.png
    python scripts/preview_local.py gif --gif-path ./some.gif --out /tmp/g.gif --frames 30
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from neomatrix.displayd.renderers.clock import ClockRenderer  # noqa: E402
from neomatrix.displayd.renderers.gif import GifRenderer  # noqa: E402
from neomatrix.displayd.renderers.marquee import MarqueeRenderer  # noqa: E402
from neomatrix.displayd.renderers.static import StaticRenderer  # noqa: E402
from neomatrix.models import Item  # noqa: E402


def make_renderer(args, gifs_dir: Path):
    if args.kind == "marquee":
        item = Item(
            id=None, position=0, kind="marquee", duration_ms=10_000,
            config={
                "text": args.text,
                "color": args.color,
                "bg": args.bg,
                "speed_px_per_s": args.speed,
                "font": "6x10",
            },
        )
        return MarqueeRenderer(item, args.cols, args.rows)
    if args.kind == "static":
        item = Item(
            id=None, position=0, kind="static", duration_ms=10_000,
            config={
                "text": args.text,
                "color": args.color,
                "bg": args.bg,
                "align": "center",
                "blink": False,
                "font": "6x10",
            },
        )
        return StaticRenderer(item, args.cols, args.rows)
    if args.kind == "clock":
        item = Item(
            id=None, position=0, kind="clock", duration_ms=10_000,
            config={"format": "HH:MM", "color": args.color, "blink_colon": True, "font": "6x10"},
        )
        return ClockRenderer(item, args.cols, args.rows)
    if args.kind == "gif":
        item = Item(
            id=None, position=0, kind="gif", duration_ms=10_000,
            config={"gif_path": "gifs/" + Path(args.gif_path).name, "loop": True, "fps_cap": 15},
        )
        # Copy the GIF into a temp gifs/ dir so resolve_gif works
        gifs_dir.mkdir(parents=True, exist_ok=True)
        target = gifs_dir / Path(args.gif_path).name
        target.write_bytes(Path(args.gif_path).read_bytes())
        return GifRenderer(item, args.cols, args.rows, gifs_dir)
    raise SystemExit(f"unknown kind: {args.kind}")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("kind", choices=["marquee", "clock", "static", "gif"])
    p.add_argument("--text", default="HELLO")
    p.add_argument("--color", default="#ff8800")
    p.add_argument("--bg", default="#000000")
    p.add_argument("--speed", type=float, default=18)
    p.add_argument("--gif-path")
    p.add_argument("--cols", type=int, default=32)
    p.add_argument("--rows", type=int, default=16)
    p.add_argument("--frames", type=int, default=1, help=">1 -> save as animated GIF")
    p.add_argument("--frame-ms", type=int, default=50)
    p.add_argument("--scale", type=int, default=10, help="upscale factor for output")
    p.add_argument("--out", default="/tmp/neomatrix-preview.png")
    args = p.parse_args(argv)

    if args.kind == "gif" and not args.gif_path:
        raise SystemExit("--gif-path required for kind=gif")

    with tempfile.TemporaryDirectory() as td:
        renderer = make_renderer(args, Path(td) / "gifs")
        frames: list[Image.Image] = []
        for _ in range(max(1, args.frames)):
            f = renderer.tick(args.frame_ms)
            if args.scale != 1:
                f = f.resize(
                    (f.width * args.scale, f.height * args.scale), Image.NEAREST
                )
            frames.append(f.convert("RGB"))

        out = Path(args.out)
        if len(frames) == 1:
            frames[0].save(out)
        else:
            frames[0].save(
                out,
                save_all=True,
                append_images=frames[1:],
                duration=args.frame_ms,
                loop=0,
            )
        print(f"wrote {out} ({len(frames)} frame(s))")
    return 0


if __name__ == "__main__":
    sys.exit(main())
