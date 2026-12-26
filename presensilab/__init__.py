"""Local terminal API. The static GitHub Pages demo remains independent."""

import os
import secrets
import sqlite3
from datetime import UTC, datetime
from hmac import compare_digest
from pathlib import Path

from flask import Flask, request

from .attendance import check_in, initialize
from .portal import close_connection, portal
from .recognition import DisabledRecognizer, Recognizer, Rejection


def create_app(config=None, *, recognizer: Recognizer | None = None, clock=None):
    app = Flask(__name__)
    app.config.from_mapping(
        DATABASE=Path(app.instance_path) / "terminal.sqlite3",
        TERMINAL_TOKEN=os.environ.get("PRESENSILAB_TERMINAL_TOKEN"),
        MAX_CONTENT_LENGTH=1024,
        SECRET_KEY=os.environ.get("PRESENSILAB_SECRET_KEY") or secrets.token_hex(32),
        SESSION_COOKIE_NAME="presensilab",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("PRESENSILAB_HTTPS") == "1",
        SESSION_SECONDS=8 * 3600,
    )
    if config:
        app.config.update(config)
    database = Path(app.config["DATABASE"])
    initialize(database)
    app.register_blueprint(portal)
    app.teardown_appcontext(close_connection)
    engine = recognizer if recognizer is not None else DisabledRecognizer()
    now = clock or (lambda: datetime.now(UTC))

    @app.get("/health")
    def health():
        return {
            "api": "ok",
            "recognition": "disabled"
            if isinstance(engine, DisabledRecognizer)
            else "configured",
        }

    @app.post("/api/v1/terminal/scans")
    def scan():
        token = app.config["TERMINAL_TOKEN"]
        if not token:
            return {"result": "unavailable"}, 503
        expected = f"Bearer {token}".encode()
        if not compare_digest(
            request.headers.get("Authorization", "").encode(), expected
        ):
            return {"result": "unauthorized"}, 401
        if request.args or request.get_data():
            return {"result": "unexpected_input"}, 400
        try:
            identity = engine.identify()
        except OSError:
            return {"result": "unavailable"}, 503
        if isinstance(identity, Rejection):
            return {
                "result": identity.value
            }, 503 if identity is Rejection.UNAVAILABLE else 422
        if not isinstance(identity, str) or not identity.strip():
            return {"result": "unavailable"}, 503
        try:
            result = check_in(database, identity, now())
        except sqlite3.OperationalError:
            app.logger.error("Attendance storage unavailable")
            return {"result": "unavailable"}, 503
        return {"result": result}, {
            "recorded": 201,
            "duplicate": 200,
            "ineligible": 422,
        }[result]

    return app
