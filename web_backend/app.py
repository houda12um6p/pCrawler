import hmac
import os
from pathlib import Path
import re
import secrets
import sqlite3
from urllib.parse import urlparse

from flask import Flask, g, jsonify, request, send_file

from . import auth, jobs, research_data
from .storage import connect, initialize_database


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ORIGINS = ("http://127.0.0.1:5173", "http://localhost:5173", "http://127.0.0.1:8765", "http://localhost:8765")


def _secret_file(data_root):
    path = Path(data_root) / ".session_secret"
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not path.exists():
        try:
            descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
                stream.write(secrets.token_urlsafe(48))
        except FileExistsError:
            pass
    value = path.read_text(encoding="utf-8").strip()
    if len(value) < 32:
        raise RuntimeError("Platform session secret is missing or invalid")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return value


def _bool_env(name, default=False):
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().casefold() in {"1", "true", "yes", "on"}


def _configured_model_label(available):
    model = os.environ.get("PCRAWLER_LLM_MODEL", "").strip()
    return model if available and model in {"qwen2.5:3b", "qwen2.5:7b"} else None


def _local_llm_available():
    base = os.environ.get("PCRAWLER_LLM_BASE_URL", "").strip()
    model = os.environ.get("PCRAWLER_LLM_MODEL", "").strip()
    if not base or not model:
        return False
    try:
        parsed = urlparse(base)
    except ValueError:
        return False
    return parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "localhost", "::1"} and not parsed.username and not parsed.password and not parsed.query and not parsed.fragment


def _resolve_data_root(value=None):
    raw = value or os.environ.get("PCRAWLER_PLATFORM_DATA_DIR", "data/web_platform")
    candidate = Path(raw)
    if not candidate.is_absolute():
        candidate = ROOT / candidate
    resolved = candidate.resolve()
    try:
        relative = resolved.relative_to(ROOT)
    except ValueError as error:
        raise ValueError("Platform data directory must remain inside the project because the existing pipeline enforces project-relative outputs") from error
    if not relative.parts:
        raise ValueError("Platform data directory cannot be the project root")
    return resolved, relative


