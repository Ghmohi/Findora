import hmac
import os
import secrets
from pathlib import Path

from flask import (
    Flask,
    render_template,
    redirect,
    url_for,
    session,
    request,
    abort,
    flash,
)
from werkzeug.exceptions import RequestEntityTooLarge

from database import init_db

BASE_DIR = Path(__file__).resolve().parent


def create_app():
    app = Flask(__name__)

    # Application configuration
    app.config["SECRET_KEY"] = os.environ.get(
        "SECRET_KEY",
        "findora-development-secret-change-before-deployment",
    )
    app.config["UPLOAD_FOLDER"] = str(BASE_DIR / "static" / "uploads")
    app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

    # Create upload directory if it doesn't exist
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    # Initialize database and safely migrate required tables
    init_db()

    # CSRF protection helpers
    def generate_csrf_token():
        if "_csrf_token" not in session:
            session["_csrf_token"] = secrets.token_hex(32)
        return session["_csrf_token"]

    app.jinja_env.globals["csrf_token"] = generate_csrf_token

    @app.before_request
    def csrf_protect():
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            max_len = app.config.get("MAX_CONTENT_LENGTH")
            if max_len and request.content_length and request.content_length > max_len:
                abort(413)

            session_token = session.get("_csrf_token")
            submitted_token = (
                request.form.get("csrf_token")
                or request.headers.get("X-CSRFToken")
            )
            if (
                not session_token
                or not submitted_token
                or not hmac.compare_digest(session_token, submitted_token)
            ):
                abort(403)

    # Register blueprints
    from auth import auth_bp
    from items import items_bp
    from claims import claims_bp
    from admin import admin_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(items_bp)
    app.register_blueprint(claims_bp)
    app.register_blueprint(admin_bp)

    # Home route
    @app.route("/")
    def home():
        if "user_id" in session:
            if session.get("role") == "admin":
                return redirect(url_for("admin.admin_dashboard"))
            return redirect(url_for("items.dashboard"))
        return redirect(url_for("auth.login"))

    # Error handlers
    @app.errorhandler(403)
    def forbidden(error):
        return render_template("403.html"), 403

    @app.errorhandler(404)
    def not_found(error):
        return render_template("404.html"), 404

    @app.errorhandler(413)
    @app.errorhandler(RequestEntityTooLarge)
    def file_too_large(error):
        flash("Uploaded file is too large. Maximum allowed size is 5 MB.", "error")
        return redirect(request.referrer or url_for("items.dashboard"))

    @app.errorhandler(500)
    def internal_error(error):
        return render_template("500.html"), 500

    return app


app = create_app()


if __name__ == "__main__":
    app.run(debug=True)
