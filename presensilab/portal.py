"""Local account portal. Public registration never grants a staff role."""

import re
import secrets
import sqlite3
import time
from functools import wraps
from hashlib import sha256

import click
from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

portal = Blueprint("portal", __name__, cli_group=None)
USERNAME = re.compile(r"[a-z0-9_.-]{3,40}")
PARTICIPANT = re.compile(r"[A-Z0-9][A-Z0-9-]{1,31}")
DUMMY_HASH = generate_password_hash(secrets.token_urlsafe(32))


def connection():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_connection(error):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def digest(token):
    return sha256(token.encode()).hexdigest()


@portal.before_request
def load_user():
    request.max_content_length = 8192
    g.user = None
    if request.method == "POST":
        expected = session.get("csrf")
        if not expected or not secrets.compare_digest(
            expected.encode(), request.form.get("csrf", "").encode()
        ):
            abort(400, "Formulir kedaluwarsa. Muat ulang halaman.")
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe()
    if "sid" in session:
        g.user = (
            connection()
            .execute(
                """SELECT a.id, a.username, a.name, a.role, a.participant_id, a.verified_by,
                      p.status, p.reference_count
               FROM user_sessions s JOIN accounts a ON a.id = s.account_id
               LEFT JOIN participants p ON p.id = a.participant_id
               WHERE s.token_hash = ? AND s.expires_at > ?
                 AND (a.role != 'participant' OR p.status != 'inactive')""",
                (digest(session["sid"]), int(time.time())),
            )
            .fetchone()
        )
        if g.user is None:
            session.pop("sid")


