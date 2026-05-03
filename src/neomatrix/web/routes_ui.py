from __future__ import annotations

from flask import (
    Blueprint,
    current_app,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from neomatrix.web.auth import check_password, login_required

ui = Blueprint("ui", __name__)


@ui.get("/")
@login_required
def dashboard():
    return render_template("dashboard.html")


@ui.get("/login")
def login():
    if session.get("auth"):
        return redirect(url_for("ui.dashboard"))
    return render_template("login.html", error=None)


@ui.post("/login")
def do_login():
    pw = request.form.get("password", "")
    cfg = current_app.config["NEOMATRIX_CONFIG"]
    if check_password(cfg, pw):
        session.clear()
        session["auth"] = True
        session.permanent = True
        nxt = request.args.get("next") or url_for("ui.dashboard")
        if not nxt.startswith("/"):
            nxt = url_for("ui.dashboard")
        return redirect(nxt)
    return render_template("login.html", error="Invalid password"), 401


@ui.get("/logout")
def logout():
    session.clear()
    return redirect(url_for("ui.login"))
