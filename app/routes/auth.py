
import re
import secrets
import sqlite3
import hashlib

from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from functools import wraps
from urllib.parse import urlparse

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

from app.db import get_db

from app.services.alerts import (
    MailError,
    app_base_url,
    mail_settings,
    smtp_send,
)


def is_safe_next(target):
    """Only allow redirects to a plain path on this site."""
    if not target or not target.startswith("/") or target.startswith("//"):
        return False

    if "\\" in target or any(
        ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in target
    ):
        return False

    parsed = urlparse(target)
    return not parsed.scheme and not parsed.netloc


bp = Blueprint("auth", __name__, url_prefix="/auth")

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MIN_PASSWORD_LENGTH = 8
RESET_TOKEN_MINUTES = 30


# ---------- helpers ----------

def get_csrf_token():
    """Return this session's CSRF token (create it once)."""
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(16)

    return session["csrf_token"]


def check_csrf():
    """Stop any POST that does not carry the session's CSRF token."""
    sent = request.form.get("csrf_token", "")

    if not sent or not secrets.compare_digest(
        sent, session.get("csrf_token", "")
    ):
        abort(
            400,
            "Invalid or missing form token. Please reload the page and try again.",
        )


def login_required(view):
    """Decorator for pages that need a logged-in user."""

    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            flash("Please log in first.", "warning")
            return redirect(
                url_for("auth.login", next=request.path)
            )

        return view(*args, **kwargs)

    return wrapped


def admin_required(view):
    """
    Allow access only to authenticated admin users.

    This decorator must be used together with login_required.
    """

    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            flash("Please log in first.", "warning")
            return redirect(
                url_for("auth.login", next=request.path)
            )

        if g.user["role"] != "admin":
            abort(403)

        return view(*args, **kwargs)

    return wrapped


def validate_password(password, confirm):
    """Validate a new password."""
    errors = {}

    if len(password) < MIN_PASSWORD_LENGTH:
        errors["password"] = (
            f"Password must be at least {MIN_PASSWORD_LENGTH} characters."
        )

    elif not (
        any(c.isalpha() for c in password)
        and any(c.isdigit() for c in password)
    ):
        errors["password"] = (
            "Password must contain at least one letter and one number."
        )

    elif len(password) > 128:
        errors["password"] = (
            "Password must be 128 characters or fewer."
        )

    if "password" not in errors and password != confirm:
        errors["confirm"] = "Passwords do not match."

    return errors


def validate_registration(name, email, password, confirm):
    """Return a dict of field -> error message."""
    errors = {}

    if not name:
        errors["name"] = "Name is required."

    elif len(name) > 100:
        errors["name"] = "Name must be 100 characters or fewer."

    if not email:
        errors["email"] = "Email is required."

    elif len(email) > 254 or not EMAIL_PATTERN.match(email):
        errors["email"] = "Enter a valid email address."

    errors.update(validate_password(password, confirm))

    return errors


def get_reset_token(token):
    """Return a valid, unused password-reset token record."""
    if not token or len(token) > 200:
        return None

    token_hash = hashlib.sha256(
        token.encode("utf-8")
    ).hexdigest()

    record = get_db().execute(
        """
        SELECT id, user_id, expires_at
        FROM password_reset_tokens
        WHERE token_hash = ?
          AND used_at IS NULL
        """,
        (token_hash,),
    ).fetchone()

    if record is None:
        return None

    try:
        expiry = datetime.fromisoformat(record["expires_at"])

        if expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)

    except (ValueError, TypeError):
        return None

    if datetime.now(timezone.utc) >= expiry:
        return None

    return record


def send_password_reset_email(email, token):
    """Send a password-reset link using the existing SMTP service."""
    settings = mail_settings()

    if settings is None:
        raise MailError("Email is not configured.")

    reset_url = (
        f"{app_base_url()}"
        f"{url_for('auth.reset_password', token=token)}"
    )

    message = EmailMessage()
    message["Subject"] = "ScholarPath AI - Password Reset"
    message["From"] = settings["sender"]
    message["To"] = email

    message.set_content(
        f"""Hello,

We received a request to reset your ScholarPath AI password.

Open the following link to create a new password:

{reset_url}

This link expires in {RESET_TOKEN_MINUTES} minutes.

If you did not request this password reset, you can ignore this email.

ScholarPath AI Team
"""
    )

    smtp_send(message)


