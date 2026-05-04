from __future__ import annotations

import os
import secrets
from dataclasses import dataclass
from pathlib import Path


def _env(name: str, default: str) -> str:
    v = os.environ.get(name)
    return v if v not in (None, "") else default


def _env_int(name: str, default: int) -> int:
    return int(_env(name, str(default)))


@dataclass(frozen=True)
class Config:
    db_path: Path
    gifs_dir: Path
    secret_key: str
    web_host: str
    web_port: int
    matrix_rows: int
    matrix_cols: int
    matrix_chain: int
    matrix_parallel: int
    hardware_mapping: str
    gpio_slowdown: int
    multiplexing: int
    row_addr_type: int
    panel_type: str
    pixel_mapper: str
    drop_privileges_user: str
    poll_interval_ms: int
    fonts_dir: Path


def load() -> Config:
    base = Path(_env("NEOMATRIX_STATE_DIR", "/var/lib/neomatrix"))
    db_path = Path(_env("NEOMATRIX_DB", str(base / "db.sqlite3")))
    gifs_dir = Path(_env("NEOMATRIX_GIFS_DIR", str(base / "gifs")))

    secret_path = Path(_env("NEOMATRIX_SECRET_FILE", str(base / "secret.key")))
    secret_key = _load_or_create_secret(secret_path)

    fonts_dir = Path(
        _env(
            "NEOMATRIX_FONTS_DIR",
            str(Path(__file__).parent / "fonts"),
        )
    )

    return Config(
        db_path=db_path,
        gifs_dir=gifs_dir,
        secret_key=secret_key,
        web_host=_env("NEOMATRIX_WEB_HOST", "0.0.0.0"),
        web_port=_env_int("NEOMATRIX_WEB_PORT", 8080),
        matrix_rows=_env_int("NEOMATRIX_ROWS", 32),
        matrix_cols=_env_int("NEOMATRIX_COLS", 64),
        matrix_chain=_env_int("NEOMATRIX_CHAIN", 1),
        matrix_parallel=_env_int("NEOMATRIX_PARALLEL", 1),
        hardware_mapping=_env("NEOMATRIX_HARDWARE_MAPPING", "adafruit-hat"),
        gpio_slowdown=_env_int("NEOMATRIX_GPIO_SLOWDOWN", 1),
        multiplexing=_env_int("NEOMATRIX_MULTIPLEXING", 0),
        row_addr_type=_env_int("NEOMATRIX_ROW_ADDR_TYPE", 0),
        panel_type=_env("NEOMATRIX_PANEL_TYPE", ""),
        pixel_mapper=_env("NEOMATRIX_PIXEL_MAPPER", ""),
        drop_privileges_user=_env("NEOMATRIX_DROP_USER", "neomatrix"),
        poll_interval_ms=_env_int("NEOMATRIX_POLL_MS", 250),
        fonts_dir=fonts_dir,
    )


def _load_or_create_secret(path: Path) -> str:
    try:
        if path.exists():
            data = path.read_text(encoding="utf-8").strip()
            if data:
                return data
    except OSError:
        pass

    secret = secrets.token_hex(32)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(secret, encoding="utf-8")
        os.chmod(path, 0o600)
    except OSError:
        return os.environ.get("NEOMATRIX_SECRET", secret)
    return secret
