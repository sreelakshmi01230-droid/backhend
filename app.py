import logging
import os
import re
import secrets
import sqlite3
from functools import wraps
from pathlib import Path

from flask import Flask, g, jsonify, render_template, request, session
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash, generate_password_hash

from agents.workflow import AGENT_DEFINITIONS
from services.notification_service import NotificationService
from services.recovery_service import RecoveryService

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

BASE_DIR = Path(__file__).resolve().parent
EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
USERNAME_REGEX = re.compile(r"^[A-Za-z0-9_-]{3,30}$")


def get_db(app: Flask) -> sqlite3.Connection:
    """Return a per-request SQLite connection with Row factory enabled."""
    if "db" not in g:
        conn = sqlite3.connect(app.config["DATABASE"])
        conn.row_factory = sqlite3.Row
        g.db = conn
    return g.db


def init_db(app: Flask) -> None:
    """Initialize the SQLite database schema if it does not exist."""
    db_path = Path(app.config["DATABASE"])
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS recovery_incidents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                route TEXT NOT NULL,
                incident_type TEXT NOT NULL,
                severity TEXT NOT NULL,
                delay_minutes INTEGER NOT NULL,
                affected_passengers INTEGER NOT NULL,
                test_mode INTEGER NOT NULL DEFAULT 1,
                problem_analysis_json TEXT NOT NULL,
                impact_assessment_json TEXT NOT NULL,
                recovery_suggestions_json TEXT NOT NULL,
                alternative_solutions_json TEXT NOT NULL,
                qa_report_json TEXT NOT NULL,
                agent_logs_json TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (id)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                incident_id INTEGER,
                channel TEXT NOT NULL,
                audience TEXT NOT NULL,
                subject TEXT NOT NULL,
                body TEXT NOT NULL,
                test_mode INTEGER NOT NULL DEFAULT 1,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (incident_id) REFERENCES recovery_incidents (id)
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


def _json_error(message: str, status_code: int):
    return jsonify({"error": message}), status_code


def _parse_json_payload():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return None
    return data


def _serialize_user(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "username": row["username"],
        "email": row["email"],
        "created_at": row["created_at"],
    }


