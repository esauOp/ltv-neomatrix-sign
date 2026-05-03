from __future__ import annotations

import hashlib
import json
import sqlite3
from io import BytesIO
from pathlib import Path

from PIL import Image

MAX_GIF_BYTES = 1_000_000  # 1 MB; the panel is tiny


def save_gif(gifs_dir: Path, file_bytes: bytes, original_name: str) -> str:
    if len(file_bytes) > MAX_GIF_BYTES:
        raise ValueError(f"gif too large ({len(file_bytes)} > {MAX_GIF_BYTES} bytes)")

    try:
        with Image.open(BytesIO(file_bytes)) as im:
            if im.format != "GIF":
                raise ValueError("file is not a GIF")
            im.seek(0)
    except Exception as exc:
        raise ValueError(f"invalid gif: {exc}") from exc

    digest = hashlib.sha1(file_bytes).hexdigest()[:16]
    suffix = ".gif"
    name = f"{digest}{suffix}"
    gifs_dir.mkdir(parents=True, exist_ok=True)
    target = gifs_dir / name
    if not target.exists():
        target.write_bytes(file_bytes)
    return f"gifs/{name}"


def resolve_gif(gifs_dir: Path, gif_path: str) -> Path:
    if not gif_path.startswith("gifs/"):
        raise ValueError("gif_path must start with gifs/")
    name = gif_path[len("gifs/") :]
    if "/" in name or "\\" in name or ".." in name:
        raise ValueError("invalid gif name")
    p = (gifs_dir / name).resolve()
    if not str(p).startswith(str(gifs_dir.resolve())):
        raise ValueError("path escape")
    if not p.exists():
        raise FileNotFoundError(p)
    return p


def gc_unreferenced(conn: sqlite3.Connection, gifs_dir: Path) -> int:
    """Delete GIFs no playlist item references. Returns count removed."""
    if not gifs_dir.exists():
        return 0
    referenced: set[str] = set()
    for row in conn.execute(
        "SELECT config_json FROM playlist WHERE kind='gif'"
    ).fetchall():
        try:
            cfg = json.loads(row["config_json"])
        except ValueError:
            continue
        p = cfg.get("gif_path")
        if isinstance(p, str) and p.startswith("gifs/"):
            referenced.add(p[len("gifs/") :])

    removed = 0
    for f in gifs_dir.iterdir():
        if f.is_file() and f.suffix.lower() == ".gif" and f.name not in referenced:
            try:
                f.unlink()
                removed += 1
            except OSError:
                pass
    return removed