# ---------- load current user on every request ----------

@bp.before_app_request
def load_logged_in_user():
    """Load the logged-in user's information, including role."""

    user_id = session.get("user_id")
    g.user = None

    if user_id is not None:
        g.user = get_db().execute(
            """
            SELECT id, name, email, role
            FROM users
            WHERE id = ?
            """,
            (user_id,),
        ).fetchone()


# ---------- registration ----------

@bp.route("/register", methods=("GET", "POST"))
def register():
    if g.user:
        return redirect(url_for("index"))

    form = {
        "name": "",
        "email": "",
    }

    errors = {}

    if request.method == "POST":
        check_csrf()

        form["name"] = request.form.get("name", "").strip()
        form["email"] = request.form.get("email", "").strip().lower()

        password = request.form.get("password", "")
        confirm = request.form.get("confirm", "")

        errors = validate_registration(
            form["name"],
            form["email"],
            password,
            confirm,
        )

        if not errors:
            db = get_db()

            try:
                # New registrations always receive student role.
                # Never accept role from the registration form.
                db.execute(
                    """
                    INSERT INTO users (
                        name,
                        email,
                        password_hash
                    )
                    VALUES (?, ?, ?)
                    """,
                    (
                        form["name"],
                        form["email"],
                        generate_password_hash(password),
                    ),
                )

                db.commit()

            except sqlite3.IntegrityError:
                errors["email"] = (
                    "An account with this email already exists."
                )

            else:
                flash(
                    "Account created. Please log in.",
                    "success",
                )

                return redirect(url_for("auth.login"))

    return render_template(
        "auth/register.html",
        form=form,
        errors=errors,
    )


# ---------- login ----------

@bp.route("/login", methods=("GET", "POST"))
def login():
    if g.user:
        if g.user["role"] == "admin":
            return redirect(url_for("admin.dashboard"))

        return redirect(url_for("index"))

    email = ""
    error = None

    next_page = (
        request.args.get("next")
        or request.form.get("next")
        or ""
    )

    if request.method == "POST":
        check_csrf()

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        user = get_db().execute(
            """
            SELECT id, password_hash
            FROM users
            WHERE email = ?
            """,
            (email,),
        ).fetchone()

        if user is None or not check_password_hash(
            user["password_hash"], password
        ):
            error = "Incorrect email or password."

        else:
            session.clear()
            session["user_id"] = user["id"]

            # Load role to choose the appropriate landing page.
            logged_in_user = get_db().execute(
                "SELECT role FROM users WHERE id = ?",
                (user["id"],),
            ).fetchone()

            if is_safe_next(next_page):
                return redirect(next_page)

            if logged_in_user["role"] == "admin":
                return redirect(url_for("admin.dashboard"))

            return redirect(url_for("index"))

    return render_template(
        "auth/login.html",
        email=email,
        error=error,
        next=next_page,
    )


# ---------- forgot password ----------

