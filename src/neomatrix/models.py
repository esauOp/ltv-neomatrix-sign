from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any


VALID_KINDS = {"marquee", "gif", "clock", "static"}


def _hex_color(v: Any, default: str = "#ffffff") -> str:
    if not isinstance(v, str):
        return default
    s = v.strip()
    if len(s) == 7 and s.startswith("#") and all(c in "0123456789abcdefABCDEF" for c in s[1:]):
        return s.lower()
    return default


@dataclass
class Item:
    id: int | None
    position: int
    kind: str
    duration_ms: int
    config: dict
    enabled: bool = True

    @staticmethod
    def from_row(row) -> "Item":
        return Item(
            id=row["id"],
            position=row["position"],
            kind=row["kind"],
            duration_ms=row["duration_ms"],
            config=json.loads(row["config_json"]),
            enabled=bool(row["enabled"]),
        )

    def to_api(self) -> dict:
        return {
            "id": self.id,
            "position": self.position,
            "kind": self.kind,
            "duration_ms": self.duration_ms,
            "config": self.config,
            "enabled": self.enabled,
        }


def validate_item_payload(payload: dict) -> tuple[str, int, dict, bool]:
    """Validate a request payload. Raises ValueError on bad input.

    Returns (kind, duration_ms, normalized_config, enabled).
    """
    if not isinstance(payload, dict):
        raise ValueError("payload must be an object")

    kind = payload.get("kind")
    if kind not in VALID_KINDS:
        raise ValueError(f"kind must be one of {sorted(VALID_KINDS)}")

    duration_ms = payload.get("duration_ms", 5000)
    if not isinstance(duration_ms, int) or duration_ms < 200 or duration_ms > 600_000:
        raise ValueError("duration_ms must be an int between 200 and 600000")

    enabled = bool(payload.get("enabled", True))

    raw_cfg = payload.get("config") or {}
    if not isinstance(raw_cfg, dict):
        raise ValueError("config must be an object")

    cfg = _normalize_config(kind, raw_cfg)
    return kind, duration_ms, cfg, enabled


def _scale(cfg: dict, default: int = 2) -> int:
    s = cfg.get("scale", default)
    if not isinstance(s, int) or s < 1 or s > 4:
        raise ValueError("scale must be int 1..4")
    return s


def _normalize_config(kind: str, cfg: dict) -> dict:
    if kind == "marquee":
        text = str(cfg.get("text", ""))[:200]
        if not text:
            raise ValueError("marquee.text required")
        speed = cfg.get("speed_px_per_s", 18)
        if not isinstance(speed, (int, float)) or speed <= 0 or speed > 200:
            raise ValueError("speed_px_per_s must be 0<x<=200")
        return {
            "text": text,
            "color": _hex_color(cfg.get("color"), "#ff8800"),
            "bg": _hex_color(cfg.get("bg"), "#000000"),
            "speed_px_per_s": float(speed),
            "font": str(cfg.get("font", "6x10")),
            "scale": _scale(cfg, 2),
        }
    if kind == "gif":
        path = cfg.get("gif_path")
        if not isinstance(path, str) or not path.startswith("gifs/"):
            raise ValueError("gif.gif_path required (gifs/<name>.gif)")
        fps = cfg.get("fps_cap", 15)
        if not isinstance(fps, int) or fps < 1 or fps > 30:
            raise ValueError("fps_cap 1..30")
        return {
            "gif_path": path,
            "loop": bool(cfg.get("loop", True)),
            "fps_cap": fps,
        }
    if kind == "clock":
        fmt = cfg.get("format", "HH:MM")
        if fmt not in ("HH:MM", "HH:MM:SS", "hh:MM"):
            raise ValueError("clock.format unsupported")
        return {
            "format": fmt,
            "color": _hex_color(cfg.get("color"), "#00ffaa"),
            "blink_colon": bool(cfg.get("blink_colon", True)),
            "font": str(cfg.get("font", "6x10")),
            "scale": _scale(cfg, 2),
        }
    if kind == "static":
        text = str(cfg.get("text", ""))[:64]
        if not text:
            raise ValueError("static.text required")
        align = cfg.get("align", "center")
        if align not in ("left", "center", "right"):
            raise ValueError("align must be left|center|right")
        return {
            "text": text,
            "color": _hex_color(cfg.get("color"), "#ff0000"),
            "bg": _hex_color(cfg.get("bg"), "#000000"),
            "align": align,
            "blink": bool(cfg.get("blink", False)),
            "font": str(cfg.get("font", "6x10")),
            "scale": _scale(cfg, 2),
        }
    raise ValueError(f"unknown kind {kind}")