def create_app(test_config: dict | None = None) -> Flask:
    """Create and configure the Flask application."""
    app = Flask(
        __name__,
        template_folder=str(BASE_DIR / "templates"),
        static_folder=str(BASE_DIR / "static"),
    )

    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
        DATABASE=str(BASE_DIR / "app.db"),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
    )

    if test_config:
        app.config.update(test_config)

    init_db(app)

    recovery_service = RecoveryService()

    def login_required(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if not session.get("user_id"):
                return _json_error("Authentication required.", 401)
            return fn(*args, **kwargs)

        return wrapper

    @app.teardown_appcontext
    def close_db(_exception=None):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/api/health")
    def health():
        return jsonify({"status": "ok"}), 200

    @app.post("/api/register")
    def register():
        data = _parse_json_payload()
        if data is None:
            return _json_error("Request body must be valid JSON.", 400)

        username = str(data.get("username", "")).strip()
        email = str(data.get("email", "")).strip().lower()
        password = data.get("password", "")

        if not USERNAME_REGEX.match(username):
            return _json_error(
                "Username must be 3-30 characters using letters, numbers, underscores, or hyphens.",
                400,
            )
        if not EMAIL_REGEX.match(email):
            return _json_error("Please provide a valid email address.", 400)
        if not isinstance(password, str) or len(password) < 8:
            return _json_error("Password must be at least 8 characters long.", 400)

        password_hash = generate_password_hash(password)
        db = get_db(app)

        try:
            cursor = db.execute(
                "INSERT INTO users (username, email, password_hash) VALUES (?, ?, ?)",
                (username, email, password_hash),
            )
            db.commit()
        except sqlite3.IntegrityError:
            return _json_error("Username or email is already registered.", 409)

        user = db.execute(
            "SELECT id, username, email, created_at FROM users WHERE id = ?",
            (cursor.lastrowid,),
        ).fetchone()

        session.clear()
        session["user_id"] = user["id"]

        return jsonify({"message": "Registration successful.", "user": _serialize_user(user)}), 201

    @app.post("/api/login")
    def login():
        data = _parse_json_payload()
        if data is None:
            return _json_error("Request body must be valid JSON.", 400)

        identifier = str(
            data.get("identifier") or data.get("email") or data.get("username") or ""
        ).strip()
        password = data.get("password", "")

        if not identifier or not isinstance(password, str) or not password:
            return _json_error("Email/username and password are required.", 400)

        db = get_db(app)
        user = db.execute(
            """
            SELECT id, username, email, password_hash, created_at
            FROM users
            WHERE lower(email) = lower(?) OR username = ?
            """,
            (identifier, identifier),
        ).fetchone()

        if user is None or not check_password_hash(user["password_hash"], password):
            return _json_error("Invalid credentials.", 401)

        session.clear()
        session["user_id"] = user["id"]

        return jsonify({"message": "Login successful.", "user": _serialize_user(user)}), 200

    @app.post("/api/logout")
    def logout():
        session.clear()
        return jsonify({"message": "Logged out successfully."}), 200

    @app.get("/api/me")
    def current_user():
        user_id = session.get("user_id")
        if not user_id:
            return _json_error("Authentication required.", 401)

        db = get_db(app)
        user = db.execute(
            "SELECT id, username, email, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()

        if user is None:
            session.clear()
            return _json_error("Authentication required.", 401)

        return jsonify({"user": _serialize_user(user)}), 200

    @app.get("/api/agents")
    def list_agents():
        return jsonify({"agents": AGENT_DEFINITIONS}), 200

    @app.post("/api/recovery/analyze")
    @login_required
    def analyze_recovery():
        data = _parse_json_payload()
        if data is None:
            return _json_error("Request body must be valid JSON.", 400)

        test_mode = bool(data.get("test_mode", True))
        db = get_db(app)
        try:
            result = recovery_service.run_recovery(
                db=db,
                user_id=session.get("user_id"),
                incident_payload=data,
                test_mode=test_mode,
            )
        except ValueError as exc:
            return _json_error(str(exc), 400)

        return jsonify(result), 201

    @app.get("/api/recovery/incidents")
    @login_required
    def get_incidents():
        db = get_db(app)
        return jsonify({"incidents": recovery_service.list_incidents(db)}), 200

    @app.get("/api/notifications")
    @login_required
    def get_notifications():
        test_only = request.args.get("test_only", "false").lower() == "true"
        db = get_db(app)
        return jsonify(
            {"notifications": NotificationService.list_notifications(db, test_only=test_only)}
        ), 200

    @app.post("/api/notifications/test")
    @login_required
    def create_test_notification():
        data = _parse_json_payload()
        if data is None:
            return _json_error("Request body must be valid JSON.", 400)

        route = str(data.get("route") or "").strip()
        if not route:
            return _json_error("Route or flight identifier is required for test notifications.", 400)

        channel = str(data.get("channel") or "SMS").strip()
        message = str(data.get("message") or "").strip()
        audience = str(data.get("audience") or "").strip() or None

        db = get_db(app)
        notification = NotificationService.send_test_notification(
            db=db,
            route=route,
            channel=channel,
            message=message,
            audience=audience,
        )
        return jsonify({"notification": notification}), 201

    @app.delete("/api/notifications/test")
    @login_required
    def delete_test_notifications():
        db = get_db(app)
        deleted = NotificationService.clear_test_notifications(db)
        return jsonify({"deleted": deleted}), 200

    @app.errorhandler(HTTPException)
    def handle_http_exception(exc: HTTPException):
        if request.path.startswith("/api/"):
            return _json_error(exc.description or exc.name, exc.code or 500)
        return exc

    @app.errorhandler(Exception)
    def handle_unexpected_error(_exc: Exception):
        if request.path.startswith("/api/"):
            return _json_error("An unexpected server error occurred.", 500)
        return "Internal Server Error", 500

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