@bp.route("/forgot-password", methods=("GET", "POST"))
def forgot_password():
    if g.user:
        return redirect(url_for("index"))

    email = ""

    if request.method == "POST":
        check_csrf()

        email = request.form.get("email", "").strip().lower()

        if not email or len(email) > 254 or not EMAIL_PATTERN.match(email):
            flash(
                "Please enter a valid email address.",
                "danger",
            )

            return render_template(
                "auth/forgot_password.html",
                email=email,
            )

        db = get_db()

        user = db.execute(
            """
            SELECT id, email
            FROM users
            WHERE email = ?
            """,
            (email,),
        ).fetchone()

        if user:
            now = datetime.now(timezone.utc)

            token = secrets.token_urlsafe(32)

            token_hash = hashlib.sha256(
                token.encode("utf-8")
            ).hexdigest()

            expires_at = (
                now + timedelta(minutes=RESET_TOKEN_MINUTES)
            ).isoformat()

            # Invalidate previous unused tokens for this user.
            db.execute(
                """
                UPDATE password_reset_tokens
                SET used_at = ?
                WHERE user_id = ?
                  AND used_at IS NULL
                """,
                (now.isoformat(), user["id"]),
            )

            db.execute(
                """
                INSERT INTO password_reset_tokens
                    (user_id, token_hash, expires_at)
                VALUES (?, ?, ?)
                """,
                (
                    user["id"],
                    token_hash,
                    expires_at,
                ),
            )

            db.commit()

            try:
                send_password_reset_email(
                    user["email"],
                    token,
                )

            except MailError as error:
                current_app.logger.warning(
                    "Password reset email could not be sent: %s",
                    error,
                )

                # Invalidate token if email delivery failed.
                db.execute(
                    """
                    UPDATE password_reset_tokens
                    SET used_at = ?
                    WHERE token_hash = ?
                      AND used_at IS NULL
                    """,
                    (
                        now.isoformat(),
                        token_hash,
                    ),
                )

                db.commit()

            except Exception:
                current_app.logger.exception(
                    "Unexpected password reset email error."
                )

                db.execute(
                    """
                    UPDATE password_reset_tokens
                    SET used_at = ?
                    WHERE token_hash = ?
                      AND used_at IS NULL
                    """,
                    (
                        now.isoformat(),
                        token_hash,
                    ),
                )

                db.commit()

        # Same response whether the account exists or not.
        flash(
            "If an account exists with that email, "
            "a password reset link will be sent.",
            "info",
        )

        return redirect(
            url_for("auth.forgot_password")
        )

    return render_template(
        "auth/forgot_password.html",
        email=email,
    )


# ---------- reset password ----------

@bp.route("/reset-password/<token>", methods=("GET", "POST"))
def reset_password(token):
    if g.user:
        return redirect(url_for("index"))

    record = get_reset_token(token)

    if record is None:
        flash(
            "This password reset link is invalid or has expired. "
            "Please request a new one.",
            "danger",
        )

        return redirect(
            url_for("auth.forgot_password")
        )

    errors = {}

    if request.method == "POST":
        check_csrf()

        password = request.form.get("password", "")
        confirm = request.form.get("confirm", "")

        errors = validate_password(password, confirm)

        if not errors:
            db = get_db()

            now = datetime.now(timezone.utc).isoformat()

            # Recheck token inside the update transaction.
            db.execute("BEGIN IMMEDIATE")

            try:
                current_record = get_reset_token(token)

                if current_record is None:
                    db.rollback()

                    flash(
                        "This reset link is invalid or has expired.",
                        "danger",
                    )

                    return redirect(
                        url_for("auth.forgot_password")
                    )

                db.execute(
                    """
                    UPDATE users
                    SET password_hash = ?
                    WHERE id = ?
                    """,
                    (
                        generate_password_hash(password),
                        current_record["user_id"],
                    ),
                )

                # Invalidate all reset tokens belonging to this user.
                db.execute(
                    """
                    UPDATE password_reset_tokens
                    SET used_at = ?
                    WHERE user_id = ?
                      AND used_at IS NULL
                    """,
                    (
                        now,
                        current_record["user_id"],
                    ),
                )

                db.commit()

            except Exception:
                db.rollback()
                raise

            session.clear()

            flash(
                "Your password has been reset successfully. "
                "Please log in with your new password.",
                "success",
            )

            return redirect(
                url_for("auth.login")
            )

    return render_template(
        "auth/reset_password.html",
        errors=errors,
        token=token,
    )


# ---------- logout ----------

@bp.route("/logout", methods=("POST",))
def logout():
    check_csrf()

    session.clear()

    flash(
        "You have been logged out.",
        "info",
    )

    return redirect(url_for("index"))
