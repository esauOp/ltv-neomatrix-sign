from __future__ import annotations

import json

from flask import Blueprint, current_app, jsonify, request, send_from_directory

from neomatrix import db as dbmod
from neomatrix import storage
from neomatrix.models import Item, validate_item_payload
from neomatrix.web.auth import login_required

api = Blueprint("api", __name__, url_prefix="/api")


def _conn():
    return dbmod.connect(current_app.config["NEOMATRIX_CONFIG"].db_path)


def _gifs_dir():
    return current_app.config["NEOMATRIX_CONFIG"].gifs_dir


@api.get("/state")
@login_required
def state():
    conn = _conn()
    items = [
        Item.from_row(r).to_api()
        for r in conn.execute(
            "SELECT id, position, kind, duration_ms, config_json, enabled "
            "FROM playlist ORDER BY position ASC, id ASC"
        )
    ]
    brightness = int(dbmod.get_setting(conn, "brightness", "100") or 100)
    return jsonify(
        {
            "version": dbmod.current_playlist_version(conn),
            "brightness": brightness,
            "items": items,
        }
    )


@api.get("/playlist")
@login_required
def get_playlist():
    conn = _conn()
    items = [
        Item.from_row(r).to_api()
        for r in conn.execute(
            "SELECT id, position, kind, duration_ms, config_json, enabled "
            "FROM playlist ORDER BY position ASC, id ASC"
        )
    ]
    return jsonify({"items": items})


@api.put("/playlist")
@login_required
def replace_playlist():
    """Replace the entire playlist atomically. Body: {"items": [...]}"""
    body = request.get_json(silent=True) or {}
    raw_items = body.get("items")
    if not isinstance(raw_items, list):
        return jsonify({"error": "items must be a list"}), 400

    normalized: list[tuple[str, int, dict, bool]] = []
    for raw in raw_items:
        try:
            normalized.append(validate_item_payload(raw))
        except ValueError as e:
            return jsonify({"error": str(e)}), 400

    conn = _conn()
    with dbmod.transaction(conn):
        conn.execute("DELETE FROM playlist")
        for pos, (kind, dur, cfg, enabled) in enumerate(normalized):
            conn.execute(
                "INSERT INTO playlist(position, kind, duration_ms, config_json, enabled) "
                "VALUES (?,?,?,?,?)",
                (pos, kind, dur, json.dumps(cfg), 1 if enabled else 0),
            )
        dbmod.bump_playlist_version(conn)

    storage.gc_unreferenced(conn, _gifs_dir())
    return get_playlist()


@api.post("/items")
@login_required
def append_item():
    try:
        kind, dur, cfg, enabled = validate_item_payload(request.get_json(silent=True) or {})
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    conn = _conn()
    with dbmod.transaction(conn):
        row = conn.execute(
            "SELECT COALESCE(MAX(position), -1) AS p FROM playlist"
        ).fetchone()
        pos = (row["p"] or -1) + 1
        cur = conn.execute(
            "INSERT INTO playlist(position, kind, duration_ms, config_json, enabled) "
            "VALUES (?,?,?,?,?)",
            (pos, kind, dur, json.dumps(cfg), 1 if enabled else 0),
        )
        new_id = cur.lastrowid
        dbmod.bump_playlist_version(conn)

    return jsonify({"id": new_id, "position": pos}), 201


@api.patch("/items/<int:item_id>")
@login_required
def update_item(item_id: int):
    body = request.get_json(silent=True) or {}
    conn = _conn()
    row = conn.execute("SELECT * FROM playlist WHERE id=?", (item_id,)).fetchone()
    if not row:
        return jsonify({"error": "not found"}), 404

    # Compose a full payload from existing values + patch, then re-validate.
    merged = {
        "kind": body.get("kind", row["kind"]),
        "duration_ms": body.get("duration_ms", row["duration_ms"]),
        "config": body.get("config", json.loads(row["config_json"])),
        "enabled": body.get("enabled", bool(row["enabled"])),
    }
    try:
        kind, dur, cfg, enabled = validate_item_payload(merged)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    new_pos = body.get("position", row["position"])
    if not isinstance(new_pos, int) or new_pos < 0:
        return jsonify({"error": "position must be non-negative int"}), 400

    with dbmod.transaction(conn):
        conn.execute(
            "UPDATE playlist SET kind=?, duration_ms=?, config_json=?, enabled=?, position=? "
            "WHERE id=?",
            (kind, dur, json.dumps(cfg), 1 if enabled else 0, new_pos, item_id),
        )
        dbmod.bump_playlist_version(conn)

    return jsonify({"ok": True})


@api.delete("/items/<int:item_id>")
@login_required
def delete_item(item_id: int):
    conn = _conn()
    with dbmod.transaction(conn):
        cur = conn.execute("DELETE FROM playlist WHERE id=?", (item_id,))
        if cur.rowcount == 0:
            return jsonify({"error": "not found"}), 404
        dbmod.bump_playlist_version(conn)
    storage.gc_unreferenced(conn, _gifs_dir())
    return jsonify({"ok": True})


@api.post("/uploads/gif")
@login_required
def upload_gif():
    f = request.files.get("file")
    if f is None:
        return jsonify({"error": "missing file"}), 400
    data = f.read()
    try:
        path = storage.save_gif(_gifs_dir(), data, f.filename or "upload.gif")
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    return jsonify({"gif_path": path}), 201


@api.get("/uploads/gif/<name>")
@login_required
def serve_gif(name: str):
    if "/" in name or "\\" in name or ".." in name:
        return jsonify({"error": "bad name"}), 400
    return send_from_directory(_gifs_dir(), name, mimetype="image/gif")


@api.post("/settings")
@login_required
def update_settings():
    body = request.get_json(silent=True) or {}
    conn = _conn()
    changed = False

    if "brightness" in body:
        b = body["brightness"]
        if not isinstance(b, int) or b < 0 or b > 100:
            return jsonify({"error": "brightness 0..100"}), 400
        with dbmod.transaction(conn):
            dbmod.set_setting(conn, "brightness", str(b))
            dbmod.bump_playlist_version(conn)
        changed = True

    if "password" in body:
        from neomatrix.web.auth import set_password

        try:
            set_password(current_app.config["NEOMATRIX_CONFIG"], body["password"])
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        changed = True

    if not changed:
        return jsonify({"error": "no recognized settings in body"}), 400
    return jsonify({"ok": True})