def create_app(overrides=None):
    app = Flask(__name__)
    configured_root = overrides.get("DATA_ROOT") if overrides and "DATA_ROOT" in overrides else None
    data_root, data_root_rel = _resolve_data_root(configured_root)
    configured_secret = overrides.get("SESSION_SECRET") if overrides else None
    app.config.update(
        DATA_ROOT=data_root,
        DATA_ROOT_REL=data_root_rel,
        DATABASE_PATH=data_root / "platform.sqlite3",
        SESSION_SECRET=os.environ.get("PCRAWLER_PLATFORM_SECRET", "").strip() or configured_secret or _secret_file(data_root),
        SESSION_COOKIE_SECURE=_bool_env("PCRAWLER_COOKIE_SECURE", False),
        ALLOWED_ORIGINS=tuple(item.strip() for item in os.environ.get("PCRAWLER_ALLOWED_ORIGINS", "").split(",") if item.strip()) or DEFAULT_ORIGINS,
        LLM_AVAILABLE=_local_llm_available(),
        MAX_CONTENT_LENGTH=16384,
        SESSION_COOKIE_NAME=auth.SESSION_COOKIE
    )
    if overrides:
        app.config.update(overrides)
    if overrides and "DATA_ROOT" in overrides and "DATA_ROOT_REL" not in overrides:
        configured_root, relative = _resolve_data_root(overrides["DATA_ROOT"])
        app.config["DATA_ROOT"] = configured_root
        app.config["DATA_ROOT_REL"] = relative
        if "DATABASE_PATH" not in overrides:
            app.config["DATABASE_PATH"] = configured_root / "platform.sqlite3"
    if not app.config.get("SESSION_SECRET") or len(str(app.config["SESSION_SECRET"])) < 32:
        raise ValueError("SESSION_SECRET must contain at least 32 characters")
    if "DATA_ROOT_REL" not in app.config or "DATA_ROOT" not in app.config:
        configured_root, relative = _resolve_data_root(app.config.get("DATA_ROOT"))
        app.config["DATA_ROOT"] = configured_root
        app.config["DATA_ROOT_REL"] = relative
        app.config["DATABASE_PATH"] = configured_root / "platform.sqlite3"
    if "DATABASE_PATH" not in app.config:
        app.config["DATABASE_PATH"] = Path(app.config["DATA_ROOT"]) / "platform.sqlite3"
    initialize_database(app.config["DATABASE_PATH"])

    @app.before_request
    def load_authenticated_user():
        g.raw_session_token = request.cookies.get(auth.SESSION_COOKIE, "")
        g.user = auth.read_session(app.config["DATABASE_PATH"], g.raw_session_token)
        exempt = {
            "/api/v1/health",
            "/api/v1/session",
            "/api/v1/auth/csrf",
            "/api/v1/auth/login"
        }
        if request.path.startswith("/api/v1/") and request.path not in exempt and g.user is None:
            return jsonify({"error": "Authentication required"}), 401

    @app.after_request
    def security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'")
        response.headers.setdefault("Cache-Control", "no-store")
        return response

    @app.errorhandler(413)
    def request_too_large(error):
        return jsonify({"error": "Request body exceeds the configured limit"}), 413

    @app.errorhandler(400)
    def invalid_request(error):
        return jsonify({"error": "Malformed request"}), 400

    def origin_allowed():
        origin = request.headers.get("Origin")
        return bool(origin and origin in app.config["ALLOWED_ORIGINS"])

    def mutation_guard(require_csrf=True):
        if not origin_allowed():
            return jsonify({"error": "Request origin is not allowed"}), 403
        if require_csrf:
            expected = auth.session_csrf(app.config["SESSION_SECRET"], g.raw_session_token)
            supplied = request.headers.get("X-CSRF-Token", "")
            if not supplied or not hmac.compare_digest(expected, supplied):
                return jsonify({"error": "CSRF validation failed"}), 403
        return None

    @app.get("/api/v1/health")
    def health():
        return jsonify({"status": "ok", "api_version": "1"})

    @app.get("/api/v1/auth/csrf")
    def auth_csrf():
        value = auth.create_login_csrf()
        response = jsonify({"csrf_token": value})
        response.set_cookie(auth.PREAUTH_COOKIE, value, httponly=False, secure=app.config["SESSION_COOKIE_SECURE"], samesite="Strict", path="/api/v1/auth", max_age=600)
        return response

    @app.post("/api/v1/auth/login")
    def login():
        denied = mutation_guard(require_csrf=False)
        if denied:
            return denied
        if not auth.preauth_csrf_valid(request):
            return jsonify({"error": "CSRF validation failed"}), 403
        if not request.is_json:
            return jsonify({"error": "Malformed request"}), 400
        try:
            body = request.get_json()
        except (TypeError, ValueError):
            return jsonify({"error": "Malformed request"}), 400
        if not isinstance(body, dict) or set(body) != {"username", "password"}:
            return jsonify({"error": "Malformed request"}), 400
        username = body.get("username")
        password = body.get("password")
        if not isinstance(username, str) or not isinstance(password, str) or len(username) > 120 or len(password) > 1024:
            return jsonify({"error": "Sign-in failed"}), 401
        username = username.strip().casefold()
        bucket = auth.login_bucket(app.config["SESSION_SECRET"], username, request.remote_addr)
        if auth.login_state(app.config["DATABASE_PATH"], bucket):
            return jsonify({"error": "Sign-in is temporarily unavailable. Try again later."}), 429
        user = auth.authenticate_user(app.config["DATABASE_PATH"], username, password)
        if user is None:
            auth.record_login_failure(app.config["DATABASE_PATH"], bucket)
            return jsonify({"error": "Sign-in failed"}), 401
        auth.clear_login_failures(app.config["DATABASE_PATH"], bucket)
        raw_token, expires = auth.create_session(app.config["DATABASE_PATH"], user["id"])
        response = jsonify({
            "authenticated": True,
            "user": {"id": user["id"], "username": user["username"], "role": user["role"]},
            "csrf_token": auth.session_csrf(app.config["SESSION_SECRET"], raw_token),
            "llm_available": app.config["LLM_AVAILABLE"],
            "model_label": _configured_model_label(app.config["LLM_AVAILABLE"]),
            "expires_at": expires.isoformat(timespec="seconds").replace("+00:00", "Z")
        })
        response.set_cookie(auth.SESSION_COOKIE, raw_token, httponly=True, secure=app.config["SESSION_COOKIE_SECURE"], samesite="Strict", path="/api/v1", max_age=auth.SESSION_HOURS * 3600)
        response.delete_cookie(auth.PREAUTH_COOKIE, path="/api/v1/auth", samesite="Strict")
        return response

    @app.get("/api/v1/session")
    def session():
        if g.user is None:
            return jsonify({"authenticated": False, "user": None, "csrf_token": None})
        return jsonify({
            "authenticated": True,
            "user": {"id": g.user["id"], "username": g.user["username"], "role": g.user["role"]},
            "csrf_token": auth.session_csrf(app.config["SESSION_SECRET"], g.raw_session_token),
            "expires_at": g.user["expires_at"],
            "llm_available": app.config["LLM_AVAILABLE"],
            "model_label": _configured_model_label(app.config["LLM_AVAILABLE"]),
            "worker_available": jobs.worker_available(app.config["DATABASE_PATH"])
        })

    @app.post("/api/v1/auth/logout")
    def logout():
        denied = mutation_guard()
        if denied:
            return denied
        auth.invalidate_session(app.config["DATABASE_PATH"], g.raw_session_token)
        response = jsonify({"authenticated": False})
        response.delete_cookie(auth.SESSION_COOKIE, path="/api/v1", httponly=True, secure=app.config["SESSION_COOKIE_SECURE"], samesite="Strict")
        return response

    @app.get("/api/v1/fixtures")
    def fixtures():
        return jsonify({"fixtures": [{"id": key, **value} for key, value in research_data.FIXTURES.items()]})

    @app.get("/api/v1/supplementary-evaluation")
    def supplementary():
        from .supplementary import supplementary_evaluation

        return jsonify(supplementary_evaluation())

    @app.get("/api/v1/supplementary-evaluation/download")
    def download_supplementary():
        from .supplementary import supplementary_evaluation

        result = supplementary_evaluation()
        if not result["available"]:
            return jsonify({"error": "Evaluation export unavailable"}), 404
        response = jsonify(result)
        response.headers["Content-Disposition"] = "attachment; filename=pcrawler-evaluation-archive.json"
        return response

    @app.get("/api/v1/experiments")
    def experiments():
        result = research_data.all_experiments(app.config["DATABASE_PATH"], app.config["DATA_ROOT"])
        result["workerAvailable"] = jobs.worker_available(app.config["DATABASE_PATH"])
        return jsonify(result)

    @app.get("/api/v1/experiments/<public_id>")
    def experiment(public_id):
        record = research_data.experiment_detail(app.config["DATABASE_PATH"], app.config["DATA_ROOT"], public_id)
        if record is None:
            return jsonify({"error": "Experiment not found"}), 404
        if record.get("kind") == "live":
            record["workerAvailable"] = jobs.worker_available(app.config["DATABASE_PATH"])
            record["canCancel"] = record.get("status") in {"queued", "starting", "running"} and (g.user["role"] == "admin" or _job_owner(app.config["DATABASE_PATH"], record["jobId"]) == g.user["id"])
        return jsonify(record)

    @app.post("/api/v1/experiments")
    def submit_experiment():
        denied = mutation_guard()
        if denied:
            return denied
        if not request.is_json:
            return jsonify({"error": "Malformed request"}), 400
        try:
            body = request.get_json()
        except (TypeError, ValueError):
            return jsonify({"error": "Malformed request"}), 400
        try:
            config = jobs.validate_job_config(body, llm_available=app.config["LLM_AVAILABLE"])
        except OverflowError as error:
            return jsonify({"error": str(error)}), 429
        except ValueError as error:
            return jsonify({"error": str(error)}), 400
        idempotency_key = request.headers.get("Idempotency-Key", "")
        if not re.fullmatch(r"[0-9a-fA-F]{32}", idempotency_key):
            return jsonify({"error": "A valid Idempotency-Key is required"}), 400
        if not jobs.worker_available(app.config["DATABASE_PATH"]):
            return jsonify({"error": "The controlled browser worker is unavailable"}), 503
        try:
            job_id, created = jobs.create_job(app.config["DATABASE_PATH"], g.user["id"], config, app.config["DATA_ROOT_REL"].as_posix(), idempotency_key)
        except OverflowError as error:
            return jsonify({"error": str(error)}), 429
        except ValueError as error:
            return jsonify({"error": str(error)}), 409
        except sqlite3.IntegrityError as error:
            message = "Experiment could not be queued"
            return jsonify({"error": message}), 400
        return jsonify({"job_id": job_id, "experiment_id": "job-" + job_id, "status": "queued", "created": created}), 202 if created else 200

    @app.post("/api/v1/experiments/<public_id>/cancel")
    def cancel_experiment(public_id):
        denied = mutation_guard()
        if denied:
            return denied
        if not public_id.startswith("job-") or len(public_id) != 36:
            return jsonify({"error": "Experiment not found"}), 404
        status, error = jobs.cancel_job(app.config["DATABASE_PATH"], public_id[4:], g.user)
        if error == "not_found":
            return jsonify({"error": "Experiment not found"}), 404
        if error == "forbidden":
            return jsonify({"error": "You are not authorized to cancel this experiment"}), 403
        return jsonify({"status": status})

    @app.get("/api/v1/findings")
    def findings():
        return jsonify({"findings": research_data.all_findings(app.config["DATABASE_PATH"], app.config["DATA_ROOT"])})

    @app.get("/api/v1/findings/<public_id>")
    def finding(public_id):
        record = research_data.finding_detail(app.config["DATABASE_PATH"], app.config["DATA_ROOT"], public_id)
        if record is None:
            return jsonify({"error": "Finding not found"}), 404
        return jsonify(record)

    @app.get("/api/v1/reports")
    def report_index():
        return jsonify({"reports": research_data.reports(app.config["DATABASE_PATH"], app.config["DATA_ROOT"])})

    @app.get("/api/v1/reports/<report_id>/download")
    def report_download(report_id):
        path = research_data.report_path(app.config["DATA_ROOT"], report_id)
        if path is None:
            return jsonify({"error": "Report not found"}), 404
        response = send_file(path, as_attachment=True, download_name=path.name, mimetype="application/octet-stream", conditional=False)
        response.headers["Content-Security-Policy"] = "sandbox; default-src 'none'"
        response.headers["Content-Disposition"] = f'attachment; filename="{path.name}"'
        return response

    return app


def _job_owner(db_path, job_id):
    connection = connect(db_path)
    try:
        row = connection.execute("SELECT owner_id FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return row["owner_id"] if row else None
    finally:
        connection.close()


def main():
    app = create_app()
    port = int(os.environ.get("PCRAWLER_WEB_PORT", "8765"))
    if not 1024 <= port <= 65535:
        raise SystemExit("PCRAWLER_WEB_PORT must be between 1024 and 65535")
    app.run(host="127.0.0.1", port=port, threaded=True, use_reloader=False)


if __name__ == "__main__":
    main()
