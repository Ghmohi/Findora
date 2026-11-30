import re
from functools import wraps

from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    session,
    abort,
)
from werkzeug.security import generate_password_hash, check_password_hash

from database import get_db

auth_bp = Blueprint("auth", __name__)


def is_valid_email(email):
    """Validate basic email syntax."""
    if not email or len(email) > 120:
        return False
    pattern = r"^[\w.-]+@[\w.-]+\.\w+$"
    return re.match(pattern, email) is not None


def _current_user_exists(user_id):
    """Verify the user referenced in the session still exists in the database."""
    db = get_db()
    try:
        user = db.execute(
            "SELECT id, name, role FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        return user
    finally:
        db.close()


def login_required(f):
    """Require an authenticated session for protected routes."""

    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to continue.", "error")
            return redirect(url_for("auth.login"))

        user = _current_user_exists(session["user_id"])
        if not user:
            session.clear()
            flash("Your session has expired. Please log in again.", "error")
            return redirect(url_for("auth.login"))

        session["name"] = user["name"]
        session["role"] = user["role"]
        return f(*args, **kwargs)

    return decorated_function


def admin_required(f):
    """Require an authenticated administrator session."""

    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in first.", "error")
            return redirect(url_for("auth.login"))

        user = _current_user_exists(session["user_id"])
        if not user:
            session.clear()
            flash("Your session has expired. Please log in again.", "error")
            return redirect(url_for("auth.login"))

        session["name"] = user["name"]
        session["role"] = user["role"]

        if user["role"] != "admin":
            abort(403)

        return f(*args, **kwargs)

    return decorated_function


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if "user_id" in session and request.method == "GET":
        if session.get("role") == "admin":
            return redirect(url_for("admin.admin_dashboard"))
        return redirect(url_for("items.dashboard"))

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not name or len(name) > 100:
            flash("A valid name (up to 100 characters) is required.", "error")
            return redirect(url_for("auth.register"))

        if not is_valid_email(email):
            flash("Enter a valid email address.", "error")
            return redirect(url_for("auth.register"))

        if len(password) < 6:
            flash("Password must contain at least 6 characters.", "error")
            return redirect(url_for("auth.register"))

        if password != confirm_password:
            flash("Passwords do not match.", "error")
            return redirect(url_for("auth.register"))

        db = get_db()
        try:
            existing_user = db.execute(
                "SELECT id FROM users WHERE email = ?",
                (email,),
            ).fetchone()

            if existing_user:
                flash("Email is already registered.", "error")
                return redirect(url_for("auth.register"))

            hashed_password = generate_password_hash(password)

            db.execute(
                """
                INSERT INTO users (name, email, password, role, created_at)
                VALUES (?, ?, ?, 'student', CURRENT_TIMESTAMP)
                """,
                (name, email, hashed_password),
            )
            db.commit()

            flash("Registration successful! Please log in.", "success")
            return redirect(url_for("auth.login"))

        finally:
            db.close()

    return render_template("auth.html", mode="register")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if "user_id" in session and request.method == "GET":
        if session.get("role") == "admin":
            return redirect(url_for("admin.admin_dashboard"))
        return redirect(url_for("items.dashboard"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not email or not password:
            flash("Invalid email or password.", "error")
            return redirect(url_for("auth.login"))

        db = get_db()
        try:
            user = db.execute(
                """
                SELECT id, name, email, password, role
                FROM users
                WHERE email = ?
                """,
                (email,),
            ).fetchone()

            if not user or not check_password_hash(user["password"], password):
                flash("Invalid email or password.", "error")
                return redirect(url_for("auth.login"))

            session.clear()
            session["user_id"] = user["id"]
            session["name"] = user["name"]
            session["role"] = user["role"]

            if user["role"] == "admin":
                return redirect(url_for("admin.admin_dashboard"))

            return redirect(url_for("items.dashboard"))

        finally:
            db.close()

    return render_template("auth.html", mode="login")


@auth_bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("auth.login"))


@auth_bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    db = get_db()
    try:
        user = db.execute(
            """
            SELECT id, name, email, role, student_id, department, created_at
            FROM users
            WHERE id = ?
            """,
            (session["user_id"],),
        ).fetchone()

        if user is None:
            session.clear()
            return redirect(url_for("auth.login"))

        if request.method == "POST":
            action = request.form.get("action", "update_profile")

            if action == "change_password":
                current_pw = request.form.get("current_password", "")
                new_pw = request.form.get("new_password", "")
                confirm_pw = request.form.get("confirm_password", "")

                full_user = db.execute(
                    "SELECT password FROM users WHERE id = ?",
                    (session["user_id"],),
                ).fetchone()

                if not full_user or not check_password_hash(full_user["password"], current_pw):
                    flash("Current password is incorrect.", "error")
                    return redirect(url_for("auth.profile"))

                if len(new_pw) < 6:
                    flash("New password must contain at least 6 characters.", "error")
                    return redirect(url_for("auth.profile"))

                if new_pw != confirm_pw:
                    flash("New passwords do not match.", "error")
                    return redirect(url_for("auth.profile"))

                db.execute(
                    "UPDATE users SET password = ? WHERE id = ?",
                    (generate_password_hash(new_pw), session["user_id"]),
                )
                db.commit()
                flash("Password updated successfully.", "success")
                return redirect(url_for("auth.profile"))

            name = request.form.get("name", "").strip()
            student_id = request.form.get("student_id", "").strip()
            department = request.form.get("department", "").strip()

            if not name or len(name) > 100:
                flash("A valid name (up to 100 characters) is required.", "error")
                return redirect(url_for("auth.profile"))

            if len(student_id) > 40 or len(department) > 80:
                flash("Student ID or department exceeds maximum length.", "error")
                return redirect(url_for("auth.profile"))

            db.execute(
                """
                UPDATE users
                SET name = ?, student_id = ?, department = ?
                WHERE id = ?
                """,
                (name, student_id or None, department or None, session["user_id"]),
            )
            db.commit()
            session["name"] = name
            flash("Profile updated successfully.", "success")
            return redirect(url_for("auth.profile"))

        stats = db.execute(
            """
            SELECT
                (SELECT COUNT(*) FROM items WHERE user_id = ?) AS total_reports,
                (SELECT COUNT(*) FROM items WHERE user_id = ? AND status = 'Recovered') AS recovered_reports,
                (SELECT COUNT(*) FROM claims WHERE user_id = ?) AS total_claims,
                (SELECT COUNT(*) FROM claims WHERE user_id = ? AND status = 'Approved') AS approved_claims
            """,
            (user["id"], user["id"], user["id"], user["id"]),
        ).fetchone()

        return render_template("profile.html", user=user, stats=stats)
    finally:
        db.close()
