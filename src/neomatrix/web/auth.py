from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from functools import wraps

from flask import jsonify, redirect, request, session, url_for

from neomatrix import db as dbmod
from neomatrix.config import Config

_PBKDF2_ITERS = 200_000
_PBKDF2_ALG = "sha256"
_DEFAULT_PASSWORD_ENV = "NEOMATRIX_INITIAL_PASSWORD"


def _hash_password(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac(
        _PBKDF2_ALG, password.encode("utf-8"), salt, _PBKDF2_ITERS
    )


def encode(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = _hash_password(password, salt)
    return f"pbkdf2_{_PBKDF2_ALG}${_PBKDF2_ITERS}${salt.hex()}${digest.hex()}"


def verify(password: str, encoded: str) -> bool:
    try:
        scheme, iters_s, salt_hex, digest_hex = encoded.split("$", 3)
        if not scheme.startswith("pbkdf2_"):
            return False
        iters = int(iters_s)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
    except (ValueError, AttributeError):
        return False
    candidate = hashlib.pbkdf2_hmac(
        scheme.split("_", 1)[1], password.encode("utf-8"), salt, iters
    )
    return hmac.compare_digest(candidate, expected)


def ensure_initial_password(cfg: Config) -> None:
    """If no password is set yet, seed one from $NEOMATRIX_INITIAL_PASSWORD or
    a random fallback printed to stdout. Idempotent."""
    conn = dbmod.connect(cfg.db_path)
    dbmod.init_schema(conn)
    if dbmod.get_setting(conn, "password_hash"):
        return

    initial = os.environ.get(_DEFAULT_PASSWORD_ENV)
    if not initial:
        initial = secrets.token_urlsafe(12)
        print(
            f"[neomatrix-web] No password set. Generated initial password: {initial}",
            flush=True,
        )
    dbmod.set_setting(conn, "password_hash", encode(initial))


def check_password(cfg: Config, password: str) -> bool:
    conn = dbmod.connect(cfg.db_path)
    encoded = dbmod.get_setting(conn, "password_hash")
    if not encoded:
        return False
    return verify(password, encoded)


def set_password(cfg: Config, password: str) -> None:
    if len(password) < 6:
        raise ValueError("password must be at least 6 characters")
    conn = dbmod.connect(cfg.db_path)
    dbmod.set_setting(conn, "password_hash", encode(password))


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not session.get("auth"):
            if request.path.startswith("/api/"):
                return jsonify({"error": "unauthorized"}), 401
            return redirect(url_for("ui.login", next=request.path))
        return view(*args, **kwargs)

    return wrapper
