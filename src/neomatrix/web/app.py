from __future__ import annotations

from datetime import timedelta

from flask import Flask

from neomatrix.config import Config
from neomatrix.web.auth import ensure_initial_password
from neomatrix.web.routes_api import api
from neomatrix.web.routes_ui import ui


def create_app(cfg: Config) -> Flask:
    app = Flask(
        __name__,
        template_folder="templates",
        static_folder="static",
        static_url_path="/static",
    )
    app.config["NEOMATRIX_CONFIG"] = cfg
    app.secret_key = cfg.secret_key
    app.config.update(
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        PERMANENT_SESSION_LIFETIME=timedelta(days=30),
        MAX_CONTENT_LENGTH=2 * 1024 * 1024,  # 2 MB cap for GIF uploads
    )

    ensure_initial_password(cfg)

    app.register_blueprint(ui)
    app.register_blueprint(api)
    return app