@portal.after_request
def private_page(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


def require(*roles):
    def decorator(view):
        @wraps(view)
        def protected(*args, **kwargs):
            if g.user is None:
                return redirect(url_for("portal.login"), code=303)
            if g.user["role"] not in roles:
                abort(403)
            return view(*args, **kwargs)

        return protected

    return decorator


def valid_account(username, password):
    return USERNAME.fullmatch(username) and 12 <= len(password) <= 128


@portal.cli.command("create-staff")
@click.argument("role", type=click.Choice(["admin", "manager"]))
@click.argument("username")
@click.password_option(prompt="Kata sandi staf")
def create_staff(role, username, password):
    """Create an administrator or lab manager from the local console."""
    username = username.strip().lower()
    if not valid_account(username, password):
        raise click.ClickException(
            "Periksa username dan panjang kata sandi (12–128 karakter)."
        )
    db = connection()
    try:
        with db:
            db.execute(
                """INSERT INTO accounts (username, password_hash, role, name, registered_at)
                   VALUES (?, ?, ?, ?, ?)""",
                (
                    username,
                    generate_password_hash(password),
                    role,
                    username,
                    int(time.time()),
                ),
            )
    except sqlite3.IntegrityError as exc:
        raise click.ClickException("Username telah terdaftar.") from exc
    click.echo(f"Akun {role} dibuat untuk {username}.")


@portal.route("/daftar", methods=["GET", "POST"])
def register():
    if g.user:
        return redirect(url_for("portal.home"), code=303)
    if request.method == "GET":
        return render_template("auth.html", signup=True)
    form = request.form
    fields = {
        "csrf",
        "participant_id",
        "name",
        "username",
        "password",
        "confirm",
        "consent",
    }
    if set(form) != fields or form.get("consent") != "yes":
        abort(400, "Periksa kolom dan persetujuan pendaftaran.")
    pid = form["participant_id"].strip().upper()
    name = " ".join(form["name"].split())
    username = form["username"].strip().lower()
    password = form["password"]
    if not (
        PARTICIPANT.fullmatch(pid)
        and 2 <= len(name) <= 80
        and valid_account(username, password)
        and password == form["confirm"]
    ):
        flash("Periksa format isian dan pastikan kedua kata sandi sama.")
        return render_template("auth.html", signup=True), 400
    password_hash = generate_password_hash(password)
    db = connection()
    try:
        with db:
            db.execute("INSERT INTO participants (id) VALUES (?)", (pid,))
            db.execute(
                """INSERT INTO accounts
                   (username, password_hash, role, participant_id, name, registered_at)
                   VALUES (?, ?, 'participant', ?, ?, ?)""",
                (username, password_hash, pid, name, int(time.time())),
            )
    except sqlite3.IntegrityError:
        flash("Nomor identitas atau username sudah terdaftar.")
        return render_template("auth.html", signup=True), 409
    flash("Pendaftaran diterima. Masuk untuk melihat status verifikasi.")
    return redirect(url_for("portal.login"), code=303)


@portal.route("/masuk", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(url_for("portal.home"), code=303)
    if request.method == "GET":
        return render_template("auth.html", signup=False)
    username = request.form.get("username", "").strip().lower()
    password = request.form.get("password", "")
    db = connection()
    now = int(time.time())
    limit = db.execute(
        "SELECT attempts FROM login_failures WHERE username = ? AND reset_at > ?",
        (username, now),
    ).fetchone()
    if limit and limit["attempts"] >= 5:
        flash("Terlalu banyak percobaan. Coba lagi dalam 5 menit.")
        return render_template("auth.html", signup=False), 429
    user = db.execute(
        """SELECT a.id, a.password_hash, p.status FROM accounts a
           LEFT JOIN participants p ON p.id = a.participant_id WHERE a.username = ?""",
        (username,),
    ).fetchone()
    valid = check_password_hash(user["password_hash"] if user else DUMMY_HASH, password)
    with db:
        db.execute("DELETE FROM login_failures WHERE reset_at <= ?", (now,))
        if not valid or not user or user["status"] == "inactive":
            db.execute(
                """INSERT INTO login_failures VALUES (?, 1, ?)
                   ON CONFLICT(username) DO UPDATE SET attempts = attempts + 1""",
                (username, now + 300),
            )
            flash("Tidak dapat masuk. Periksa akun dan kata sandi.")
            return render_template("auth.html", signup=False), 401
        db.execute("DELETE FROM login_failures WHERE username = ?", (username,))
        db.execute("DELETE FROM user_sessions WHERE expires_at <= ?", (now,))
        token = secrets.token_urlsafe()
        db.execute(
            "INSERT INTO user_sessions VALUES (?, ?, ?)",
            (digest(token), user["id"], now + current_app.config["SESSION_SECONDS"]),
        )
    session.clear()
    session.update(sid=token, csrf=secrets.token_urlsafe())
    return redirect(url_for("portal.home"), code=303)


@portal.post("/keluar")
def logout():
    if "sid" in session:
        db = connection()
        with db:
            db.execute(
                "DELETE FROM user_sessions WHERE token_hash = ?",
                (digest(session["sid"]),),
            )
    session.clear()
    return redirect(url_for("portal.login"), code=303)


@portal.get("/")
@require("participant", "admin", "manager")
def home():
    user = g.user
    query = """SELECT t.participant_id, a.name, t.local_day,
               strftime('%H:%M:%S', t.recorded_at_utc, '+8 hours') AS local_time
               FROM attendance t LEFT JOIN accounts a ON a.participant_id = t.participant_id"""
    params = ()
    if user["role"] == "participant":
        if user["status"] != "active":
            return render_template("home.html", rows=[], pending=True)
        query += " WHERE t.participant_id = ?"
        params = (user["participant_id"],)
    rows = (
        connection()
        .execute(query + " ORDER BY t.recorded_at_utc DESC LIMIT 100", params)
        .fetchall()
    )
    return render_template("home.html", rows=rows, pending=False)


@portal.get("/peserta")
@require("admin")
def participants():
    people = (
        connection()
        .execute(
            """SELECT a.name, p.id, p.status, p.reference_count, a.verified_by
           FROM participants p JOIN accounts a ON a.participant_id = p.id
           ORDER BY p.status = 'pending' DESC, a.registered_at DESC, p.id"""
        )
        .fetchall()
    )
    return render_template("people.html", people=people)


@portal.post("/peserta/<pid>/<action>")
@require("admin")
def review(pid, action):
    db = connection()
    with db:
        db.execute("BEGIN IMMEDIATE")
        person = db.execute(
            """SELECT a.id, a.verified_by, p.status, p.reference_count
               FROM accounts a JOIN participants p ON p.id = a.participant_id
               WHERE p.id = ?""",
            (pid,),
        ).fetchone()
        if not person:
            abort(404)
        if action == "verifikasi" and person["status"] == "pending":
            db.execute(
                "UPDATE accounts SET verified_by = ? WHERE id = ? AND verified_by IS NULL",
                (g.user["id"], person["id"]),
            )
            flash("Identitas diperiksa. Aktivasi memerlukan lima referensi wajah.")
        elif (
            action == "aktifkan"
            and person["verified_by"]
            and person["reference_count"] == 5
        ):
            db.execute("UPDATE participants SET status = 'active' WHERE id = ?", (pid,))
            flash("Peserta aktif.")
        elif action == "nonaktifkan" and person["status"] == "active":
            db.execute(
                "UPDATE participants SET status = 'inactive' WHERE id = ?", (pid,)
            )
            db.execute(
                "DELETE FROM user_sessions WHERE account_id = ?", (person["id"],)
            )
            flash("Peserta dinonaktifkan dan semua sesinya ditutup.")
        else:
            abort(
                409, "Periksa status, verifikasi identitas dan kelengkapan referensi."
            )
    return redirect(url_for("portal.participants"), code=303)
