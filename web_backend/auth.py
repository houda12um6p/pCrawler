from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets
import time
import uuid

from werkzeug.security import check_password_hash, generate_password_hash

from .storage import connect, transaction, utc_now


SESSION_COOKIE = "pcrawler_session"
PREAUTH_COOKIE = "pcrawler_preauth_csrf"
SESSION_HOURS = 8
LOGIN_WINDOW_SECONDS = 900
LOGIN_MAX_FAILURES = 5
DUMMY_PASSWORD_HASH = generate_password_hash("unused-placeholder-password", method="scrypt")


def token_hash(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def session_csrf(secret, raw_token):
    return hmac.new(secret.encode("utf-8"), ("session-csrf:" + raw_token).encode("utf-8"), hashlib.sha256).hexdigest()


def login_bucket(secret, username, remote_addr):
    material = (username.casefold() + "\0" + (remote_addr or "unknown")).encode("utf-8")
    return hmac.new(secret.encode("utf-8"), b"login:" + material, hashlib.sha256).hexdigest()


def login_state(db_path, bucket):
    now = time.time()
    with transaction(db_path, immediate=True) as connection:
        row = connection.execute("SELECT * FROM login_attempts WHERE bucket_key = ?", (bucket,)).fetchone()
        if row is None:
            return False
        if row["window_start"] + LOGIN_WINDOW_SECONDS <= now and row["blocked_until"] <= now:
            connection.execute("DELETE FROM login_attempts WHERE bucket_key = ?", (bucket,))
            return False
        return row["blocked_until"] > now


def record_login_failure(db_path, bucket):
    now = time.time()
    with transaction(db_path, immediate=True) as connection:
        row = connection.execute("SELECT * FROM login_attempts WHERE bucket_key = ?", (bucket,)).fetchone()
        if row is None or row["window_start"] + LOGIN_WINDOW_SECONDS <= now:
            connection.execute("INSERT OR REPLACE INTO login_attempts(bucket_key, failures, window_start, blocked_until) VALUES (?, 1, ?, 0)", (bucket, now))
            return
        failures = row["failures"] + 1
        blocked_until = now + LOGIN_WINDOW_SECONDS if failures >= LOGIN_MAX_FAILURES else row["blocked_until"]
        connection.execute("UPDATE login_attempts SET failures = ?, blocked_until = ? WHERE bucket_key = ?", (failures, blocked_until, bucket))


def clear_login_failures(db_path, bucket):
    with transaction(db_path, immediate=True) as connection:
        connection.execute("DELETE FROM login_attempts WHERE bucket_key = ?", (bucket,))


def preauth_csrf_valid(request):
    cookie = request.cookies.get(PREAUTH_COOKIE, "")
    header = request.headers.get("X-CSRF-Token", "")
    return bool(cookie and header and hmac.compare_digest(cookie, header))


def create_login_csrf():
    return secrets.token_urlsafe(32)


def authenticate_user(db_path, username, password):
    connection = connect(db_path)
    try:
        row = connection.execute("SELECT * FROM users WHERE username = ? AND active = 1", (username,)).fetchone()
        if row is None:
            check_password_hash(DUMMY_PASSWORD_HASH, password)
            return None
        if not check_password_hash(row["password_hash"], password):
            return None
        return dict(row)
    finally:
        connection.close()


def create_session(db_path, user_id):
    raw_token = secrets.token_urlsafe(32)
    created = datetime.now(timezone.utc)
    expires = created + timedelta(hours=SESSION_HOURS)
    with transaction(db_path, immediate=True) as connection:
        connection.execute("INSERT INTO sessions(token_hash, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)", (token_hash(raw_token), user_id, created.isoformat(timespec="seconds").replace("+00:00", "Z"), expires.isoformat(timespec="seconds").replace("+00:00", "Z")))
    return raw_token, expires


def read_session(db_path, raw_token):
    if not raw_token:
        return None
    now = datetime.now(timezone.utc)
    with transaction(db_path, immediate=True) as connection:
        row = connection.execute("SELECT sessions.*, users.username, users.role, users.active FROM sessions JOIN users ON users.id = sessions.user_id WHERE token_hash = ?", (token_hash(raw_token),)).fetchone()
        if row is None:
            return None
        try:
            expires = datetime.fromisoformat(row["expires_at"].replace("Z", "+00:00"))
        except ValueError:
            expires = now
        if expires <= now or not row["active"]:
            connection.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash(raw_token),))
            return None
        return {"id": row["user_id"], "username": row["username"], "role": row["role"], "expires_at": row["expires_at"]}


def invalidate_session(db_path, raw_token):
    if not raw_token:
        return
    with transaction(db_path, immediate=True) as connection:
        connection.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash(raw_token),))


def bootstrap_user(db_path, username, password, role):
    normalized = username.strip().casefold()
    if not normalized or len(normalized) > 120 or any(ord(char) < 33 for char in normalized):
        raise ValueError("Username must contain 1–120 non-whitespace characters")
    if len(password) < 14 or len(password) > 1024:
        raise ValueError("Password must contain between 14 and 1024 characters")
    if role not in {"admin", "researcher"}:
        raise ValueError("Role must be admin or researcher")
    user_id = str(uuid.uuid4())
    password_hash = generate_password_hash(password, method="scrypt")
    with transaction(db_path, immediate=True) as connection:
        exists = connection.execute("SELECT 1 FROM users WHERE username = ?", (normalized,)).fetchone()
        if exists:
            raise ValueError("A user with that username already exists")
        if role == "admin" and connection.execute("SELECT 1 FROM users WHERE role = 'admin' AND active = 1").fetchone():
            raise ValueError("An active administrator already exists")
        connection.execute("INSERT INTO users(id, username, password_hash, role, created_at) VALUES (?, ?, ?, ?, ?)", (user_id, normalized, password_hash, role, utc_now()))
    return user_id
