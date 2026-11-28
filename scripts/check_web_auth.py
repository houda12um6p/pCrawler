from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import shutil
import sys
import uuid


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from web_backend import auth, jobs
from web_backend.app import create_app
from web_backend.auth import bootstrap_user
from web_backend.storage import connect, transaction


ORIGIN = "http://127.0.0.1:5173"
PASSWORD = "a long private test password 42"
CONFIG = {"fixture_id": "dynamic_panels", "strategy": "bfs", "max_states": 20, "max_expansions": 10, "max_findings": 10, "max_browser_actions": 120, "max_llm_calls": 0, "validation_enabled": False, "ai_modes": []}


def require(value, message):
    if not value:
        raise SystemExit(message)


def login(client, username, password=PASSWORD, ip="127.0.0.2"):
    csrf = client.get("/api/v1/auth/csrf", environ_base={"REMOTE_ADDR": ip}).json["csrf_token"]
    response = client.post("/api/v1/auth/login", json={"username": username, "password": password}, headers={"Origin": ORIGIN, "X-CSRF-Token": csrf}, environ_base={"REMOTE_ADDR": ip})
    return response


def main():
    temporary_root = ROOT / "data" / "web_platform" / ("check-auth-" + uuid.uuid4().hex)
    temporary_root.mkdir(parents=True, mode=0o700)
    try:
        app = create_app({"TESTING": True, "DATA_ROOT": temporary_root, "SESSION_SECRET": "authentication-test-secret-longer-than-32-characters", "ALLOWED_ORIGINS": (ORIGIN,)})
        db_path = app.config["DATABASE_PATH"]
        researcher = bootstrap_user(db_path, "researcher", PASSWORD, "researcher")
        another = bootstrap_user(db_path, "another", "another private testing password 42", "researcher")
        admin = bootstrap_user(db_path, "admin", "administrator password for tests 42", "admin")
        connection = connect(db_path)
        try:
            password_hash = connection.execute("SELECT password_hash FROM users WHERE id = ?", (researcher,)).fetchone()["password_hash"]
        finally:
            connection.close()
        require(password_hash.startswith("scrypt:") and PASSWORD not in password_hash, "Password was not stored using a password hash")

        client = app.test_client()
        require(client.get("/api/v1/session").json["authenticated"] is False, "Unauthenticated session response was not explicit")
        for path in ["/api/v1/experiments", "/api/v1/findings", "/api/v1/reports", "/api/v1/fixtures"]:
            require(client.get(path).status_code == 401, f"Private endpoint {path} did not require authentication")
        require(client.post("/api/v1/experiments", json=CONFIG, headers={"Origin": ORIGIN}).status_code == 401, "Anonymous experiment submission was permitted")

        csrf = client.get("/api/v1/auth/csrf").json["csrf_token"]
        wrong_origin = client.post("/api/v1/auth/login", json={"username": "researcher", "password": PASSWORD}, headers={"Origin": "https://attacker.invalid", "X-CSRF-Token": csrf})
        require(wrong_origin.status_code == 403, "Login accepted an invalid origin")
        missing_csrf = client.post("/api/v1/auth/login", json={"username": "researcher", "password": PASSWORD}, headers={"Origin": ORIGIN})
        require(missing_csrf.status_code == 403, "Login accepted a missing pre-auth CSRF token")
        bad_password = login(client, "researcher", "wrong password 000", ip="127.0.0.3")
        unknown_user = login(client, "unknown-user", "wrong password 000", ip="127.0.0.4")
        require(bad_password.status_code == 401 and unknown_user.status_code == 401 and bad_password.json["error"] == unknown_user.json["error"], "Authentication error disclosed whether an account exists")

        limited = app.test_client()
        for _ in range(auth.LOGIN_MAX_FAILURES):
            response = login(limited, "researcher", "incorrect test password", ip="127.0.0.5")
            require(response.status_code == 401, "Login failure threshold was applied too early")
        blocked = login(limited, "researcher", PASSWORD, ip="127.0.0.5")
        require(blocked.status_code == 429 and "temporarily" in blocked.json["error"], "Repeated login attempts were not rate limited")

        user_client = app.test_client()
        authenticated = login(user_client, "researcher")
        require(authenticated.status_code == 200 and authenticated.json["authenticated"], "Correct credentials were rejected")
        cookie = user_client.get_cookie(auth.SESSION_COOKIE, path="/api/v1")
        require(cookie is not None and cookie.http_only and cookie.same_site == "Strict" and cookie.path == "/api/v1", "Session cookie flags were insufficient")
        require(auth.SESSION_COOKIE not in json.dumps(authenticated.json) and "session_id" not in authenticated.json, "Authentication secret was returned to JavaScript")
        session = user_client.get("/api/v1/session")
        require(session.status_code == 200 and session.json["user"]["role"] == "researcher" and session.json["csrf_token"], "Authenticated session metadata was incomplete")
        csrf_token = session.json["csrf_token"]

        malformed = user_client.post("/api/v1/auth/logout", headers={"Origin": ORIGIN, "X-CSRF-Token": "wrong"})
        require(malformed.status_code == 403, "Logout accepted invalid CSRF")
        wrong_origin_logout = user_client.post("/api/v1/auth/logout", headers={"Origin": "https://attacker.invalid", "X-CSRF-Token": csrf_token})
        require(wrong_origin_logout.status_code == 403, "Logout accepted invalid origin")

        job_config = jobs.validate_job_config(CONFIG)
        other_job, _ = jobs.create_job(db_path, another, job_config, app.config["DATA_ROOT_REL"].as_posix(), uuid.uuid4().hex)
        cancel = user_client.post(f"/api/v1/experiments/job-{other_job}/cancel", headers={"Origin": ORIGIN, "X-CSRF-Token": csrf_token})
        require(cancel.status_code == 403, "Researcher canceled another user's job")
        anonymous_download = app.test_client().get("/api/v1/reports/historical-phase30-clean/download")
        require(anonymous_download.status_code == 401, "Anonymous report download was allowed")

        signed_out = user_client.post("/api/v1/auth/logout", headers={"Origin": ORIGIN, "X-CSRF-Token": csrf_token})
        require(signed_out.status_code == 200 and user_client.get("/api/v1/session").json["authenticated"] is False, "Logout did not invalidate the server-side session")
        require(user_client.get("/api/v1/experiments").status_code == 401, "Private data remained available after logout")
        require(user_client.get("/api/v1/reports/historical-phase30-clean/download").status_code == 401, "Report remained available after logout")

        expiring = app.test_client()
        logged_in = login(expiring, "admin", "administrator password for tests 42")
        require(logged_in.status_code == 200 and logged_in.json["user"]["role"] == "admin", "Administrator sign-in failed")
        raw_session = expiring.get_cookie(auth.SESSION_COOKIE, path="/api/v1").value
        past = (datetime.now(timezone.utc) - timedelta(seconds=10)).isoformat(timespec="seconds").replace("+00:00", "Z")
        with transaction(db_path, immediate=True) as connection:
            connection.execute("UPDATE sessions SET expires_at = ? WHERE token_hash = ?", (past, auth.token_hash(raw_session)))
        require(expiring.get("/api/v1/session").json["authenticated"] is False, "Expired session was accepted")
        require(expiring.get("/api/v1/findings").status_code == 401, "Expired session could access research data")

        secure_origin = "https://127.0.0.1:5173"
        secure_app = create_app({"TESTING": True, "DATA_ROOT": temporary_root / "secure-cookie", "SESSION_SECRET": "secure-cookie-test-secret-longer-than-32-characters", "ALLOWED_ORIGINS": (secure_origin,), "SESSION_COOKIE_SECURE": True})
        secure_client = secure_app.test_client()
        bootstrap_user(secure_app.config["DATABASE_PATH"], "secure-user", "secure cookie test password 42", "researcher")
        secure_csrf = secure_client.get("/api/v1/auth/csrf", base_url=secure_origin).json["csrf_token"]
        secure_login = secure_client.post("/api/v1/auth/login", json={"username": "secure-user", "password": "secure cookie test password 42"}, headers={"Origin": secure_origin, "X-CSRF-Token": secure_csrf}, base_url=secure_origin)
        require(secure_login.status_code == 200 and "; Secure;" in "".join(secure_login.headers.getlist("Set-Cookie")), f"HTTPS deployment cookie setting was not supported: {secure_login.status_code} {secure_login.headers.getlist('Set-Cookie')}")

        print("Web authentication check: passed")
        print("Password hashing, generic failures, login throttling, server-side sessions, expiry, logout, role enforcement, CSRF, origin and protected artifact access verified")
    finally:
        shutil.rmtree(temporary_root, ignore_errors=True)


if __name__ == "__main__":
    main()
